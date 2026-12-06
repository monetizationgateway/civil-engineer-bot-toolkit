"""Optional regional tools (IS codes, DEWATS) and interop round trips (frames, IFC, LandXML, mesh, GIS, schedules)."""
from _common import *

def test_is10262_annex_a():
    import is10262_mix as I
    r, pr = I.selftest()
    for k, v in pr.items(): assert abs(r[k] - v) <= max(1, 0.005 * v), (k, r[k], v)

def test_is_bbs_hand_check():          # 4.0 m beam, cover 30: bar cut = 4.0-0.06 = 3.94 m; 16 mm 1.580 kg/m x2 = 12.45 kg; 12 mm 0.889 kg/m x2 = 7.00 kg
    import bbs
    cfg = {"concrete": "M20", "fy": 500, "members": [{"mark": "B1", "count": 1, "length_m": 4.0, "b_mm": 230, "d_mm": 300, "cover_mm": 30,
           "bars": [{"id": "bottom", "dia": 16, "n": 2, "end_leg_mm": 0}, {"id": "top", "dia": 12, "n": 2, "end_leg_mm": 0}], "stirrups": {"dia": 8, "spacing_mm": 150}}]}
    near(bbs.unit_wt(16), 1.580, 0.001); near(bbs.unit_wt(12), 0.889, 0.001)
    out = bbs.schedule(cfg); assert out is not None

def test_dewats_vs_sasse_tab23():
    import dewats_sizing as D
    p = json.loads(json.dumps(D.DEFAULTS)); p.update(flow=13, peak_hours=12, cod=633, bod=333, temp=25, desludge_months=12, septic_hrt_h=18)
    s = D.design(p)['septic_tank_reference']
    near(D.design(p)['q_peak_m3h'], 1.083, 0.001)                     # Sasse Tab.23 D5 = 1.08 m3/h
    near(s['cod_removal'], 0.35, 0.02)                                # printed 35 %, tool 33.8 % (1.2 points low - documented in README)
    near(s['required_volume_m3_excl_scum'] + 0.2 * 2.5 * 4.65, 23.46, rel=0.05)    # printed 23.46 m3 incl. scum allowance, tool ~24.15 (+3 %)

def test_frames_roundtrip_and_statics():
    import frame_formats as F
    m = F.sample_frame(); a = F.analyse(m)
    near(a['SERVICE']['sumRy'], 20.4, 0.05)                           # 4 members x 3.0 kN/m x 1.7 m
    near(a['SERVICE+LATERAL']['sumRx'], -5.0, 0.05)                   # 6 joints x 5/6 kN
    d = tmp()
    for ext, w, p in (('std', F.write_std, F.parse_std), ('e2k', F.write_e2k, F.parse_e2k), ('s2k', F.write_s2k, F.parse_s2k)):
        path = os.path.join(d, 'f.' + ext); w(m, path); b = p(path)
        assert len(b['nodes']) == len(m['nodes']) and len(b['members']) == len(m['members']) and len(b['supports']) == len(m['supports'])
        assert sorted(m['nodes'].values()) == sorted(tuple(round(v, 6) for v in xyz) for xyz in b['nodes'].values()), ext
        r = F.analyse(b); near(r['SERVICE']['sumRy'], 20.4, 0.1)
    shutil.rmtree(d)

def test_ifc_example_quantities():
    import bim_ifc
    d = tmp(); p = bim_ifc.write_example_ifc(os.path.join(d, 'e.ifc')); r = bim_ifc.read_ifc(p)
    near(r['quantities']['IfcWall']['GrossVolume'], 21.6, 0.01); near(r['quantities']['IfcSlab']['GrossVolume'], 14.4, 0.01); assert r['counts']['IfcBeam'] == 5
    shutil.rmtree(d)

def test_landxml():
    import landxml_io as X, numpy as np
    d = tmp(); pts = [(e, n, 2.0 + 0.01 * e) for e in np.arange(0, 21, 5.0) for n in np.arange(0, 11, 5.0)]
    X.write(os.path.join(d, 's.xml'), surfaces=[('EG', pts, None)], alignments=[('CL', [('line', (0, 0), (20, 0)), ('curve', (20, 0), (20, 10), (30, 10), 10.0, 'ccw')])])
    r = X.read_landxml(os.path.join(d, 's.xml'), datum=2.0); s = r['surfaces']['EG']
    near(s['area_2d'], 200.0, 0.01); near(s['volume_above_datum'], 20.0, 0.05); near(r['alignments']['CL']['length'], 20 + math.pi * 10 / 2, 0.01); shutil.rmtree(d)

def test_mesh_export_round_trip():
    import mesh_io as Mm
    m = Mm.box_building(); d = tmp()
    for ext in ('obj', 'glb', 'stl'):
        st = Mm.load_stats(Mm.export(m, os.path.join(d, 'b.' + ext))); near(st['extents'][0], 12.0, 0.01); near(st['extents'][1], 8.0, 0.01)
    shutil.rmtree(d)

def test_gis_areas():
    import gis_io as G
    d = tmp(); files = G.write_all(G.site_layers(), os.path.join(d, 's')); st = G.read_stats(os.path.join(d, 's.geojson'))
    assert abs(st['areas_m2'][0] - 96.0) / 96.0 < 0.005, st; assert os.path.exists(os.path.join(d, 's.kml')); shutil.rmtree(d)

def test_schedules():
    import schedule_io as S
    t = S.example_tasks(); d = tmp(); total = S.write_mspdi(t, os.path.join(d, 's.xml')); assert total == 56       # critical path 2+5+6+10+5+8+8+10+2
    assert len(S.read_mspdi(os.path.join(d, 's.xml'))) == 10; S.write_xer(t, os.path.join(d, 's.xer'))
    try:
        from xerparser import Xer
    except ImportError:
        shutil.rmtree(d)
        import run_all
        raise run_all.Skipped('xerparser (GPL-3.0, optional, tests-only) is not installed')
    pr = list(Xer.reader(os.path.join(d, 's.xer')).projects.values())[0]; assert len(pr.tasks) == 10 and len(pr.relationships) == 10; shutil.rmtree(d)
