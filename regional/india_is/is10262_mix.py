#!/usr/bin/env python3
"""is10262_mix.py - concrete mix proportioning to IS 10262:2019 (Section 2, M10-M60).

Clauses used (IS 10262:2019, public copy at archive.org id gov.in.is.10262.2019):
  4.2  target mean strength f'ck = max(fck + 1.65 S, fck + X)   Table 1 (X), Table 2 (S)
  5.1  free w/c from Fig. 1 (curve 1 OPC33, 2 OPC43 / PPC / PSC if strength unknown, 3 OPC53),
       then the lower of that and IS 456 Table 5 (5.1.1)
  5.2  entrapped air, Table 3
  5.3  water, Table 4 (+/-3 % per 25 mm slump from 50 mm; -10/-15/-20 kg sub-angular/gravel/rounded;
       admixture reduction as specified)
  5.4  cement = water / (w/c), >= IS 456 Table 5 minimum, <= 450 kg/m3 (IS 456 cl. 8.2.4.2)
  5.5  coarse aggregate volume fraction, Table 5 at w/c 0.50, +/-0.01 per -/+0.05 w/c; up to -10 % for pumping
  5.7  absolute volume calculation (A-9 of Annex A)
Fig. 1 values below were DIGITISED BY EYE from the printed figure (page 4) at 0.05 w/c steps,
accuracy about +/-1 N/mm2 (curve 2 adjusted to pass through the Annex A reading 0.36 -> 48.25).
Treat the w/c from Fig. 1 as a trial value; the code requires trial mixes (A-15).

CLI:  python is10262_mix.py --grade M25 --cement OPC43 --agg 20 --zone II --slump 75 \
          --exposure moderate [--sp-reduction 0.20 --sp-dose 0.01] [--xlsx out.xlsx]
"""
import argparse, json, math

S_TABLE2 = [(15, 3.5), (25, 4.0), (60, 5.0)]               # Table 2 (good control; fair: +1)
X_TABLE1 = [(15, 5.0), (25, 5.5), (60, 6.5)]               # Table 1
AIR_TABLE3 = {10: 1.5, 20: 1.0, 40: 0.8}                   # % of volume
WATER_TABLE4 = {10: 208, 20: 186, 40: 165}                 # kg/m3, 50 mm slump, angular, SSD
CA_TABLE5 = {10: {'IV': 0.54, 'III': 0.52, 'II': 0.50, 'I': 0.48},
             20: {'IV': 0.66, 'III': 0.64, 'II': 0.62, 'I': 0.60},
             40: {'IV': 0.73, 'III': 0.72, 'II': 0.71, 'I': 0.69}}
SHAPE_REDUCTION = {'angular': 0, 'sub-angular': 10, 'gravel': 15, 'rounded': 20}   # kg, 5.3
# Fig. 1 digitised (w/c -> 28 d strength N/mm2)
WC = [0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65]
FIG1 = {1: [60.0, 50.5, 43.0, 37.0, 30.5, 26.0, 22.0, 18.0, 15.0],
        2: [65.5, 56.5, 49.6, 42.0, 36.0, 31.0, 26.5, 23.0, 19.5],
        3: [74.5, 63.5, 55.5, 49.0, 43.5, 39.0, 34.0, 30.0, 25.5]}
CEMENT_CURVE = {'OPC33': 1, 'OPC43': 2, 'OPC53': 3, 'PPC': 2, 'PSC': 2}
# IS 456:2000 Table 5 (reinforced concrete) + Table 6 adjustment
IS456_T5 = {'mild': (300, 0.55, 20), 'moderate': (300, 0.50, 25), 'severe': (320, 0.45, 30),
            'very severe': (340, 0.45, 35), 'extreme': (360, 0.40, 40)}
IS456_T6_ADJ = {10: +40, 20: 0, 40: -30}

def band(table, fck):
    for lim, v in table:
        if fck <= lim: return v
    return table[-1][1]

def wc_from_fig1(target, curve):
    ys = FIG1[curve]
    if target >= ys[0]: return WC[0]
    if target <= ys[-1]: return WC[-1]
    for i in range(len(WC) - 1):
        if ys[i] >= target >= ys[i + 1]:
            return WC[i] + (ys[i] - target) / (ys[i] - ys[i + 1]) * (WC[i + 1] - WC[i])

