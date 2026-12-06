#!/usr/bin/env python3
"""frame_formats.py - neutral 3D frame model <-> STAAD.Pro .std, ETABS .e2k, SAP2000 .s2k (text formats).

Neutral model (dict, kN-m units, Y vertical like STAAD/Pynite):
  nodes {id: (x, y, z)}, members {id: (i, j, section)}, sections {name: dict(A, Ix(J), Iy, Iz)},
  material dict(E, G, nu, density_kNm3), supports {node: 'FIXED'|'PINNED'},
  loads {case: {'type': 'Dead'|'Live'|'Wind', 'member_udl': [(member, w_kN_per_m_downward, x1, x2)],
                 'joint': [(node, FX, FY, FZ)]}}, combos {name: {case: factor}}
Writers produce the documented plain-text input formats; parsers read back the subset written
(joints, members, properties, supports, member UDLs, joint loads, combinations).
STATUS: round-trip and Pynite re-analysis tested here; NO file was opened in STAAD.Pro, ETABS or SAP2000
(UNTESTED in the real applications - keywords follow the published manuals / example files).
ETABS and SAP2000 are Z-up: writer maps (x, y_up, z) -> (X=x, Y=z, Z=y_up) and the parser maps back.
"""
import re, datetime

# ---------------- example model: a small braced steel frame (ALL ASSUMED, capability test) -------------
def sample_frame():
    L, W, H = 3.4, 1.6, 1.5
    nodes, members = {}, {}
    xs, zs = [0, L / 2, L], [0, W]
    n = 0; idx = {}
    for i, x in enumerate(xs):
        for k, z in enumerate(zs):
            n += 1; nodes[n] = (x, 0.0, z); idx[('B', i, k)] = n
            n += 1; nodes[n] = (x, H, z); idx[('T', i, k)] = n
    m = 0
    for i in range(3):
        for k in range(2):
            m += 1; members[m] = (idx[('B', i, k)], idx[('T', i, k)], 'HSS4x4x1/4')
    long_ids = []
    for k in range(2):
        for i in range(2):
            m += 1; members[m] = (idx[('T', i, k)], idx[('T', i + 1, k)], 'W8x18'); long_ids.append(m)
    for i in range(3):
        m += 1; members[m] = (idx[('T', i, 0)], idx[('T', i, 1)], 'W8x18')
    w = 3.0       # kN/m ASSUMED uniform gravity load on the two long beams
    return dict(title='Sample steel frame (ASSUMED geometry)', nodes=nodes, members=members,
                sections={'HSS4x4x1/4': dict(A=3.37 * 6.4516e-4, Ix=12.8 * 4.16231e-7, Iy=7.80 * 4.16231e-7, Iz=7.80 * 4.16231e-7),     # AISC shapes, inches -> m (ASSUMED values, check the AISC Manual)
                          'W8x18': dict(A=5.26 * 6.4516e-4, Ix=0.172 * 4.16231e-7, Iy=7.97 * 4.16231e-7, Iz=61.9 * 4.16231e-7)},
                material=dict(E=200e6, G=77e6, nu=0.3, density=77.0),
                supports={idx[('B', i, k)]: 'FIXED' for i in range(3) for k in range(2)},
                loads={'GRAVITY': dict(type='Dead', member_udl=[(mm, w, 0.0, 1.7) for mm in long_ids], joint=[]),
                       'LATERAL': dict(type='Wind', member_udl=[], joint=[(idx[('T', i, k)], 5 / 6, 0, 0) for i in range(3) for k in range(2)])},
                combos={'SERVICE': {'GRAVITY': 1.0}, 'SERVICE+LATERAL': {'GRAVITY': 1.0, 'LATERAL': 1.0}})

def _g(v): return f'{v:.6g}'

