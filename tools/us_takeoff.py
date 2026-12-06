#!/usr/bin/env python3
"""us_takeoff.py - US quantity takeoff in feet/inches: concrete (CY), rebar (lb), lumber (pieces, board-ft), drywall (sheets),
roofing (squares), paint (gallons).  ROUGH-ORDER quantities for estimating conversations - NOT a bid, NOT a material order.

Every function states its assumptions in the returned rows. Waste factors, spacings, member sizes and thicknesses are DEFAULTS to be
confirmed against the actual drawings and specification; change them with arguments.

Python API (used by the tests):
  concrete_cy(cubic_ft, waste=0.05)                       slab_cf(area_sf, thick_in)       footing_cf(length_ft, width_in, depth_in)
  rebar_lb({"#4": length_ft, ...}, lap_factor=1.0)         bars_for_grid(len_ft, wid_ft, spacing_in, size, lap=...)    ASTM A615 unit weights
  studs(wall_len_ft, oc_in=16, openings=0, corners=0)       board_feet(n, nominal_thk_in, nominal_w_in, length_ft)
  joists(span_ft, run_ft, oc_in)    drywall_sheets(area_sf, sheet=(4,8), waste=0.10)    roofing_squares(plan_area_sf, pitch_per_12, waste=0.10)
  paint_gallons(area_sf, coats=2, coverage_sf_per_gal=350)
CLI:  python us_takeoff.py plan plan.json brief_resolved.json -o takeoff.csv     (plan.json from design_from_brief; geometry is schematic)
Status: arithmetic hand-checked in tests/test_takeoff.py; the plan-based mode is a schematic estimate from a concept plan.
"""
import argparse, csv, json, math, os, sys

BAR_LB_FT = {'#3': 0.376, '#4': 0.668, '#5': 1.043, '#6': 1.502, '#7': 2.044, '#8': 2.670, '#9': 3.400, '#10': 4.303, '#11': 5.313}   # ASTM A615 nominal unit weights

def slab_cf(area_sf, thick_in): return area_sf * thick_in / 12.0
def footing_cf(length_ft, width_in, depth_in): return length_ft * (width_in / 12.0) * (depth_in / 12.0)
def concrete_cy(cubic_ft, waste=0.05): return cubic_ft * (1 + waste) / 27.0

def rebar_lb(lengths_ft_by_size, lap_factor=1.0):
    return sum(BAR_LB_FT[s] * l * lap_factor for s, l in lengths_ft_by_size.items())

def bars_for_grid(len_ft, wid_ft, spacing_in, size='#4', lap=1.0):
    """Two-way mat: bars each way at spacing; returns (total length ft, lb)."""
    nx = math.floor(wid_ft * 12 / spacing_in) + 1; ny = math.floor(len_ft * 12 / spacing_in) + 1
    L = (nx * len_ft + ny * wid_ft) * lap
    return L, L * BAR_LB_FT[size]

def studs(wall_len_ft, oc_in=16, openings=0, corners=0):
    """Studs for a wall run: one per OC + 1 end stud, +2 per opening (jack + king beyond the count), +2 per corner. Plates counted separately."""
    return math.ceil(wall_len_ft * 12 / oc_in) + 1 + 2 * openings + 2 * corners

def board_feet(n, thk_in, wid_in, length_ft): return n * thk_in * wid_in * length_ft / 12.0      # NOMINAL dimensions (2x4 -> 2 x 4)

def joists(span_ft, run_ft, oc_in):
    """span_ft = joist length, run_ft = distance over which they repeat; count = run/oc + 1 (+1 for the rim)."""
    return math.ceil(run_ft * 12 / oc_in) + 1

def drywall_sheets(area_sf, sheet=(4, 8), waste=0.10): return math.ceil(area_sf * (1 + waste) / (sheet[0] * sheet[1]))
def roofing_squares(plan_area_sf, pitch_per_12, waste=0.10): return plan_area_sf * math.sqrt(1 + (pitch_per_12 / 12.0) ** 2) * (1 + waste) / 100.0
def paint_gallons(area_sf, coats=2, coverage_sf_per_gal=350): return area_sf * coats / coverage_sf_per_gal

