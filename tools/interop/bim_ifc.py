#!/usr/bin/env python3
"""bim_ifc.py - write and read IFC4 with IfcOpenShell (the open route into and out of Revit, ArchiCAD, Tekla).

write_example_ifc(path): project > site > building > storey; 200 mm outer walls of a 12 x 8 m box (height 2.7 m ASSUMED),
  a 150 mm roof slab, 150 x 300 beams with an example rebar Pset; quantity sets
  (Qto_WallBaseQuantities etc.) so Revit/BIM tools can schedule them.
read_ifc(path): element counts, storeys, and summed quantities per IFC class (works on any IFC2x3/IFC4 file).
Revit: File > Open > IFC (or Link IFC) imports; Revit exports IFC from File > Export > IFC. NOT tested in Revit.
"""
import ifcopenshell, ifcopenshell.api as api, ifcopenshell.util.element as ue, ifcopenshell.util.placement
import numpy as np, collections, json, sys

def _place(f, el, x, y, z, rot_deg=0.0):
    a = np.radians(rot_deg); M = np.eye(4); M[0, 0] = M[1, 1] = np.cos(a); M[1, 0] = np.sin(a); M[0, 1] = -np.sin(a)
    M[:3, 3] = (x, y, z); api.run('geometry.edit_object_placement', f, product=el, matrix=M, is_si=True)

def _qto(f, el, qname, vals):
    q = api.run('pset.add_qto', f, product=el, name=qname); api.run('pset.edit_qto', f, qto=q, properties=vals)

def write_example_ifc(path, L=12.0, W=8.0, t=0.2, h=2.7, slab=0.15):
    f = api.run('project.create_file', version='IFC4')
    proj = api.run('root.create_entity', f, ifc_class='IfcProject', name='Example building - schematic')
    api.run('unit.assign_unit', f)          # metres
    ctx = api.run('context.add_context', f, context_type='Model')
    body = api.run('context.add_context', f, context_type='Model', context_identifier='Body', target_view='MODEL_VIEW', parent=ctx)
    site = api.run('root.create_entity', f, ifc_class='IfcSite', name='Site')
    bld = api.run('root.create_entity', f, ifc_class='IfcBuilding', name='Example building')
    gf = api.run('root.create_entity', f, ifc_class='IfcBuildingStorey', name='Ground floor')
    api.run('aggregate.assign_object', f, relating_object=proj, products=[site])
    api.run('aggregate.assign_object', f, relating_object=site, products=[bld])
    api.run('aggregate.assign_object', f, relating_object=bld, products=[gf])
    walls = [((0, 0), L, 0), ((L, 0), W, 90), ((L, W), L, 180), ((0, W), W, 270)]
    for k, ((x, y), length, rot) in enumerate(walls):
        w = api.run('root.create_entity', f, ifc_class='IfcWall', name=f'W{k + 1} exterior')
        rep = api.run('geometry.add_wall_representation', f, context=body, length=length, height=h, thickness=t)
        api.run('geometry.assign_representation', f, product=w, representation=rep); _place(f, w, x, y, 0, rot)
        api.run('spatial.assign_container', f, relating_structure=gf, products=[w])
        _qto(f, w, 'Qto_WallBaseQuantities', dict(Length=length, Height=h, Width=t, GrossVolume=length * h * t))
    s = api.run('root.create_entity', f, ifc_class='IfcSlab', name='Roof slab')
    rep = api.run('geometry.add_slab_representation', f, context=body, depth=slab, polyline=[(0, 0), (L, 0), (L, W), (0, W)])
    api.run('geometry.assign_representation', f, product=s, representation=rep); _place(f, s, 0, 0, h)
    api.run('spatial.assign_container', f, relating_structure=gf, products=[s])
    _qto(f, s, 'Qto_SlabBaseQuantities', dict(Depth=slab, GrossArea=L * W, GrossVolume=L * W * slab))
    prof = f.create_entity('IfcRectangleProfileDef', ProfileType='AREA', ProfileName='Beam 150x300', XDim=0.15, YDim=0.30)
    x = t
    for i in range(5):
        x += 1.9
        b = api.run('root.create_entity', f, ifc_class='IfcBeam', name=f'B{i + 1}')
        rep = api.run('geometry.add_profile_representation', f, context=body, profile=prof, depth=W - 2 * t)
        api.run('geometry.assign_representation', f, product=b, representation=rep)
        M = np.array([[0, 0, 1, x], [1, 0, 0, t], [0, 1, 0, -0.30 / 2], [0, 0, 0, 1]], dtype=float)
        api.run('geometry.edit_object_placement', f, product=b, matrix=M, is_si=True)
        api.run('spatial.assign_container', f, relating_structure=gf, products=[b])
        _qto(f, b, 'Qto_BeamBaseQuantities', dict(Length=W - 2 * t, CrossSectionArea=0.15 * 0.30, GrossVolume=(W - 2 * t) * 0.15 * 0.30))
        ps = api.run('pset.add_pset', f, product=b, name='Example_Rebar')
        api.run('pset.edit_pset', f, pset=ps, properties=dict(Top='2 #5', Bottom='3 #6', Stirrups='#3 @ 8 in', Source='example only'))
    f.write(path); return path

def read_ifc(path):
    f = ifcopenshell.open(path)
    out = dict(schema=f.schema, storeys=[s.Name for s in f.by_type('IfcBuildingStorey')], counts={}, quantities={})
    q = collections.defaultdict(lambda: collections.defaultdict(float))
    for el in f.by_type('IfcElement'):
        out['counts'][el.is_a()] = out['counts'].get(el.is_a(), 0) + 1
        for pname, props in ue.get_psets(el, qtos_only=True).items():
            for k, v in props.items():
                if isinstance(v, (int, float)) and k != 'id' and ('Volume' in k or 'Area' in k or k == 'Length'):
                    q[el.is_a()][k] += v
    out['quantities'] = {k: {kk: round(vv, 3) for kk, vv in d.items()} for k, d in q.items()}
    return out

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'write': write_example_ifc(sys.argv[2])
    print(json.dumps(read_ifc(sys.argv[-1]), indent=1))
