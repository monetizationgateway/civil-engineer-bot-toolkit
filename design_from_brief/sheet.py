"""sheet.py - a tiny drawing model (lines, polygons, arcs, text, dimensions in FEET) with two back ends:
DXF (ezdxf, inches, AIA layers, architectural dims) and matplotlib (PNG / multi-page PDF). Both come from the same primitives,
so the PNG you look at is what the DXF contains. Concept / schematic output only."""
import os, math
from .tools_path import TOOLS      # noqa: F401  (puts tools/ on sys.path)
import dxf_export as dx

STYLE = {  # layer -> (matplotlib colour, linewidth pt)
    'A-WALL': ('#111111', 1.2), 'A-DOOR': ('#1b5e20', 0.8), 'A-GLAZ': ('#0d47a1', 0.8), 'A-ANNO-DIMS': ('#8a5a00', 0.5), 'A-ANNO-TEXT': ('#222222', 0.6),
    'A-AREA-IDEN': ('#222222', 0.6), 'A-ANNO-TTLB': ('#000000', 1.0), 'A-ROOF': ('#7b1fa2', 0.9), 'A-ELEV': ('#111111', 1.0), 'A-SECT': ('#111111', 1.0),
    'A-FLOR-STRS': ('#6a1b9a', 0.6), 'A-FLOR-FIXT': ('#666666', 0.5), 'C-PROP': ('#b71c1c', 1.0), 'C-SITE': ('#2e7d32', 0.7), 'C-BLDG': ('#111111', 1.4),
    'S-FNDN': ('#4e342e', 0.8)}
FILLS = {'A-WALL': '#3a3a3a', 'POCHE': '#444444', 'GRASS': '#eef6e8', 'PAVE': '#d9d9d9', 'GLASS': '#e3f1fb', 'WALLFACE': '#f7f3ea', 'ROOFFACE': '#e9dfe9'}

class Sheet:
    def __init__(self, title, scale, number, project='CONCEPT', note=''):
        self.title, self.scale, self.number, self.project, self.note = title, scale, number, project, note      # scale = plot inches per foot
        self.p = []
    def th(self, plot_in): return plot_in * 1.7 / self.scale                       # text height in feet for a given plotted height (inches)
    def line(self, layer, a, b, dashed=False): self.p.append(('line', layer, a, b, dashed))
    def poly(self, layer, pts, close=True, dashed=False): self.p.append(('poly', layer, list(pts), close, dashed))
    def fill(self, key, rings, layer='A-WALL', edge=True):                     # rings[0] outer, others holes
        self.p.append(('fill', key, layer, [list(r) for r in rings], edge))
    def arc(self, layer, c, r, a0, a1): self.p.append(('arc', layer, c, r, a0, a1))
    def text(self, layer, pt, s, h, rot=0, align='mc'): self.p.append(('text', layer, pt, s, h, rot, align))
    def dim(self, p1, p2, off, angle=0): self.p.append(('dim', p1, p2, off, angle))
    def extents(self):
        xs, ys = [], []
        for e in self.p:
            k = e[0]
            if k == 'line': xs += [e[2][0], e[3][0]]; ys += [e[2][1], e[3][1]]
            elif k == 'poly': xs += [q[0] for q in e[2]]; ys += [q[1] for q in e[2]]
            elif k == 'fill': xs += [q[0] for q in e[3][0]]; ys += [q[1] for q in e[3][0]]
            elif k == 'arc': xs += [e[2][0] - e[3], e[2][0] + e[3]]; ys += [e[2][1] - e[3], e[2][1] + e[3]]
            elif k == 'text': xs.append(e[2][0]); ys.append(e[2][1])
            elif k == 'dim':
                xs += [e[1][0], e[2][0]]; ys += [e[1][1], e[2][1]]
                if e[4] == 90: xs.append(e[1][0] + e[3])
                else: ys.append(e[1][1] + e[3])
        return min(xs), min(ys), max(xs), max(ys)
    def frame(self, disclaimer=True):
        """Border + title strip (feet at the sheet scale)."""
        x0, y0, x1, y1 = self.extents(); m = 5.0 / self.scale * 0.2 + 4 / self.scale * 0.5; strip = 1.3 / self.scale
        X0, Y0, X1, Y1 = x0 - m, y0 - m - strip, x1 + m, y1 + m
        self.poly('A-ANNO-TTLB', [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)])
        self.line('A-ANNO-TTLB', (X0, Y0 + strip), (X1, Y0 + strip))
        h = self.th(0.16); h2 = self.th(0.10)
        self.text('A-ANNO-TTLB', (X0 + self.th(0.15), Y0 + strip * 0.62), f'{self.number}   {self.title}', h, align='ml')
        sc = scale_label(self.scale)
        self.text('A-ANNO-TTLB', (X0 + self.th(0.15), Y0 + strip * 0.25), f'{self.project}   |   SCALE: {sc}   |   {self.note}', h2, align='ml')
        if disclaimer:
            self.text('A-ANNO-TTLB', (X1 - self.th(0.15), Y0 + strip * 0.62), 'CONCEPT / SCHEMATIC - NOT FOR CONSTRUCTION', h2 * 1.3, align='mr')
            self.text('A-ANNO-TTLB', (X1 - self.th(0.15), Y0 + strip * 0.25), 'Requires review by a licensed architect or engineer; verify code locally.', h2, align='mr')