# ---------------- STAAD.Pro .std -----------------------------------------------------------------------------
def write_std(m, path):
    L = ['STAAD SPACE', 'START JOB INFORMATION', f'JOB NAME {m["title"][:60]}',
         f'DATE {datetime.date.today():%d-%b-%y}', 'END JOB INFORMATION', 'INPUT WIDTH 79', 'UNIT METER KN',
         'JOINT COORDINATES']
    L += [f'{n} {_g(x)} {_g(y)} {_g(z)};' for n, (x, y, z) in m['nodes'].items()]
    L += ['MEMBER INCIDENCES'] + [f'{e} {i} {j};' for e, (i, j, s) in m['members'].items()]
    mt = m['material']
    L += ['DEFINE MATERIAL START', 'ISOTROPIC STEEL', f'E {_g(mt["E"])}', f'POISSON {mt["nu"]}', f'DENSITY {mt["density"]}',
          'ALPHA 1.2e-05', 'DAMP 0.03', f'G {_g(mt["G"])}', 'END DEFINE MATERIAL', 'MEMBER PROPERTY']
    for sname, p in m['sections'].items():
        ids = ' '.join(str(e) for e, (_, _, s) in m['members'].items() if s == sname)
        L.append(f'{ids} PRIS AX {_g(p["A"])} IX {_g(p["Ix"])} IY {_g(p["Iy"])} IZ {_g(p["Iz"])}   ; * {sname}')
    L += ['CONSTANTS', 'MATERIAL STEEL ALL', 'SUPPORTS']
    for kind in ('FIXED', 'PINNED'):
        ids = [str(n) for n, t in m['supports'].items() if t == kind]
        if ids: L.append(' '.join(ids) + ' ' + kind)
    cases = list(m['loads'])
    for c, (name, ld) in enumerate(m['loads'].items(), 1):
        L.append(f'LOAD {c} LOADTYPE {ld["type"]} TITLE {name}')
        if ld['member_udl']:
            L.append('MEMBER LOAD')
            L += [f'{e} UNI GY {_g(-w)} {_g(a)} {_g(b)}' for e, w, a, b in ld['member_udl']]
        if ld['joint']:
            L.append('JOINT LOAD')
            for n, fx, fy, fz in ld['joint']:
                L.append(f'{n} ' + ' '.join(f'{k} {_g(v)}' for k, v in (('FX', fx), ('FY', fy), ('FZ', fz)) if v))
    for c2, (cname, fac) in enumerate(m['combos'].items(), len(cases) + 1):
        L.append(f'LOAD COMBINATION {c2} {cname}')
        L.append(' '.join(f'{cases.index(k) + 1} {v}' for k, v in fac.items()))
    L += ['PERFORM ANALYSIS', 'FINISH']
    open(path, 'w').write('\n'.join(L) + '\n')

def _expand_ids(tokens):
    out = []; i = 0
    while i < len(tokens):
        if i + 2 < len(tokens) and tokens[i + 1].upper() == 'TO':
            out += list(range(int(tokens[i]), int(tokens[i + 2]) + 1)); i += 3
        else:
            out.append(int(tokens[i])); i += 1
    return out

