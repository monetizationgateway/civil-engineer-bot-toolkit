"""Hand checks for tools/us_takeoff.py."""
from _common import *
import us_takeoff as T

def test_slab_cy():            # 30 x 40 ft x 4 in = 400 cf = 14.81 CY; +5 % = 15.56
    near(T.concrete_cy(T.slab_cf(1200, 4), waste=0.0), 14.815, 0.001); near(T.concrete_cy(T.slab_cf(1200, 4)), 15.556, 0.001)

def test_footing_cy():         # 100 ft x 20 in x 10 in = 100*1.6667*0.8333 = 138.9 cf = 5.144 CY
    near(T.concrete_cy(T.footing_cf(100, 20, 10), waste=0.0), 5.144, 0.001)

def test_rebar_weights():      # #4 = 0.668 lb/ft: 100 ft = 66.8 lb; #5 1.043; mat 10x10 ft #4 @12": 11 bars each way x 10 ft = 220 ft = 146.96 lb
    near(T.rebar_lb({'#4': 100}), 66.8, 1e-6); L, lb = T.bars_for_grid(10, 10, 12, '#4'); near(L, 220, 1e-6); near(lb, 146.96, 0.01)
    near(T.BAR_LB_FT['#8'], 2.670, 1e-9)       # ASTM A615 nominal weight, also pi/4*1.0^2*490 lb/ft3/144 = 2.673

def test_studs_and_bf():       # 20 ft wall at 16 in OC: 15 spaces + 1 = 16 studs; 10 pcs 2x4x8 = 10*2*4*8/12 = 53.33 bf
    assert T.studs(20, 16) == 16 and T.studs(20, 16, openings=2, corners=1) == 16 + 4 + 2
    near(T.board_feet(10, 2, 4, 8), 53.333, 0.001)

def test_joists():             # 12 ft run at 16 in: 9 spaces -> 10 joists
    assert T.joists(14, 12, 16) == 10

def test_drywall_roof_paint():  # 1000 sf +10 % = 1100 / 32 = 34.4 -> 35 sheets; roof 2000 sf plan, 6:12: factor 1.1180 x 1.10 = 24.6 sq; paint 1000*2/350 = 5.71 gal
    assert T.drywall_sheets(1000) == 35; near(T.roofing_squares(2000, 6), 2000 * 1.118034 * 1.1 / 100, 0.01); near(T.paint_gallons(1000), 5.714, 0.001)

def test_from_plan_runs_on_generated_house():
    import design_from_brief.__main__ as M
    out = tmp(); res = M.build(brief('ranch_3bd_1600.json'), out)
    rows = T.from_plan(json.load(open(os.path.join(out, 'plan.json'))), json.load(open(os.path.join(out, 'brief_resolved.json'))))
    d = {r['item']: r for r in rows}
    assert d['Slab on grade']['qty'] > 20 and d['Windows']['qty'] >= 10 and any(r['unit'] == 'squares' for r in rows)
    shutil.rmtree(out)
