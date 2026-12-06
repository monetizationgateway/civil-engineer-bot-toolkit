#!/usr/bin/env python3
"""drawing_set.py - read a US construction/permit drawing SET (PDF): sheet index, title blocks, scales, schedules, crops.

What it does
  index      page-by-page: sheet number (A1.1, A-101, S2.0 ...), sheet title, discipline, scale(s) found, page size, plus the sheet-index
             table if the set has one (cross-checked against the pages actually present).
  schedules  finds tables with pdfplumber and classifies door / window / room-finish / other schedules by their header words, writes one CSV each.
  crops      renders a page region (or the title block) to PNG so a vision model or a person can read what text extraction cannot (pypdfium2).
  measure    converts a length measured on the PDF (points) to real feet-inches using the sheet scale.
  ocr        OCR of one crop with Tesseract (a fallback; CAD stroke fonts read badly, see README).
Works on vector PDFs with real text (CAD/Revit "print to PDF"). Scanned sets (image only) need `ocr` on crops; no automatic table reading there.
Assumptions: US sheet numbering (discipline letter + digits), architectural scales (1/4" = 1'-0"), tables drawn with ruling lines or aligned text.
Status: tested only on synthetic sets built by tests/make_synthetic_set.py and on this toolkit's own design_from_brief set.pdf (see README).
Usage
  python drawing_set.py index set.pdf -o out_dir
  python drawing_set.py crops set.pdf --page 3 --bbox 0.55,0.80,1,1 -o crop.png     (bbox as fractions of the page: x0,y0,x1,y1; top-left origin)
  python drawing_set.py measure --pts 144 --scale '1/4" = 1'-0"'
"""
import argparse, csv, json, os, re, sys
import pdfplumber
import pypdfium2 as pdfium

SHEET_RE = re.compile(r'\b([A-Z]{1,2})[- ]?(\d{1,3})(?:[.\-](\d{1,2}))?\b')
SHEET_STRICT = re.compile(r'^([A-Z]{1,2})[- ]?(\d{1,3})(?:[.\-](\d{1,2}))?$')
DISC = {'G': 'General', 'C': 'Civil', 'L': 'Landscape', 'S': 'Structural', 'A': 'Architectural', 'I': 'Interiors', 'F': 'Fire protection',
        'P': 'Plumbing', 'M': 'Mechanical', 'E': 'Electrical', 'T': 'Telecom', 'AS': 'Architectural site', 'D': 'Demolition', 'Q': 'Equipment'}
SCALE_RES = [
    re.compile(r"""(\d+)\s*/\s*(\d+)\s*(?:"|''|in|inch)?\s*=\s*(\d+)\s*(?:'|ft|feet)\s*-?\s*(\d+)?\s*(?:"|''|in)?""", re.I),    # 1/4" = 1'-0"
    re.compile(r"""(\d+(?:\.\d+)?)\s*(?:"|in|inch)\s*=\s*(\d+)\s*(?:'|ft|feet)""", re.I),                                     # 1" = 20'
    re.compile(r'\b1\s*:\s*(\d{1,4})\b'),                                                                                   # 1:48
    re.compile(r'\b(NTS|NOT TO SCALE)\b', re.I),
]
TITLE_KEYS = ('PLAN', 'ELEVATION', 'SECTION', 'DETAIL', 'SCHEDULE', 'NOTES', 'SITE', 'COVER', 'INDEX', 'FRAMING', 'FOUNDATION', 'ROOF', 'DIAGRAM', 'LEGEND')


def scale_ratio(text):
    """'1/4" = 1'-0"' -> paper inches per real foot (0.25); '1:48' -> 0.25; NTS -> None."""
    t = text.replace('\u201d', '"').replace('\u2019', "'").replace('\u2032', "'").replace('\u2033', '"')
    m = SCALE_RES[0].search(t)
    if m:
        n, d, ft, inch = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        real_ft = ft + (int(inch) / 12 if inch else 0)
        return (n / d) / real_ft if real_ft else None
    m = SCALE_RES[1].search(t)
    if m: return float(m.group(1)) / float(m.group(2))
    m = SCALE_RES[2].search(t)
    if m: return 12.0 / int(m.group(1))
    return None

def find_scales(text):
    out = []
    for line in re.split(r'[\n|]', text):
        if re.search(r'scale|[=:]', line, re.I):
            r = scale_ratio(line)
            if r: out.append(dict(text=line.strip(), paper_in_per_ft=round(r, 5)))
            elif SCALE_RES[3].search(line): out.append(dict(text=line.strip(), paper_in_per_ft=None))
    seen, uniq = set(), []
    for s in out:
        if s['text'] not in seen: seen.add(s['text']); uniq.append(s)
    return uniq

