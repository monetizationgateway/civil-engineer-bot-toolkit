"""layout.py - rule-based schematic floor-plan generator.

Method (all rules, no machine learning):
  1. FOOTPRINT  body area per level = target_sqft / stories; depth D searched (26-48 ft, even) so that body + garage fit the lot
     (setbacks) and the aspect ratio is near 1.5; width grows if the rooms' minimum widths need it.
  2. ZONING     each level is a double-loaded "banded" plan: a south (street) row and a north (rear) row, with a hall strip between
     them where bedrooms are reached (public rooms open directly to each other). Public wing west, private wing east
     (single-family); two units mirrored about a stair core (multifamily).
  3. PACKING    rooms in a row get widths proportional to their nominal area / row depth, with fixed widths (foyer, laundry, closets)
     and minimum widths (IRC-driven) honoured; sizes in the brief's `rooms` overrides raise the minimums (the house grows).
  4. OPENINGS   doors by adjacency rules (bedroom/bath -> hall, ensuite -> master, garage -> laundry, kitchen/living open, entry from foyer)
     and windows on exterior walls (egress casement in every bedroom).
Coordinates: feet, x east, y north, origin = south-west corner of the whole footprint (garage included). Rooms are rectangles on WALL
CENTRELINES; net (clear) sizes subtract half the wall thickness (exterior 6 in, interior 4.5 in). Street is on the south.
Everything is CONCEPT / SCHEMATIC - not for construction.
"""
import math, copy
from .tools_path import ftin_stair

EXT_T, INT_T = 0.5, 0.375
HABITABLE = {'living', 'dining', 'kitchen', 'family', 'bedroom', 'master', 'study'}
NOM_SF = dict(living=260, dining=140, kitchen=170, family=250, foyer=50, laundry=50, powder=30, master=220, bedroom=135, bath=55,
              ensuite=75, wic=45, closet=40, study=120, hall=0, core=0, garage=0, stair=63)
MIN_W = dict(living=12.0, dining=9.0, kitchen=9.5, family=12.0, foyer=6.0, laundry=6.5, powder=4.5, master=12.5, bedroom=10.5, bath=5.5,
             ensuite=6.0, wic=4.5, closet=4.0, study=9.5, stair=7.0)
FIX_W = dict(foyer=7.0, laundry=7.0, closet=4.5, powder=5.5, stair=7.0)
NAMES = dict(living='LIVING', dining='DINING', kitchen='KITCHEN', family='FAMILY ROOM', foyer='FOYER', laundry='LAUNDRY / MUD', powder='POWDER',
             master='PRIMARY BEDROOM', bedroom='BEDROOM', bath='BATH', ensuite='PRIMARY BATH', wic='WALK-IN CLOSET', closet='CLOSET', study='OFFICE / DEN',
             hall='HALL', core='ENTRY / STAIR', garage='GARAGE', stair='STAIR')

def ev(x): return 2 * math.ceil(x / 2 - 1e-9)

class Room:
    def __init__(self, kind, x, y, w, h, level, name=None, unit=None, ceil=8.0):
        self.kind, self.x, self.y, self.w, self.h, self.level, self.unit, self.ceil = kind, x, y, w, h, level, unit, ceil
        self.name = name or NAMES.get(kind, kind.upper()); self.id = ''
    @property
    def x1(self): return self.x + self.w
    @property
    def y1(self): return self.y + self.h
    def as_dict(self): return dict(id=self.id, name=self.name, kind=self.kind, level=self.level, unit=self.unit, x=self.x, y=self.y, w=self.w, h=self.h)

