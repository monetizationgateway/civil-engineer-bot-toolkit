#!/usr/bin/env python3
"""us_code_checks.py - simple US code-check helpers (IRC / IBC / ASCE 7 / NDS / ACI 318 / AISC).

SCREENING TOOL, NOT A CODE REVIEW. Every function returns rows {check, status, value, limit, ref, note}
with status PASS / FAIL / WARN / INFO. Limits are for the model-code edition named in `ref` (IRC/IBC 2021 unless stated);
the edition ADOPTED LOCALLY (and local amendments) governs - always confirm with the authority having jurisdiction.
Values marked verify=True were not checked against the printed code by the author of this toolkit (typed from published
summaries / memory). IRC egress (R310.2.1), stair (R311.7.5, R311.7.1/2), guard (R312.1.2) values WERE cross-checked against
2021 IRC summaries on 7 Dec 2026. Results must be reviewed by a licensed architect or engineer.

Units: inches, feet, square feet, psf, psi, kips unless a name says otherwise.
"""
import math

def row(check, status, value, limit, ref, note='', verify=False):
    return dict(check=check, status=status, value=value, limit=limit, ref=ref, note=note + (' [limit not cross-checked]' if verify else ''))

def parse_ftin(s):
    """\"12'-6 1/2\\\"\" / \"12' 6\\\"\" / \"6\\\"\" / \"12'\" / \"150.5\" (inches) -> inches (float)."""
    s = str(s).strip().replace('"', ' ').replace('\u2033', ' ').replace('\u2032', "'").replace('-', ' ')
    ft = 0.0
    if "'" in s:
        a, s = s.split("'", 1); ft = float(a)
    inch = 0.0
    for tok in s.split():
        if '/' in tok:
            n, d = tok.split('/'); inch += float(n) / float(d)
        else:
            inch += float(tok)
    return ft * 12 + inch

# ------------------------------------------------------------------------------------------------ IRC
def irc_stair(total_rise_in, tread_in=10.0, width_in=36.0, headroom_in=80.0, riser_variation_in=0.0):
    """IRC R311.7: riser <= 7 3/4, tread >= 10, width >= 36, headroom >= 6'8", one flight <= 151 in, variation <= 3/8."""
    n = math.ceil(total_rise_in / 7.75 - 1e-9); riser = total_rise_in / n
    out = [row('stair riser height (equal risers)', 'PASS' if riser <= 7.75 else 'FAIL', round(riser, 3), '<= 7.75 in', 'IRC R311.7.5.1',
               f'{n} risers, {n - 1} treads, run {(n - 1) * tread_in / 12:.2f} ft'),
           row('stair tread depth', 'PASS' if tread_in >= 10 else 'FAIL', tread_in, '>= 10 in', 'IRC R311.7.5.2'),
           row('stair width', 'PASS' if width_in >= 36 else 'FAIL', width_in, '>= 36 in', 'IRC R311.7.1'),
           row('stair headroom', 'PASS' if headroom_in >= 80 else 'FAIL', headroom_in, '>= 80 in (6 ft 8 in)', 'IRC R311.7.2'),
           row('rise of one flight', 'PASS' if total_rise_in <= 151 else 'FAIL', total_rise_in, '<= 151 in', 'IRC R311.7.3', 'landing needed above this'),
           row('riser/tread variation in a flight', 'PASS' if riser_variation_in <= 0.375 else 'FAIL', riser_variation_in, '<= 3/8 in', 'IRC R311.7.5')]
    return out

def stair_layout(floor_to_floor_in, tread_in=10.0, max_riser=7.75):
    n = math.ceil(floor_to_floor_in / max_riser - 1e-9)
    return dict(risers=n, treads=n - 1, riser_in=floor_to_floor_in / n, run_in=(n - 1) * tread_in, run_ft=(n - 1) * tread_in / 12)