def scale_label(s):
    table = {0.25: '1/4" = 1\'-0"', 0.125: '1/8" = 1\'-0"', 0.1: '1" = 10\'-0"', 0.05: '1" = 20\'-0"', 0.0625: '3/4" = 1\'-0" /12 (1/16")'}
    for k, v in table.items():
        if abs(k - s) < 1e-9: return v
    return f'{s:.3f} in/ft'

# ------------------------------------------------------------------------------------------ DXF back end
def to_dxf(sheet, path):
    from ezdxf.enums import TextEntityAlignment as TA
    doc = dx.new_doc(); msp = doc.modelspace(); I = 12.0
    al = dict(mc=TA.MIDDLE_CENTER, ml=TA.MIDDLE_LEFT, mr=TA.MIDDLE_RIGHT, bc=TA.BOTTOM_CENTER, bl=TA.BOTTOM_LEFT, tl=TA.TOP_LEFT)
    for lay in ('A-ANNO-TTLB',):
        pass
    def P(q): return (q[0] * I, q[1] * I)
    for e in sheet.p:
        k = e[0]
        if k == 'line':
            msp.add_line(P(e[2]), P(e[3]), dxfattribs={'layer': e[1], **({'linetype': 'DASHED'} if e[4] and 'DASHED' in doc.linetypes else {})})
        elif k == 'poly':
            msp.add_lwpolyline([P(q) for q in e[2]], close=e[3], dxfattribs={'layer': e[1], **({'linetype': 'DASHED'} if e[4] and 'DASHED' in doc.linetypes else {})})
        elif k == 'fill':
            _, key, layer, rings, edge = e
            solid = key in ('A-WALL', 'POCHE')
            if solid:
                h = msp.add_hatch(color=8, dxfattribs={'layer': layer}); h.set_solid_fill(color=8)
                for r in rings: h.paths.add_polyline_path([P(q) for q in r], is_closed=True)
            if edge or solid:
                for r in rings: msp.add_lwpolyline([P(q) for q in r], close=True, dxfattribs={'layer': layer})
        elif k == 'arc':
            msp.add_arc(P(e[2]), e[3] * I, e[4], e[5], dxfattribs={'layer': e[1]})
        elif k == 'text':
            dx.text(msp, e[3], P(e[2]), e[4] * I, e[1], al.get(e[6], TA.MIDDLE_CENTER), e[5])
        elif k == 'dim':
            dx.dim(msp, P(e[1]), P(e[2]), e[3] * I, style='ARCH-48', angle=e[4])
    x0, y0, x1, y1 = sheet.extents()
    doc.set_modelspace_vport(height=(y1 - y0) * I * 1.15, center=((x0 + x1) / 2 * I, (y0 + y1) / 2 * I))
    doc.saveas(path); return path