# ----------------------------------------------------------------------------- row packing
def pack(items, x0, x1, y0, y1, level, over, ceil, unit=None, notes=None):
    """items: list of (kind, label or None) or ('stack', [children]). Returns list[Room]. Widths proportional to nominal sf."""
    total = x1 - x0
    spec = []
    for it in items:
        if it[0] == 'stack':
            kids = it[1]; sf = sum(NOM_SF[k[0]] for k in kids)
            mw = max(_minw(k[0], k[1], over) for k in kids); spec.append(dict(stack=kids, sf=sf, fix=None, minw=mw))
        else:
            k, lab = it; spec.append(dict(kind=k, lab=lab, sf=NOM_SF[k] * _scale(k, lab, over), fix=_fixw(k, lab, over), minw=_minw(k, lab, over)))
    w = [s['fix'] if s['fix'] else None for s in spec]
    free = [i for i, v in enumerate(w) if v is None]; rem = total - sum(v for v in w if v)
    # iterative min-width handling
    pinned = {}
    while True:
        wsum = sum(spec[i]['sf'] for i in free if i not in pinned)
        if wsum == 0: break
        r = rem - sum(pinned.values()); changed = False
        for i in free:
            if i in pinned: continue
            wi = r * spec[i]['sf'] / wsum
            if wi < spec[i]['minw'] - 1e-9: pinned[i] = spec[i]['minw']; changed = True
        if not changed: break
    r = rem - sum(pinned.values()); wsum = sum(spec[i]['sf'] for i in free if i not in pinned)
    for i in free: w[i] = pinned.get(i, r * spec[i]['sf'] / wsum if wsum else 0)
    if notes is not None and r < -1e-6: notes.append(f'row at y={y0:.1f} lacks {-r:.1f} ft of width')
    rooms, x = [], x0
    for s, wi in zip(spec, w):
        wi = round(wi * 4) / 4.0                       # 3 in grid
        if s.get('stack'):
            hh = y1 - y0; sfs = [NOM_SF[k[0]] for k in s['stack']]; y = y0
            for j, (k, lab) in enumerate(s['stack']):
                hj = round(hh * sfs[j] / sum(sfs) * 4) / 4.0 if j < len(s['stack']) - 1 else (y0 + hh - y)
                rooms.append(Room(k, x, y, wi, hj, level, lab, unit, ceil)); y += hj
        else:
            rooms.append(Room(s['kind'], x, y0, wi, y1 - y0, level, s['lab'], unit, ceil))
        x += wi
    if rooms and abs(x - x1) > 1e-6:                    # absorb rounding in the widest free room
        big = max((r for r in rooms if r.kind not in FIX_W), key=lambda r: r.w, default=rooms[-1])
        diff = x1 - x
        idx = rooms.index(big); big.w += diff
        for r in rooms[idx + 1:]: r.x += diff
    return rooms

def _ov(kind, lab, over):
    d = {}
    for key in (kind, (lab or '').lower().replace(' ', '_')):
        d.update(over.get(key, {}))
    return d
def _minw(kind, lab, over):
    d = _ov(kind, lab, over); return max(MIN_W.get(kind, 4.0), d.get('min_w', 0))
def _fixw(kind, lab, over):
    d = _ov(kind, lab, over)
    if kind in FIX_W and 'min_w' not in d: return FIX_W[kind]
    return None
def _scale(kind, lab, over):
    d = _ov(kind, lab, over); s = 1.0
    if 'min_sf' in d: s = max(s, d['min_sf'] / NOM_SF[kind])
    if 'min_w' in d: s = max(s, 1.15)
    return s

def need_width(items, over):
    t = 0
    for it in items:
        if it[0] == 'stack': t += max(_minw(k[0], k[1], over) for k in it[1])
        else: t += _fixw(it[0], it[1], over) or _minw(it[0], it[1], over)
    return t

# ----------------------------------------------------------------------------- programs
def bath_counts(baths):
    full = int(math.floor(baths + 1e-9)); half = (baths - full) > 0.25
    return full, half