def parse_std(path):
    txt = open(path).read()
    lines = []
    for raw in txt.splitlines():
        parts = [p.strip() for p in raw.split(';') if p.strip()]
        for p in parts:
            if p.startswith('*'):           # STAAD comment; a '* name' right after a PRIS line names that section
                if lines and 'PRIS' in lines[-1].upper() and '* ' not in lines[-1]: lines[-1] += ' * ' + p[1:].strip()
                continue
            lines.append(p)
    m = dict(title='', nodes={}, members={}, sections={}, material={}, supports={}, loads={}, combos={})
    sec = None; case_names = {}; cur = None; mode = None
    for ln in lines:
        u = ln.upper(); tok = ln.split()
        if u.startswith('JOB NAME'): m['title'] = ln[8:].strip(); continue
        if u.startswith('JOINT COORDINATES'): sec = 'J'; continue
        if u.startswith('MEMBER INCIDENCES'): sec = 'M'; continue
        if u.startswith('DEFINE MATERIAL START'): sec = 'MAT'; continue
        if u.startswith('END DEFINE MATERIAL'): sec = None; continue
        if u.startswith('MEMBER PROPERTY'): sec = 'P'; continue
        if u.startswith('CONSTANTS'): sec = None; continue
        if u.startswith('SUPPORTS'): sec = 'S'; continue
        if u.startswith('LOAD COMBINATION'):
            sec = 'C'; cur = ' '.join(tok[3:]) or f'COMB{tok[2]}'; m['combos'][cur] = {}; continue
        if re.match(r'^LOAD \d+', u):
            sec = 'L'; num = int(tok[1]); t = tok[tok.index('LOADTYPE') + 1] if 'LOADTYPE' in u.split() else 'Dead'
            title = ln.split('TITLE', 1)[1].strip() if 'TITLE' in u else f'LOAD{num}'
            case_names[num] = title; cur = title; m['loads'][cur] = dict(type=t, member_udl=[], joint=[]); continue
        if u.startswith(('PERFORM', 'FINISH')): sec = None; continue
        if sec == 'J': m['nodes'][int(tok[0])] = tuple(float(v) for v in tok[1:4])
        elif sec == 'M': m['members'][int(tok[0])] = (int(tok[1]), int(tok[2]), None)
        elif sec == 'MAT':
            if tok[0].upper() in ('E', 'POISSON', 'DENSITY', 'G'):
                m['material'][{'E': 'E', 'POISSON': 'nu', 'DENSITY': 'density', 'G': 'G'}[tok[0].upper()]] = float(tok[1])
        elif sec == 'P' and 'PRIS' in u:
            name = ln.split('* ', 1)[1].strip() if '* ' in ln else None
            ln = ln.split(' * ')[0]; tok = ln.split(); u = ln.upper()
            k = u.split().index('PRIS'); ids = _expand_ids(tok[:k]); kv = tok[k + 1:]
            props = {kv[i].upper(): float(kv[i + 1]) for i in range(0, len(kv) - 1, 2)}
            name = name or f'PRIS{len(m["sections"]) + 1}'
            m['sections'][name] = dict(A=props.get('AX'), Ix=props.get('IX'), Iy=props.get('IY'), Iz=props.get('IZ'))
            for e in ids: i, j, _ = m['members'][e]; m['members'][e] = (i, j, name)
        elif sec == 'S':
            kind = tok[-1].upper(); [m['supports'].__setitem__(n, kind) for n in _expand_ids(tok[:-1])]
        elif sec == 'L':
            if u.startswith('MEMBER LOAD'): mode = 'ML'; continue
            if u.startswith('JOINT LOAD'): mode = 'JL'; continue
            if mode == 'ML' and 'UNI' in u:
                k = u.split().index('UNI'); ids = _expand_ids(tok[:k]); w = -float(tok[k + 2])
                a = float(tok[k + 3]) if len(tok) > k + 3 else 0.0; b = float(tok[k + 4]) if len(tok) > k + 4 else None
                m['loads'][cur]['member_udl'] += [(e, w, a, b) for e in ids]
            elif mode == 'JL':
                k = next(i for i, t in enumerate(tok) if t.upper() in ('FX', 'FY', 'FZ'))
                f = {tok[i].upper(): float(tok[i + 1]) for i in range(k, len(tok) - 1, 2)}
                m['loads'][cur]['joint'] += [(n, f.get('FX', 0), f.get('FY', 0), f.get('FZ', 0)) for n in _expand_ids(tok[:k])]
        elif sec == 'C':
            for i in range(0, len(tok) - 1, 2): m['combos'][cur][case_names[int(tok[i])]] = float(tok[i + 1])
    return m

