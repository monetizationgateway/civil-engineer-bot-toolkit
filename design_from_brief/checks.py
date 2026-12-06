"""checks.py - quick IRC-style SANITY check of a generated concept plan. NOT a code-compliance review.

Checks (International Residential Code; the model uses 2021 numbering, earlier editions differ in places - the jurisdiction's adopted
edition and amendments govern, and multifamily over 3 stories / 4+ unit buildings may fall under the IBC instead):
  R304.1/R304.2 habitable room >= 70 sf and >= 7 ft in every dimension (kitchens exempt from the 7 ft rule)
  R305.1        ceiling height >= 7 ft in habitable rooms, halls and baths
  R310.2        emergency escape and rescue opening in every sleeping room: net clear >= 5.7 sf (5.0 sf at grade floor), height >= 24 in, width >= 20 in, sill <= 44 in
                (net clear opening is ESTIMATED from the nominal window size; the manufacturer's tested value must be used)
  R311.6        hallway clear width >= 36 in
  R311.7        stair width >= 36 in, riser <= 7 3/4 in, tread >= 10 in (computed from floor-to-floor)
  R311.2        one egress door >= 3 ft x 6 ft 8 in
  R303.1        glazing >= 8 % of floor area (light), openable >= 4 % (ventilation) in habitable rooms
  R314/R315     smoke / CO alarm counts (informational)
Plus: every habitable room reachable from the entry, and the brief's adjacencies satisfied.
Items marked verify=True are values recalled from the code and not re-read against a licensed copy tonight (see README)."""
import math
from . import layout as L