def design(grade, cement='OPC43', agg=20, zone='II', slump=75, exposure='moderate', shape='angular',
           sp_reduction=0.0, sp_dose=0.0, sp_sg=1.145, sg_cement=3.15, sg_ca=2.74, sg_fa=2.65,
           pumpable=False, control='good', wc_override=None, absorption_ca=0.005, absorption_fa=0.01,
           moisture_ca=None, moisture_fa=None, round_up=True):
    fck = int(str(grade).upper().replace('M', ''))
    S = band(S_TABLE2, fck) + (1.0 if control == 'fair' else 0.0); X = band(X_TABLE1, fck)
    target = max(fck + 1.65 * S, fck + X)
    curve = CEMENT_CURVE[cement]
    wc_fig = wc_override if wc_override else wc_from_fig1(target, curve)
    min_c, max_wc, min_grade = IS456_T5[exposure]
    min_c += IS456_T6_ADJ[agg]
    wc = min(round(wc_fig, 2), max_wc)
    water = WATER_TABLE4[agg] - SHAPE_REDUCTION[shape]
    water *= (1 + 0.03 * (slump - 50) / 25)
    water *= (1 - sp_reduction)
    water_r = math.ceil(water) if round_up else water         # Annex A rounds 147.52 -> 148
    cement_kg = water_r / wc
    cement_kg = math.ceil(cement_kg) if round_up else cement_kg
    notes = []
    if cement_kg < min_c: notes.append(f'cement raised from {cement_kg} to IS 456 minimum {min_c} kg/m3'); cement_kg = min_c
    if cement_kg > 450: notes.append('cement > 450 kg/m3 (IS 456 8.2.4.2 limit) - use admixture / review')
    if fck < min_grade: notes.append(f'IS 456 Table 5: minimum grade for {exposure} exposure (RCC) is M{min_grade}; M{fck} not permitted for RCC')
    ca_frac = CA_TABLE5[agg][zone] + 0.01 * (0.50 - wc) / 0.05
    if pumpable: ca_frac *= 0.9
    admix = sp_dose * cement_kg
    air = AIR_TABLE3[agg] / 100
    v_agg = (1 - air) - (cement_kg / (sg_cement * 1000) + water_r / 1000 + admix / (sp_sg * 1000))
    ca = v_agg * ca_frac * sg_ca * 1000; fa = v_agg * (1 - ca_frac) * sg_fa * 1000
    res = dict(grade=f'M{fck}', target_mean_strength=round(target, 2), S=S, X=X, cement_type=cement, fig1_curve=curve,
               wc_from_fig1=round(wc_fig, 3), wc_limit_IS456=max_wc, wc_adopted=wc, water_kg=water_r, cement_kg=cement_kg,
               admixture_kg=round(admix, 2), air_pct=AIR_TABLE3[agg], ca_volume_fraction=round(ca_frac, 3),
               aggregate_volume_m3=round(v_agg, 4), coarse_agg_ssd_kg=round(ca), fine_agg_ssd_kg=round(fa),
               ratio_by_mass=f"1 : {fa / cement_kg:.2f} : {ca / cement_kg:.2f}", bags_per_m3=round(cement_kg / 50, 2),
               min_cement_IS456=min_c, notes=notes)
    if moisture_ca is not None and moisture_fa is not None:      # field correction (A-11)
        ca_f = ca * (1 + moisture_ca) / (1 + absorption_ca); fa_f = fa * (1 + moisture_fa) / (1 + absorption_fa)
        res.update(field_coarse_kg=round(ca_f), field_fine_kg=round(fa_f), field_water_kg=round(water_r - (ca_f - ca) - (fa_f - fa)))
    return res

def selftest():
    """IS 10262:2019 Annex A: M40, PPC (SG 2.88), 20 mm angular, zone II, 75 mm slump, SP 1.0 %
    saving 23 % water (SG 1.145), severe exposure, w/c 0.36 read from Fig. 1 curve 2, CA 2.74, FA 2.65.
    Printed result: cement 412, water 148, FA 648, CA 1234, admixture 4.12 kg/m3; dry-aggregate water 160."""
    r = design('M40', 'PPC', 20, 'II', 75, 'severe', sp_reduction=0.23, sp_dose=0.01, sg_cement=2.88,
               moisture_ca=0.0, moisture_fa=0.0)
    printed = dict(cement_kg=412, water_kg=148, fine_agg_ssd_kg=648, coarse_agg_ssd_kg=1234, admixture_kg=4.12, field_water_kg=160)
    return r, printed

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--grade', default='M25'); ap.add_argument('--cement', default='OPC43', choices=list(CEMENT_CURVE))
    ap.add_argument('--agg', type=int, default=20, choices=[10, 20, 40]); ap.add_argument('--zone', default='II', choices=['I', 'II', 'III', 'IV'])
    ap.add_argument('--slump', type=float, default=75); ap.add_argument('--exposure', default='moderate', choices=list(IS456_T5))
    ap.add_argument('--shape', default='angular', choices=list(SHAPE_REDUCTION))
    ap.add_argument('--sp-reduction', type=float, default=0.0); ap.add_argument('--sp-dose', type=float, default=0.0)
    ap.add_argument('--sg-cement', type=float, default=3.15); ap.add_argument('--sg-ca', type=float, default=2.74); ap.add_argument('--sg-fa', type=float, default=2.65)
    ap.add_argument('--pumpable', action='store_true'); ap.add_argument('--control', default='good', choices=['good', 'fair'])
    ap.add_argument('--wc', type=float, help='override w/c (e.g. from trials)')
    ap.add_argument('--selftest', action='store_true'); ap.add_argument('--xlsx'); ap.add_argument('--json')
    a = ap.parse_args()
    if a.selftest:
        r, pr = selftest()
        for k, v in pr.items(): print(f'{k:20s} tool {r[k]:>8}  IS 10262 Annex A {v:>8}  {"OK" if abs(r[k]-v) <= max(1, 0.005*v) else "DIFF"}')
        print('w/c from digitised Fig.1 curve 2:', r['wc_from_fig1'], '(code reads 0.36)'); return
    r = design(a.grade, a.cement, a.agg, a.zone, a.slump, a.exposure, a.shape, a.sp_reduction, a.sp_dose,
               sg_cement=a.sg_cement, sg_ca=a.sg_ca, sg_fa=a.sg_fa, pumpable=a.pumpable, control=a.control, wc_override=a.wc)
    print(json.dumps(r, indent=1))
    if a.json: json.dump(r, open(a.json, 'w'), indent=1)
    if a.xlsx:
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = r['grade']
        ws.append(['Item', 'Value'])
        for k, v in r.items(): ws.append([k, '; '.join(v) if isinstance(v, list) else v])
        ws.column_dimensions['A'].width = 28; ws.column_dimensions['B'].width = 60; wb.save(a.xlsx)

if __name__ == '__main__':
    main()
