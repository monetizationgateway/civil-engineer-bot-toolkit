"""model3d.py - 3D massing model from the generated plan: extruded walls, floor slabs, gable roofs, window/door boxes.
Outputs GLB (trimesh), a rendered PNG (matplotlib, no GPU needed) and IFC4 (IfcOpenShell: IfcWall per wall segment, IfcSlab, IfcRoof, IfcSpace,
IfcWindow/IfcDoor as boxes - openings are NOT voided in the walls). CONCEPT / SCHEMATIC ONLY."""
import math, os
import numpy as np
import trimesh
from shapely.geometry import box
from shapely.ops import unary_union
from . import layout as L
from . import draw as D

FT = 0.3048
COL = dict(wall=(236, 226, 205, 255), slab=(170, 170, 170, 255), roof=(150, 70, 60, 255), glass=(120, 175, 225, 200), door=(110, 70, 40, 255), grade=(205, 225, 190, 255))

def _extrude(poly, z0, z1, color):
    meshes = []
    for g in (poly.geoms if hasattr(poly, 'geoms') else [poly]):
        if g.is_empty or g.geom_type != 'Polygon' or g.area < 1e-6: continue
        m = trimesh.creation.extrude_polygon(g, z1 - z0); m.apply_translation((0, 0, z0)); m.visual.face_colors = color; meshes.append(m)
    return meshes

def _gable(m, pitch, plate, oh=1.0, color=COL['roof']):
    x0, x1, y0, y1 = m['x0'], m['x1'], m['y0'], m['y1']; ridge_ew = (x1 - x0) > (y1 - y0)
    v, f = [], []
    def add(pts, tris):
        base = len(v); v.extend(pts); f.extend([[base + a, base + b, base + c] for a, b, c in tris])
    if ridge_ew:
        ym = (y0 + y1) / 2; zr = plate + pitch * (y1 - y0) / 2; ze = plate - pitch * oh
        add([(x0 - oh, y0 - oh, ze), (x1 + oh, y0 - oh, ze), (x1 + oh, ym, zr), (x0 - oh, ym, zr), (x0 - oh, y1 + oh, ze), (x1 + oh, y1 + oh, ze)], [(0, 1, 2), (0, 2, 3), (3, 2, 5), (3, 5, 4)])
        add([(x0, y0, plate), (x0, y1, plate), (x0, ym, zr)], [(0, 1, 2)]); add([(x1, y0, plate), (x1, y1, plate), (x1, ym, zr)], [(0, 2, 1)])
    else:
        xm = (x0 + x1) / 2; zr = plate + pitch * (x1 - x0) / 2; ze = plate - pitch * oh
        add([(x0 - oh, y0 - oh, ze), (xm, y0 - oh, zr), (xm, y1 + oh, zr), (x0 - oh, y1 + oh, ze), (x1 + oh, y0 - oh, ze), (x1 + oh, y1 + oh, ze)], [(0, 1, 2), (0, 2, 3), (1, 4, 5), (1, 5, 2)])
        add([(x0, y0, plate), (x1, y0, plate), (xm, y0, zr)], [(0, 1, 2)]); add([(x0, y1, plate), (xm, y1, zr), (x1, y1, plate)], [(0, 1, 2)])
    mesh = trimesh.Trimesh(vertices=np.array(v, float), faces=np.array(f), process=False)
    mesh.visual.face_colors = color; return mesh