def single_family(b, notes):
    over = b['rooms']; st = b['stories']; beds = b['bedrooms']; full, half = bath_counts(b['bathrooms'])
    ens = full >= 2; hallbaths = full - (1 if ens else 0)
    g = b['garage']; gw = {1: 14.0, 2: 22.0}.get(g.get('cars', 2), 22.0) if g.get('type') == 'attached' else 0.0
    ceil = b['ceiling_height_ft']; hh = 3.5 if st == 1 else 4.0
    run = ftin_stair(ceil + 1.0)
    area_lvl = b['target_sqft'] / st
    lot = b['lot']; sb = lot['setbacks']
    avail_w = lot['width_ft'] - 2 * sb['side']; avail_d = lot['depth_ft'] - sb['front'] - sb['rear']
    # programs (kind, label) lists
    if st == 1:
        others = beds - 1
        S_west = [('foyer', None), ('living', None)]; N_west = [('laundry', None)] + ([('powder', None)] if half else []) + [('kitchen', None), ('dining', None)]
        beds_s = [('bedroom', f'BEDROOM {i + 2}') for i in range(min(others, 2))]
        baths_l = [('bath', 'HALL BATH' if hallbaths == 1 else f'BATH {j + 2}') for j in range(hallbaths)]
        S_east = []
        for i, bd in enumerate(beds_s):
            S_east.append(bd)
            if i == 0 and baths_l: S_east.append(baths_l.pop(0))
        S_east += baths_l
        N_east = [('master', None)] + ([('stack', [('ensuite', None), ('wic', None)])] if ens else [('wic', None)])
        for i in range(max(0, others - 2)): N_east.append(('bedroom', f'BEDROOM {i + 4}'))
        hall = True; xp_frac = 0.52
        rows = dict(S_west=S_west, N_west=N_west, S_east=S_east, N_east=N_east)
        lvls = [dict(rows=rows, hall_x='east')]
    else:
        # ground
        gS_west = [('foyer', None), ('living', None)]; gN_west = [('laundry', None), ('dining', None), ('kitchen', None)]
        gS_east = [('powder', None), ('study', None)] if half else [('study', None)]
        gN_east = [('family', None), ('stair', None)]
        # upper
        up_others = beds - 1
        uS = []; uN = [('master', None), ('stack', [('ensuite', None), ('wic', None)])] if ens else [('master', None), ('wic', None)]
        slots = [('bedroom', f'BEDROOM {i + 2}') for i in range(up_others)]
        for s_ in slots[:2]: uS.append(s_)
        for k in range(hallbaths): uS.insert(2 if len(uS) >= 2 else len(uS), ('bath', 'HALL BATH' if hallbaths == 1 else f'BATH {k + 2}'))
        for s_ in slots[2:]: uN.append(s_)
        uN.append(('stair', None))
        lvls = [dict(rows=dict(S_west=gS_west, N_west=gN_west, S_east=gS_east, N_east=gN_east), hall_x='east'),
                dict(rows=dict(S_west=[], N_west=[], S_east=uS, N_east=uN), hall_x='all')]
    # ---- choose footprint
    xp_frac = 0.52
    best = None
    for D in range(26, 50, 2):
        W = ev(area_lvl / D)
        # width needs
        need = 0
        for lv in lvls:
            r = lv['rows']; ex = None
            if lv['hall_x'] == 'all':
                need = max(need, need_width(r['S_east'], over), need_width(r['N_east'], over))
            else:
                west = max(need_width(r['S_west'], over), need_width(r['N_west'], over))
                east = max(need_width(r['S_east'], over), need_width(r['N_east'], over), ex or 0)
                need = max(need, west + east)
        W2 = max(W, ev(need))
        fits = (gw + W2 <= avail_w) and (D <= avail_d)
        score = abs((W2 / D) - 1.5) + (0 if fits else 10) + (W2 - W) * 0.05
        if best is None or score < best[0]: best = (score, D, W2, fits)
    _, D, W, fits = best
    if not fits: notes.append(f'footprint {gw + W:.0f} x {D:.0f} ft does not fit the buildable area {avail_w:.0f} x {avail_d:.0f} ft (lot minus setbacks)')
    if W * D < area_lvl * 0.98: notes.append('footprint smaller than target area')
    hy0 = (D - hh) / 2.0
    hm = hy0 + hh
    rooms_by_level = []
    gd = max(22.0 if g.get('cars', 2) >= 2 else 20.0, hm + 6.0); gd = min(gd, D) if gw else 0
    for li, lv in enumerate(lvls):
        r = lv['rows']; x0 = gw if li == 0 else gw   # upper floor sits over the body only; same x origin
        rooms = []
        if lv['hall_x'] == 'all':
            Srow = pack(r['S_east'], x0, x0 + W, 0, hy0, li, over, ceil, notes=notes)
            Nrow = pack(r['N_east'], x0, x0 + W, hy0 + hh, D, li, over, ceil, notes=notes)
            hall = Room('hall', x0, hy0, W, hh, li, ceil=ceil); rooms += Srow + Nrow + [hall]
            xp = x0
        else:
            if True:
                weW = max(need_width(r['S_west'], over), need_width(r['N_west'], over)); eaW = max(need_width(r['S_east'], over), need_width(r['N_east'], over))
                xp_local = x0 + max(weW, min(W - eaW, ev(W * xp_frac)))
                xp_local = round(xp_local * 2) / 2.0
            xp = xp_local
            rooms += pack(r['S_west'], x0, xp, 0, hm, li, over, ceil, notes=notes) + pack(r['N_west'], x0, xp, hm, D, li, over, ceil, notes=notes)
            rooms += pack(r['S_east'], xp, x0 + W, 0, hy0, li, over, ceil, notes=notes) + pack(r['N_east'], xp, x0 + W, hy0 + hh, D, li, over, ceil, notes=notes)
            rooms.append(Room('hall', xp, hy0, x0 + W - xp, hh, li, ceil=ceil))
        if li == 0 and gw:
            rooms.append(Room('garage', 0, 0, gw, gd, 0, ceil=ceil))
        rooms_by_level.append(rooms)
    stair = None
    if st == 2:
        sr = [r for r in rooms_by_level[0] if r.kind == 'stair'][0]
        stair = dict(x=sr.x, y=sr.y, w=sr.w, h=sr.h, run=run, type='U', room=sr)
    return dict(W=W, D=D, gw=gw, gd=gd, hm=hm, hy0=hy0, hh=hh, xp=xp, rooms=rooms_by_level, stair=stair, ceil=ceil, stories=st)