def row(item, qty, unit, basis): return dict(item=item, qty=round(qty, 2), unit=unit, basis=basis)

def from_plan(plan, brief, ext_wall='2x6', int_wall='2x4', oc=16, slab_in=4, footing=(20, 10), stem_in=8, joist='2x10', floor_oc=16, truss_oc=24, rebar_slab=('#3', 18)):
    """Takeoff from a design_from_brief plan.json dict (rooms/doors/windows in feet). Schematic geometry: wall lengths are centreline lengths."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    ceil = brief['ceiling_height_ft']; pitch = brief['roof_pitch']; rows = []
    lv = {}
    for r in plan['rooms']: lv.setdefault(r['level'], []).append(r)
    ext_len = int_len = 0.0; ext_area = int_area = 0.0; floor_area = {}; per_level = {}
    for li, rooms in lv.items():
        foot = unary_union([box(r['x'], r['y'], r['x'] + r['w'], r['y'] + r['h']) for r in rooms])
        e = foot.length                                               # exterior centreline perimeter
        segs = set()
        for r in rooms:
            for (o, c, a0, a1) in (('H', r['y'], r['x'], r['x'] + r['w']), ('H', r['y'] + r['h'], r['x'], r['x'] + r['w']), ('V', r['x'], r['y'], r['y'] + r['h']), ('V', r['x'] + r['w'], r['y'], r['y'] + r['h'])):
                segs.add((o, round(c, 3), round(a0, 3), round(a1, 3)))
        # interior length = union length of all room edges minus exterior perimeter
        from shapely.geometry import LineString
        lines = unary_union([LineString([(a0, c), (a1, c)]) if o == 'H' else LineString([(c, a0), (c, a1)]) for (o, c, a0, a1) in segs])
        total = lines.length; per_level[li] = (e, max(total - e, 0.0), foot.area)
        ext_len += e; int_len += max(total - e, 0.0); floor_area[li] = foot.area
    nwin = len(plan['windows']); ndoor = len([d for d in plan['doors'] if d['type'] not in ('open', 'overhead')]); nover = len([d for d in plan['doors'] if d['type'] == 'overhead'])
    open_ext = sum(w['width'] * w['height'] for w in plan['windows']) + sum(d['width'] * 6.667 for d in plan['doors'] if d['to'] == 'EXT' and d['type'] != 'overhead') + sum(d['width'] * 7 for d in plan['doors'] if d['type'] == 'overhead')
    open_int = sum(d['width'] * 6.667 for d in plan['doors'] if d['to'] != 'EXT' and d['type'] not in ('open', 'overhead'))
    # concrete
    foot0 = per_level[min(per_level)]
    f_cf = footing_cf(foot0[0], footing[0], footing[1]); stem_cf = foot0[0] * (stem_in / 12.0) * 3.0       # 3 ft of stem (frost / grade) ASSUMED
    s_cf = slab_cf(foot0[2], slab_in)
    rows += [row('Footings (continuous, ext. perimeter)', concrete_cy(f_cf), 'CY', f'{footing[0]}" x {footing[1]}" x {foot0[0]:.0f} ft, +5% waste'),
             row('Stem walls', concrete_cy(stem_cf), 'CY', f'{stem_in}" x 3 ft high x {foot0[0]:.0f} ft (ASSUMED 3 ft)'),
             row('Slab on grade', concrete_cy(s_cf), 'CY', f'{slab_in}" x {foot0[2]:.0f} sf, +5% waste')]
    bs, bsp = rebar_slab; L, lb = bars_for_grid(math.sqrt(foot0[2] * 1.5), math.sqrt(foot0[2] / 1.5), bsp, bs, 1.1)
    rows += [row('Rebar - footings (2 continuous #4)', rebar_lb({'#4': 2 * foot0[0]}, 1.15), 'lb', '2 bars, 15% lap/hook allowance (ASSUMED)'),
             row('Rebar - slab mat', lb, 'lb', f'{bs} @ {bsp}" each way, 10% laps, rectangle of equal area (ASSUMED)')]
    # lumber
    n_corn = 4
    for li in sorted(per_level):
        e, i, a = per_level[li]
        ns = studs(e, oc, corners=n_corn); nsi = studs(i, oc)
        rows += [row(f'Level {li + 1} exterior studs {ext_wall}', ns, 'pcs', f'{e:.0f} ft at {oc}" OC + corners; openings deducted? NO (headers/jacks not counted)'),
                 row(f'Level {li + 1} interior studs {int_wall}', nsi, 'pcs', f'{i:.0f} ft at {oc}" OC')]
        tw = {'2x6': 6, '2x4': 4}; ew_, iw_ = int(ext_wall.split('x')[1]), int(int_wall.split('x')[1])
        rows += [row(f'Level {li + 1} plates {ext_wall} (1 bottom + 2 top)', 3 * e / 16.0, '16-ft pcs', f'{3 * e:.0f} lf'),
                 row(f'Level {li + 1} plates {int_wall}', 3 * i / 16.0, '16-ft pcs', f'{3 * i:.0f} lf')]
        bf = board_feet(ns, 2, ew_, ceil + 0.5) + board_feet(nsi, 2, iw_, ceil + 0.5) + board_feet(1, 2, ew_, 3 * e) + board_feet(1, 2, iw_, 3 * i)
        rows.append(row(f'Level {li + 1} wall lumber total', bf, 'board-ft', 'studs + plates, nominal sizes, stud length = ceiling + 6"'))
    for li in sorted(per_level):
        if li == 0: continue
        e, i, a = per_level[li]; run = math.sqrt(a * 1.5); span = a / run
        n = joists(span, run, floor_oc); rows.append(row(f'Floor joists above level {li} ({joist} @ {floor_oc}")', n, 'pcs', f'span ~{span:.0f} ft (schematic), count over {run:.0f} ft; engineer sizes the system'))
    roof_plan = sum((m['x1'] - m['x0'] + 2) * (m['y1'] - m['y0'] + 2) for m in plan['masses'])        # 1 ft overhang each side, per roof mass
    rows += [row('Roofing', roofing_squares(roof_plan, pitch), 'squares', f'plan area with 1 ft overhang ~{roof_plan:.0f} sf x pitch {pitch}:12 factor, +10% waste (ASSUMED simple gable per mass; overlaps between masses double-counted slightly)'),
             row('Roof trusses (engineered, shop drawings)', math.ceil(math.sqrt(foot0[2] * 1.5) * 12 / truss_oc) + 1, 'pcs', f'{truss_oc}" OC over the long side (schematic)')]
    # finishes
    ceil_area = sum(a for (_, _, a) in per_level.values())
    wall_area = ext_len * ceil + 2 * int_len * ceil - open_ext - open_int
    dw = wall_area + ceil_area
    rows += [row('Drywall (walls both faces + ceilings)', drywall_sheets(dw), '4x8 sheets', f'{dw:.0f} sf net of openings, +10% waste; garage walls/ceiling included (fire-rated board not separated)'),
             row('Paint (walls + ceilings, 2 coats)', paint_gallons(dw), 'gal', f'{dw:.0f} sf at 350 sf/gal/coat; excludes primer, trim, exterior'),
             row('Windows', nwin, 'ea', 'from plan'), row('Doors (swing / entry)', ndoor, 'ea', 'from plan; openings without doors not counted'), row('Garage doors', nover, 'ea', 'from plan')]
    return rows

def write_csv(rows, path):
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['item', 'qty', 'unit', 'basis']); w.writeheader(); w.writerows(rows)
    return path

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('mode', choices=['plan']); ap.add_argument('plan'); ap.add_argument('brief')
    ap.add_argument('-o', '--out', required=True); a = ap.parse_args()
    rows = from_plan(json.load(open(a.plan)), json.load(open(a.brief))); write_csv(rows, a.out)
    for r in rows: print(f"{r['item']:<62} {r['qty']:>10,.1f} {r['unit']:<10} {r['basis']}")

if __name__ == '__main__': main()
