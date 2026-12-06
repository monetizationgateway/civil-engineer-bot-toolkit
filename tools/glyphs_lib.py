"""Glyph segmentation + template classifier for CAD stroke fonts (SHX-style text that a CAD
program exploded into line segments when it printed to PDF). Tesseract reads these poorly,
but the glyphs are exact copies of one font, so nearest-template matching works well."""
import json, numpy as np, cv2

N = 20  # template raster size

def split_rows(img, char_h=None):
    """split a text blob image (white bg, black ink) into text rows. Rows separated by blank
    pixel rows are split directly; a row taller than ~1.7 character heights (two lines that
    touch, e.g. '0.91' over '[3']') is cut at its lowest-ink line."""
    ink = (img < 128).sum(1)
    rows, start = [], None
    for i, v in enumerate(ink):
        if v > 0 and start is None: start = i
        if v == 0 and start is not None: rows.append((start, i)); start = None
    if start is not None: rows.append((start, len(ink)))
    rows = [(a, b) for a, b in rows if b - a >= 4]
    if char_h is None:
        hs = []
        inv = (img < 128).astype(np.uint8)
        n, _, st, _ = cv2.connectedComponentsWithStats(inv, 8)
        hs = sorted(st[i][3] for i in range(1, n) if st[i][4] > 10)
        char_h = hs[int(len(hs) * 0.75)] if hs else 0
    out = []
    stack = list(rows)
    while stack:
        a, b = stack.pop(0)
        if char_h and (b - a) > 1.7 * char_h:
            lo, hi = a + int(0.35 * (b - a)), a + int(0.65 * (b - a))
            m = lo + int(np.argmin(ink[lo:hi]))
            stack[0:0] = [(a, m), (m + 1, b)]
            continue
        out.append(img[a:b])
    return out

def components(row):
    """connected components of one row, merged when they overlap strongly in x (e.g. 'i', '"')"""
    inv = (row < 128).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(inv, 8)
    comps = [list(st[i][:4]) + [i] for i in range(1, n) if st[i][4] >= 3]
    comps.sort(key=lambda c: c[0])
    return comps, lab

def features(row, comp, lab, row_h):
    x, y, w, h, i = comp
    g = (lab[y:y+h, x:x+w] == i).astype(np.uint8) * 255
    s = max(w, h)
    sq = np.zeros((s, s), np.uint8); sq[(s-h)//2:(s-h)//2+h, (s-w)//2:(s-w)//2+w] = g
    sq = cv2.dilate(sq, np.ones((max(1, s//12), max(1, s//12)), np.uint8))
    r = cv2.resize(sq, (N, N), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    geo = np.array([w / max(h, 1), h / row_h, (y + h / 2) / row_h], np.float32)
    return np.concatenate([r.ravel(), geo * 3.0])

def read_blob(img, templates, labels):
    """returns (text, mean_distance) for an upright blob image"""
    texts, dists = [], []
    for row in split_rows(img):
        comps, lab = components(row)
        if not comps: continue
        row_h = row.shape[0]
        s = ''
        prev_x1 = None
        for c in comps:
            f = features(row, c, lab, row_h)
            d = np.linalg.norm(templates - f, axis=1); k = int(np.argmin(d))
            ch = labels[k]
            if prev_x1 is not None and c[0] - prev_x1 > 0.6 * row_h: s += ' '
            s += ch; dists.append(float(d[k])); prev_x1 = c[0] + c[2]
        s = s.replace("''", '"')
        texts.append(s)
    return texts, (float(np.mean(dists)) if dists else 1e9)

def load_templates(path):
    js = json.load(open(path))
    return np.array(js['features'], np.float32), js['labels']