def multifamily(b, notes):
    u = b['units']; over = b['rooms']; per = u.get('per_floor', 2); st = b['stories']; ceil = b['ceiling_height_ft']
    beds, baths, sqft = u['bedrooms'], u['bathrooms'], u['sqft']
    hh = 3.5; cw = 9.0; D = 32.0
    full, half = bath_counts(baths)
    S = [('kitchen', None), ('living', None)]
    ens = full >= 2
    N = [('bedroom', 'BEDROOM 2'), ('bath', 'BATH'), ('master', 'BEDROOM 1')] if beds >= 2 else [('master', 'BEDROOM'), ('bath', 'BATH')]
    if ens: N = [('bedroom', 'BEDROOM 2'), ('bath', 'BATH 2'), ('stack', [('ensuite', 'BATH 1'), ('wic', None)]), ('master', 'BEDROOM 1')][:4]
    if beds >= 3: N.insert(0, ('bedroom', 'BEDROOM 3'))
    unit_w = ev(sqft / D); unit_w = max(unit_w, ev(max(need_width(S, over), need_width(N, over)))); 
    hm = D / 2.0; hy0 = (D - hh) / 2.0
    lot = b['lot']; sb = lot['setbacks']; W = 2 * unit_w + cw
    if W > lot['width_ft'] - 2 * sb['side']: notes.append(f'building width {W:.0f} ft exceeds buildable width {lot["width_ft"] - 2 * sb["side"]:.0f} ft')
    levels = []
    for li in range(st):
        rooms = []; label = lambda s, k: s
        for ui, (x0, mirror) in enumerate(((0.0, False), (unit_w + cw, True))):
            tag = f'{"AB"[ui]}{li + 1}'
            Sx = list(reversed(S)) if mirror else list(S); Nx = list(reversed(N)) if mirror else list(N)
            # stacks inside N keep order (ensuite, wic)
            rs = pack(Sx, x0, x0 + unit_w, 0, hy0, li, over, ceil, unit=tag, notes=notes) + pack(Nx, x0, x0 + unit_w, hy0 + hh, D, li, over, ceil, unit=tag, notes=notes)
            rs.append(Room('hall', x0, hy0, unit_w, hh, li, ceil=ceil, unit=tag))
            # the south row must stop at hy0 over the whole unit width where the hall sits: shrink S rooms (living/kitchen stay to hm)
            for r in rs: r.name = (f'{tag} ' + r.name) if r.kind not in ('hall',) else f'{tag} HALL'
            rooms += rs
        core = Room('core', unit_w, 0, cw, D, li, name=('ENTRY / STAIR' if li == 0 else 'LANDING / STAIR'), ceil=ceil)
        rooms.append(core); levels.append(rooms)
    run = ftin_stair(ceil + 1.0)
    stair = dict(x=unit_w + cw - 3.5 - 0.25, y=hy0 + hh, w=3.5, h=run, run=run, type='S', room=None)
    return dict(W=W, D=D, gw=0.0, gd=0.0, hm=hm, hy0=hy0, hh=hh, xp=0.0, rooms=levels, stair=stair, ceil=ceil, stories=st, unit_w=unit_w, core_w=cw)

