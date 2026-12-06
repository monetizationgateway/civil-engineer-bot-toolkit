"""Hand-calculation checks of tools/us_code_checks.py (values re-derived by hand in the comments)."""
from _common import *
import us_code_checks as U, dxf_export as dx

def test_wind_qz():            # qz = 0.00256 Kz Kzt Kd Ke V^2, Kz(15 ft, B) = 2.01 (15/1200)^(2/7) = 0.575
    r = U.wind_qz(115, 15, 'B'); near(r['Kz'], 0.575, 0.002); near(r['qz_psf'], 0.00256 * 0.575 * 0.85 * 115 ** 2, 0.1)

def test_snow():               # pf = 0.7 Ce Ct Is pg = 0.7 * 30
    near(U.snow_flat_roof(30)['pf_psf'], 21.0, 1e-6)

def test_lrfd():               # 1.2D + 1.6L = 12 + 64
    r = U.lrfd_combinations(D=10, L=40); near(r['combos']['1.2D+1.6L+0.5(Lr|S)'], 76.0, 1e-6)

def test_stair():              # 9 ft floor-to-floor = 108 in -> 14 risers of 7.714 in, 13 treads of 10 in = 130 in run
    s = U.stair_layout(108); assert s['risers'] == 14 and s['treads'] == 13; near(s['riser_in'], 7.714, 0.001); near(s['run_in'], 130, 1e-6)

def test_egress_fail_and_pass():    # 20 x 24 in = 3.33 sf < 5.0 sf at grade -> FAIL; 24 x 40 in = 6.67 sf >= 5.7 sf -> PASS
    assert any(r['status'] == 'FAIL' for r in U.irc_egress_window(20, 24, 44, True))
    assert all(r['status'] == 'PASS' for r in U.irc_egress_window(24, 40, 40, False))

def test_nds_joist_bending():  # 2x10 DF-L No.2 @16 in, 10+40 psf, 14 ft: w = 50*16/12 = 66.7 plf, M = wL^2/8 = 1633 lb-ft, fb = M*12/S(21.39) = 916 psi
    r = U.nds_beam(14, 16, 10, 40, '2x10'); b = [x for x in r['rows'] if x['check'] == 'bending'][0]; near(b['value'], 916, 2); assert r['ok']

def test_aci_flexure():        # b=12 d=17.5 f'c=4 ksi fy=60 ksi Mu=100 kip-ft: As = 1.346 in2 (phi 0.9, a = 1.979 in)
    near(U.aci_beam_flexure(12, 17.5, 4000, 60000, 100)['As_req_in2'], 1.346, 0.005)

def test_dev_length():         # ld = fy/(25 sqrt(f'c)) db = 60000/(25*63.25)*0.625 = 23.7 in
    near(U.aci_dev_length_in(5), 23.7, 0.1)

def test_footing():            # 30 k / 2 ksf = 15 sf -> 3.87 ft square
    near(U.footing_size(30, 2000), 3.87, 0.01)

def test_aisc_flexure():       # W8x18 Zx 17.0 in3 * 50 ksi * 0.9 = 765 kip-in
    r = U.aisc_beam('W8x18', 10, 0.2, 0.4); fl = [x for x in r['rows'] if x['check'] == 'flexure'][0]; assert '765' in fl['limit']

def test_ftin():
    assert dx.fmt_ftin(144) == "12'-0\"" and dx.fmt_ftin(150.5) == "12'-6 1/2\"" and dx.fmt_ftin(0.5) == '1/2"' and dx.fmt_ftin(6) == '6"'
