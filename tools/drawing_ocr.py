#!/usr/bin/env python3
"""drawing_ocr.py - OCR dimension strings off CAD-exported drawing PDFs.

Why: on some CAD-exported sheets the dimension text is either in a font with no
ToUnicode map (garbage when extracted) or drawn as outlined vector paths (no text at all).
So we render each page with pypdfium2 at high DPI and OCR it with Tesseract.

Method
  1. --mode vector (default, for CAD exports): rebuild a text-only page from the small vector
     paths (glyph strokes), dropping walls, dimension lines and 45-degree tick marks.
     --mode raster (scans): use the page as is. Render with /Rotate applied at --dpi (600).
  2. Grey -> Otsu threshold (OpenCV).
  3. Keep only character-sized connected components (this strips walls and dimension lines),
     group them into text blobs, and OCR each blob (psm 6, dimension-character whitelist) at
     0/90/270 deg, keeping the orientation that reads best.
  4. Merge neighbouring words on the same line, then keep only strings that look like
     dimensions:  metres 1.51 / 0.115 ; mm 120mm / 120 MM ; feet-inch 3'-1"  [4'-11"]  6'
     inches 9"  4.5" ; level marks +2'9"  +0.84  -1.51  NGL-4'11" ; sizes 9"x12" 0.61x0.61.
  5. CSV: page,file,rotation,text,kind,value_m,x0,y0,x1,y1 (pixels in the upright page render),conf

Usage
  python drawing_ocr.py in1.pdf [in2.pdf ...] -o out.csv [--dpi 600] [--pages 1,2] [--png-dir dir]
Needs: tesseract binary (apt install tesseract-ocr), pytesseract, opencv-python-headless, pypdfium2, pdfplumber.
Limits (tested on exported sheets whose text was exploded to strokes): Tesseract reads these exploded
         SHX-style stroke fonts poorly (low hit rate, see REPORT). Use --crops-dir to get every text
         blob as an image and read those with a vision model or by eye. OCR also mistakes ' and " very often, can merge two stacked dimensions, and reads
         title-block / notes text as well. Always review against the drawing.
"""
import argparse, csv, os, re, sys
import numpy as np
import cv2
import pytesseract
import pdfplumber
import pypdfium2 as pdfium
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tempfile
# whitelist goes in a tesseract config file (quotes in it break pytesseract's shlex parsing)
WL_CFG = os.path.join(tempfile.gettempdir(), "drawing_ocr_whitelist.cfg")
with open(WL_CFG, "w") as _fh:
    _fh.write("tessedit_char_whitelist 0123456789.'\"-+[]()xX/mMNGL\n")

FT = r"\d{1,3}'\s*-?\s*\d{0,2}(?:\s*\d/\d)?\s*\"?"          # 3'-1"  4'11"  30'
INCH = r"\d{1,2}(?:\.\d)?\s*\""                               # 9"  4.5"
MET = r"\d{1,2}\.\d{2,3}"                                      # 1.51  0.115
MM = r"\d{2,4}\s*(?:mm|MM|Mm)"                                 # 120mm
PATTERNS = [
    ("level", re.compile(rf"^(?:NGL|GL|FFL|TOS)?\s*[+\-±]\s*(?:{FT}|{MET}|0'?\s*-?\s*0\"?)$")),
    ("size", re.compile(rf"^(?:{INCH}|{MET}|{FT})\s*[xX×]\s*(?:{INCH}|{MET}|{FT})$")),
    ("ft-in", re.compile(rf"^\[?\(?{FT}\]?\)?$")),
    ("inch", re.compile(rf"^\[?{INCH}\]?$")),
    ("mm", re.compile(rf"^{MM}$")),
    ("m", re.compile(rf"^{MET}\s*(?:m|M)?$")),
]