# ---------------- ETABS .e2k ---------------------------------------------------------------------------------
def write_e2k(m, path):
    H = max(y for _, y, _ in m['nodes'].values())
    mt = m['material']
    L = ['$ File generated by frame_formats.py - UNTESTED in ETABS', '', '$ PROGRAM INFORMATION',
         '  PROGRAM  "ETABS"  VERSION "21.0.0"', '', '$ CONTROLS', '  UNITS  "KN"  "M"  "C"  ', '',
         '$ STORIES - IN SEQUENCE FROM TOP', f'  STORY "Story1"  HEIGHT {_g(H)}  MASTERSTORY "Yes"', '  STORY "Base"  ELEV 0 ', '',
         '$ MATERIAL PROPERTIES', f'  MATERIAL  "STEEL"  TYPE "Steel"  WEIGHTPERVOLUME {mt["density"]}',
         f'  MATERIAL  "STEEL"  SYMTYPE "Isotropic"  E {_g(mt["E"])}  U {mt["nu"]}  A 1.17E-05', '', '$ FRAME SECTIONS']
    for s, p in m['sections'].items():
        L.append(f'  FRAMESECTION  "{s}"  MATERIAL "STEEL"  SHAPE "General"  AREA {_g(p["A"])}  TORSION {_g(p["Ix"])}  I33 {_g(p["Iz"])}  I22 {_g(p["Iy"])}')
    # plan points: unique (x, z) -> ETABS point id; column/beam located by story
    plan = {}
    for n, (x, y, z) in m['nodes'].items():
        plan.setdefault((round(x, 6), round(z, 6)), len(plan) + 1)
    L += ['', '$ POINT COORDINATES'] + [f'  POINT "{pid}"  {_g(x)} {_g(z)} ' for (x, z), pid in plan.items()]
    def story(n): return 'Story1' if m['nodes'][n][1] > 1e-6 else 'Base'
    def pid(n): x, y, z = m['nodes'][n]; return plan[(round(x, 6), round(z, 6))]
    L += ['', '$ LINE CONNECTIVITIES']
    for e, (i, j, s) in m['members'].items():
        if abs(m['nodes'][i][1] - m['nodes'][j][1]) > 1e-6:
            top = i if m['nodes'][i][1] > m['nodes'][j][1] else j
            bot = j if top == i else i
            L.append(f'  LINE  "M{e}"  COLUMN  "{pid(bot)}"  "{pid(top)}"  1')
        else:
            L.append(f'  LINE  "M{e}"  BEAM  "{pid(i)}"  "{pid(j)}"  0')
    L += ['', '$ POINT ASSIGNS']
    for n, t in m['supports'].items():
        r = 'UX UY UZ RX RY RZ' if t == 'FIXED' else 'UX UY UZ'
        L.append(f'  POINTASSIGN  "{pid(n)}"  "{story(n)}"  RESTRAINT "{r}"')
    L += ['', '$ LINE ASSIGNS'] + [f'  LINEASSIGN  "M{e}"  "Story1"  SECTION "{s}"' for e, (i, j, s) in m['members'].items()]
    L += ['', '$ LOAD PATTERNS'] + [f'  LOADPATTERN "{c}"  TYPE  "{ld["type"]}"  SELFWEIGHT  0' for c, ld in m['loads'].items()]
    L += ['', '$ POINT OBJECT LOADS']
    for c, ld in m['loads'].items():
        for n, fx, fy, fz in ld['joint']:
            L.append(f'  POINTLOAD  "{pid(n)}"  "{story(n)}"  TYPE "FORCE"  LC "{c}"  FX {_g(fx)}  FY {_g(fz)}  FZ {_g(fy)}')
    L += ['', '$ FRAME OBJECT LOADS']
    for c, ld in m['loads'].items():
        for e, w, a, b in ld['member_udl']:
            i, j, _ = m['members'][e]; Lm = sum((p - q) ** 2 for p, q in zip(m['nodes'][i], m['nodes'][j])) ** 0.5
            L.append(f'  LINELOAD  "M{e}"  "Story1"  TYPE "UNIFF"  DIR "GRAV"  LC "{c}"  FSTART {_g(w)}  FEND {_g(w)}  RDSTART {_g(a / Lm)}  RDEND {_g((b if b else Lm) / Lm)}')
    L += ['', '$ LOAD COMBINATIONS']
    for cn, fac in m['combos'].items():
        L.append(f'  COMBO "{cn}"  TYPE "Linear Add"  ')
        L += [f'  COMBO "{cn}"  LOADCASE "{k}"  SF {v}' for k, v in fac.items()]
    L += ['', '$ END OF MODEL FILE']
    open(path, 'w').write('\n'.join(L) + '\n')