def measure(points, scale_text):
    """PDF points (1/72 in) -> real feet using a scale string. Returns (feet, 'ft-in string')."""
    r = scale_ratio(scale_text)
    if not r: raise ValueError(f'cannot read scale {scale_text!r}')
    ft = points / 72.0 / r
    inches = round(ft * 12 * 8) / 8; f, i = divmod(inches, 12)
    return ft, f"{int(f)}'-{i:g}\""

def _clip(page, bbox):
    """bbox is (x0, top, x1, bottom) in points, top-left origin, y downward."""
    x0, y0, x1, y1 = bbox
    x0, x1 = max(0, min(page.width, x0)), max(0, min(page.width, x1))
    y0, y1 = max(0, min(page.height, y0)), max(0, min(page.height, y1))
    if x1 <= x0 or y1 <= y0: return page
    return page.crop((x0, y0, x1, y1))

def _text(page, clip=None):
    src = _clip(page, clip) if clip else page
    return src.extract_text() or ''

def _words(page):
    """x0, top, x1, bottom, word - same order as the old get_text('words') tuple, top-left origin."""
    return [(w['x0'], w['top'], w['x1'], w['bottom'], w['text'], 0, 0, 0) for w in page.extract_words()]

def sheet_id_from_block(page):
    """Look for a sheet number in the title-block region (bottom-right quarter first, then anywhere); return (id, title_guess)."""
    W, H = page.width, page.height
    regions = [(W * .55, H * .72, W, H), (0, H * .85, W, H), None]
    for reg in regions:
        txt = _text(page, reg)
        lines = [l.strip() for l in txt.splitlines() if l.strip()]
        for i, l in enumerate(lines):
            m = SHEET_STRICT.match(l) or re.match(r'^(?:SHEET|DWG|NO\.?)\s*[:#]?\s*([A-Z]{1,2}[- ]?\d{1,3}(?:[.\-]\d{1,2})?)\b', l, re.I)
            if m:
                sid = m.group(0) if SHEET_STRICT.match(l) else m.group(1)
                return sid.upper().replace(' ', ''), None
        for l in lines:                      # e.g. "A1.1   FIRST FLOOR PLAN"
            m = re.match(r'^([A-Z]{1,2}[- ]?\d{1,3}(?:[.\-]\d{1,2})?)\s{1,}(.+)$', l)
            if m and any(k in m.group(2).upper() for k in TITLE_KEYS):
                return m.group(1).upper().replace(' ', ''), m.group(2).strip()
    return None, None

def title_guess(page, sid):
    W, H = page.width, page.height
    lines = [l.strip() for l in _text(page, (0, H * .72, W, H)).splitlines() if l.strip()]
    for l in lines:
        if sid and sid in l.upper().replace(' ', ''):
            rest = re.sub(r'^\s*' + re.escape(sid[0]) + r'.*?\d\S*\s+', '', l, count=1)
            if rest and rest != l: return rest.strip()
    cands = [l for l in lines if any(k in l.upper() for k in TITLE_KEYS) and len(l) < 80]
    return cands[0] if cands else None

CLASS = [('door_schedule', ('DOOR',)), ('window_schedule', ('WINDOW', 'GLAZ')), ('room_schedule', ('ROOM', 'FINISH', 'FLOOR', 'CEILING', 'AREA')),
         ('wall_types', ('WALL TYPE', 'ASSEMBLY')), ('footing_schedule', ('FOOTING',)), ('beam_schedule', ('BEAM', 'HEADER', 'LINTEL'))]

def classify_table(rows, above_text=''):
    head = ' '.join(' '.join(str(c or '') for c in r) for r in rows[:2]).upper() + ' ' + above_text.upper()
    for name, keys in CLASS:
        if any(k in head for k in keys): return name
    return 'other'

def tables_on_page(page):
    res = []
    try: tabs = page.find_tables()
    except Exception: return res
    for t in tabs or []:
        rows = t.extract()
        if not rows or len(rows) < 2 or max(len(r) for r in rows) < 2: continue
        above = _text(page, (t.bbox[0], max(0, t.bbox[1] - 28), t.bbox[2], t.bbox[1]))
        res.append(dict(kind=classify_table(rows, above), bbox=[round(v, 1) for v in t.bbox], rows=[[('' if c is None else str(c).replace('\n', ' ').strip()) for c in r] for r in rows]))
    return res

def parse_index_table(page):
    """A sheet-index table: rows of (sheet no., title). Returns list of dict."""
    out = []
    for t in tables_on_page(page):
        for r in t['rows']:
            cells = [c for c in r if c]
            if len(cells) >= 2 and SHEET_STRICT.match(cells[0].upper().replace(' ', '')): out.append(dict(sheet=cells[0].upper().replace(' ', ''), title=cells[1]))
    if out: return out
    for l in _text(page).splitlines():
        m = re.match(r'^\s*([A-Z]{1,2}[- ]?\d{1,3}(?:[.\-]\d{1,2})?)\s{2,}(.+?)\s*$', l)
        if m: out.append(dict(sheet=m.group(1).upper().replace(' ', ''), title=m.group(2)))
    return out

