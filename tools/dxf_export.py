#!/usr/bin/env python3
"""dxf_export.py - write AutoCAD-friendly DXF (R2013 = AC1027 by default) with US/AIA (NCS) layers,
a text style and architectural dimension styles, optionally converted to DWG with LibreDWG.

Units: drawing units are INCHES (INSUNITS=1), the usual US architectural convention, so a 12'-0" wall is 144 units.
Dimension text is written as feet-inches (12'-6 1/2"): ezdxf cannot format architectural units itself, so the
tool replaces the text in the dimension's anonymous block while leaving the dimension measurement-driven; the
dimstyles also carry DIMLUNIT=4 (architectural) so AutoCAD regenerates the same format when a dimension is edited.

Layers (US National CAD Standard / AIA names):
  A-WALL walls | A-DOOR doors | A-GLAZ windows | A-ANNO-DIMS dimensions | A-ANNO-TEXT notes | A-AREA-IDEN room labels
  A-ANNO-TTLB title block | A-ROOF roof | A-ELEV elevations | A-SECT sections | A-FLOR-STRS stairs | A-FLOR-FIXT fixtures
  C-PROP property lines | C-SITE site items | C-BLDG building outline | S-BEAM | S-COLS | S-FNDN | S-REBR | S-ANNO-TEXT
Modes
  demo     python dxf_export.py demo -o out.dxf [--dwg]              (small rectangular plan with dimensions)
  relayer  python dxf_export.py relayer in.dxf -o out.dxf --map map.json [--dwg]   (map = {"old": "NEW", "*": "A-WALL"})
  json     python dxf_export.py json model.json -o out.dxf           (lines/polylines/text/dims per layer, inches)
  qty      python dxf_export.py qty in.dxf -o qty.csv                (length and closed area per layer; twin of ce_layerqty.lsp)
DWG: --dwg runs LibreDWG dxf2dwg (GPLv3, external binary; install with ./install.sh --libredwg, or set LIBREDWG_BIN).
Default output is DWG R2000 (AC1015), LibreDWG's most mature writer; every AutoCAD since 2000 opens it. r2004+ writing is
experimental in LibreDWG. No DWG here was opened in real AutoCAD (UNTESTED there); round trips were checked with LibreDWG + ezdxf.
"""
import argparse, json, os, shutil, subprocess
import ezdxf
from ezdxf.enums import TextEntityAlignment

LAYERS = {  # name: (ACI colour, linetype, lineweight 1/100 mm, description)
    'A-WALL': (7, 'Continuous', 50, 'Walls'), 'A-DOOR': (3, 'Continuous', 25, 'Doors and swings'),
    'A-GLAZ': (4, 'Continuous', 25, 'Windows'), 'A-ANNO-DIMS': (2, 'Continuous', 18, 'Dimensions'),
    'A-ANNO-TEXT': (7, 'Continuous', 18, 'Notes'), 'A-AREA-IDEN': (7, 'Continuous', 18, 'Room names and areas'),
    'A-ANNO-TTLB': (7, 'Continuous', 35, 'Title block'), 'A-ROOF': (5, 'Continuous', 35, 'Roof'),
    'A-ELEV': (7, 'Continuous', 35, 'Elevation linework'), 'A-SECT': (7, 'Continuous', 35, 'Section linework'),
    'A-FLOR-STRS': (6, 'Continuous', 25, 'Stairs'), 'A-FLOR-FIXT': (8, 'Continuous', 18, 'Fixtures'),
    'C-PROP': (1, 'DASHED', 35, 'Property lines'), 'C-SITE': (3, 'Continuous', 25, 'Site items, setbacks'),
    'C-BLDG': (7, 'Continuous', 50, 'Building outline'), 'S-BEAM': (1, 'Continuous', 35, 'Beams, headers'),
    'S-COLS': (5, 'Continuous', 50, 'Columns'), 'S-FNDN': (6, 'DASHED', 35, 'Foundations'),
    'S-REBR': (1, 'Continuous', 30, 'Reinforcement'), 'S-ANNO-TEXT': (1, 'Continuous', 18, 'Structural notes'),
}

def fmt_ftin(inches, frac=8):
    """Inches (float) -> architectural string 12'-6 1/2" (rounded to 1/frac inch)."""
    sign = '-' if inches < 0 else ''
    q = round(abs(inches) * frac); whole, num = divmod(q, frac)
    ft, inch = divmod(whole, 12)
    if num:
        from math import gcd
        g = gcd(num, frac); f = f' {num // g}/{frac // g}'
    else:
        f = ''
    if ft and (inch or f): return f"{sign}{ft}'-{inch}{f}\""
    if ft: return f"{sign}{ft}'-0\""
    if inch == 0 and f: return f'{sign}{f.strip()}"'
    return f'{sign}{inch}{f}"'