def to_metres(kind, s):
    s2 = s.replace('[', '').replace(']', '').replace('(', '').replace(')', '').replace('NGL', '').replace('GL', '')
    try:
        if kind == 'm': return float(re.findall(r"\d+\.\d+", s2)[0])
        if kind == 'mm': return float(re.findall(r"\d+", s2)[0]) / 1000
        if kind in ('ft-in', 'level'):
            m = re.search(r"([+\-])?\s*(\d+)'\s*-?\s*(\d{0,2})", s2)
            if m:
                v = (int(m.group(2)) * 12 + (int(m.group(3)) if m.group(3) else 0)) * 0.0254
                return -v if m.group(1) == '-' else v
            m = re.search(r"([+\-])\s*(\d+\.\d+)", s2)
            if m: return float(m.group(1) + m.group(2))
        if kind == 'inch': return float(re.findall(r"\d+(?:\.\d)?", s2)[0]) * 0.0254
    except Exception:
        pass
    return None

def classify(text):
    t = text.strip().replace('’', "'").replace('‘', "'").replace('”', '"').replace('“', '"').replace("''", '"')
    t = re.sub(r"\s+", " ", t)
    for kind, rx in PATTERNS:
        if rx.match(t):
            return kind, t
    return None, t

def preprocess(img):
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    _, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    inv = 255 - bw
    # remove long straight lines (dimension/extension lines) that are longer than ~1 char
    for k in ((60, 1), (1, 60)):
        ker = cv2.getStructuringElement(cv2.MORPH_RECT, k)
        lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, ker)
        inv = cv2.subtract(inv, lines)
    return 255 - inv

def ocr_words(img, rot):
    """rot: 0 or 90 (clockwise rotation applied before OCR). Returns words with bbox in upright coords."""
    H, W = img.shape[:2]
    work = img if rot == 0 else cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    d = pytesseract.image_to_data(work, config="--psm 11 -c preserve_interword_spaces=1",
                                  output_type=pytesseract.Output.DICT)
    out = []
    for i, txt in enumerate(d['text']):
        txt = (txt or '').strip()
        if not txt: continue
        x, y, w, h, c = d['left'][i], d['top'][i], d['width'][i], d['height'][i], float(d['conf'][i])
        if rot == 90:   # rotated image coords (xr,yr) -> upright: x = yr, y = H-1-xr
            x0, x1 = y, y + h
            y0, y1 = H - (x + w), H - x
        else:
            x0, y0, x1, y1 = x, y, x + w, y + h
        out.append(dict(text=txt, x0=x0, y0=y0, x1=x1, y1=y1, conf=c, rot=rot,
                        block=d['block_num'][i], line=(d['block_num'][i], d['par_num'][i], d['line_num'][i])))
    return out

def merge_line_words(words):
    """join words Tesseract put on the same line and that are close together"""
    by = {}
    for w in words: by.setdefault((w['rot'],) + w['line'], []).append(w)
    merged = []
    for key, ws in by.items():
        ws.sort(key=lambda w: (w['x0'] if w['rot'] == 0 else -w['y1']))
        cur = None
        for w in ws:
            if cur is None: cur = dict(w); continue
            gap = (w['x0'] - cur['x1']) if w['rot'] == 0 else (cur['y0'] - w['y1'])
            hgt = (cur['y1'] - cur['y0']) if w['rot'] == 0 else (cur['x1'] - cur['x0'])
            if gap < 0.8 * hgt:
                cur['text'] += ' ' + w['text']
                cur.update(x0=min(cur['x0'], w['x0']), y0=min(cur['y0'], w['y0']),
                           x1=max(cur['x1'], w['x1']), y1=max(cur['y1'], w['y1']),
                           conf=min(cur['conf'], w['conf']))
            else:
                merged.append(cur); cur = dict(w)
        if cur: merged.append(cur)
    return merged

def candidates(words):
    """single words + merged phrases + bracket splits, each classified"""
    seen, out = set(), []
    pool = list(words) + merge_line_words(words)
    for w in pool:
        parts = [w['text']]
        # split "0.94 [3'-1"]" style into metre + bracket
        parts += re.findall(r"\[[^\]]+\]", w['text'])
        parts += re.findall(r"\d{1,2}\.\d{2,3}", w['text']) if re.search(r"\d\.\d{2}", w['text']) else []
        for p in parts:
            kind, t = classify(p)
            if not kind: continue
            k = (t, round(w['x0'] / 20), round(w['y0'] / 20))
            if k in seen: continue
            seen.add(k)
            out.append(dict(w, text=t, kind=kind, value_m=to_metres(kind, t)))
    return out