def irc_egress_window(net_w_in, net_h_in, sill_in, grade_floor=True):
    """IRC R310.2.1-3: net clear opening >= 5.7 sf (5.0 sf at grade floor), height >= 24 in, width >= 20 in, sill <= 44 in."""
    area = net_w_in * net_h_in / 144.0; need = 5.0 if grade_floor else 5.7
    return [row('egress net clear area', 'PASS' if area >= need else 'FAIL', round(area, 2), f'>= {need} sf', 'IRC R310.2.1'),
            row('egress net clear height', 'PASS' if net_h_in >= 24 else 'FAIL', round(net_h_in, 1), '>= 24 in', 'IRC R310.2.2'),
            row('egress net clear width', 'PASS' if net_w_in >= 20 else 'FAIL', round(net_w_in, 1), '>= 20 in', 'IRC R310.2.2'),
            row('egress sill height', 'PASS' if sill_in <= 44 else 'FAIL', sill_in, '<= 44 in', 'IRC R310.2.3')]

def irc_habitable_room(name, area_sf, min_dim_ft, kind='habitable'):
    """IRC R304 (2021): habitable rooms >= 70 sf (kitchens excepted), horizontal dimension >= 7 ft (kitchens excepted)."""
    if kind == 'kitchen':
        return [row(f'{name} area', 'INFO', round(area_sf, 1), 'no minimum for kitchens', 'IRC R304.1')]
    return [row(f'{name} area', 'PASS' if area_sf >= 70 else 'FAIL', round(area_sf, 1), '>= 70 sf', 'IRC R304.1'),
            row(f'{name} least dimension', 'PASS' if min_dim_ft >= 7 else 'FAIL', round(min_dim_ft, 2), '>= 7 ft', 'IRC R304.2')]

def irc_one_room_120(areas):
    """Older editions (IRC 2009/2012 R304.1) required one room >= 120 sf; later IRC editions dropped it. Reported as INFO."""
    m = max(areas) if areas else 0
    return row('largest habitable room', 'PASS' if m >= 120 else 'WARN', round(m, 1), '>= 120 sf (older IRC editions / some local codes)', 'IRC 2009-2012 R304.1', verify=True)

def irc_ceiling_height(name, height_ft, kind='habitable'):
    """IRC R305.1: habitable space, hallways, bathrooms, toilet and laundry rooms >= 7 ft (basements 6 ft 8 in)."""
    lim = 6 + 8 / 12 if kind == 'basement' else 7.0
    return row(f'{name} ceiling height', 'PASS' if height_ft >= lim - 1e-9 else 'FAIL', round(height_ft, 2), f'>= {lim:.2f} ft', 'IRC R305.1', 'exceptions exist (beams, sloped ceilings, fixtures)')

def irc_hall(width_in):
    return row('hallway width', 'PASS' if width_in >= 36 else 'FAIL', width_in, '>= 36 in', 'IRC R311.6')

def irc_exit_door(clear_w_in, h_in=80):
    """IRC R311.2: at least one egress door per dwelling, 32 in clear width (door open 90 deg), 78 in clear height."""
    return [row('egress door clear width', 'PASS' if clear_w_in >= 32 else 'FAIL', clear_w_in, '>= 32 in', 'IRC R311.2'),
            row('egress door height', 'PASS' if h_in >= 78 else 'FAIL', h_in, '>= 78 in', 'IRC R311.2')]

def irc_guard(height_in, drop_in, opening_in=4.0, on_stair=False):
    """IRC R312.1: guard where drop > 30 in; height >= 36 in (34 in on stairs); openings must not pass a 4 in sphere (4 3/8 on stair sides)."""
    if drop_in <= 30: return [row('guard required', 'INFO', drop_in, 'guard needed where drop > 30 in', 'IRC R312.1.1')]
    lim = 34 if on_stair else 36
    return [row('guard height', 'PASS' if height_in >= lim else 'FAIL', height_in, f'>= {lim} in', 'IRC R312.1.2'),
            row('guard opening', 'PASS' if opening_in < (4.375 if on_stair else 4.0) else 'FAIL', opening_in, '4 in sphere must not pass', 'IRC R312.1.3')]