def generate(b):
    notes = []
    plan = single_family(b, notes) if b['building_type'] == 'single_family' else multifamily(b, notes)
    plan['notes'] = notes
    # id and unique naming
    seen = {}
    for lvl in plan['rooms']:
        for r in lvl:
            seen[r.kind] = seen.get(r.kind, 0) + 1
            r.id = f'L{r.level + 1}-{r.kind}{seen[r.kind]}' if not r.unit else f'{r.unit}-{r.kind}{seen[r.kind]}'
    add_openings(plan, b)
    return plan

# ----------------------------------------------------------------------------- geometry: shared walls, exterior segments, openings
def edges(r):
    return {'S': ('H', r.y, r.x, r.x1), 'N': ('H', r.y1, r.x, r.x1), 'W': ('V', r.x, r.y, r.y1), 'E': ('V', r.x1, r.y, r.y1)}

def shared(a, b):
    """Shared wall segments between rooms a and b: list of dict(orient, c, a0, a1, side_a, side_b)."""
    out = []; ea, eb = edges(a), edges(b)
    for sa, sb_ in (('S', 'N'), ('N', 'S'), ('W', 'E'), ('E', 'W')):
        oa, ca, a0, a1 = ea[sa]; ob, cb, b0, b1 = eb[sb_]
        if abs(ca - cb) < 1e-6:
            lo, hi = max(a0, b0), min(a1, b1)
            if hi - lo > 1e-6: out.append(dict(orient=oa, c=ca, a0=lo, a1=hi, side_a=sa, side_b=sb_))
    return out

def exterior_segments(room, others):
    """Edge pieces of `room` not shared with any other room of the same level."""
    res = []
    for side, (o, c, a0, a1) in edges(room).items():
        cuts = []
        for ot in others:
            for s in shared(room, ot):
                if s['side_a'] == side: cuts.append((s['a0'], s['a1']))
        cuts.sort(); cur = a0
        for lo, hi in cuts:
            if lo > cur + 1e-6: res.append(dict(side=side, orient=o, c=c, a0=cur, a1=lo))
            cur = max(cur, hi)
        if a1 > cur + 1e-6: res.append(dict(side=side, orient=o, c=c, a0=cur, a1=a1))
    return res

def net_dims(room, rooms):
    """Clear width/depth: subtract half wall thickness on each side (6 in exterior, 4.5 in interior)."""
    ext = {s['side'] for s in exterior_segments(room, [r for r in rooms if r is not room])}
    full = {s['side']: (s['a1'] - s['a0']) for s in exterior_segments(room, [r for r in rooms if r is not room])}
    def t(side):
        e = edges(room)[side]; L = e[3] - e[2]
        ext_len = full.get(side, 0.0)
        return EXT_T / 2 if ext_len > L * 0.5 else INT_T / 2
    return room.w - t('W') - t('E'), room.h - t('S') - t('N')