# ------------------------------------------------------------------------------------------ matplotlib back end
def draw_mpl(sheet, ax):
    import matplotlib.patches as mp
    x0, y0, x1, y1 = sheet.extents(); pt_per_ft = sheet.scale * 72.0
    for e in sheet.p:
        k = e[0]
        if k == 'fill':
            _, key, layer, rings, edge = e
            from matplotlib.path import Path
            verts, codes = [], []
            for r in rings:
                rr = list(r) + [r[0]]; verts += rr; codes += [Path.MOVETO] + [Path.LINETO] * (len(rr) - 2) + [Path.CLOSEPOLY]
            col = FILLS.get(key, FILLS.get(layer, '#cccccc'))
            ax.add_patch(mp.PathPatch(Path(verts, codes), facecolor=col, edgecolor=STYLE.get(layer, ('#000', 1))[0] if edge else 'none', lw=STYLE.get(layer, ('#000', 1))[1] * 0.8, zorder=1 if key in ('GRASS', 'PAVE') else 2))
    for e in sheet.p:
        k = e[0]
        if k == 'line':
            c, w = STYLE.get(e[1], ('#000', 0.6)); ax.plot([e[2][0], e[3][0]], [e[2][1], e[3][1]], color=c, lw=w, ls='--' if e[4] else '-', zorder=4, solid_capstyle='butt')
        elif k == 'poly':
            c, w = STYLE.get(e[1], ('#000', 0.6)); pts = e[2] + ([e[2][0]] if e[3] else [])
            ax.plot([q[0] for q in pts], [q[1] for q in pts], color=c, lw=w, ls='--' if e[4] else '-', zorder=4)
        elif k == 'arc':
            c, w = STYLE.get(e[1], ('#000', 0.6)); ax.add_patch(mp.Arc(e[2], 2 * e[3], 2 * e[3], theta1=e[4], theta2=e[5], color=c, lw=w, zorder=4))
        elif k == 'text':
            c = STYLE.get(e[1], ('#000', 0.6))[0]; ha = {'c': 'center', 'm': 'center', 'l': 'left', 'r': 'right'}[e[6][1]]; va = {'m': 'center', 'b': 'bottom', 't': 'top'}[e[6][0]]
            ax.text(e[2][0], e[2][1], e[3], fontsize=max(2.0, e[4] * pt_per_ft * 0.95), rotation=e[5], ha=ha, va=va, color=c, zorder=6, family='DejaVu Sans')
        elif k == 'dim':
            _, p1, p2, off, ang = e; c, w = STYLE['A-ANNO-DIMS']
            if ang == 90:
                xb = p1[0] + off; a, b = (xb, p1[1]), (xb, p2[1]); tick = 0.1 / sheet.scale
                ax.plot([p1[0] + math.copysign(0.2, off), xb + math.copysign(0.4, off)], [p1[1]] * 2, color=c, lw=w * .7, zorder=5)
                ax.plot([p2[0] + math.copysign(0.2, off), xb + math.copysign(0.4, off)], [p2[1]] * 2, color=c, lw=w * .7, zorder=5)
                ax.plot([xb, xb], [p1[1], p2[1]], color=c, lw=w, zorder=5)
                for yy in (p1[1], p2[1]): ax.plot([xb - tick / 2, xb + tick / 2], [yy - tick / 2, yy + tick / 2], color=c, lw=w * 1.6, zorder=5)
                ax.text(xb + math.copysign(0.3 / 1, off) * 0, (p1[1] + p2[1]) / 2, dx.fmt_ftin(abs(p2[1] - p1[1]) * 12), rotation=90, fontsize=9, color=c, ha='right' if off > 0 else 'left', va='center', zorder=6, bbox=dict(fc='white', ec='none', pad=0.3))
            else:
                yb = p1[1] + off; tick = 0.1 / sheet.scale
                ax.plot([p1[0]] * 2, [p1[1] + math.copysign(0.2, off), yb + math.copysign(0.4, off)], color=c, lw=w * .7, zorder=5)
                ax.plot([p2[0]] * 2, [p2[1] + math.copysign(0.2, off), yb + math.copysign(0.4, off)], color=c, lw=w * .7, zorder=5)
                ax.plot([p1[0], p2[0]], [yb, yb], color=c, lw=w, zorder=5)
                for xx in (p1[0], p2[0]): ax.plot([xx - tick / 2, xx + tick / 2], [yb - tick / 2, yb + tick / 2], color=c, lw=w * 1.6, zorder=5)
                ax.text((p1[0] + p2[0]) / 2, yb, dx.fmt_ftin(abs(p2[0] - p1[0]) * 12), fontsize=9, color=c, ha='center', va='bottom' if off > 0 else 'top', zorder=6)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect('equal'); ax.axis('off')

def fig_for(sheet):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    x0, y0, x1, y1 = sheet.extents()
    fig = plt.figure(figsize=((x1 - x0) * sheet.scale, (y1 - y0) * sheet.scale)); ax = fig.add_axes([0, 0, 1, 1])
    draw_mpl(sheet, ax); return fig

def to_png(sheet, path, dpi=100):
    fig = fig_for(sheet); fig.savefig(path, dpi=dpi, facecolor='white'); import matplotlib.pyplot as plt; plt.close(fig); return path

def to_pdf(sheets, path):
    from matplotlib.backends.backend_pdf import PdfPages
    import matplotlib; matplotlib.rcParams['pdf.fonttype'] = 42      # real TrueType text, so the PDF text is extractable
    import matplotlib.pyplot as plt
    with PdfPages(path) as pdf:
        for s in sheets:
            fig = fig_for(s); pdf.savefig(fig, facecolor='white'); plt.close(fig)
    return path