def parse_e2k(path):
    m = dict(title='', nodes={}, members={}, sections={}, material={}, supports={}, loads={}, combos={})
    q = lambda s: re.findall(r'"([^"]*)"', s)
    stories = {}; plan = {}; lines = {}; lassign = {}
    for ln in open(path):
        s = ln.strip()
        if s.startswith('STORY '):
            nm = q(s)[0]; t = s.split()
            stories[nm] = float(t[t.index('HEIGHT') + 1]) if 'HEIGHT' in t else 0.0
        elif s.startswith('MATERIAL ') and ' E ' in s:
            t = s.split(); m['material'].update(E=float(t[t.index('E') + 1]), nu=float(t[t.index('U') + 1]))
        elif s.startswith('MATERIAL ') and 'WEIGHTPERVOLUME' in s:
            t = s.split(); m['material']['density'] = float(t[t.index('WEIGHTPERVOLUME') + 1])
        elif s.startswith('FRAMESECTION'):
            t = s.split(); nm = q(s)[0]
            g = lambda k: float(t[t.index(k) + 1])
            m['sections'][nm] = dict(A=g('AREA'), Ix=g('TORSION'), Iz=g('I33'), Iy=g('I22'))
        elif s.startswith('POINT '):
            t = s.split(); plan[q(s)[0]] = (float(t[2]), float(t[3]))
        elif s.startswith('LINE '):
            nm, a, b = q(s)[:3]; kind = s.split()[2]; lines[nm] = (kind, a, b)
        elif s.startswith('LINEASSIGN'):
            nm, st, sec = q(s)[:3]; lassign[nm] = sec
        elif s.startswith('POINTASSIGN') and 'RESTRAINT' in s:
            p, st, r = q(s)[:3]; m['supports'][(p, st)] = 'FIXED' if 'RX' in r else 'PINNED'
        elif s.startswith('LOADPATTERN'):
            nm, t = q(s)[:2]; m['loads'][nm] = dict(type=t, member_udl=[], joint=[])
        elif s.startswith('POINTLOAD'):
            p, st, _, lc = q(s)[:4]; t = s.split()
            f = {k: float(t[t.index(k) + 1]) if k in t else 0.0 for k in ('FX', 'FY', 'FZ')}
            m['loads'][lc]['joint'].append(((p, st), f['FX'], f['FZ'], f['FY']))
        elif s.startswith('LINELOAD'):
            nm, st, _, _, lc = q(s)[:5]; t = s.split()
            m['loads'][lc]['member_udl'].append((nm, float(t[t.index('FSTART') + 1]), float(t[t.index('RDSTART') + 1]), float(t[t.index('RDEND') + 1])))
        elif s.startswith('COMBO') and 'LOADCASE' in s:
            cn, lc = q(s)[:2]; m['combos'].setdefault(cn, {})[lc] = float(s.split()[-1])
    H = max(stories.values())
    nid = {}
    def node(p, st):
        key = (p, st)
        if key not in nid:
            nid[key] = len(nid) + 1; x, z = plan[p]; m['nodes'][nid[key]] = (x, H if st == 'Story1' else 0.0, z)
        return nid[key]
    for e, (nm, (kind, a, b)) in enumerate(lines.items(), 1):
        i, j = (node(a, 'Base'), node(b, 'Story1')) if kind == 'COLUMN' else (node(a, 'Story1'), node(b, 'Story1'))
        m['members'][e] = (i, j, lassign.get(nm)); lines[nm] = e
    m['supports'] = {node(*k): v for k, v in m['supports'].items()}
    for ld in m['loads'].values():
        ld['joint'] = [(node(*k), fx, fy, fz) for k, fx, fy, fz in ld['joint']]
        out = []
        for nm, w, ra, rb in ld['member_udl']:
            e = lines[nm]; i, j, _ = m['members'][e]
            Lm = sum((p - q2) ** 2 for p, q2 in zip(m['nodes'][i], m['nodes'][j])) ** 0.5
            out.append((e, w, ra * Lm, rb * Lm))
        ld['member_udl'] = out
    return m