def irc_light_vent(name, floor_sf, glazing_sf, openable_sf):
    """IRC R303.1/R303.3: natural light >= 8 % of floor area, ventilation >= 4 % (or mechanical)."""
    return [row(f'{name} glazing', 'PASS' if glazing_sf >= 0.08 * floor_sf else 'FAIL', round(glazing_sf, 1), f'>= {0.08 * floor_sf:.1f} sf (8 %)', 'IRC R303.1'),
            row(f'{name} openable area', 'PASS' if openable_sf >= 0.04 * floor_sf else 'WARN', round(openable_sf, 1), f'>= {0.04 * floor_sf:.1f} sf (4 %)', 'IRC R303.1', 'mechanical ventilation may substitute')]

def irc_fire_separation(distance_ft, opening_pct=0.0, sprinklered=False):
    """IRC R302.1 (Table R302.1(1)/(2)): exterior walls < 5 ft from lot line need 1-hr rating; no openings < 3 ft; 25 % max 3-5 ft (sprinklered table)."""
    out = [row('exterior wall rating', 'INFO', distance_ft, '1-hr rated wall if fire separation distance < 5 ft', 'IRC R302.1', verify=True)]
    if distance_ft < 3: out.append(row('openings in wall', 'FAIL' if opening_pct > 0 else 'PASS', opening_pct, 'not permitted < 3 ft', 'IRC R302.1', verify=True))
    elif distance_ft < 5: out.append(row('openings in wall', 'PASS' if opening_pct <= 25 else 'FAIL', opening_pct, '<= 25 % between 3 and 5 ft', 'IRC R302.1', verify=True))
    return out

def irc_dwelling_separation(kind, sprinklered=False):
    """Two-family (R302.3) and townhouse (R302.2) separation. Townhouse: 1-hr with NFPA 13D sprinklers, else 2-hr (R302.2). Two-family: 1-hr (R302.3)."""
    if kind == 'townhouse':
        return row('townhouse common wall', 'INFO', '1-hr' if sprinklered else '2-hr', 'rating of common wall', 'IRC R302.2', 'two 1-hr walls or one 2-hr wall; sprinklered 13D reduces to 1-hr', verify=True)
    return row('duplex dwelling-unit separation', 'INFO', '1-hr', 'fire-resistance rating of separation', 'IRC R302.3', verify=True)

def irc_garage_separation():
    return [row('garage / dwelling wall', 'INFO', '1/2 in gypsum on garage side', 'minimum', 'IRC R302.6 Table', verify=True),
            row('garage ceiling under habitable room', 'INFO', '5/8 in Type X', 'minimum', 'IRC R302.6 Table', verify=True),
            row('door garage to dwelling', 'INFO', "1 3/8 in solid wood / 20-min rated, no sleeping room opening", 'minimum', 'IRC R302.5.1', verify=True)]

# ------------------------------------------------------------------------------------------------ IBC / accessibility (multifamily)
def ibc_multifamily(occupant_load=20, has_elevator=False, units=4, stories=2):
    """Short list of IBC / accessibility items to check on an R-2 building. Informational (INFO) rows with the limits to verify."""
    rows = [row('corridor width', 'INFO', None, '>= 44 in (36 in if occupant load < 50 and in dwelling units)', 'IBC 1020.2', verify=True),
            row('stair riser/tread (IBC)', 'INFO', None, 'riser <= 7 in, tread >= 11 in; width >= 44 in (36 in if load < 50)', 'IBC 1011.5, 1011.2', verify=True),
            row('guard height (IBC)', 'INFO', None, '>= 42 in (36 in within dwelling units)', 'IBC 1015.3', verify=True),
            row('ceiling height (IBC)', 'INFO', None, '>= 7 ft 6 in habitable, 7 ft corridors', 'IBC 1208.2', verify=True),
            row('dwelling unit separation', 'INFO', '1-hr (1/2-hr in some sprinklered construction types)', 'fire partitions / floor-ceiling', 'IBC 420, 708, 711', verify=True),
            row('sprinklers', 'INFO', None, 'NFPA 13R/13 typically required for R-2', 'IBC 903.2.8', verify=True)]
    covered = 'all units' if has_elevator else 'all ground-floor units'
    rows.append(row('Fair Housing Act covered units', 'INFO' if units < 4 else 'WARN', covered if units >= 4 else 'none (fewer than 4 units)',
                    'buildings with 4+ units: elevator building -> all units; no elevator -> ground-floor units', 'FHA design requirements / IBC 1107', verify=True))
    rows.append(row('FHA basics', 'INFO', None, "accessible entrance & route; 32 in clear doors; light switches/outlets/thermostats 15-48 in AFF; "
                    "reinforced bathroom walls for grab bars; usable kitchens and bathrooms (maneuvering space)", 'FHA 7 requirements / ANSI A117.1 Type B', verify=True))
    return rows