DOOR_W = dict(entry=3.0, door=2.667, bath=2.5, closet=2.5, garage_service=3.0, open=3.0, wide_open=6.0, overhead=16.0)
CONNECT = {  # kind -> ordered preferences (neighbour kind, opening type)
    'bedroom': [('hall', 'door')], 'master': [('hall', 'door')], 'bath': [('hall', 'door'), ('foyer', 'door')],
    'ensuite': [('master', 'door')], 'wic': [('master', 'door'), ('ensuite', 'door')], 'closet': [('bedroom', 'closet'), ('master', 'closet'), ('hall', 'closet')],
    'laundry': [('kitchen', 'door'), ('foyer', 'door'), ('hall', 'door')], 'powder': [('hall', 'door'), ('foyer', 'door'), ('living', 'door'), ('kitchen', 'door')],
    'study': [('hall', 'door'), ('foyer', 'door'), ('living', 'door')], 'garage': [('laundry', 'door'), ('foyer', 'door'), ('hall', 'door')],
}
OPEN_PAIRS = [('foyer', 'living', 'open'), ('kitchen', 'living', 'wide_open'), ('kitchen', 'dining', 'wide_open'), ('family', 'dining', 'wide_open'), ('kitchen', 'family', 'wide_open'),
              ('hall', 'living', 'open'), ('hall', 'family', 'open'), ('hall', 'stair', 'open'), ('core', 'living', 'entry')]