# ---------------- SAP2000 .s2k -------------------------------------------------------------------------------
def write_s2k(m, path):
    mt = m['material']
    T = lambda name: f'\nTABLE:  "{name}"'
    L = ['File generated by frame_formats.py - UNTESTED in SAP2000', T('PROGRAM CONTROL'),
         '   ProgramName=SAP2000   Version=24.0.0   CurrUnits="KN, m, C"   SteelCode="AISC 360-16"', T('MATERIAL PROPERTIES 01 - GENERAL'),
         '   Material=STEEL   Type=Steel   SymType=Isotropic', T('MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES'),
         f'   Material=STEEL   UnitWeight={mt["density"]}   E1={_g(mt["E"])}   G12={_g(mt["G"])}   U12={mt["nu"]}   A1=1.17E-05',
         T('FRAME SECTION PROPERTIES 01 - GENERAL')]
    L += [f'   SectionName={s}   Material=STEEL   Shape=General   Area={_g(p["A"])}   TorsConst={_g(p["Ix"])}   I33={_g(p["Iz"])}   I22={_g(p["Iy"])}'
          for s, p in m['sections'].items()]
    L += [T('JOINT COORDINATES')] + [f'   Joint={n}   CoordSys=GLOBAL   CoordType=Cartesian   XorR={_g(x)}   Y={_g(z)}   Z={_g(y)}'
                                     for n, (x, y, z) in m['nodes'].items()]
    L += [T('CONNECTIVITY - FRAME')] + [f'   Frame={e}   JointI={i}   JointJ={j}' for e, (i, j, s) in m['members'].items()]
    L += [T('FRAME SECTION ASSIGNMENTS')] + [f'   Frame={e}   SectionType=General   AnalSect={s}   MatProp=Default' for e, (i, j, s) in m['members'].items()]
    L += [T('JOINT RESTRAINT ASSIGNMENTS')]
    for n, t in m['supports'].items():
        r = 'Yes' if t == 'FIXED' else 'No'
        L.append(f'   Joint={n}   U1=Yes   U2=Yes   U3=Yes   R1={r}   R2={r}   R3={r}')
    L += [T('LOAD PATTERN DEFINITIONS')] + [f'   LoadPat={c}   DesignType={ld["type"]}   SelfWtMult=0' for c, ld in m['loads'].items()]
    L += [T('JOINT LOADS - FORCE')]
    for c, ld in m['loads'].items():
        L += [f'   Joint={n}   LoadPat={c}   CoordSys=GLOBAL   F1={_g(fx)}   F2={_g(fz)}   F3={_g(fy)}   M1=0   M2=0   M3=0' for n, fx, fy, fz in ld['joint']]
    L += [T('FRAME LOADS - DISTRIBUTED')]
    for c, ld in m['loads'].items():
        L += [f'   Frame={e}   LoadPat={c}   CoordSys=GLOBAL   Type=Force   Dir=Gravity   DistType=AbsDist   AbsDistA={_g(a)}   AbsDistB={_g(b)}   FOverLA={_g(w)}   FOverLB={_g(w)}'
              for e, w, a, b in ld['member_udl']]
    L += [T('COMBINATION DEFINITIONS')]
    for cn, fac in m['combos'].items():
        L += [f'   ComboName="{cn}"   ComboType="Linear Add"   CaseName={k}   ScaleFactor={v}' for k, v in fac.items()]
    L += ['', 'END TABLE DATA']
    open(path, 'w').write('\n'.join(L) + '\n')