# ------------------------------------------------------------------------------------------------ ASCE 7
LIVE_PSF = {'dwelling rooms': 40, 'sleeping rooms': 30, 'uninhabitable attic no storage': 10, 'uninhabitable attic storage': 20,
            'habitable attic': 30, 'balcony/deck': 60, 'stairs': 40, 'corridor first floor': 100, 'corridor above first floor': 80,
            'garage passenger vehicles': 40, 'office': 50, 'retail first floor': 100, 'roof ordinary flat': 20, 'residential multifamily rooms': 40}
LIVE_REF = ('ASCE 7-16/22 Table 4.3-1 and IRC Table R301.5: dwellings 40 psf (sleeping rooms 30), decks and balconies 60 psf (IRC) , '
            'stairs 40 psf, roof 20 psf. Corridor and retail values typed from memory: verify.')

def wind_qz(V_mph, z_ft=15.0, exposure='B', Kzt=1.0, Kd=0.85, Ke=1.0):
    """ASCE 7-16/22 velocity pressure qz = 0.00256 Kz Kzt Kd Ke V^2 (psf). Kz = 2.01 (max(z,15)/zg)^(2/alpha) (z >= 15 ft);
    exposure constants (alpha, zg): B 7.0/1200 ft, C 9.5/900 ft, D 11.5/700 ft. Kd 0.85 buildings (MWFRS). Verified: B at 15 ft = 0.57."""
    alpha, zg = {'B': (7.0, 1200.0), 'C': (9.5, 900.0), 'D': (11.5, 700.0)}[exposure]
    Kz = 2.01 * (max(z_ft, 15.0) / zg) ** (2.0 / alpha)
    return dict(Kz=round(Kz, 3), qz_psf=round(0.00256 * Kz * Kzt * Kd * Ke * V_mph ** 2, 2), ref='ASCE 7-16 Eq. 26.10-1 / 26.10-1 Kz')

def snow_flat_roof(pg_psf, Ce=1.0, Ct=1.0, Is=1.0):
    """ASCE 7 Eq. 7.3-1: pf = 0.7 Ce Ct Is pg (flat roof; sloped roofs multiply by slope factor Cs; minimum values apply)."""
    return dict(pf_psf=round(0.7 * Ce * Ct * Is * pg_psf, 2), ref='ASCE 7-16 Eq. 7.3-1')

def asd_combinations(D=0, L=0, Lr=0, S=0, W=0, E=0):
    """ASCE 7-16 2.4.1 basic ASD combinations (kinds of load in consistent units). Returns {name: value} and the governing name."""
    c = {'D': D, 'D+L': D + L, 'D+(Lr|S)': D + max(Lr, S), 'D+0.75L+0.75(Lr|S)': D + 0.75 * L + 0.75 * max(Lr, S),
         'D+0.6W': D + 0.6 * W, 'D+0.75L+0.75(0.6W)+0.75(Lr|S)': D + 0.75 * L + 0.75 * 0.6 * W + 0.75 * max(Lr, S),
         '0.6D+0.6W': 0.6 * D + 0.6 * W, 'D+0.7E': D + 0.7 * E}
    g = max(c, key=lambda k: abs(c[k])); return dict(combos={k: round(v, 3) for k, v in c.items()}, governing=g)