def index_set(pdf, out_dir=None, dpi=110):
    pages, listed = [], []
    with pdfplumber.open(pdf) as doc:
        for i, page in enumerate(doc.pages):
            text = _text(page); sid, t0 = sheet_id_from_block(page)
            title = t0 or title_guess(page, sid)
            disc = DISC.get((re.match(r'[A-Z]+', sid).group(0) if sid else ''), None) if sid else None
            if sid and sid[:2] in DISC: disc = DISC[sid[:2]]
            tabs = tables_on_page(page)
            idx = parse_index_table(page) if ('INDEX' in text.upper() or 'SHEET LIST' in text.upper()) else []
            listed += idx
            pages.append(dict(page=i + 1, sheet=sid, title=title, discipline=disc, scales=find_scales(text), size_in=[round(page.width / 72, 1), round(page.height / 72, 1)],
                              rotation=int(page.rotation or 0), text_chars=len(text.strip()), scanned_suspect=len(text.strip()) < 40 and bool(page.images),
                              tables=[dict(kind=t['kind'], rows=len(t['rows']), cols=max(len(r) for r in t['rows'])) for t in tabs]))
            if out_dir:
                for k, t in enumerate(tabs):
                    os.makedirs(os.path.join(out_dir, 'schedules'), exist_ok=True)
                    with open(os.path.join(out_dir, 'schedules', f'p{i + 1}_{k + 1}_{t["kind"]}.csv'), 'w', newline='') as f: csv.writer(f).writerows(t['rows'])
    present = {p['sheet'] for p in pages if p['sheet']}
    res = dict(file=os.path.basename(pdf), pages=len(pages), sheets=pages, index_table=listed,
               index_missing_from_pdf=sorted({x['sheet'] for x in listed} - present), pdf_not_in_index=sorted(present - {x['sheet'] for x in listed}) if listed else [])
    if out_dir:
        os.makedirs(out_dir, exist_ok=True); json.dump(res, open(os.path.join(out_dir, 'index.json'), 'w'), indent=1)
    return res

def crop_png(pdf, page_no, bbox_frac, out, dpi=200):
    """bbox as fractions of the page (x0,y0,x1,y1) with top-left origin. Writes a PNG for a vision model or a person."""
    x0, y0, x1, y1 = bbox_frac
    doc = pdfium.PdfDocument(pdf)
    try:
        page = doc[page_no - 1]
        W, H = page.get_width(), page.get_height()
        # pypdfium2 crop is (left, bottom, right, top) amounts cut from each edge, in canvas units, after rotation.
        bmp = page.render(scale=dpi / 72.0, crop=(W * x0, H * (1 - y1), W * (1 - x1), H * y0), rev_byteorder=True)
        bmp.to_pil().save(out)
    finally:
        doc.close()
    return out

def ocr_png(path, psm=6):
    import pytesseract; from PIL import Image
    return pytesseract.image_to_string(Image.open(path), config=f'--psm {psm}').strip()

def door_window_counts(tables):
    """From classified tables (rows incl. header) count doors / windows by a QTY column when there is one, else by rows."""
    out = {}
    for t in tables:
        if t['kind'] not in ('door_schedule', 'window_schedule'): continue
        hdr = [c.upper() for c in t['rows'][0]]; q = next((i for i, c in enumerate(hdr) if c in ('QTY', 'QTY.', 'COUNT', 'NO.', 'NO')), None)
        n = 0
        for r in t['rows'][1:]:
            if not any(r): continue
            try: n += int(float(r[q])) if q is not None and r[q] else 1
            except ValueError: n += 1
        out[t['kind']] = out.get(t['kind'], 0) + n
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('index'); a.add_argument('pdf'); a.add_argument('-o', '--out', required=True)
    c = sub.add_parser('crops'); c.add_argument('pdf'); c.add_argument('--page', type=int, required=True); c.add_argument('--bbox', default='0.55,0.8,1,1'); c.add_argument('-o', '--out', required=True); c.add_argument('--dpi', type=int, default=200)
    m = sub.add_parser('measure'); m.add_argument('--pts', type=float, required=True); m.add_argument('--scale', required=True)
    o = sub.add_parser('ocr'); o.add_argument('png'); o.add_argument('--psm', type=int, default=6)
    n = ap.parse_args()
    if n.cmd == 'index': print(json.dumps(index_set(n.pdf, n.out), indent=1))
    elif n.cmd == 'crops': print(crop_png(n.pdf, n.page, [float(v) for v in n.bbox.split(',')], n.out, n.dpi))
    elif n.cmd == 'measure': print(measure(n.pts, n.scale))
    else: print(ocr_png(n.png, n.psm))

if __name__ == '__main__': main()