def build(plan, b):
    """Returns list of (name, kind, trimesh) in FEET (x east, y north, z up; grade z=0, first floor FF)."""
    ceil = plan['ceil']; st = plan['stories']; out = []; pitch = b['roof_pitch'] / 12.0
    zf = lambda lv: D.FF + lv * (ceil + 1)
    for li in range(st):
        wg = D.wall_geometry(plan, li)
        for k, m in enumerate(_extrude(wg, zf(li), zf(li) + ceil, COL['wall'])): out.append((f'Walls L{li + 1}.{k}', 'wall', m))
        foot = unary_union([box(r.x - 0.25, r.y - 0.25, r.x1 + 0.25, r.y1 + 0.25) for r in plan['rooms'][li]])
        for k, m in enumerate(_extrude(foot, zf(li) - (0.33 if li == 0 else 1.0), zf(li), COL['slab'])): out.append((f'Slab L{li + 1}.{k}', 'slab', m))
    for k, m in enumerate(D.masses(plan, b)): out.append((f'Roof {k}', 'roof', _gable(m, pitch, m['plate'])))
    for w in plan['windows']:
        n = {'S': (0, -1), 'N': (0, 1), 'W': (-1, 0), 'E': (1, 0)}[w['side']]
        cx, cy = (w['pos'], w['c']) if w['orient'] == 'H' else (w['c'], w['pos'])
        sx, sy = (w['width'], 0.3) if w['orient'] == 'H' else (0.3, w['width'])
        gm = trimesh.creation.box(extents=(sx, sy, w['height'])); gm.apply_translation((cx + n[0] * 0.2, cy + n[1] * 0.2, zf(w['level']) + w['sill'] + w['height'] / 2)); gm.visual.face_colors = COL['glass']
        out.append(('Window', 'window', gm))
    for d in plan['doors']:
        if d['to'] != 'EXT': continue
        n = {'S': (0, -1), 'N': (0, 1), 'W': (-1, 0), 'E': (1, 0)}[d['side']]; hgt = 7.0 if d['type'] == 'overhead' else 6.667
        cx, cy = (d['pos'], d['c']) if d['orient'] == 'H' else (d['c'], d['pos'])
        sx, sy = (d['width'], 0.3) if d['orient'] == 'H' else (0.3, d['width'])
        dm = trimesh.creation.box(extents=(sx, sy, hgt)); dm.apply_translation((cx + n[0] * 0.2, cy + n[1] * 0.2, zf(d['level']) + hgt / 2)); dm.visual.face_colors = COL['door']
        out.append(('Door', 'door', dm))
    return out

def to_glb(parts, path):
    sc = trimesh.Scene()
    for name, kind, m in parts:
        mm = m.copy(); mm.apply_scale(FT); sc.add_geometry(mm, node_name=name, geom_name=name)   # metres, glTF convention is Y-up: rotate from Z-up
    rot = trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0])
    sc.apply_transform(rot)
    sc.export(path); return path

def render_png(parts, path, title='', azim=-58, elev=26, size=(12, 8), dpi=170):
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    fig = plt.figure(figsize=size); ax = fig.add_axes([-0.12, -0.2, 1.24, 1.4], projection='3d')
    light = np.array([-0.4, -0.7, 0.9]); light /= np.linalg.norm(light)
    allv = np.vstack([m.vertices for _, _, m in parts])
    order = {'slab': 0, 'wall': 1, 'roof': 2, 'window': 3, 'door': 3}
    polys, cols = [], []
    for name, kind, m in sorted(parts, key=lambda p: order[p[1]]):
        col0 = np.array(m.visual.face_colors[0, :3], float) / 255.0
        vv, ff = trimesh.remesh.subdivide_to_size(m.vertices, m.faces, max_edge=3.0)      # small triangles keep matplotlib's painter's sort honest
        mm = trimesh.Trimesh(vv, ff, process=False); n = mm.face_normals; base = np.tile(col0, (len(ff), 1))
        shade = 0.55 + 0.45 * np.clip(np.abs(n @ light), 0, 1)
        for i, f in enumerate(ff):
            polys.append(vv[f]); cols.append(tuple(float(x) for x in base[i] * shade[i]) + ((0.85 if kind == 'window' else 1.0),))
    pc = Poly3DCollection(polys, facecolors=cols, edgecolors=(0.25, 0.25, 0.25, 0.35), linewidths=0.25); ax.add_collection3d(pc)
    mn, mx = allv.min(0), allv.max(0); c = (mn + mx) / 2; r = (mx - mn)[:2].max() / 2 + 9
    ax.set_xlim(c[0] - r, c[0] + r); ax.set_ylim(c[1] - r, c[1] + r); ax.set_zlim(0, 2 * r * 0.6)
    ax.set_box_aspect((1, 1, 0.6), zoom=1.0); ax.view_init(elev=elev, azim=azim); ax.set_axis_off()
    gx = [mn[0] - 8, mx[0] + 8, mx[0] + 8, mn[0] - 8, mn[0] - 8]; gy = [mn[1] - 8, mn[1] - 8, mx[1] + 8, mx[1] + 8, mn[1] - 8]; ax.plot(gx, gy, [0] * 5, color=(0.35, 0.6, 0.3), lw=1.2)
    import io
    buf = io.BytesIO(); fig.savefig(buf, dpi=dpi, facecolor='white'); plt.close(fig); buf.seek(0)
    img = plt.imread(buf)[:, :, :3]; nz = np.where(img.min(axis=2) < 0.98); pad = 25
    y0, y1, x0, x1 = max(nz[0].min() - pad, 0), min(nz[0].max() + pad, img.shape[0]), max(nz[1].min() - pad, 0), min(nz[1].max() + pad, img.shape[1])
    img = img[y0:y1, x0:x1]
    h, w = img.shape[:2]; f2 = plt.figure(figsize=(max(w, 1000) / dpi, (h + 90) / dpi)); ax2 = f2.add_axes([0, 90 / (h + 90), 1, h / (h + 90)]); ax2.imshow(img, aspect='equal'); ax2.axis('off')
    f2.text(0.015, 1 - 28 / (h + 90), title, fontsize=13, weight='bold', va='center')
    f2.text(0.015, 30 / (h + 90), 'CONCEPT MASSING - NOT FOR CONSTRUCTION. Licensed architect or engineer review required.', fontsize=7.5, va='center')
    f2.savefig(path, dpi=dpi, facecolor='white'); plt.close(f2); return path