def lrfd_combinations(D=0, L=0, Lr=0, S=0, W=0, E=0):
    """ASCE 7-16 2.3.1 basic LRFD combinations."""
    c = {'1.4D': 1.4 * D, '1.2D+1.6L+0.5(Lr|S)': 1.2 * D + 1.6 * L + 0.5 * max(Lr, S), '1.2D+1.6(Lr|S)+L': 1.2 * D + 1.6 * max(Lr, S) + L,
         '1.2D+W+L+0.5(Lr|S)': 1.2 * D + W + L + 0.5 * max(Lr, S), '0.9D+W': 0.9 * D + W, '1.2D+E+L+0.2S': 1.2 * D + E + L + 0.2 * S}
    g = max(c, key=lambda k: abs(c[k])); return dict(combos={k: round(v, 3) for k, v in c.items()}, governing=g)

# ------------------------------------------------------------------------------------------------ NDS (sawn lumber, ASD)
# Dimension lumber actual sizes (in): nominal -> (b, d)
LUMBER = {'2x4': (1.5, 3.5), '2x6': (1.5, 5.5), '2x8': (1.5, 7.25), '2x10': (1.5, 9.25), '2x12': (1.5, 11.25)}
CF_FB = {'2x4': 1.5, '2x6': 1.3, '2x8': 1.2, '2x10': 1.1, '2x12': 1.0}      # NDS Supp. Table 4A size factors for No.2 dimension lumber
# Reference design values (psi) NDS Supplement Table 4A - TYPED FROM MEMORY, verify against the printed table / AWC span tables.
SPECIES = {'DF-L No.2': dict(Fb=900, Fv=180, E=1.6e6, Fc_perp=625), 'Hem-Fir No.2': dict(Fb=850, Fv=150, E=1.3e6, Fc_perp=405),
           'SPF No.2': dict(Fb=875, Fv=135, E=1.4e6, Fc_perp=425)}

def nds_beam(span_ft, spacing_in, dead_psf, live_psf, size='2x10', species='DF-L No.2', plies=1, repetitive=True, CD=1.0,
             defl_live=360, defl_total=240, bearing_in=1.5, vals=None):
    """Simple-span sawn lumber member (joist, rafter, header) under uniform load. ASD: fb <= Fb' = Fb CD CF Cr, fv <= Fv CD,
    deflection from E (no creep factor beyond the total-load limit). CD: 1.0 floors (10-yr), 1.15 snow, 1.25 roof construction.
    Cr 1.15 (repetitive, spacing <= 24 in, >= 3 members). Rafters: span is the HORIZONTAL projection; uniform loads in psf on that projection.
    Not included: lateral stability (assumes full-length sheathing bracing), notches/holes, wet service, temperature, point loads."""
    v = dict(SPECIES[species]); v.update(vals or {})
    b0, d = LUMBER[size]; b = b0 * plies
    A = b * d; S = b * d * d / 6.0; I = b * d ** 3 / 12.0
    w_d = dead_psf * spacing_in / 12.0 if plies == 1 or repetitive else dead_psf * spacing_in / 12.0   # plf (spacing = tributary width in)
    w_l = live_psf * spacing_in / 12.0; w = w_d + w_l; L = span_ft * 12.0
    M = w / 12.0 * L ** 2 / 8.0; V = w / 12.0 * L / 2.0
    Cr = 1.15 if (repetitive and spacing_in <= 24 and plies == 1) else 1.0
    Fb_a = v['Fb'] * CD * CF_FB[size] * Cr; Fv_a = v['Fv'] * CD
    fb = M / S; fv = 1.5 * V / A
    dl = 5 * (w_l / 12.0) * L ** 4 / (384 * v['E'] * I); dt = 5 * (w / 12.0) * L ** 4 / (384 * v['E'] * I)
    brg = V / (b * bearing_in)
    rows = [row('bending', 'PASS' if fb <= Fb_a else 'FAIL', round(fb), f"<= {Fb_a:.0f} psi (Fb {v['Fb']} x CD {CD} x CF {CF_FB[size]} x Cr {Cr})", 'NDS 4.3'),
            row('shear', 'PASS' if fv <= Fv_a else 'FAIL', round(fv, 1), f'<= {Fv_a:.0f} psi', 'NDS 3.4 (V at support, conservative)'),
            row('live-load deflection', 'PASS' if dl <= L / defl_live else 'FAIL', round(dl, 3), f'<= L/{defl_live} = {L / defl_live:.3f} in', 'IRC Table R301.7'),
            row('total-load deflection', 'PASS' if dt <= L / defl_total else 'FAIL', round(dt, 3), f'<= L/{defl_total} = {L / defl_total:.3f} in', 'IRC Table R301.7'),
            row('bearing perpendicular to grain', 'PASS' if brg <= v['Fc_perp'] else 'FAIL', round(brg), f"<= {v['Fc_perp']} psi at {bearing_in} in bearing", 'NDS 3.10')]
    return dict(rows=rows, ok=all(r['status'] == 'PASS' for r in rows), section=dict(A=A, S=S, I=I), reaction_lb=round(V), values=v)