def add_openings(plan, b):
    plan['doors'] = []; plan['windows'] = []; plan['warnings'] = []; plan['conn'] = []
    gcars = b['garage'].get('cars', 2) if b['garage'].get('type') == 'attached' else 0
    for li, rooms in enumerate(plan['rooms']):
        byid = {r.id: r for r in rooms}
        def neighbours(r, kind):
            res = []
            for o in rooms:
                if o is r or o.kind != kind or (r.unit and o.unit != r.unit and o.kind != 'core' and r.kind != 'core'): continue
                for s in shared(r, o):
                    if s['a1'] - s['a0'] >= 2.4: res.append((s['a1'] - s['a0'], o, s))
            res.sort(key=lambda t: -t[0]); return res
        def door(r, o, s, typ, swing_room=None):
            L = DOOR_W['bath'] if (typ == 'door' and r.kind in ('bath', 'ensuite', 'powder', 'wic', 'laundry')) else DOOR_W.get(typ, 2.667)
            if typ == 'closet': L = 2.5
            mid = (s['a0'] + s['a1']) / 2.0
            L = min(L, s['a1'] - s['a0'] - 0.8)
            if typ in ('door', 'closet') and s['a1'] - s['a0'] > L + 2.0: mid = s['a0'] + L / 2 + 0.9    # keep clear of the corner
            plan['doors'].append(dict(level=li, room=r.id, to=o.id if o else 'EXT', type=typ, orient=s['orient'], c=s['c'], pos=mid, width=L,
                                      swing=(swing_room or r).id, side=s['side_a']))
            plan['conn'].append((r.id, o.id if o else 'EXT'))
        # entry
        for r in rooms:
            if r.kind in ('foyer',) or (r.kind == 'core' and li == 0):
                segs = [s for s in exterior_segments(r, [o for o in rooms if o is not r]) if s['side'] == 'S']
                if segs:
                    s = max(segs, key=lambda s: s['a1'] - s['a0']); s2 = dict(s, side_a='S')
                    plan['doors'].append(dict(level=li, room=r.id, to='EXT', type='entry', orient='H', c=s['c'], pos=(s['a0'] + s['a1']) / 2, width=3.0, swing=r.id, side='S'))
                    plan['conn'].append((r.id, 'EXT'))
                else: plan['warnings'].append(f'{r.id} has no south wall for an entry door')
        # rule connections
        for r in rooms:
            for kind, typ in CONNECT.get(r.kind, []):
                nb = neighbours(r, kind)
                if r.kind == 'garage': nb = [t for t in nb]
                if nb:
                    L, o, s = nb[0]
                    swing = r if typ not in ('closet',) else o
                    if r.kind in ('bath', 'bedroom', 'master') and kind == 'hall': swing = r
                    door(r, o, s, typ, swing); break
            else:
                if r.kind in CONNECT: plan['warnings'].append(f'{r.name} ({r.id}) has no adjacent room to connect to')
        # open pairs
        done = set()
        for ka, kb, typ in OPEN_PAIRS:
            for r in rooms:
                if r.kind != ka: continue
                for L, o, s in neighbours(r, kb):
                    key = frozenset((r.id, o.id))
                    if key in done: continue
                    done.add(key)
                    if r.kind == 'hall' and o.kind == 'living' and any(d['room'] == r.id and d['type'] == 'open' for d in plan['doors']): continue
                    w = DOOR_W['wide_open'] if typ == 'wide_open' else 3.0
                    w = min(w, s['a1'] - s['a0'] - 1.0)
                    if w >= 2.5:
                        mid = (s['a0'] + s['a1']) / 2.0
                        plan['doors'].append(dict(level=li, room=r.id, to=o.id, type='open' if typ != 'entry' else 'door', orient=s['orient'], c=s['c'], pos=mid,
                                                  width=w, swing=o.id if typ == 'entry' else r.id, side=s['side_a']))
                        plan['conn'].append((r.id, o.id))
        # garage overhead door and windows
        for r in rooms:
            ext = exterior_segments(r, [o for o in rooms if o is not r])
            if r.kind == 'garage':
                s = [e for e in ext if e['side'] == 'S']
                if s:
                    s = max(s, key=lambda e: e['a1'] - e['a0']); w = 16.0 if gcars >= 2 else 9.0
                    plan['doors'].append(dict(level=li, room=r.id, to='EXT', type='overhead', orient='H', c=s['c'], pos=(s['a0'] + s['a1']) / 2, width=w, swing=r.id, side='S'))
                continue
            if r.kind in ('hall', 'closet', 'wic', 'core', 'laundry' if False else 'none'): continue
            spec = {'living': (5.0, 4.0, 2.5, 'double hung'), 'dining': (5.0, 4.0, 2.5, 'slider'), 'kitchen': (4.0, 3.0, 3.5, 'double hung'),
                    'family': (5.0, 4.0, 2.5, 'double hung'), 'bedroom': (2.5, 4.0, 3.0, 'casement'), 'master': (2.5, 4.0, 3.0, 'casement'),
                    'bath': (2.0, 2.0, 5.0, 'obscure'), 'ensuite': (2.0, 2.0, 5.0, 'obscure'), 'powder': (1.5, 2.0, 5.0, 'obscure'),
                    'study': (3.0, 4.0, 3.0, 'casement'), 'foyer': (1.5, 5.0, 1.5, 'sidelight'), 'laundry': (2.5, 3.0, 4.0, 'double hung')}.get(r.kind)
            if not spec: continue
            ww, wh, sill, typ = spec
            segs = sorted([e for e in ext if e['a1'] - e['a0'] >= ww + 2.0], key=lambda e: -(e['a1'] - e['a0']))
            used_doors = [d for d in plan['doors'] if d['level'] == li and d['to'] == 'EXT' and d['room'] == r.id]
            want = 2 if r.kind in ('master', 'living', 'family', 'bedroom') else 1
            cands = []
            for e in segs:
                if e['side'] == 'S' and r.kind == 'foyer': continue
                Lseg = e['a1'] - e['a0']; n = 1 if Lseg < 11 else 2
                if r.kind in ('kitchen', 'dining', 'bath', 'ensuite', 'powder', 'study', 'laundry'): n = 1
                for i in range(n): cands.append((e, e['a0'] + Lseg * (i + 0.5) / n, Lseg / n))
            cands = [c for c in cands if all(not (d['orient'] == c[0]['orient'] and abs(d['c'] - c[0]['c']) < 1e-6 and abs(d['pos'] - c[1]) < (d['width'] + ww) / 2 + 0.5) for d in used_doors)][:want]
            if r.kind in HABITABLE and cands:      # glazing >= 9 % of floor area (IRC R303.1 asks 8 %)
                ww = max(ww, min(min(c[2] for c in cands) - 1.5, math.ceil(0.09 * r.w * r.h / (wh * len(cands)) * 2) / 2.0))
            for e, cen, _ in cands:
                plan['windows'].append(dict(level=li, room=r.id, orient=e['orient'], c=e['c'], pos=cen, width=ww, height=wh, sill=sill, type=typ, side=e['side']))
            placed = len(cands)
            if placed == 0 and r.kind in HABITABLE | {'bath'} and r.kind not in ('dining',):
                plan['warnings'].append(f'{r.name} ({r.id}): no exterior wall long enough for a window')
        # reachability from outside
        adj = {}
        for a, c in plan['conn']:
            adj.setdefault(a, set()).add(c); adj.setdefault(c, set()).add(a)
    # reachability over levels is handled in checks.py (needs stair connection)