def text_blobs(img, dpi, prefiltered=False):
    """Find clusters of character-sized connected components (lines/walls are dropped
    because they are too long). Returns (mask_image, list of (x0,y0,x1,y1))."""
    _, bw = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    hmin, hmax = 0.025 * dpi, 0.16 * dpi          # char heights 0.6-4 mm on the sheet (tunable)
    # strip straight horizontal/vertical runs longer than any character (dimension lines,
    # walls) first, so digits that touch a dimension line are not thrown away with it
    L = int(hmax * 1.1)
    for kx, ky in (() if prefiltered else ((L, 1), (1, L))):
        bw = cv2.subtract(bw, cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (kx, ky))))
    n, lab, st, _ = cv2.connectedComponentsWithStats(bw, 8)
    keep = np.zeros(n, dtype=bool)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        big, small = max(w, h), min(w, h)
        if not prefiltered and (big > hmax or big < 0.012 * dpi): continue
        if prefiltered and big < 0.004 * dpi: continue
        if big < hmin and small < 0.3 * hmin: continue      # specks
        keep[i] = True
    mask = (keep[lab] * 255).astype(np.uint8)
    k = max(3, int(0.03 * dpi))
    grown = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    n2, _, st2, _ = cv2.connectedComponentsWithStats(grown, 8)
    boxes = []
    for i in range(1, n2):
        x, y, w, h, a = st2[i]
        if max(w, h) < 0.05 * dpi: continue
        boxes.append((x, y, x + w, y + h))
    return 255 - mask, boxes

def normalise(t):
    """fix the usual Tesseract confusions on CAD stroke fonts"""
    t = t.strip().replace('’', "'").replace('‘', "'").replace('”', '"').replace('“', '"')
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)          # 0,91 -> 0.91
    t = re.sub(r"^[L\(\{|]", "[", t) if re.search(r"\d'", t) else t
    t = re.sub(r"[J\)\}|]$", "]", t) if t.startswith('[') else t
    t = t.replace('O', '0') if re.fullmatch(r"[\dO.\[\]'\"-]+", t) else t
    return t

def ocr_blob(clean, box, dpi):
    """OCR one blob: try 0/90/270 deg, split into text rows (dimension blocks stack the metre
    value over the [ft-in] value and the two rows often touch), OCR each row with psm 7 with and
    without a digit whitelist, keep the reading that best looks like dimensions."""
    from glyphs_lib import split_rows
    x0, y0, x1, y1 = box
    pad = int(0.02 * dpi)
    crop = clean[max(0, y0-pad):y1+pad, max(0, x0-pad):x1+pad]
    w, h = x1 - x0, y1 - y0
    rots = [0] if w > 1.3 * h else ([90, 270] if h > 1.3 * w else [0, 90, 270])
    best = None
    for r in rots:
        im = crop if r == 0 else cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE if r == 90 else cv2.ROTATE_90_COUNTERCLOCKWISE)
        lines, score = [], 0.0
        for row in split_rows(im):
            row = cv2.copyMakeBorder(row, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)
            opts = []
            for cfg in ("--psm 7", "--psm 7 " + WL_CFG):
                d = pytesseract.image_to_data(row, config=cfg, output_type=pytesseract.Output.DICT)
                ws = [(t.strip(), float(c)) for t, c in zip(d['text'], d['conf']) if t and t.strip()]
                if not ws: continue
                text = normalise(' '.join(t for t, _ in ws)); conf = min(c for _, c in ws)
                sc = conf + (100 if classify(text)[0] else 0)
                opts.append((sc, text, conf))
            if opts:
                o = max(opts); lines.append((o[1], o[2])); score += o[0]
        if lines and (best is None or score > best[0]):
            best = (score, lines, r)
    if not best: return []
    return [dict(text=t, conf=c, rot=best[2], x0=x0, y0=y0, x1=x1, y1=y1) for t, c in best[1]]