def nds_max_span(spacing_in, dead_psf, live_psf, size='2x10', species='DF-L No.2', step_in=1.0, **kw):
    """Largest span (ft, to nearest inch) that passes nds_beam()."""
    ok = 0.0
    for i in range(24, 40 * 12, int(step_in)):
        if nds_beam(i / 12.0, spacing_in, dead_psf, live_psf, size, species, **kw)['ok']: ok = i / 12.0
        else: break
    return ok

# ------------------------------------------------------------------------------------------------ AISC (LRFD, rolled W)
W_SHAPES = {  # name: (d in, tw in, Ix in4, Zx in3, weight plf) - typed from the AISC Manual shape table; verify (Sx = Ix/(d/2) consistency checked)
    'W8x18': (8.14, 0.230, 61.9, 17.0, 18), 'W10x22': (10.2, 0.240, 118, 26.0, 22), 'W12x26': (12.2, 0.230, 204, 37.2, 26),
    'W14x30': (13.8, 0.270, 291, 47.3, 30), 'W16x31': (15.9, 0.275, 375, 54.0, 31), 'W18x35': (17.7, 0.300, 510, 66.5, 35),
    'W21x44': (20.7, 0.350, 843, 95.4, 44)}

def aisc_beam(shape, span_ft, dead_klf, live_klf, Fy=50.0, E=29000.0, defl_live=360, braced=True):
    """LRFD simple beam: wu = 1.2D + 1.6L (+ self-weight added to D); phi_b Mn = 0.9 Fy Zx (assumes COMPACT section and Lb <= Lp, i.e.
    continuously braced top flange - reported as an assumption); phi_v Vn = 1.0 x 0.6 Fy d tw (rolled I-shapes, h/tw <= 2.24 sqrt(E/Fy));
    live-load deflection 5wL^4/384EI. Not included: LTB when unbraced, web crippling, connections, local buckling check."""
    d, tw, Ix, Zx, wt = W_SHAPES[shape]
    wD = dead_klf + wt / 1000.0; wu = 1.2 * wD + 1.6 * live_klf
    Mu = wu * span_ft ** 2 / 8.0 * 12.0; Vu = wu * span_ft / 2.0
    phiM = 0.9 * Fy * Zx; phiV = 1.0 * 0.6 * Fy * d * tw
    dl = 5 * (live_klf / 12.0) * (span_ft * 12) ** 4 / (384 * E * Ix); lim = span_ft * 12 / defl_live
    rows = [row('flexure', 'PASS' if Mu <= phiM else 'FAIL', round(Mu), f'<= phiMn {phiM:.0f} kip-in', 'AISC 360-16 F2', 'ASSUMES compact section and full lateral bracing' if braced else ''),
            row('shear', 'PASS' if Vu <= phiV else 'FAIL', round(Vu, 1), f'<= phiVn {phiV:.1f} kips', 'AISC 360-16 G2.1'),
            row('live deflection', 'PASS' if dl <= lim else 'FAIL', round(dl, 3), f'<= L/{defl_live} = {lim:.3f} in', 'IBC Table 1604.3')]
    return dict(rows=rows, ok=all(r['status'] == 'PASS' for r in rows), wu_klf=round(wu, 3))