def new_doc(version='R2013'):
    doc = ezdxf.new(version, setup=True)
    doc.units = ezdxf.units.IN
    doc.header['$MEASUREMENT'] = 0                      # imperial
    doc.header['$LUNITS'] = 4; doc.header['$LUPREC'] = 4  # architectural
    for name, (col, lt, lw, desc) in LAYERS.items():
        if name not in doc.layers:
            lay = doc.layers.add(name, color=col, linetype=lt if lt in doc.linetypes else 'Continuous', lineweight=lw)
            lay.description = desc
    if 'CE-TEXT' not in doc.styles:
        doc.styles.add('CE-TEXT', font='arial.ttf')
    for name, scale in (('ARCH-48', 48), ('ARCH-96', 96), ('ARCH-24', 24)):   # 1/4"=1'-0" -> 48, 1/8" -> 96, 1/2" -> 24
        ds = doc.dimstyles.new(name)
        ds.dxf.dimtxsty = 'CE-TEXT'; ds.dxf.dimtxt = 0.09375; ds.dxf.dimasz = 0.09375; ds.dxf.dimscale = scale   # 3/32" text at plot size
        ds.dxf.dimexe = 0.0625; ds.dxf.dimexo = 0.0625; ds.dxf.dimgap = 0.03125; ds.dxf.dimtad = 1
        ds.dxf.dimblk = 'ARCHTICK'; ds.dxf.dimlunit = 4; ds.dxf.dimdec = 0; ds.dxf.dimfrac = 1
        ds.dxf.dimzin = 0
    doc.header['$DIMSTYLE'] = 'ARCH-48'
    return doc

def text(msp, s, at, h=6, layer='A-ANNO-TEXT', align=TextEntityAlignment.MIDDLE_CENTER, rot=0):
    msp.add_text(s, height=h, rotation=rot, dxfattribs={'layer': layer, 'style': 'CE-TEXT'}).set_placement(at, align=align)

def dim(msp, p1, p2, offset, style='ARCH-48', angle=0, layer='A-ANNO-DIMS'):
    """Linear dimension p1-p2 (inches); offset = distance of the dimension line from p1/p2 (sign = side)."""
    if angle == 90: base = (p1[0] + offset, (p1[1] + p2[1]) / 2)
    else: base = ((p1[0] + p2[0]) / 2, p1[1] + offset)
    d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle=style, dxfattribs={'layer': layer})
    d.render()
    meas = abs(p2[1] - p1[1]) if angle == 90 else abs(p2[0] - p1[0])
    for e in msp.doc.blocks.get(d.dimension.dxf.geometry):
        if e.dxftype() == 'MTEXT': e.text = fmt_ftin(meas)
        elif e.dxftype() == 'TEXT': e.dxf.text = fmt_ftin(meas)
    return d

def demo(doc):
    """Generic rectangular plan 30'-0" x 20'-0": 6" exterior walls, one interior wall, three dimensions."""
    msp = doc.modelspace(); L, W, t = 360, 240, 6
    msp.add_lwpolyline([(0, 0), (L, 0), (L, W), (0, W)], close=True, dxfattribs={'layer': 'A-WALL'})
    msp.add_lwpolyline([(t, t), (L - t, t), (L - t, W - t), (t, W - t)], close=True, dxfattribs={'layer': 'A-WALL'})
    msp.add_line((180, t), (180, W - t), dxfattribs={'layer': 'A-WALL'})
    text(msp, 'ROOM A', (90, 120), 8, 'A-AREA-IDEN'); text(msp, 'ROOM B', (270, 120), 8, 'A-AREA-IDEN')
    dim(msp, (0, 0), (L, 0), -36); dim(msp, (L, 0), (L, W), 36, angle=90); dim(msp, (0, W), (180, W), 24)
    text(msp, 'DXF EXPORT DEMO - SCHEMATIC', (L / 2, -72), 8)
    doc.set_modelspace_vport(height=420, center=(L / 2, W / 2))

def relayer(src, mapping, version='R2013'):
    s = ezdxf.readfile(src); doc = new_doc(version); msp = doc.modelspace()
    from ezdxf.addons import importer
    imp = importer.Importer(s, doc); imp.import_modelspace(); imp.finalize()
    for e in msp:
        lay = e.dxf.get('layer', '0'); e.dxf.layer = mapping.get(lay, mapping.get('*', lay))
    return doc

