"""Drawing-set reader on a SYNTHETIC set (tests/make_synthetic_set.py) and on this toolkit's own generated PDF."""
from _common import *
import drawing_set as DS, make_synthetic_set as MS

def test_scale_parser():
    near(DS.scale_ratio('1/4" = 1\'-0"'), 0.25, 1e-9); near(DS.scale_ratio('1/8"=1\'-0"'), 0.125, 1e-9); near(DS.scale_ratio('3/16" = 1\'-0"'), 0.1875, 1e-9)
    near(DS.scale_ratio('1" = 20\''), 0.05, 1e-9); near(DS.scale_ratio('1:48'), 0.25, 1e-9); assert DS.scale_ratio('NTS') is None

def test_measure():            # 18 pt per ft at 1/4" scale: 720 pt = 40 ft
    ft, s = DS.measure(720, '1/4" = 1\'-0"'); near(ft, 40.0, 1e-6); assert s == "40'-0\""

def test_index_synthetic():
    d = tmp(); pdf = MS.build(os.path.join(d, 's.pdf')); r = DS.index_set(pdf, os.path.join(d, 'out'))
    assert [s['sheet'] for s in r['sheets']] == ['G0.1', 'A1.1', 'A2.1', 'S1.1']
    assert r['sheets'][1]['title'] == 'FIRST FLOOR PLAN' and r['sheets'][1]['discipline'] == 'Architectural' and r['sheets'][3]['discipline'] == 'Structural'
    near(r['sheets'][1]['scales'][0]['paper_in_per_ft'], 0.25, 1e-6); near(r['sheets'][2]['scales'][0]['paper_in_per_ft'], 0.125, 1e-6)
    assert r['index_missing_from_pdf'] == ['A9.9']                 # listed in the index table but no such page
    kinds = {t['kind'] for s in r['sheets'] for t in s['tables']}; assert {'door_schedule', 'window_schedule'} <= kinds
    shutil.rmtree(d)

def test_schedule_counts():
    d = tmp(); pdf = MS.build(os.path.join(d, 's.pdf')); import pdfplumber
    with pdfplumber.open(pdf) as doc:
        tabs = DS.tables_on_page(doc.pages[1]) + DS.tables_on_page(doc.pages[2])
    c = DS.door_window_counts(tabs); assert c == {'door_schedule': 8, 'window_schedule': 8}, c       # 1+5+2 doors, 6+2 windows
    shutil.rmtree(d)

def test_crop_png():
    d = tmp(); pdf = MS.build(os.path.join(d, 's.pdf')); p = DS.crop_png(pdf, 2, (0.55, 0.8, 1, 1), os.path.join(d, 'c.png'), dpi=80)
    assert os.path.getsize(p) > 1000; shutil.rmtree(d)

def test_own_generated_set_pdf():          # a PDF written by design_from_brief (matplotlib, real text) - sheet numbers and scale come back
    import design_from_brief.__main__ as M
    d = tmp(); M.build(brief('twostory_4bd_2400.json'), d); r = DS.index_set(os.path.join(d, 'set.pdf'))
    sheets = [s['sheet'] for s in r['sheets']]; assert 'A1.1' in sheets and 'A1.2' in sheets and 'A0.1' in sheets, sheets
    a11 = [s for s in r['sheets'] if s['sheet'] == 'A1.1'][0]; assert 'FLOOR PLAN' in (a11['title'] or ''); near(a11['scales'][0]['paper_in_per_ft'], 0.25, 1e-6)
    shutil.rmtree(d)