def parse_s2k(path):
    m = dict(title='', nodes={}, members={}, sections={}, material={}, supports={}, loads={}, combos={})
    table = None; buf = ''
    rows = []
    for ln in open(path):
        s = ln.rstrip('\n')
        if s.startswith('TABLE:'): table = re.findall(r'"([^"]*)"', s)[0]; continue
        if s.strip() == '' or table is None or s.startswith('END TABLE'): continue
        buf += ' ' + s.rstrip(' _')
        if s.rstrip().endswith('_'): continue           # SAP continuation char
        kv = dict((k, v.strip('"')) for k, v in re.findall(r'(\w+)=("[^"]*"|\S+)', buf)); buf = ''
        rows.append((table, kv))
    for t, kv in rows:
        f = lambda k: float(kv[k])
        if t == 'JOINT COORDINATES': m['nodes'][int(kv['Joint'])] = (f('XorR'), f('Z'), f('Y'))
        elif t == 'CONNECTIVITY - FRAME': m['members'][int(kv['Frame'])] = (int(kv['JointI']), int(kv['JointJ']), None)
        elif t.startswith('FRAME SECTION PROPERTIES'): m['sections'][kv['SectionName']] = dict(A=f('Area'), Ix=f('TorsConst'), Iz=f('I33'), Iy=f('I22'))
        elif t == 'FRAME SECTION ASSIGNMENTS': e = int(kv['Frame']); i, j, _ = m['members'][e]; m['members'][e] = (i, j, kv['AnalSect'])
        elif t == 'MATERIAL PROPERTIES 02 - BASIC MECHANICAL PROPERTIES': m['material'] = dict(E=f('E1'), G=f('G12'), nu=f('U12'), density=f('UnitWeight'))
        elif t == 'JOINT RESTRAINT ASSIGNMENTS': m['supports'][int(kv['Joint'])] = 'FIXED' if kv.get('R1') == 'Yes' else 'PINNED'
        elif t == 'LOAD PATTERN DEFINITIONS': m['loads'][kv['LoadPat']] = dict(type=kv['DesignType'], member_udl=[], joint=[])
        elif t == 'JOINT LOADS - FORCE': m['loads'][kv['LoadPat']]['joint'].append((int(kv['Joint']), f('F1'), f('F3'), f('F2')))
        elif t == 'FRAME LOADS - DISTRIBUTED': m['loads'][kv['LoadPat']]['member_udl'].append((int(kv['Frame']), f('FOverLA'), f('AbsDistA'), f('AbsDistB')))
        elif t == 'COMBINATION DEFINITIONS': m['combos'].setdefault(kv['ComboName'], {})[kv['CaseName']] = f('ScaleFactor')
    return m

# ---------------- Pynite bridge (re-analyse a parsed model) ----------------------------------------------------
def analyse(m):
    from Pynite import FEModel3D
    fe = FEModel3D(); mt = m['material']
    fe.add_material('Steel', mt['E'], mt.get('G', mt['E'] / 2.6), mt['nu'], mt['density'])
    for s, p in m['sections'].items(): fe.add_section(s, A=p['A'], Iy=p['Iy'], Iz=p['Iz'], J=p['Ix'])
    for n, (x, y, z) in m['nodes'].items(): fe.add_node(str(n), x, y, z)
    for e, (i, j, s) in m['members'].items(): fe.add_member(str(e), str(i), str(j), 'Steel', s)
    for n, t in m['supports'].items(): fe.def_support(str(n), True, True, True, t == 'FIXED', t == 'FIXED', t == 'FIXED')
    for c, ld in m['loads'].items():
        for e, w, a, b in ld['member_udl']: fe.add_member_dist_load(str(e), 'Fy', -w, -w, x1=a, x2=b, case=c)
        for n, fx, fy, fz in ld['joint']:
            for d, v in (('FX', fx), ('FY', fy), ('FZ', fz)):
                if v: fe.add_node_load(str(n), d, v, case=c)
    for cn, fac in m['combos'].items(): fe.add_load_combo(cn, fac)
    fe.analyze()
    out = {}
    for cn in m['combos']:
        out[cn] = dict(sumRy=round(sum(fe.nodes[str(n)].RxnFY[cn] for n in m['supports']), 3),
                       sumRx=round(sum(fe.nodes[str(n)].RxnFX[cn] for n in m['supports']), 3),
                       max_beam_Mz=round(max(max(abs(mb.max_moment('Mz', cn)), abs(mb.min_moment('Mz', cn))) for mb in fe.members.values()), 3))
    return out
