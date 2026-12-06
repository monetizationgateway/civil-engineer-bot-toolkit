"""draw.py - turns a generated plan (layout.py) into drawing sheets: floor plans, elevations, section, site plan, room schedule.
CONCEPT / SCHEMATIC ONLY. Walls are drawn on room centrelines; dimensions are to centrelines (stated on the sheet)."""
import math
from shapely.geometry import box, Polygon, MultiPolygon, LineString
from shapely.ops import unary_union
from . import layout as L
from .sheet import Sheet
import dxf_export as dx

FF = 1.5          # finished floor above grade (ft)
def ftin(ft): return dx.fmt_ftin(ft * 12)

def rect(o, c, a0, a1, t):
    return box(a0 - t / 2, c - t / 2, a1 + t / 2, c + t / 2) if o == 'H' else box(c - t / 2, a0 - t / 2, c + t / 2, a1 + t / 2)

def rings(geom):
    out = []
    for g in (geom.geoms if hasattr(geom, 'geoms') else [geom]):
        if g.is_empty or g.geom_type != 'Polygon': continue
        out.append([list(g.exterior.coords)[:-1]] + [list(i.coords)[:-1] for i in g.interiors])
    return out

def wall_geometry(plan, li):
    rooms = plan['rooms'][li]; polys = []
    for r in rooms:
        if r.kind == 'hall' and False: continue
        for side, (o, c, a0, a1) in L.edges(r).items(): polys.append(rect(o, c, a0, a1, L.INT_T))
        for e in L.exterior_segments(r, [q for q in rooms if q is not r]): polys.append(rect(e['orient'], e['c'], e['a0'], e['a1'], L.EXT_T))
    walls = unary_union(polys)
    cuts = []
    for d in plan['doors']:
        if d['level'] == li: cuts.append(rect(d['orient'], d['c'], d['pos'] - d['width'] / 2, d['pos'] + d['width'] / 2 - 0.0, L.EXT_T + 0.2).buffer(0, join_style=2))
    for w in plan['windows']:
        if w['level'] == li: cuts.append(rect(w['orient'], w['c'], w['pos'] - w['width'] / 2, w['pos'] + w['width'] / 2, L.EXT_T + 0.2))
    # cut only across the wall thickness, not past its ends
    return walls.difference(unary_union(cuts)) if cuts else walls

def inward(side): return {'S': (0, 1), 'N': (0, -1), 'W': (1, 0), 'E': (-1, 0)}[side]

def draw_openings(sh, plan, li, byid):
    for d in plan['doors']:
        if d['level'] != li: continue
        w, c, p, o = d['width'], d['c'], d['pos'], d['orient']
        a, b = p - w / 2, p + w / 2
        if d['type'] == 'overhead':
            sh.line('A-DOOR', (a, c - 0.1), (b, c - 0.1), dashed=True); sh.line('A-DOOR', (a, c + 0.1), (b, c + 0.1), dashed=True); continue
        if d['type'] in ('open', 'wide_open'):
            for q in (a, b): sh.line('A-DOOR', (q, c - 0.25), (q, c + 0.25)) if o == 'H' else sh.line('A-DOOR', (c - 0.25, q), (c + 0.25, q))
            continue
        ix, iy = inward(d['side']); sgn = 1 if d['swing'] == d['room'] else -1
        dxs, dys = ix * sgn, iy * sgn
        if o == 'H':
            hx, hy = a, c; tip = (hx, hy + dys * w); sh.line('A-DOOR', (hx, hy), tip)
            a0, a1 = (0, 90) if dys > 0 else (270, 360); sh.arc('A-DOOR', (hx, hy), w, a0, a1)
        else:
            hx, hy = c, a; tip = (hx + dxs * w, hy); sh.line('A-DOOR', (hx, hy), tip)
            a0, a1 = (0, 90) if dxs > 0 else (90, 180); sh.arc('A-DOOR', (hx, hy), w, a0, a1)
    for wn in plan['windows']:
        if wn['level'] != li: continue
        a, b, c = wn['pos'] - wn['width'] / 2, wn['pos'] + wn['width'] / 2, wn['c']
        for off in (-0.2, 0, 0.2):
            sh.line('A-GLAZ', (a, c + off), (b, c + off)) if wn['orient'] == 'H' else sh.line('A-GLAZ', (c + off, a), (c + off, b))

