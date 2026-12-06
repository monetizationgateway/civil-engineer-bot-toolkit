"""design_from_brief: three synthetic US briefs, outputs, IRC sanity checks, a negative test, revision, file round trips."""
from _common import *
import design_from_brief.__main__ as M
from design_from_brief import brief as B, layout as L, checks as C, draw as D

CASES = [('ranch_3bd_1600.json', 1600, 1, 3), ('twostory_4bd_2400.json', 2400, 2, 4), ('apartment_4unit_2bd.json', 3600, 2, 8)]
_cache = {}
def run(name, **kw):
    if name not in _cache:
        d = tmp(); _cache[name] = (d, M.build(brief(name), d, **kw))
    return _cache[name]

def test_briefs_generate_and_pass_sanity_checks():
    for name, sf, st, beds in CASES:
        d, res = run(name); assert res['ok'] and res['check']['FAIL'] == 0, (name, res['check'], res['warnings'])

def test_program_matches_brief():
    for name, sf, st, beds in CASES:
        d, res = run(name); rows = json.load(open(os.path.join(d, 'room_schedule.json')))
        nb = sum(1 for r in rows if r['kind'] in ('bedroom', 'master')); assert nb == beds, (name, nb)
        assert max(r['level'] for r in rows) == st
        total = sum(r['net_sf'] for r in rows if r['kind'] not in ('garage', 'core'))
        assert abs(total - sf) / sf < 0.12, (name, total, sf)       # net area within 12 % of the target (walls and halls make up the rest)

def test_every_bedroom_has_egress_and_halls_are_36in():
    for name, *_ in CASES:
        d, _ = run(name); chk = json.load(open(os.path.join(d, 'irc_check.json')))
        eg = [c for c in chk if c['rule'].startswith('Egress net clear')]; assert eg and all(c['status'] == 'PASS' for c in eg)
        hl = [c for c in chk if c['rule'] == 'Hallway clear width']; assert hl and all(c['status'] == 'PASS' for c in hl)

def test_outputs_exist_and_open():
    import ezdxf, ifcopenshell, trimesh
    d, _ = run('twostory_4bd_2400.json')
    for f in ('set.pdf', 'model.glb', 'model.ifc', 'massing.png', 'png/plan_L1.png', 'png/plan_L2.png', 'png/elevation_S.png', 'png/elevation_E.png', 'png/section_AA.png', 'png/site_plan.png', 'room_schedule.csv', 'irc_check.md'):
        assert os.path.getsize(os.path.join(d, f)) > 500, f
    doc = ezdxf.readfile(os.path.join(d, 'dxf', 'plan_L1.dxf')); layers = {e.dxf.layer for e in doc.modelspace()}
    assert {'A-WALL', 'A-DOOR', 'A-GLAZ', 'A-ANNO-DIMS', 'A-AREA-IDEN'} <= layers
    dims = [e for e in doc.modelspace() if e.dxftype() == 'DIMENSION']; assert dims
    txt = [e.dxf.text for blk in [doc.blocks.get(x.dxf.geometry) for x in dims] for e in blk if e.dxftype() in ('TEXT',)] + [e.text for blk in [doc.blocks.get(x.dxf.geometry) for x in dims] for e in blk if e.dxftype() == 'MTEXT']
    assert txt and all("'" in t or '"' in t for t in txt), txt[:5]           # dimension text is feet-inches
    f = ifcopenshell.open(os.path.join(d, 'model.ifc')); assert len(f.by_type('IfcWall')) > 30 and len(f.by_type('IfcSpace')) >= 15 and len(f.by_type('IfcBuildingStorey')) == 2
    sc = trimesh.load(os.path.join(d, 'model.glb')); assert len(sc.geometry) > 20

def test_dwg_via_libredwg_if_available():
    import dxf_export as dx
    if not dx.libredwg_bin(): print('SKIP (LibreDWG not installed)'); return
    import ezdxf, subprocess
    d, _ = run('ranch_3bd_1600.json'); p, msg = dx.to_dwg(os.path.join(d, 'dxf', 'plan_L1.dxf'), 'r2000', os.path.join(d, 'plan.dwg')); assert p, msg
    b = dx.libredwg_bin(); out = os.path.join(d, 'rt.dxf'); env = dict(os.environ, LD_LIBRARY_PATH=os.path.join(os.path.dirname(b), 'lib') + ':' + os.environ.get('LD_LIBRARY_PATH', ''))
    subprocess.run([os.path.join(b, 'dwg2dxf'), '-y', '-o', out, p], capture_output=True, env=env)
    a = ezdxf.readfile(os.path.join(d, 'dxf', 'plan_L1.dxf')); c = ezdxf.readfile(out)
    from collections import Counter
    ca = Counter(e.dxftype() for e in a.modelspace()); cb = Counter(e.dxftype() for e in c.modelspace()); assert ca == cb, (ca, cb)

def test_checks_can_fail():                  # a bedroom window shrunk to 1.5 x 1.5 ft must fail egress; a 30 in hall must fail R311.6
    b, _ = B.resolve(brief('ranch_3bd_1600.json')); plan = L.generate(b)
    for w in plan['windows']:
        if w['room'].endswith('bedroom1'): w['width'] = w['height'] = 1.5
    rows = C.run(plan, b); assert any(r['status'] == 'FAIL' and r['rule'].startswith('Egress') for r in rows)
    for r in plan['rooms'][0]:
        if r.kind == 'hall': r.h = 2.9
    rows = C.run(plan, b); assert any(r['status'] == 'FAIL' and r['rule'] == 'Hallway clear width' for r in rows)

def test_missing_required_fields_ask_questions():
    d = tmp(); res = M.build({'name': 'x'}, d); assert not res['ok'] and res['questions']; shutil.rmtree(d)

def test_revision_master_plus_2ft():
    d0, _ = run('ranch_3bd_1600.json'); d1 = tmp()
    bi = B.apply_sets(brief('ranch_3bd_1600.json'), [])
    old = {r['id']: r for r in json.load(open(os.path.join(d0, 'room_schedule.json')))}['L1-master1']
    bi.setdefault('rooms', {})['master'] = {'min_w': round(max(old['net_w_ft'], old['net_d_ft']) + 2 + 0.44, 2)}
    res = M.build(bi, d1, compare=d0); new = {r['id']: r for r in json.load(open(os.path.join(d1, 'room_schedule.json')))}['L1-master1']
    assert 1.5 <= new['net_w_ft'] - old['net_w_ft'] <= 2.6, (old['net_w_ft'], new['net_w_ft']); assert res['changes_vs_previous'] and res['check']['FAIL'] == 0

def test_lot_too_small_is_reported():
    b = brief('twostory_4bd_2400.json'); b['lot'] = {'width_ft': 60, 'depth_ft': 90, 'setbacks': {'front': 25, 'rear': 20, 'side': 7.5}}
    d = tmp(); res = M.build(b, d); assert any('does not fit' in w for w in res['warnings']), res['warnings']; shutil.rmtree(d)
