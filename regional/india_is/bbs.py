#!/usr/bin/env python3
"""bbs.py - bar bending schedule (cut lengths, numbers, weights) with Excel output.

Rules (sources / status):
  unit weight      w = d^2/162 kg/m (d in mm) - standard (steel 7850 kg/m3).
  bend deductions  45 deg 1d, 90 deg 2d, 135 deg 3d, 180 deg 4d - common Indian site practice derived
                   from IS 2502:1963 / SP 34:1987 bend allowances. PRACTICE VALUES, not quoted from the code text.
  135 deg hook     stirrup hook extension 10d each (IS 13920 asks >= 6d and >= 65 mm; 10d is site practice) - ASSUMPTION.
  180 deg hook     allowance 9d (IS 2502 standard hook, mild steel) - practice value.
  lap / anchorage  IS 456 cl 26.2.1: Ld = phi*0.87fy/(4*tau_bd); tau_bd (M20 1.2, M25 1.4, M30 1.5 N/mm2)
                   x1.6 for deformed bars; tension lap = max(Ld, 30d) (26.2.5.1). Computed per bar.
  stock length     12 m bars; a lap is added each time a run exceeds stock length.

Input: JSON {"concrete":"M20","fy":500,"members":[{"mark":"B-3","count":6,"length_m":1.70,"b_mm":114,"d_mm":152,
        "cover_mm":30,"bars":[{"id":"top","dia":10,"n":2,"end_leg_mm":150}], "stirrups":{"dia":8,"spacing_mm":178}}]}
  length_m = member length out-to-out (bars run full length minus covers, with 90 deg end legs).
CLI:  python bbs.py input.json -o bbs.xlsx
"""
import argparse, json, math

TAU_BD = {'M15': 1.0, 'M20': 1.2, 'M25': 1.4, 'M30': 1.5, 'M35': 1.7, 'M40': 1.9}
BEND_DED = {45: 1, 90: 2, 135: 3, 180: 4}

def unit_wt(d): return d * d / 162.0

def ld(d, conc='M20', fy=500, deformed=True):
    return d * 0.87 * fy / (4 * TAU_BD[conc] * (1.6 if deformed else 1.0))

def main_bar(L_mm, cover, d, end_leg, conc, fy, stock=12000):
    straight = L_mm - 2 * cover
    cut = straight + 2 * end_leg - 2 * BEND_DED[90] * d if end_leg else straight
    lap = max(ld(d, conc, fy), 30 * d)
    nlaps = max(0, math.ceil((cut - stock) / (stock - lap))) if cut > stock else 0
    return cut + nlaps * lap, nlaps, lap

def stirrup(b, D, cover, d, hook=10):
    a = b - 2 * cover - d; c = D - 2 * cover - d          # centreline dimensions
    return 2 * (a + c) + 2 * hook * d - 3 * BEND_DED[90] * d - 2 * BEND_DED[135] * d, a, c

def schedule(cfg):
    conc, fy = cfg.get('concrete', 'M20'), cfg.get('fy', 500)
    rows = []
    for m in cfg['members']:
        L = m['length_m'] * 1000; cov = m.get('cover_mm', 30)
        for b in m['bars']:
            cut, nl, lap = main_bar(L, cov, b['dia'], b.get('end_leg_mm', 0), conc, fy)
            n = b['n'] * m['count']
            rows.append(dict(member=m['mark'], bar=b['id'], dia=b['dia'], shape='L-ended' if b.get('end_leg_mm') else 'straight',
                             no_per_member=b['n'], members=m['count'], total_no=n, cut_length_m=round(cut / 1000, 3),
                             laps=nl, lap_mm=round(lap), total_length_m=round(n * cut / 1000, 2),
                             kg_per_m=round(unit_wt(b['dia']), 3), weight_kg=round(n * cut / 1000 * unit_wt(b['dia']), 2),
                             note=b.get('note', '')))
        s = m.get('stirrups')
        if s:
            cut, a, c = stirrup(m['b_mm'], m['d_mm'], cov, s['dia'], s.get('hook_d', 10))
            nos = math.floor((L - 2 * cov) / s['spacing_mm']) + 1
            n = nos * m['count']
            rows.append(dict(member=m['mark'], bar='stirrup', dia=s['dia'], shape=f'closed {a:.0f}x{c:.0f} c/l, 2x135 hooks',
                             no_per_member=nos, members=m['count'], total_no=n, cut_length_m=round(cut / 1000, 3), laps=0, lap_mm=0,
                             total_length_m=round(n * cut / 1000, 2), kg_per_m=round(unit_wt(s['dia']), 3),
                             weight_kg=round(n * cut / 1000 * unit_wt(s['dia']), 2), note=s.get('note', '')))
    return rows

def write_xlsx(rows, cfg, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook(); ws = wb.active; ws.title = 'BBS'
    hdr = list(rows[0].keys()); ws.append(hdr)
    for c in ws[1]: c.font = Font(bold=True)
    for r in rows: ws.append([r[k] for k in hdr])
    n = len(rows) + 1
    ws.append([]); ws.append(['TOTAL', '', '', '', '', '', '', '', '', '', '', '', f'=SUM(M2:M{n})'])
    s = wb.create_sheet('By diameter'); s.append(['dia mm', 'kg'])
    for d in sorted({r['dia'] for r in rows}):
        s.append([d, round(sum(r['weight_kg'] for r in rows if r['dia'] == d), 2)])
    a = wb.create_sheet('Assumptions')
    for line in cfg.get('_assumptions', []) + ['Bend deductions 1d/2d/3d/4d for 45/90/135/180 deg (practice, IS 2502/SP 34 basis)',
                                               '135 deg stirrup hooks 10d each (practice; IS 13920 min 6d/65 mm)',
                                               'Unit weight d^2/162 kg/m', 'Lap = max(Ld, 30d) per IS 456 26.2.5.1; 12 m stock']:
        a.append([line])
    wb.save(path)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input'); ap.add_argument('-o', '--xlsx'); a = ap.parse_args()
    cfg = json.load(open(a.input)); rows = schedule(cfg)
    for r in rows: print(f"{r['member']:6s} {r['bar']:8s} Y{r['dia']:<3d} x{r['total_no']:<4d} cut {r['cut_length_m']:.3f} m  {r['weight_kg']:8.2f} kg  {r['shape']}")
    print('TOTAL kg', round(sum(r['weight_kg'] for r in rows), 1))
    if a.xlsx: write_xlsx(rows, cfg, a.xlsx)

if __name__ == '__main__':
    main()
