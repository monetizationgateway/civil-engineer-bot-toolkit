#!/usr/bin/env python3
"""is875_loads.py - dead, imposed and basic wind loads to IS 875 (Parts 1, 2, 3).

Sources (public copies on archive.org: gov.in.is.875.1.1987, .2.1987, .3.2015):
  Part 1:1987 Table 1 unit weights (kN/m3):
     cement concrete plain, sand+gravel/crushed stone aggregate 22.00-23.50
     cement concrete reinforced, 1 % steel 22.75-24.20; 2 % 23.25-24.80; 5 % 24.80-26.50
     cement mortar 20.40; cement plaster 20.40; common burnt clay bricks 18.85 (1920 kg/m3);
     water 9.81 (physics). 25.0 for RCC is the usual design value (upper end of the range) - used here.
  Part 2:1987 Table 1 & 2: toilets and bathrooms 2.0 kN/m2; flat roof (<= 10 deg) with access 1.5 kN/m2,
     access not provided (maintenance only) 0.75 kN/m2.
  Part 3:2015: Vz = Vb k1 k2 k3 k4 (6.3); pz = 0.6 Vz^2 (7.2); pd = Kd Ka Kc pz >= 0.7 pz.
     Vb (Annex A / Fig. 1): read basic wind speed for the site from the code's map or city table and pass it with --vb.
     k1 Table 1: general buildings, 50-year life -> 1.0.  k2 Table 2 at z <= 10 m: TC1 1.05, TC2 1.00,
     TC3 0.91, TC4 0.80.  k3 = 1.0 flat ground (6.3.3).  k4 (6.3.4, 60 km east-coast belt): post-cyclone
     importance 1.30 (cyclone shelters, hospitals, schools), industrial 1.15, all other 1.00.
     Kd 0.9 for buildings, but 1.0 in cyclone-affected regions (7.2.1). Ka Table 4: <=10 m2 1.0, 25 m2 0.9,
     >=100 m2 0.8.  Kc 0.9 (combination factor, 7.3.3.13) - optional.
  Amendment 1 (2016) and 2 (2020) to Part 3 exist; not checked here - verify before final design.
"""
import argparse, json

UNIT_WEIGHT = {'rcc': 25.0, 'pcc': 23.5, 'brick': 18.85, 'mortar': 20.40, 'plaster': 20.40, 'water': 9.81,
               'screed': 20.40}
LIVE = {'bathroom': 2.0, 'roof_access': 1.5, 'roof_no_access': 0.75}
K2_10M = {1: 1.05, 2: 1.00, 3: 0.91, 4: 0.80}
K2_TABLE = {10: (1.05, 1.00, 0.91, 0.80), 15: (1.09, 1.05, 0.97, 0.80), 20: (1.12, 1.07, 1.01, 0.80),
            30: (1.15, 1.12, 1.06, 0.97), 50: (1.20, 1.17, 1.12, 1.10)}
K4 = {'post-cyclone': 1.30, 'industrial': 1.15, 'other': 1.00}

def k2(z, tc):
    zs = sorted(K2_TABLE)
    if z <= zs[0]: return K2_TABLE[zs[0]][tc - 1]
    for a, b in zip(zs, zs[1:]):
        if a <= z <= b:
            ka, kb = K2_TABLE[a][tc - 1], K2_TABLE[b][tc - 1]
            return ka + (kb - ka) * (z - a) / (b - a)
    return K2_TABLE[zs[-1]][tc - 1]

def ka(area):
    if area <= 10: return 1.0
    if area <= 25: return 1.0 - 0.1 * (area - 10) / 15
    if area <= 100: return 0.9 - 0.1 * (area - 25) / 75
    return 0.8

def wind(vb=50, z=4.0, tc=2, k1=1.0, k3=1.0, importance='other', cyclonic=True, area=10.0, kc=1.0):
    vz = vb * k1 * k2(z, tc) * k3 * K4[importance]
    pz = 0.6 * vz ** 2 / 1000                       # kN/m2
    kd = 1.0 if cyclonic else 0.9
    pd = max(kd * ka(area) * kc * pz, 0.7 * pz)
    return dict(Vb=vb, k1=k1, k2=round(k2(z, tc), 3), k3=k3, k4=K4[importance], Vz=round(vz, 2),
                pz_kNm2=round(pz, 3), Kd=kd, Ka=round(ka(area), 3), Kc=kc, pd_kNm2=round(pd, 3))

def slab_dead(thk, finish_kNm2=1.0, unit='rcc'):
    return thk * UNIT_WEIGHT[unit] + finish_kNm2

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--vb', type=float, default=50); ap.add_argument('--z', type=float, default=4.0)
    ap.add_argument('--tc', type=int, default=2, choices=[1, 2, 3, 4]); ap.add_argument('--importance', default='other', choices=list(K4))
    ap.add_argument('--not-cyclonic', action='store_true'); ap.add_argument('--area', type=float, default=10.0)
    ap.add_argument('--json')
    a = ap.parse_args()
    out = dict(wind=wind(a.vb, a.z, a.tc, importance=a.importance, cyclonic=not a.not_cyclonic, area=a.area),
               unit_weights_kNm3=UNIT_WEIGHT, imposed_kNm2=LIVE)
    print(json.dumps(out, indent=1))
    if a.json: json.dump(out, open(a.json, 'w'), indent=1)

if __name__ == '__main__':
    main()