def _path_segments(obj):
    """Yield (x0,y0,x1,y1) in pdfplumber top-left coordinates from a line, curve or rect."""
    path = obj.get('path')
    if path:
        cx = cy = start = None
        for item in path:
            op = item[0]
            pts = item[1:]
            if op == 'm':
                cx, cy = pts[0]; start = (cx, cy)
            elif op == 'l':
                x, y = pts[0]; yield (cx, cy, x, y); cx, cy = x, y
            elif op in ('c', 'v', 'y'):          # bezier: flatten through the given points
                coords = []
                for pt in pts:
                    if isinstance(pt, (list, tuple)) and len(pt) == 2: coords.append(pt)
                for a, b in zip([(cx, cy)] + coords, coords):
                    yield (a[0], a[1], b[0], b[1])
                if coords: cx, cy = coords[-1]
            elif op == 'h' and start is not None:
                yield (cx, cy, start[0], start[1]); cx, cy = start
        return
    pts = obj.get('pts') or []
    if len(pts) >= 2:
        for a, b in zip(pts, pts[1:]):
            yield (a[0], a[1], b[0], b[1])
        return
    if obj.get('object_type') == 'rect' or ('width' in obj and 'height' in obj and obj.get('height', 0) and obj.get('width', 0)):
        x0, top, x1, bot = obj['x0'], obj['top'], obj['x1'], obj['bottom']
        yield (x0, top, x1, top); yield (x1, top, x1, bot); yield (x1, bot, x0, bot); yield (x0, bot, x0, top)


def vector_text_image(page, dpi, max_size_pt=7.0):
    """Many CAD PDFs draw dimension text as stroked vector paths (no real text).
    Re-draw only SHORT segments (glyph strokes, <= max_size_pt long) onto a blank raster and
    drop single-segment ~45 deg lines (dimension ticks/arrows). Walls, dimension lines and
    hatching vanish, so OCR sees clean text. Returns a grayscale uint8 image (white background)."""
    import math
    scale = dpi / 72.0
    W, H = page.width, page.height
    img = np.full((max(1, int(round(H * scale))), max(1, int(round(W * scale)))), 255, np.uint8)

    def length(x0, y0, x1, y1):
        return math.hypot(x1 - x0, y1 - y0)

    objects = list(page.lines) + list(page.curves) + list(page.rects)
    # long straight segments = dimension / extension lines; used to recognise tick marks
    longs = []
    items = []  # (segments, linewidth)
    for obj in objects:
        segs = list(_path_segments(obj))
        if not segs: continue
        items.append((segs, float(obj.get('linewidth') or 0.5)))
        for x0, y0, x1, y1 in segs:
            if length(x0, y0, x1, y1) > 3 * max_size_pt:
                longs.append((x0, y0, x1, y1))
    longs_arr = np.array(longs) if longs else np.zeros((0, 4))

    def dist_to_longs(px, py):
        if not len(longs_arr): return 1e9
        a, b = longs_arr[:, :2], longs_arr[:, 2:]
        ab = b - a; ap_ = np.array([px, py]) - a
        t = np.clip((ap_ * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-9), 0, 1)
        return float(np.min(np.linalg.norm(a + ab * t[:, None] - np.array([px, py]), axis=1)))

    for segs, lw in items:
        if len(segs) == 1:
            x0, y0, x1, y1 = segs[0]
            ang = abs(math.degrees(math.atan2(y1 - y0, x1 - x0))) % 180
            # a lone diagonal stroke whose middle sits ON a dimension line is a tick mark;
            # glyph strokes (the 7 in 7.25, apostrophes) look the same but sit off the line
            if (20 < ang < 70 or 110 < ang < 160) and dist_to_longs((x0 + x1) / 2, (y0 + y1) / 2) < 0.35:
                continue
        thick = max(1, int(round((lw or 0.5) * scale)))
        for x0, y0, x1, y1 in segs:
            if length(x0, y0, x1, y1) > max_size_pt: continue
            p1 = (int(round(x0 * scale)), int(round(y0 * scale)))
            p2 = (int(round(x1 * scale)), int(round(y1 * scale)))
            cv2.line(img, p1, p2, 0, thick, lineType=cv2.LINE_AA)
    return img