def aisc_pick(span_ft, dead_klf, live_klf, **kw):
    for s in sorted(W_SHAPES, key=lambda k: W_SHAPES[k][4]):
        if aisc_beam(s, span_ft, dead_klf, live_klf, **kw)['ok']: return s
    return None

# ------------------------------------------------------------------------------------------------ ACI 318
REBAR = {3: (0.375, 0.11, 0.376), 4: (0.500, 0.20, 0.668), 5: (0.625, 0.31, 1.043), 6: (0.750, 0.44, 1.502), 7: (0.875, 0.60, 2.044),
         8: (1.000, 0.79, 2.670), 9: (1.128, 1.00, 3.400), 10: (1.270, 1.27, 4.303), 11: (1.410, 1.56, 5.313)}   # bar no: (dia in, area in2, lb/ft) ASTM A615

def aci_beam_flexure(b_in, d_in, fc_psi, fy_psi, Mu_kipft):
    """Singly reinforced rectangular beam (ACI 318-19): As from Mu with phi = 0.9; checks tension-controlled (c/d <= 0.375) and As,min.
    As,min = max(3 sqrt(f'c)/fy, 200/fy) b d (9.6.1.2). Beta1 = 0.85 for f'c <= 4000 psi (-0.05 per 1000 psi, min 0.65)."""
    Mu = Mu_kipft * 12000.0; phi = 0.9
    # Mu = phi As fy (d - a/2), a = As fy / (0.85 fc b)  -> quadratic in As
    A = phi * fy_psi ** 2 / (2 * 0.85 * fc_psi * b_in); B = -phi * fy_psi * d_in
    disc = B * B - 4 * A * Mu
    if disc < 0: return dict(ok=False, note='section too small for singly reinforced design')
    As = (-B - math.sqrt(disc)) / (2 * A)
    a = As * fy_psi / (0.85 * fc_psi * b_in); beta1 = max(0.65, 0.85 - 0.05 * max(0, fc_psi - 4000) / 1000.0); c = a / beta1
    Asmin = max(3 * math.sqrt(fc_psi) / fy_psi, 200.0 / fy_psi) * b_in * d_in
    return dict(ok=c / d_in <= 0.375, As_req_in2=round(As, 3), As_min_in2=round(Asmin, 3), As_use_in2=round(max(As, Asmin), 3), c_over_d=round(c / d_in, 3),
                ref='ACI 318-19 22.2, 9.3.3.1, 9.6.1.2')

def aci_bars(As_in2, bar=5):
    n = math.ceil(As_in2 / REBAR[bar][1] - 1e-9); return dict(bar=f'#{bar}', n=n, provided_in2=round(n * REBAR[bar][1], 3))

def aci_dev_length_in(bar, fy_psi=60000, fc_psi=4000, psi_t=1.0, psi_e=1.0, lam=1.0):
    """ACI 318-19 25.4.2.3 simplified tension development length: ld = fy psi_t psi_e / (25 lam sqrt(fc)) db (#6 and smaller), /20 for #7 and larger; min 12 in."""
    db = REBAR[bar][0]; k = 25.0 if bar <= 6 else 20.0
    return round(max(12.0, fy_psi * psi_t * psi_e / (k * lam * math.sqrt(fc_psi)) * db), 1)

def footing_size(P_kips, q_allow_psf):
    """Square spread footing side (ft) for service load P on allowable bearing q (self-weight not included)."""
    return round(math.sqrt(P_kips * 1000.0 / q_allow_psf), 2)

def summarize(rows):
    c = {}
    for r in rows: c[r['status']] = c.get(r['status'], 0) + 1
    return c

if __name__ == '__main__':
    import json
    print(json.dumps(dict(stair=irc_stair(120), egress=irc_egress_window(28, 46, 36), wind=wind_qz(115, 20, 'C'),
                          joist=nds_beam(14, 16, 10, 40, '2x10')['rows']), indent=1))