def draw_stair(sh, plan, li, st):
    n = math.ceil((plan['ceil'] + 1) * 12 / 7.75 - 1e-9); run_l, run_r = n // 2, n - n // 2
    x, y, w, h = st['x'], st['y'], st['w'], st['h']; T = 10 / 12.0
    if st['type'] == 'U':
        sh.poly('A-FLOR-STRS', [(x + 0.3, y + 0.0), (x + w - 0.3, y), (x + w - 0.3, y + h - 0.3), (x + 0.3, y + h - 0.3)])
        hw = (w - 0.6) / 2; xm = x + 0.3 + hw
        sh.line('A-FLOR-STRS', (xm, y), (xm, y + (run_l - 1) * T + 0.0))
        for i in range(run_l):
            yy = y + i * T; sh.line('A-FLOR-STRS', (x + 0.3, yy), (xm, yy))
        for i in range(run_r):
            yy = y + i * T; sh.line('A-FLOR-STRS', (xm, yy), (x + w - 0.3, yy))
        yl = y + run_l * T; sh.line('A-FLOR-STRS', (x + 0.3, yl), (x + w - 0.3, yl))
        sh.text('A-FLOR-STRS', (x + 0.3 + hw / 2, y + 1.0), 'UP' if li == 0 else 'DN', sh.th(0.09), align='mc')
        sh.line('A-FLOR-STRS', (x + 0.3 + hw / 2, y + 1.6), (x + 0.3 + hw / 2, y + run_l * T - 0.4))
    else:
        sh.poly('A-FLOR-STRS', [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
        for i in range(1, n):
            yy = y + i * T; sh.line('A-FLOR-STRS', (x, yy), (x + w, yy))
        sh.line('A-FLOR-STRS', (x + w / 2, y + 0.5), (x + w / 2, y + h - 0.8)); sh.text('A-FLOR-STRS', (x + w / 2, y + 1.2), 'UP' if li == 0 else 'DN', sh.th(0.09))
        sh.text('A-FLOR-STRS', (x + w / 2, y + h + 0.6), f'{n} R @ 7 3/4" MAX', sh.th(0.07))

def fixtures(sh, r, rooms):
    # very small schematic symbols: tub in baths, counter in kitchen, W/D in laundry (not for layout dimensions)
    x, y, w, h = r.x, r.y, r.w, r.h
    if r.kind in ('bath', 'ensuite'):
        sh.poly('A-FLOR-FIXT', [(x + 0.4, y + 0.4), (x + 0.4 + min(5.0, w - 0.8), y + 0.4), (x + 0.4 + min(5.0, w - 0.8), y + 2.8), (x + 0.4, y + 2.8)])
    elif r.kind == 'kitchen':
        sh.poly('A-FLOR-FIXT', [(x + 0.4, y + h - 0.4), (x + w - 0.4, y + h - 0.4), (x + w - 0.4, y + h - 2.4), (x + 0.4, y + h - 2.4)])
    elif r.kind == 'laundry':
        sh.poly('A-FLOR-FIXT', [(x + 0.4, y + 0.4), (x + 2.8, y + 0.4), (x + 2.8, y + 2.8), (x + 0.4, y + 2.8)])

def plan_sheet(plan, b, li, project):
    rooms = plan['rooms'][li]; sc = 0.25
    sh = Sheet(f'{"FIRST" if li == 0 else "SECOND"} FLOOR PLAN' if plan['stories'] > 1 else 'FLOOR PLAN', sc, f'A1.{li + 1}', project, 'Dimensions to wall centrelines; rooms net of half-wall')
    if b['building_type'] == 'multifamily': sh.title = f'LEVEL {li + 1} PLAN (UNITS {" / ".join(sorted({r.unit for r in rooms if r.unit}))})'
    walls = wall_geometry(plan, li)
    for rg in rings(walls): sh.fill('A-WALL', rg, 'A-WALL', edge=True)
    byid = {r.id: r for r in rooms}
    draw_openings(sh, plan, li, byid)
    if plan.get('stair'): draw_stair(sh, plan, li, plan['stair'])
    for r in rooms:
        if r.kind in ('hall', 'core', 'stair'):
            if r.kind == 'hall': sh.text('A-AREA-IDEN', (r.x + r.w / 2, r.y + r.h / 2), r.name if not r.unit else 'HALL', sh.th(0.07), align='mc')
            elif r.kind == 'core': sh.text('A-AREA-IDEN', (r.x + 2.2, r.y + r.h * 0.18), r.name, sh.th(0.09), align='mc', rot=0)
            continue
        fixtures(sh, r, rooms)
        nw, nd = L.net_dims(r, rooms); cx, cy = r.x + r.w / 2, r.y + r.h / 2
        big = r.w > 8 and r.h > 8; hs = sh.th(0.10 if big else 0.075)
        nm = r.name if big or len(r.name) < 9 else r.name.replace(' / ', '/').replace('WALK-IN CLOSET', 'WIC')
        sh.text('A-AREA-IDEN', (cx, cy + hs * 1.1), nm, hs, align='mc')
        sh.text('A-AREA-IDEN', (cx, cy - hs * 0.3), f'{ftin(nw)} x {ftin(nd)}', hs * 0.78, align='mc')
        sh.text('A-AREA-IDEN', (cx, cy - hs * 1.4), f'{nw * nd:,.0f} SF', hs * 0.78, align='mc')
    # dimensions
    x0 = min(r.x for r in rooms); x1 = max(r.x1 for r in rooms); y0 = min(r.y for r in rooms); y1 = max(r.y1 for r in rooms)
    brk = sorted({round(v, 4) for r in rooms if abs(r.y - y0) < 1e-6 and r.kind != 'hall' for v in (r.x, r.x1)})
    for a, c in zip(brk, brk[1:]):
        if c - a > 2.0: sh.dim((a, y0), (c, y0), -3.0)
    sh.dim((x0, y0), (x1, y0), -6.5)
    wbrk = sorted({round(v, 4) for r in rooms if abs(r.x - x0) < 1e-6 and r.kind not in ('hall',) for v in (r.y, r.y1)})
    for a, c in zip(wbrk, wbrk[1:]):
        if c - a > 2.0: sh.dim((x0, a), (x0, c), -3.0, angle=90)
    sh.dim((x0, y0), (x0, y1), -6.5, angle=90)
    sh.dim((x0, y1), (x1, y1), 3.0)
    ebrk = sorted({round(v, 4) for r in rooms if abs(r.x1 - x1) < 1e-6 and r.kind not in ('hall',) for v in (r.y, r.y1)})
    for a, c in zip(ebrk, ebrk[1:]):
        if c - a > 2.0: sh.dim((x1, a), (x1, c), 3.0, angle=90)
    sh.dim((x1, y0), (x1, y1), 6.5, angle=90)
    # north arrow and street note
    nx, ny = x1 + 12, y1 - 6
    sh.line('A-ANNO-TEXT', (nx, ny - 3), (nx, ny + 3)); sh.poly('A-ANNO-TEXT', [(nx - 1, ny + 1), (nx, ny + 3.5), (nx + 1, ny + 1)]); sh.text('A-ANNO-TEXT', (nx, ny + 5), 'N', sh.th(0.14))
    sh.text('A-ANNO-TEXT', ((x0 + x1) / 2, y0 - 10.5), 'STREET (SOUTH)', sh.th(0.10))
    return sh

# ---------------------------------------------------------------------------------------------- elevations
VIEWS = {'S': 'FRONT (SOUTH) ELEVATION', 'E': 'RIGHT (EAST) ELEVATION', 'N': 'REAR (NORTH) ELEVATION', 'W': 'LEFT (WEST) ELEVATION'}

def masses(plan, b):
    ceil = plan['ceil']; res = []
    W, D, gw = plan['W'], plan['D'], plan['gw']
    st = plan['stories']; plate = FF + ceil + (st - 1) * (ceil + 1)
    if b['building_type'] == 'multifamily': res.append(dict(x0=0, x1=W, y0=0, y1=D, plate=plate, st=st))
    else:
        res.append(dict(x0=gw, x1=gw + W, y0=0, y1=D, plate=plate, st=st))
        if gw: res.append(dict(x0=0, x1=gw, y0=0, y1=plan['gd'], plate=FF + ceil, st=1))
    return res

def proj(view, x, y, W, D):
    return {'S': (x, y), 'N': (W - x, D - y), 'E': (y, W - x), 'W': (D - y, x)}[view]

def elevation_sheet(plan, b, view, project):
    sc = 0.25; sh = Sheet(VIEWS[view], sc, f'A2.{"SENE".index(view) + 1}' if view in 'SENW' else 'A2', project, 'Schematic massing; gable roofs; floor-to-floor = ceiling + 1 ft')
    ms = masses(plan, b); xs0 = min(m['x0'] for m in ms); xs1 = max(m['x1'] for m in ms); ys1 = max(m['y1'] for m in ms)
    Wt, Dt = xs1, ys1; pitch = b['roof_pitch'] / 12.0; oh = 1.0; ceil = plan['ceil']
    faces = []        # (depth, kind, polygon)
    for mi, m in enumerate(ms):
        pts = [proj(view, x, y, Wt, Dt) for x in (m['x0'], m['x1']) for y in (m['y0'], m['y1'])]
        u0, u1 = min(p[0] for p in pts), max(p[0] for p in pts); d_near = min(p[1] for p in pts); d_far = max(p[1] for p in pts)
        plate = m['plate']
        faces.append((d_near + 0.02 * mi, 'wall', box(u0, 0, u1, plate)))
        ridge_ew = (m['x1'] - m['x0']) >= (m['y1'] - m['y0']) if not (m['x1'] - m['x0'] == m['y1'] - m['y0']) else False
        along_u = (view in 'SN') == ridge_ew            # ridge parallel to the picture plane -> see the eave side
        span = (m['y1'] - m['y0']) if ridge_ew else (m['x1'] - m['x0'])
        if along_u:
            rp = Polygon([(u0 - oh, plate - pitch * oh), (u1 + oh, plate - pitch * oh), (u1 + oh, plate + pitch * span / 2), (u0 - oh, plate + pitch * span / 2)])
        else:
            ww = u1 - u0; rp = Polygon([(u0 - oh, plate - pitch * oh), (u1 + oh, plate - pitch * oh), ((u0 + u1) / 2, plate + pitch * ww / 2)])
        faces.append((d_near - oh + 0.01 * mi - 0.05, 'roof', rp))
    # openings on walls facing the viewer
    side_for = {'S': 'S', 'N': 'N', 'E': 'E', 'W': 'W'}[view]
    zf = lambda lv: FF + lv * (ceil + 1)
    for w in plan['windows']:
        if w['side'] != side_for: continue
        if w['orient'] == 'H': x, y = w['pos'], w['c']
        else: x, y = w['c'], w['pos']
        u, dep = proj(view, x, y, Wt, Dt); z0 = zf(w['level']) + w['sill']
        faces.append((dep - 0.2, 'window', box(u - w['width'] / 2, z0, u + w['width'] / 2, z0 + w['height'])))
    for d in plan['doors']:
        if d['side'] != side_for or d['to'] != 'EXT': continue
        if d['orient'] == 'H': x, y = d['pos'], d['c']
        else: x, y = d['c'], d['pos']
        u, dep = proj(view, x, y, Wt, Dt); hgt = 7.0 if d['type'] == 'overhead' else 6.667
        faces.append((dep - 0.2, 'door' if d['type'] != 'overhead' else 'overhead', box(u - d['width'] / 2, zf(d['level']), u + d['width'] / 2, zf(d['level']) + hgt)))
    faces.sort(key=lambda f: f[0])
    seen = None; drawn = []
    for dep, kind, poly in faces:
        vis = poly if seen is None else poly.difference(seen)
        seen = poly if seen is None else seen.union(poly)
        if vis.is_empty: continue
        drawn.append((kind, poly, vis))
    for kind, poly, vis in drawn:
        for rg in rings(vis):
            key = {'wall': 'WALLFACE', 'roof': 'ROOFFACE', 'window': 'GLASS', 'door': 'WALLFACE', 'overhead': 'WALLFACE'}[kind]
            layer = 'A-ROOF' if kind == 'roof' else ('A-GLAZ' if kind == 'window' else 'A-ELEV')
            sh.fill(key, rg, layer, edge=True)
        if kind in ('window', 'overhead', 'door') and not vis.is_empty and vis.area > poly.area * 0.9:
            x0_, y0_, x1_, y1_ = poly.bounds
            if kind == 'window': sh.line('A-GLAZ', ((x0_ + x1_) / 2, y0_), ((x0_ + x1_) / 2, y1_)); sh.line('A-GLAZ', (x0_, (y0_ + y1_) / 2), (x1_, (y0_ + y1_) / 2)) if (x1_ - x0_) > 5 else None
            if kind == 'overhead':
                for k in range(1, 4): sh.line('A-ELEV', (x0_, y0_ + k * 1.75), (x1_, y0_ + k * 1.75))
            if kind == 'door': sh.fill('GLASS', [[(x0_ + .3, y0_ + 3.2), (x1_ - .3, y0_ + 3.2), (x1_ - .3, y1_ - .5), (x0_ + .3, y1_ - .5)]], 'A-GLAZ', edge=True)
    # grade, floor lines, level markers
    us = [proj(view, x, y, Wt, Dt)[0] for x in (0, Wt) for y in (0, Dt)]; ua, ub = min(us), max(us)
    sh.line('A-ELEV', (ua - 8, 0), (ub + 8, 0)); sh.poly('A-ELEV', [(ua - 8, 0), (ub + 8, 0), (ub + 8, -0.8), (ua - 8, -0.8)], close=False)
    sh.text('A-ANNO-TEXT', (ua - 8.5, 0.0), 'GRADE', sh.th(0.09), align='mr')
    for lv in range(plan['stories']):
        z = zf(lv); sh.line('A-ANNO-DIMS', (ua - 3, z), (ub + 3, z), dashed=True)
        sh.text('A-ANNO-DIMS', (ub + 3.5, z), f'LEVEL {lv + 1} FF  +{ftin(z)}', sh.th(0.09), align='ml')
    top = max(m['plate'] for m in ms)
    sh.text('A-ANNO-DIMS', (ub + 3.5, top), f'TOP PLATE  +{ftin(top)}', sh.th(0.09), align='ml')
    ridge = max(m['plate'] + pitch * (min(m['x1'] - m['x0'], m['y1'] - m['y0'])) / 2 for m in ms)
    sh.text('A-ANNO-DIMS', (ub + 3.5, ridge), f'RIDGE (approx.)  +{ftin(ridge)}', sh.th(0.09), align='ml')
    sh.dim((ub + 1, 0), (ub + 1, top), 0, angle=90) if False else None
    sh.text('A-ANNO-TEXT', ((ua + ub) / 2, -3.5), f'ROOF PITCH {b["roof_pitch"]}:12  |  SIDING / ROOFING NOT SPECIFIED', sh.th(0.09))
    return sh

# ---------------------------------------------------------------------------------------------- section
def section_x(plan, b):
    if plan.get('stair'):
        s = plan['stair']; return s['x'] + s['w'] / 2 if s['type'] == 'U' else s['x'] + s['w'] / 2
    ms = [r for r in plan['rooms'][0] if r.kind == 'master'] or plan['rooms'][0]
    return ms[0].x + ms[0].w / 2

def section_sheet(plan, b, project):
    sc = 0.25; sh = Sheet('BUILDING SECTION A-A (looking east)', sc, 'A3.1', project, 'Schematic; foundation and framing per engineer')
    xc = section_x(plan, b); D = plan['D']; ceil = plan['ceil']; st = plan['stories']; pitch = b['roof_pitch'] / 12.0
    plate = FF + ceil + (st - 1) * (ceil + 1); oh = 1.0
    # ground / foundation
    sh.line('A-SECT', (-10, 0), (D + 10, 0))
    for y in (0.0, D):
        sh.fill('POCHE', [[(y - 0.33 if y == 0 else y - 0.33, -3.5), (y + 0.33, -3.5), (y + 0.33, FF), (y - 0.33, FF)]], 'A-SECT', edge=True)
        sh.fill('POCHE', [[(y - 1.0, -4.5), (y + 1.0, -4.5), (y + 1.0, -3.5), (y - 1.0, -3.5)]], 'A-SECT', edge=True)
    sh.fill('POCHE', [[(0.33, FF - 0.33), (D - 0.33, FF - 0.33), (D - 0.33, FF), (0.33, FF)]], 'A-SECT', edge=True)
    sh.text('A-ANNO-TEXT', (D / 2, -3.2), 'SLAB ON GRADE / FOOTING SIZE AND FROST DEPTH PER ENGINEER AND LOCAL CODE', sh.th(0.07))
    # walls cut by the section plane, per level
    for li in range(st):
        z0 = FF + li * (ceil + 1); line = LineString([(xc, -5), (xc, D + 5)])
        wg = wall_geometry(plan, li)
        inter = wg.intersection(line)
        segs = [inter] if inter.geom_type == 'LineString' else list(getattr(inter, 'geoms', []))
        for sg in segs:
            if sg.geom_type != 'LineString' or sg.length < 0.1: continue
            ya, yb = sorted([sg.coords[0][1], sg.coords[-1][1]])
            sh.fill('POCHE', [[(ya, z0), (yb, z0), (yb, z0 + ceil), (ya, z0 + ceil)]], 'A-SECT', edge=True)
        for r in plan['rooms'][li]:
            if r.x < xc < r.x1 and r.kind not in ('hall',):
                sh.text('A-AREA-IDEN', (r.y + r.h / 2, z0 + ceil * 0.55), r.name, sh.th(0.08))
        if li > 0:
            zf = z0 - 1.0
            sh.fill('POCHE', [[(-0.25, zf), (D + 0.25, zf), (D + 0.25, zf + 1.0), (-0.25, zf + 1.0)]], 'A-SECT', edge=True)
        sh.dim((D + 3 + 2.5 * li, z0), (D + 3 + 2.5 * li, z0 + ceil), 0, angle=90)
        sh.text('A-ANNO-DIMS', (-1.5, z0), f'LEVEL {li + 1}  +{ftin(z0)}', sh.th(0.08), align='mr')
    # ceiling line and roof
    ridge_ew = plan['W'] >= plan['D']
    for z in [plate]:
        sh.line('A-SECT', (0.0, z), (D, z))
    if ridge_ew:
        pts = [(-oh, plate - pitch * oh), (D / 2, plate + pitch * D / 2), (D + oh, plate - pitch * oh)]
        sh.poly('A-ROOF', pts, close=False); sh.poly('A-ROOF', [(p[0], p[1] - 0.4) for p in pts], close=False)
        sh.text('A-ANNO-TEXT', (D / 2, plate + pitch * D / 2 + 1.5), f'{b["roof_pitch"]}:12 GABLE ROOF (ridge shown at section)', sh.th(0.08))
        sh.dim((D + 3, 0), (D + 3, plate + pitch * D / 2), 6.0 + 2.5 * st, angle=90) if False else None
    else:
        top = plate + pitch * plan['W'] / 2
        sh.poly('A-ROOF', [(-oh, plate), (-oh, top), (D + oh, top), (D + oh, plate)], close=False)
    # stair profile if straight stair is cut
    s = plan.get('stair')
    if s and s['type'] == 'S' and s['x'] <= xc <= s['x'] + s['w']:
        n = math.ceil((ceil + 1) * 12 / 7.75 - 1e-9); rise = (ceil + 1) / n; T = 10 / 12.0
        pts = [(s['y'], FF)]
        for i in range(n):
            y = s['y'] + i * T; z = FF + (i + 1) * rise
            pts += [(y, z), (y + T, z)] if i < n - 1 else [(y, z)]
        sh.poly('A-FLOR-STRS', pts, close=False); sh.text('A-FLOR-STRS', (s['y'] + s['h'] / 2 + 1, FF + 2), f'STAIR  {n} R @ {rise * 12:.2f}"', sh.th(0.07), rot=0)
    elif s and s['type'] == 'U': sh.text('A-ANNO-TEXT', (D / 2, -6.5), 'U-stair is not detailed in this section (see plans)', sh.th(0.07))
    ov = plate + (pitch * D / 2 if ridge_ew else 0)
    sh.text('A-ANNO-DIMS', (D + 8, ov), f'OVERALL HEIGHT ABOVE GRADE (approx.) {ftin(ov)}', sh.th(0.08), align='ml')
    sh.text('A-ANNO-TEXT', (D / 2, -9.0), f'SECTION CUT AT x = {ftin(xc)} FROM WEST FACE (see plan)', sh.th(0.08))
    return sh

# ---------------------------------------------------------------------------------------------- site plan
def site_sheet(plan, b, project):
    sc = 0.1; sh = Sheet('SITE PLAN', sc, 'A0.1', project, 'Schematic; survey, drainage, utilities not shown')
    lot = b['lot']; lw, ld = lot['width_ft'], lot['depth_ft']; sb = lot['setbacks']
    foot = unary_union([box(r.x, r.y, r.x1, r.y1) for r in plan['rooms'][0]])
    bw = foot.bounds[2] - foot.bounds[0]; bd = foot.bounds[3]
    bx0 = (lw - bw) / 2 if b['building_type'] == 'single_family' else sb['side']; by0 = sb['front']
    dx_, dy_ = bx0 - foot.bounds[0], by0
    notes = []
    sh.fill('GRASS', [[(-30, -30), (lw + 30, -30), (lw + 30, ld + 30), (-30, ld + 30)]], 'C-SITE', edge=False)
    sh.fill('PAVE', [[(-30, -34), (lw + 30, -34), (lw + 30, -10), (-30, -10)]], 'C-SITE', edge=False)
    sh.poly('C-SITE', [(-30, -10), (lw + 30, -10)]); sh.line('C-SITE', (-30, -5), (lw + 30, -5))
    sh.text('C-SITE', (lw / 2, -22), 'STREET', sh.th(0.14)); sh.text('C-SITE', (lw + 12, -7.5), 'SIDEWALK', sh.th(0.07))
    sh.poly('C-PROP', [(0, 0), (lw, 0), (lw, ld), (0, ld)], dashed=True)
    sh.poly('C-SITE', [(sb['side'], sb['front']), (lw - sb['side'], sb['front']), (lw - sb['side'], ld - sb['rear']), (sb['side'], ld - sb['rear'])], dashed=True)
    sh.text('C-SITE', (lw / 2, ld - sb['rear'] - 3), 'BUILDABLE AREA (setbacks assumed - verify with local zoning)', sh.th(0.08))
    ov = foot.buffer(1.0, join_style=2)
    for rg in rings(ov): sh.poly('A-ROOF', [(p[0] + dx_, p[1] + dy_) for p in rg[0]], dashed=True)
    for rg in rings(foot): sh.fill('PAVE' if False else 'WALLFACE', [[(p[0] + dx_, p[1] + dy_) for p in r] for r in rg], 'C-BLDG', edge=True)
    sh.text('C-BLDG', (bx0 + bw / 2 + 0, by0 + foot.bounds[3] / 2), f'{"RESIDENCE" if b["building_type"] == "single_family" else "4-UNIT BUILDING"}\n'.split('\n')[0], sh.th(0.12))
    g = [r for r in plan['rooms'][0] if r.kind == 'garage']
    if g:
        r = g[0]; dw = 20.0 if b['garage'].get('cars', 2) >= 2 else 12.0; cx = r.x + r.w / 2 + dx_
        sh.fill('PAVE', [[(cx - dw / 2, -10), (cx + dw / 2, -10), (cx + dw / 2, by0), (cx - dw / 2, by0)]], 'C-SITE', edge=True)
        sh.text('C-SITE', (cx, (by0 - 10) / 2 - 0.0 + 5), 'DRIVEWAY', sh.th(0.07))
        sh.text('C-BLDG', (r.x + r.w / 2 + dx_, by0 + r.h / 2), 'GARAGE', sh.th(0.09))
    ent = [d for d in plan['doors'] if d['type'] == 'entry' and d['level'] == 0]
    if ent:
        e = ent[0]; ex = e['pos'] + dx_
        sh.fill('PAVE', [[(ex - 2, -5), (ex + 2, -5), (ex + 2, by0), (ex - 2, by0)]], 'C-SITE', edge=True); sh.text('C-SITE', (ex + 3, by0 / 2), 'WALK', sh.th(0.07), align='ml')
    if b['building_type'] == 'multifamily':
        W, D = plan['W'], plan['D']; ax = lw - sb['side'] - 16
        sh.fill('PAVE', [[(ax, -10), (lw - sb['side'], -10), (lw - sb['side'], 100), (ax, 100)]], 'C-SITE', edge=True); sh.text('C-SITE', ((ax + lw - sb['side']) / 2, 20), 'DRIVE', sh.th(0.08), rot=90)
        n = 2 * b['units'].get('per_floor', 2) * plan['stories'] // plan['stories'] * 2 if False else b['units']['count'] * 2
        ya = by0 + D + 14; aisle = 24.0; per_row = (n + 1) // 2; sx0 = ax - per_row * 9.0
        if sx0 < sb['side'] or ya + aisle + 36 > ld - sb['rear'] + 1: notes.append('parking does not fit the lot as drawn (2 spaces per unit assumed)')
        sh.fill('PAVE', [[(sx0, ya), (ax, ya), (ax, ya + aisle), (sx0, ya + aisle)]], 'C-SITE', edge=True)
        for i in range(per_row):
            for row, y0_ in ((0, ya - 18), (1, ya + aisle)):
                sh.poly('C-SITE', [(sx0 + i * 9, y0_), (sx0 + (i + 1) * 9, y0_), (sx0 + (i + 1) * 9, y0_ + 18), (sx0 + i * 9, y0_ + 18)])
        sh.text('C-SITE', ((sx0 + ax) / 2, ya + aisle / 2), f'PARKING - {n} STALLS (2 PER UNIT, 9 x 18)', sh.th(0.08))
    sh.dim((0, 0), (lw, 0), -12.5); sh.dim((0, 0), (0, ld), -12.5, angle=90)
    sh.dim((bx0, 0), (bx0, by0), -3, angle=90) if False else None
    sh.dim((lw, 0), (lw, sb['front']), 6, angle=90); sh.dim((lw, ld - sb['rear']), (lw, ld), 6, angle=90)
    sh.dim((0, ld + 2), (bx0, ld + 2), 0) if False else None
    sh.dim((0, by0 - 0.0), (bx0, by0), -0.0, angle=0) if False else None
    sh.text('C-SITE', (lw / 2, ld + 8), f'LOT {ftin(lw)} x {ftin(ld)}  =  {lw * ld:,.0f} SF   |   BUILDING COVERAGE {foot.area / (lw * ld) * 100:.0f}%', sh.th(0.1))
    sh.text('C-SITE', (lw / 2, -43), f'FRONT SETBACK {ftin(sb["front"])}  |  REAR {ftin(sb["rear"])}  |  SIDES {ftin(sb["side"])}  (assumed)', sh.th(0.09))
    nx, ny = lw + 18, ld - 15
    sh.line('A-ANNO-TEXT', (nx, ny - 6), (nx, ny + 6)); sh.poly('A-ANNO-TEXT', [(nx - 2, ny + 2), (nx, ny + 7), (nx + 2, ny + 2)]); sh.text('A-ANNO-TEXT', (nx, ny + 10), 'N', sh.th(0.14))
    plan['site'] = dict(building_x=bx0, building_y=by0, coverage_pct=foot.area / (lw * ld) * 100, notes=notes)
    return sh

# ---------------------------------------------------------------------------------------------- schedule
def room_table(plan, b):
    rows = []
    for li, rooms in enumerate(plan['rooms']):
        for r in rooms:
            nw, nd = L.net_dims(r, rooms)
            rows.append(dict(level=li + 1, unit=r.unit or '', id=r.id, name=r.name, kind=r.kind, net_w_ft=round(nw, 2), net_d_ft=round(nd, 2), net_sf=round(nw * nd, 1), gross_sf=round(r.w * r.h, 1),
                             ceiling_ft=r.ceil, habitable=r.kind in L.HABITABLE))
    return rows

def schedule_sheet(plan, b, project, rows):
    sc = 0.125; sh = Sheet('ROOM SCHEDULE (net areas, wall centrelines less half-wall)', sc, 'A6.1', project, 'Areas for concept only; verify with final design')
    cols = [('LVL', 0), ('UNIT', 4), ('ROOM', 10), ('NET W x D', 42), ('NET SF', 62), ('CEIL', 72)]; h = sh.th(0.09); y = 0.0; dy = sh.th(0.15)
    for t, x in cols: sh.text('A-ANNO-TEXT', (x, y), t, h, align='ml')
    sh.line('A-ANNO-TEXT', (0, y - dy / 2), (80, y - dy / 2))
    tot = {}
    for r in rows:
        if r['kind'] in ('hall', 'core', 'stair', 'garage') and False: continue
        y -= dy
        vals = [str(r['level']), r['unit'], r['name'], f"{ftin(r['net_w_ft'])} x {ftin(r['net_d_ft'])}", f"{r['net_sf']:,.0f}", ftin(r['ceiling_ft'])]
        for (t, x), v in zip(cols, vals): sh.text('A-ANNO-TEXT', (x, y), v, h, align='ml')
        if r['kind'] != 'garage': tot[r['level']] = tot.get(r['level'], 0) + r['net_sf']
    y -= dy * 1.5
    for lv, v in tot.items(): sh.text('A-ANNO-TEXT', (10, y), f'LEVEL {lv} NET (excl. garage): {v:,.0f} SF', h, align='ml'); y -= dy
    return sh
