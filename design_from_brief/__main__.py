"""CLI:  python -m design_from_brief BRIEF.json -o OUT_DIR [--set rooms.master.min_w=16 ...] [--dwg] [--compare OLD_OUT_DIR]

Writes (CONCEPT / SCHEMATIC - NOT FOR CONSTRUCTION):
  dxf/*.dxf (+ dwg/*.dwg with --dwg), set.pdf, png/*.png, room_schedule.csv/.json, irc_check.md/.json, model.glb, model.ifc, massing.png, plan.json, brief_resolved.json"""
import argparse, csv, json, os, sys, copy
from . import brief as B, layout as L, draw as D, sheet as S, model3d as M, checks as C

def build(brief_in, out, dwg=False, compare=None, quiet=False):
    b, questions = B.resolve(brief_in)
    if questions and any(q.startswith('Please give') or 'not generated' in q for q in questions):
        return dict(ok=False, questions=questions)
    os.makedirs(out, exist_ok=True)
    for sub in ('dxf', 'png', 'dwg'): os.makedirs(os.path.join(out, sub), exist_ok=True)
    plan = L.generate(b); project = f'{b["name"].upper()} - CONCEPT'
    sheets = []
    for li in range(len(plan['rooms'])): sheets.append((f'plan_L{li + 1}', D.plan_sheet(plan, b, li, project)))
    for v in ('S', 'E'): sheets.append((f'elevation_{v}', D.elevation_sheet(plan, b, v, project)))
    sheets.append(('section_AA', D.section_sheet(plan, b, project)))
    sheets.append(('site_plan', D.site_sheet(plan, b, project)))
    rows = D.room_table(plan, b); sheets.append(('room_schedule', D.schedule_sheet(plan, b, project, rows)))
    files = {}
    for name, sh in sheets:
        sh.frame()
        S.to_png(sh, os.path.join(out, 'png', name + '.png'), dpi=100)
        dxf = S.to_dxf(sh, os.path.join(out, 'dxf', name + '.dxf')); files[name] = dxf
        if dwg:
            import dxf_export as dx
            p, msg = dx.to_dwg(dxf, 'r2000', os.path.join(out, 'dwg', name + '.dwg'))
            if not p: files[name + '_dwg_error'] = msg
    S.to_pdf([s for _, s in sheets], os.path.join(out, 'set.pdf'))
    with open(os.path.join(out, 'room_schedule.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    json.dump(rows, open(os.path.join(out, 'room_schedule.json'), 'w'), indent=1)
    chk = C.run(plan, b); open(os.path.join(out, 'irc_check.md'), 'w').write(C.to_markdown(chk, b['name'])); json.dump(chk, open(os.path.join(out, 'irc_check.json'), 'w'), indent=1)
    parts = M.build(plan, b); M.to_glb(parts, os.path.join(out, 'model.glb')); M.to_ifc(plan, b, os.path.join(out, 'model.ifc'), b['name'])
    M.render_png(parts, os.path.join(out, 'massing.png'), title=f'{b["name"]} - concept massing')
    pj = dict(W=plan['W'], D=plan['D'], notes=plan['notes'], warnings=plan['warnings'], rooms=[r.as_dict() for lv in plan['rooms'] for r in lv],
              doors=plan['doors'], windows=plan['windows'], site=plan.get('site'), masses=D.masses(plan, b))
    json.dump(pj, open(os.path.join(out, 'plan.json'), 'w'), indent=1); json.dump(b, open(os.path.join(out, 'brief_resolved.json'), 'w'), indent=1)
    errs = {k: v for k, v in files.items() if k.endswith('_dwg_error')}
    res = dict(ok=True, out=out, dwg_errors=errs or None, footprint_ft=[plan['W'] + plan['gw'], plan['D']], net_sf_by_level={}, check=C.summary(chk), warnings=plan['warnings'] + plan['notes'], questions=questions)
    for r in rows:
        if r['kind'] != 'garage': res['net_sf_by_level'][r['level']] = round(res['net_sf_by_level'].get(r['level'], 0) + r['net_sf'], 0)
    if compare:
        old = {r['id']: r for r in json.load(open(os.path.join(compare, 'room_schedule.json')))}
        diffs = []
        for r in rows:
            o = old.get(r['id'])
            if not o: diffs.append(f"+ {r['id']} {r['name']} {r['net_sf']} sf (new)")
            elif abs(o['net_sf'] - r['net_sf']) > 1: diffs.append(f"{r['id']} {r['name']}: {o['net_sf']:.0f} -> {r['net_sf']:.0f} sf ({r['net_w_ft']:.1f} x {r['net_d_ft']:.1f} ft)")
        res['changes_vs_previous'] = diffs
    json.dump(res, open(os.path.join(out, 'summary.json'), 'w'), indent=1)
    return res

def main(argv=None):
    ap = argparse.ArgumentParser(prog='design_from_brief', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('brief'); ap.add_argument('-o', '--out', required=True); ap.add_argument('--set', action='append', default=[]); ap.add_argument('--dwg', action='store_true')
    ap.add_argument('--compare'); ap.add_argument('--grow', action='append', default=[], help='ROOMKEY:+FT  make that room FT feet wider than in the --compare run, e.g. master:+2')
    a = ap.parse_args(argv)
    bi = B.apply_sets(B.load(a.brief), a.set)
    for g in a.grow:
        if not a.compare: ap.error('--grow needs --compare OLD_OUT_DIR (the run to grow from)')
        key, delta = g.split(':'); old = json.load(open(os.path.join(a.compare, 'room_schedule.json')))
        cur = [r for r in old if r['kind'] == key or r['name'].lower().replace(' ', '_') == key]
        if not cur: ap.error(f'no room {key} in {a.compare}')
        bi.setdefault('rooms', {}).setdefault(key, {})['min_w'] = round(max(cur[0]['net_w_ft'], cur[0]['net_d_ft']) + float(delta) + 0.44, 2)
    res = build(bi, a.out, a.dwg, a.compare)
    print(json.dumps(res, indent=1)); return 0 if res.get('ok') else 2

if __name__ == '__main__': sys.exit(main())