def _wall_segments(plan, li):
    seen = {}
    rooms = plan['rooms'][li]
    for r in rooms:
        for e in L.exterior_segments(r, [q for q in rooms if q is not r]):
            seen[(e['orient'], round(e['c'], 3), round(e['a0'], 3), round(e['a1'], 3))] = L.EXT_T
    for r in rooms:
        for side, (o, c, a0, a1) in L.edges(r).items():
            key = (o, round(c, 3), round(a0, 3), round(a1, 3))
            if key in seen: continue
            if any(k[0] == o and k[1] == key[1] and k[2] <= key[2] + 1e-6 and k[3] >= key[3] - 1e-6 for k in seen): continue
            seen[key] = L.INT_T
    return seen

def to_ifc(plan, b, path, project='Concept house'):
    import ifcopenshell, ifcopenshell.api as api
    f = api.run('project.create_file', version='IFC4')
    proj = api.run('root.create_entity', f, ifc_class='IfcProject', name=f'{project} (concept, not for construction)')
    api.run('unit.assign_unit', f)
    ctx = api.run('context.add_context', f, context_type='Model')
    body = api.run('context.add_context', f, context_type='Model', context_identifier='Body', target_view='MODEL_VIEW', parent=ctx)
    site = api.run('root.create_entity', f, ifc_class='IfcSite', name='Site'); bld = api.run('root.create_entity', f, ifc_class='IfcBuilding', name='Building')
    api.run('aggregate.assign_object', f, relating_object=proj, products=[site]); api.run('aggregate.assign_object', f, relating_object=site, products=[bld])
    ceil = plan['ceil']; pitch = b['roof_pitch'] / 12.0; store = []
    def place(el, x, y, z, rot=0.0):
        a = math.radians(rot); M = np.eye(4); M[0, 0] = M[1, 1] = math.cos(a); M[1, 0] = math.sin(a); M[0, 1] = -math.sin(a); M[:3, 3] = (x * FT, y * FT, z * FT)
        api.run('geometry.edit_object_placement', f, product=el, matrix=M, is_si=True)
    for li in range(plan['stories']):
        z0 = D.FF + li * (ceil + 1)
        s = api.run('root.create_entity', f, ifc_class='IfcBuildingStorey', name=f'Level {li + 1}'); s.Elevation = z0 * FT
        api.run('aggregate.assign_object', f, relating_object=bld, products=[s]); store.append(s)
        for (o, c, a0, a1), t in _wall_segments(plan, li).items():
            w = api.run('root.create_entity', f, ifc_class='IfcWall', name=f'Wall L{li + 1} {"ext" if t == L.EXT_T else "int"}')
            length = (a1 - a0) * FT
            rep = api.run('geometry.add_wall_representation', f, context=body, length=length, height=ceil * FT, thickness=t * FT)
            api.run('geometry.assign_representation', f, product=w, representation=rep)
            if o == 'H': place(w, a0, c, z0, 0)
            else: place(w, c, a0, z0, 90)
            api.run('spatial.assign_container', f, relating_structure=s, products=[w])
            q = api.run('pset.add_qto', f, product=w, name='Qto_WallBaseQuantities'); api.run('pset.edit_qto', f, qto=q, properties=dict(Length=length, Height=ceil * FT, Width=t * FT, GrossVolume=length * ceil * FT * t * FT))
        foot = unary_union([box(r.x, r.y, r.x1, r.y1) for r in plan['rooms'][li]])
        for g in (foot.geoms if hasattr(foot, 'geoms') else [foot]):
            sl = api.run('root.create_entity', f, ifc_class='IfcSlab', name=f'Floor L{li + 1}')
            pts = [(x * FT, y * FT) for x, y in list(g.exterior.coords)[:-1]]
            rep = api.run('geometry.add_slab_representation', f, context=body, depth=(0.33 if li == 0 else 1.0) * FT, polyline=pts)
            api.run('geometry.assign_representation', f, product=sl, representation=rep); place(sl, 0, 0, z0 - (0.33 if li == 0 else 1.0))
            api.run('spatial.assign_container', f, relating_structure=s, products=[sl])
        for r in plan['rooms'][li]:
            sp = api.run('root.create_entity', f, ifc_class='IfcSpace', name=f'{r.name} ({r.id})')
            rep = api.run('geometry.add_slab_representation', f, context=body, depth=ceil * FT, polyline=[(r.x * FT, r.y * FT), (r.x1 * FT, r.y * FT), (r.x1 * FT, r.y1 * FT), (r.x * FT, r.y1 * FT)])
            api.run('geometry.assign_representation', f, product=sp, representation=rep); place(sp, 0, 0, z0)
            api.run('aggregate.assign_object', f, relating_object=s, products=[sp])
            nw, nd = L.net_dims(r, plan['rooms'][li]); q = api.run('pset.add_qto', f, product=sp, name='Qto_SpaceBaseQuantities')
            api.run('pset.edit_qto', f, qto=q, properties=dict(NetFloorArea=nw * nd * FT * FT, Height=ceil * FT))
        for kind, items in (('IfcWindow', [w for w in plan['windows'] if w['level'] == li]), ('IfcDoor', [d for d in plan['doors'] if d['level'] == li and d['type'] not in ('open',)])):
            for it in items:
                el = api.run('root.create_entity', f, ifc_class=kind, name=f'{kind[3:]} {it.get("type", "")}')
                wd = it['width'] * FT; ht = (it['height'] if kind == 'IfcWindow' else (7.0 if it['type'] == 'overhead' else 6.667)) * FT
                prof = f.create_entity('IfcRectangleProfileDef', ProfileType='AREA', XDim=wd, YDim=0.1)
                rep = api.run('geometry.add_profile_representation', f, context=body, profile=prof, depth=ht)
                api.run('geometry.assign_representation', f, product=el, representation=rep)
                zz = z0 + (it['sill'] if kind == 'IfcWindow' else 0)
                cx, cy = (it['pos'], it['c']) if it['orient'] == 'H' else (it['c'], it['pos'])
                a = 0 if it['orient'] == 'H' else math.pi / 2
                M = np.array([[math.cos(a), -math.sin(a), 0, cx * FT], [math.sin(a), math.cos(a), 0, cy * FT], [0, 0, 1, zz * FT], [0, 0, 0, 1]], float)
                # profile extrudes along local Z; placement keeps it vertical (profile in local XY, depth = height)
                api.run('geometry.edit_object_placement', f, product=el, matrix=M, is_si=True)
                api.run('spatial.assign_container', f, relating_structure=s, products=[el])
    for k, m in enumerate(D.masses(plan, b)):
        rf = api.run('root.create_entity', f, ifc_class='IfcRoof', name=f'Roof {k + 1} (gable, {b["roof_pitch"]}:12)')
        gm = _gable(m, pitch, m['plate']); verts = [tuple(float(c) * FT for c in v) for v in gm.vertices]; faces = [tuple(int(i) for i in fc) for fc in gm.faces]
        rep = api.run('geometry.add_mesh_representation', f, context=body, vertices=[verts], faces=[faces])
        api.run('geometry.assign_representation', f, product=rf, representation=rep)
        api.run('spatial.assign_container', f, relating_structure=store[-1 if m['st'] >= plan['stories'] else 0], products=[rf])
    f.write(path); return path