def render_page_gray(path, pno, dpi=600):
    """Render page pno (0-based) of a PDF to a grayscale uint8 array at the given DPI (pypdfium2)."""
    doc = pdfium.PdfDocument(path)
    try:
        bmp = doc[pno].render(scale=dpi / 72.0, grayscale=True)
        img = np.array(bmp.to_numpy(), copy=True)
        if img.ndim == 3: img = img[..., 0]
        return img
    finally:
        doc.close()


def run(pdfs, out_csv, dpi=600, pages=None, png_dir=None, mode='vector', max_size=7.0, crops_dir=None):
    rows, raw_rows = [], []
    for f in pdfs:
        with pdfplumber.open(f) as pl:
            for pno, pl_page in enumerate(pl.pages):
                if pages and (pno + 1) not in pages: continue
                img = vector_text_image(pl_page, dpi, max_size) if mode == 'vector' else render_page_gray(f, pno, dpi)
                clean, boxes = text_blobs(img, dpi, prefiltered=(mode == 'vector'))
                if png_dir:
                    os.makedirs(png_dir, exist_ok=True)
                    vis = cv2.cvtColor(clean, cv2.COLOR_GRAY2BGR)
                    for b in boxes: cv2.rectangle(vis, b[:2], b[2:], (0, 0, 255), 3)
                    cv2.imwrite(os.path.join(png_dir, f"{os.path.basename(f)[:14]}_p{pno+1}_blobs.png"), vis)
                if crops_dir:   # every text blob as an image, for a person or a vision model to read
                    os.makedirs(crops_dir, exist_ok=True)
                    for bi, (bx0, by0, bx1, by1) in enumerate(boxes):
                        if max(bx1 - bx0, by1 - by0) < 0.08 * dpi: continue
                        cv2.imwrite(os.path.join(crops_dir, f"{os.path.basename(f)[:14]}_p{pno+1}_{bi:04d}_{bx0}_{by0}.png"),
                                    clean[max(0, by0-10):by1+10, max(0, bx0-10):bx1+10])
                words = []
                for b in boxes: words += ocr_blob(clean, b, dpi)
                for w in words: w['line'] = (id(w),); w['block'] = 0
                raw_rows.extend(dict(page=pno + 1, file=os.path.basename(f), rotation=w['rot'], text=w['text'],
                                     x0=w['x0'], y0=w['y0'], x1=w['x1'], y1=w['y1'], conf=w['conf']) for w in words)
                for c in candidates(words):
                    rows.append(dict(page=pno + 1, file=os.path.basename(f), rotation=c['rot'], text=c['text'],
                                     kind=c['kind'], value_m=None if c['value_m'] is None else round(c['value_m'], 4),
                                     x0=c['x0'], y0=c['y0'], x1=c['x1'], y1=c['y1'], conf=round(c['conf'], 1)))
    with open(out_csv, 'w', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=['page', 'file', 'rotation', 'text', 'kind', 'value_m', 'x0', 'y0', 'x1', 'y1', 'conf'])
        wr.writeheader(); wr.writerows(rows)
    with open(os.path.splitext(out_csv)[0] + '_raw.csv', 'w', newline='') as fh:   # every OCR reading, for review
        wr = csv.DictWriter(fh, fieldnames=['page', 'file', 'rotation', 'text', 'x0', 'y0', 'x1', 'y1', 'conf'])
        wr.writeheader(); wr.writerows(raw_rows)
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pdfs', nargs='+'); ap.add_argument('-o', '--out', default='dimensions.csv')
    ap.add_argument('--dpi', type=int, default=600); ap.add_argument('--pages', default='')
    ap.add_argument('--png-dir', default=None)
    ap.add_argument('--mode', choices=['vector', 'raster'], default='vector',
                    help="vector: OCR only small vector paths (CAD exports); raster: OCR the full render (scans)")
    ap.add_argument('--crops-dir', default=None, help='also save every text blob as a PNG (for vision/manual reading)')
    ap.add_argument('--max-glyph-pt', type=float, default=7.0, help='longest stroke kept as text (points)')
    a = ap.parse_args()
    pg = [int(x) for x in a.pages.split(',') if x] or None
    rows = run(a.pdfs, a.out, a.dpi, pg, a.png_dir, a.mode, a.max_glyph_pt, a.crops_dir)
    print(f"{len(rows)} dimension strings -> {a.out}")