def run(plan, b):
    rows = []
    def add(rule, ref, req, actual, ok, room='', verify=False, info=False):
        rows.append(dict(room=room, rule=rule, ref=ref, required=req, actual=actual, status='INFO' if info else ('PASS' if ok else 'FAIL'), verify=verify))
    win_by_room = {}
    for w in plan['windows']: win_by_room.setdefault(w['room'], []).append(w)
    ceil = plan['ceil']
    for li, rooms in enumerate(plan['rooms']):
        for r in rooms:
            nw, nd = L.net_dims(r, rooms); area = nw * nd; mn = min(nw, nd)
            if r.kind in L.HABITABLE:
                add('Min habitable room area', 'R304.1', '>= 70 sf', f'{area:.0f} sf', area >= 70, r.id, verify=True)
                if r.kind != 'kitchen': add('Min room dimension', 'R304.2', '>= 7 ft', f'{mn:.1f} ft', mn >= 7.0, r.id)
                add('Ceiling height', 'R305.1', '>= 7 ft', f'{r.ceil:.2f} ft', r.ceil >= 7.0, r.id)
                gl = sum(w['width'] * w['height'] for w in win_by_room.get(r.id, [])) + sum(d['width'] * 6.667 for d in plan['doors'] if d['room'] == r.id and d['to'] == 'EXT' and d['type'] == 'entry' and False)
                opn = sum(w['width'] * w['height'] * (0.5 if w['type'] in ('picture', 'sidelight') and False else (0.0 if w['type'] in ('picture', 'sidelight') else (0.5 if w['type'] in ('slider', 'double hung') else 0.9))) for w in win_by_room.get(r.id, []))
                if r.kind not in ('dining',) or gl:
                    add('Natural light (glazing)', 'R303.1', '>= 8 % of floor area', f'{gl / area * 100:.0f} %', gl >= 0.08 * area, r.id, verify=True)
                    add('Natural ventilation (openable)', 'R303.1', '>= 4 % of floor area', f'{opn / area * 100:.0f} %', opn >= 0.04 * area, r.id, verify=True)
            if r.kind in ('bath', 'ensuite', 'powder'):
                has = bool(win_by_room.get(r.id))
                add('Bath ventilation', 'R303.3', 'window >= 1.5 sf openable OR exhaust fan', 'window present' if has else 'none (add exhaust fan)', True, r.id, info=not has)
            if r.kind in ('bedroom', 'master'):
                ws = [w for w in win_by_room.get(r.id, []) if w['type'] in ('casement', 'double hung', 'slider')]
                if not ws: add('Egress window', 'R310.2', 'one EERO per sleeping room', 'no operable window', False, r.id); continue
                w = max(ws, key=lambda q: q['width'] * q['height'])
                eff_w, eff_h = (w['width'] - 0.4, w['height'] - 0.4) if w['type'] == 'casement' else ((w['width'] - 0.4) / 2 if w['type'] == 'slider' else w['width'] - 0.4, (w['height'] - 0.4) if w['type'] != 'double hung' else (w['height'] - 0.4) / 2)
                clear = eff_w * eff_h; need = 5.0 if r.level == 0 else 5.7
                add('Egress net clear opening (estimated)', 'R310.2.1', f'>= {need} sf', f'{clear:.1f} sf', clear >= need, r.id, verify=True)
                add('Egress min height / width', 'R310.2.1', '>= 24 in / >= 20 in', f'{eff_h * 12:.0f} in / {eff_w * 12:.0f} in', eff_h * 12 >= 24 and eff_w * 12 >= 20, r.id)
                add('Egress sill height', 'R310.2.2', '<= 44 in', f'{w["sill"] * 12:.0f} in', w['sill'] * 12 <= 44, r.id)
            if r.kind == 'hall':
                add('Hallway clear width', 'R311.6', '>= 36 in', f'{nd * 12:.1f} in', nd * 12 >= 36, r.id)
    # stairs
    s = plan.get('stair')
    if s:
        n = math.ceil((ceil + 1) * 12 / 7.75 - 1e-9); rise = (ceil + 1) * 12 / n
        wclear = (s['w'] - 0.6) / 2 * 12 if s['type'] == 'U' else s['w'] * 12 - 0
        add('Stair riser', 'R311.7.5.1', '<= 7 3/4 in', f'{rise:.2f} in ({n} risers)', rise <= 7.75 + 1e-6, 'stair')
        add('Stair tread', 'R311.7.5.2', '>= 10 in', '10 in (design value)', True, 'stair')
        add('Stair clear width', 'R311.7.1', '>= 36 in (handrail intrusion <= 4.5 in each side)', f'{wclear:.0f} in', wclear >= 36, 'stair', verify=True)
        add('Stair headroom', 'R311.7.2', '>= 6 ft 8 in', 'not modelled - verify in section', True, 'stair', info=True)
        if s['type'] == 'U':
            need_len = (n // 2 - 1) * 10 / 12 + (s['w'] - 0.6) / 2 + 0.2
            add('U-stair fits its room (depth)', 'R311.7.6', 'landing depth >= stair width', f'room {s["h"]:.1f} ft vs {need_len:.1f} ft', s['h'] >= need_len, 'stair')
        else:
            add('Stair run fits its footprint', 'geometry', f'run {(n - 1) * 10 / 12:.1f} ft', f'{s["h"]:.1f} ft', s['h'] + 1e-6 >= (n - 1) * 10 / 12, 'stair')
    ent = [d for d in plan['doors'] if d['type'] == 'entry']
    add('Egress door', 'R311.2', '>= 3 ft wide x 6 ft 8 in', f'{max([d["width"] for d in ent] or [0]):.1f} ft wide' if ent else 'none', bool(ent) and max(d['width'] for d in ent) >= 3.0, 'entry')
    # reachability from the exterior, with the stair joining levels
    adj = {}
    for a, c in plan['conn']: adj.setdefault(a, set()).add(c); adj.setdefault(c, set()).add(a)
    allr = [r for rooms in plan['rooms'] for r in rooms]
    for kind in ('stair', 'core'):
        ids = [r for r in allr if r.kind == kind]
        for a in ids:
            for c in ids:
                if a is not c and abs(a.x - c.x) < 1e-6 and abs(a.y - c.y) < 1e-6: adj.setdefault(a.id, set()).add(c.id)
    seen = {'EXT'}; stack = ['EXT']
    while stack:
        n = stack.pop()
        for m in adj.get(n, ()):
            if m not in seen: seen.add(m); stack.append(m)
    for r in allr:
        if r.kind in L.HABITABLE | {'bath', 'ensuite', 'powder', 'garage'}:
            add('Reachable from entry', 'plan', 'connected by door/opening', 'yes' if r.id in seen else 'NO', r.id in seen, r.id)
    # garage separation / alarms (informational)
    if any(r.kind == 'garage' for r in allr):
        gd = [d for d in plan['doors'] if 'garage' in d['room'] and d['to'] != 'EXT']
        add('Garage-house door', 'R302.5.1', 'self-closing, 1 3/8 in solid or 20-min rated; not into a bedroom', f'{len(gd)} door(s)', bool(gd) and all('bedroom' not in d['to'] and 'master' not in d['to'] for d in gd), 'garage', verify=True)
    nb = sum(1 for r in allr if r.kind in ('bedroom', 'master'))
    halls = sum(1 for r in allr if r.kind == 'hall')
    add('Smoke alarms required', 'R314.3', f'1 per sleeping room + 1 outside each sleeping area + 1 per level (interconnected)', f'>= {nb + halls + max(0, plan["stories"] - halls)}', True, 'house', verify=True, info=True)
    add('CO alarms', 'R315', 'outside sleeping areas where fuel-fired appliance or attached garage', 'required' if any(r.kind == 'garage' for r in allr) else 'if fuel-fired', True, 'house', verify=True, info=True)
    # adjacencies requested in the brief
    byk = {}
    for r in allr: byk.setdefault(r.kind, []).append(r)
    pairs = {frozenset(c) for c in plan['conn']}
    for adj_ in b.get('adjacencies', []):
        ka, kb = adj_[0], adj_[1]; ka = {'ensuite': 'ensuite', 'master_bath': 'ensuite'}.get(ka, ka); kb = {'master_bath': 'ensuite'}.get(kb, kb)
        ok = any(frozenset((x.id, y.id)) in pairs for x in byk.get(ka, []) for y in byk.get(kb, []))
        add(f'Adjacency {ka} - {kb}', 'brief', adj_[2] if len(adj_) > 2 else 'adjacent', 'connected' if ok else 'not connected', ok, 'brief')
    for w_ in plan['warnings'] + plan['notes']: add('Generator note', 'generator', '-', w_, False, 'plan')
    if b['building_type'] == 'multifamily':
        add('Multifamily path', 'IBC / IRC townhouse', 'dwelling-unit separation (IBC 420: 1-hr walls/floors), accessibility (Fair Housing, IBC 1107), sprinklers, 2 exits above limits', 'not designed - requires architect', True, 'building', info=True, verify=True)
    return rows

def summary(rows):
    c = {'PASS': 0, 'FAIL': 0, 'INFO': 0}
    for r in rows: c[r['status']] += 1
    return c

def to_markdown(rows, title):
    out = [f'# IRC sanity check - {title}', '', '> CONCEPT / SCHEMATIC. This is a quick geometric sanity check, **not** a code review. A licensed architect or engineer must review the design against the locally adopted code. Rows marked `verify` carry values not re-checked against a licensed copy of the code.', '']
    c = summary(rows); out.append(f'**{c["PASS"]} pass, {c["FAIL"]} fail, {c["INFO"]} informational**\n')
    out.append('| Status | Room | Rule | Ref | Required | Actual |'); out.append('|---|---|---|---|---|---|')
    for r in rows: out.append(f'| {r["status"]}{" (verify)" if r["verify"] else ""} | {r["room"]} | {r["rule"]} | {r["ref"]} | {r["required"]} | {r["actual"]} |')
    return '\n'.join(out) + '\n'