def from_json(model, version='R2013'):
    doc = new_doc(version); msp = doc.modelspace()
    for it in model.get('entities', []):
        k, lay = it['type'], it.get('layer', 'A-ANNO-TEXT')
        if k == 'line': msp.add_line(it['p1'], it['p2'], dxfattribs={'layer': lay})
        elif k == 'polyline': msp.add_lwpolyline(it['points'], close=it.get('closed', False), dxfattribs={'layer': lay})
        elif k == 'circle': msp.add_circle(it['c'], it['r'], dxfattribs={'layer': lay})
        elif k == 'text': text(msp, it['text'], it['at'], it.get('h', 6), lay)
        elif k == 'dim': dim(msp, it['p1'], it['p2'], it.get('offset', 24), it.get('style', 'ARCH-48'), it.get('angle', 0))
    return doc

def layer_qty(path, csv_path=None):
    """Python twin of autocad/ce_layerqty.lsp: total curve length and closed area per layer (drawing units)."""
    from ezdxf import path as zpath
    import collections, csv
    doc = ezdxf.readfile(path); q = collections.defaultdict(lambda: [0.0, 0.0, 0])
    for e in doc.modelspace().query('LINE ARC CIRCLE LWPOLYLINE POLYLINE SPLINE ELLIPSE'):
        try:
            p = zpath.make_path(e); pts = list(p.flattening(0.01))
        except Exception:
            continue
        ln = sum(a.distance(b) for a, b in zip(pts, pts[1:])); ar = 0.0
        closed = e.dxftype() == 'CIRCLE' or (e.dxftype() == 'LWPOLYLINE' and e.closed) or (e.dxftype() == 'POLYLINE' and e.is_closed)
        if closed:
            if pts[0] != pts[-1]: ln += pts[-1].distance(pts[0])
            ar = abs(sum(a.x * b.y - b.x * a.y for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
        r = q[e.dxf.layer]; r[0] += ln; r[1] += ar; r[2] += 1
    rows = [(k, round(v[0], 3), round(v[1], 3), v[2]) for k, v in sorted(q.items())]
    if csv_path:
        with open(csv_path, 'w', newline='') as fh:
            w = csv.writer(fh); w.writerow(['layer', 'total_length', 'closed_area', 'objects']); w.writerows(rows)
    return rows

def libredwg_bin():
    env = os.environ.get('LIBREDWG_BIN')
    if env and os.path.exists(os.path.join(env, 'dxf2dwg')): return env
    for cand in (os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'opt', 'libredwg', 'bin'), '/usr/local/bin', '/usr/bin'):
        if os.path.exists(os.path.join(cand, 'dxf2dwg')): return os.path.abspath(cand)
    w = shutil.which('dxf2dwg')
    return os.path.dirname(w) if w else None

def to_dwg(dxf_path, as_version='r2000', out=None):
    """Returns (dwg_path or None, message). Needs the LibreDWG binary dxf2dwg (optional, external, GPLv3)."""
    b = libredwg_bin()
    if not b: return None, 'LibreDWG dxf2dwg not found (run ./install.sh --libredwg or set LIBREDWG_BIN)'
    dwg = out or os.path.splitext(dxf_path)[0] + '.dwg'
    env = dict(os.environ); lib = os.path.join(os.path.dirname(b), 'lib')
    if os.path.isdir(lib): env['LD_LIBRARY_PATH'] = lib + ':' + env.get('LD_LIBRARY_PATH', '')
    r = subprocess.run([os.path.join(b, 'dxf2dwg'), '-y', '--as', as_version, '-o', dwg, dxf_path], capture_output=True, text=True, env=env)
    ok = r.returncode == 0 and os.path.exists(dwg)
    return (dwg if ok else None), r.stderr[-400:]

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mode', choices=['demo', 'relayer', 'json', 'qty']); ap.add_argument('src', nargs='?')
    ap.add_argument('-o', '--out', required=True); ap.add_argument('--map'); ap.add_argument('--version', default='R2013')
    ap.add_argument('--dwg', action='store_true'); ap.add_argument('--dwg-version', default='r2000')
    a = ap.parse_args()
    if a.mode == 'qty':
        for r in layer_qty(a.src, a.out): print(*r, sep=',')
        return
    if a.mode == 'demo': doc = new_doc(a.version); demo(doc)
    elif a.mode == 'relayer': doc = relayer(a.src, json.load(open(a.map)) if a.map else {'*': 'A-WALL'}, a.version)
    else: doc = from_json(json.load(open(a.src)), a.version)
    doc.saveas(a.out)
    aud = ezdxf.readfile(a.out).audit()
    print(f'wrote {a.out} ({doc.dxfversion}); audit errors={len(aud.errors)} fixes={len(aud.fixes)}')
    if a.dwg:
        dwg, msg = to_dwg(a.out, a.dwg_version); print('DWG:', dwg or 'FAILED', '' if dwg else msg)

if __name__ == '__main__':
    main()
