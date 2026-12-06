#!/usr/bin/env python3
"""dewats_sizing.py - DEWATS sizing (settler/septic tank, ABR, AF, HPGF) after the BORDA method.

SOURCES (formulas are transcribed cell by cell; cell names are given in comments)
  [S98]  Sasse, L. (1998) DEWATS - Decentralised Wastewater Treatment in Developing Countries.
         BORDA, Bremen. Ch. 13 "Computer spread sheets": Tab. 23 septic tank, Tab. 25 anaerobic
         filter, Tab. 26 baffled septic tank (ABR), Tab. 28 horizontal gravel filter.
         (PDF via the SuSanA library, resource 1933 - download it yourself; it is not redistributed here)
  [G09]  Gutterer, Sasse, Panzerbieter, Reckerzuegel (2009) DEWATS and Sanitation in Developing
         Countries - A Practical Guide. BORDA/WEDC. Section 10.2 (same spreadsheets, revised).
  [MADE] "Anaerobic Baffled Reactor (ABR) / Anaerobic Filter design considerations", MADE manual,
         Gates Open Research posters 197545 / 197555 - quotes the [G09] ABR formulas cleanly.
  [SuSanA note] BORDA no longer recommends the 2 m/h ABR up-flow limit of [S98]; the current
         BORDA limit is max 1.0 m/h. Tilley et al. (2014) Compendium: < 0.6 m/h.
Anything not from those sources is marked ASSUMPTION.

Units: flow m3/d, concentrations mg/l, temperature degC, lengths m, HRT hours (HPGF: days).

CLI
  python dewats_sizing.py --flow 10.0 --peak-hours 10 --cod 1000 --bod 500 --temp 25 \
      --desludge-months 24 [--drawn drawn.json] [--xlsx out.xlsx] [--json out.json]
"""
import argparse, json, math

# ---------------------------------------------------------------- curves from [S98]/[G09]
def settler_cod_removal(ss_cod, hrt_h):
    """[S98] Tab.23 H5 / Tab.26 K5 / Tab.25 J5 (Fig. 68): COD removal in settlers.
    0.6 = 'factor found by experience' (Sasse)."""
    h = hrt_h
    if h < 1: f = h * 0.3
    elif h < 3: f = (h - 1) * 0.1 / 2 + 0.3
    elif h < 30: f = (h - 3) * 0.15 / 27 + 0.4
    else: f = 0.55
    return ss_cod / 0.6 * f

def bod_cod_factor(cod_rem):
    """[S98] Fig. 65 (Tab.23 J6, Tab.25 L5): ratio BOD removal / COD removal."""
    r = cod_rem
    if r < 0.5: return 1.06
    if r < 0.75: return (r - 0.5) * 0.065 / 0.25 + 1.06
    if r < 0.85: return 1.125 - (r - 0.75) * 0.1 / 0.1
    return 1.025

def sludge_rate(months):
    """[S98] Fig. 67 (Tab.23 H12, Tab.25 J17, Tab.26 F17): l sludge per g BOD removed,
    reduced for compaction during storage."""
    m = months
    if m < 36: f = 1 - m * 0.014
    elif m < 120: f = 0.5 - (m - 36) * 0.002
    else: f = 1 / 3
    return 0.005 * f

# ABR factors - [S98] Tab.26 cells E11..H11 and [G09]/[MADE] H11, J11
def abr_f_overload(bod_load):          # [S98] E11 (Fig. 77), BOD load kg/m3.d
    return 1.0 if bod_load < 6 else max(0.0, 1 - (bod_load - 6) * 0.28 / 14)

def abr_f_strength(bod_in):            # [S98] F11 (Fig. 78)
    c = bod_in
    if c < 150: return c * 0.37 / 150 + 0.4
    if c < 300: return (c - 150) * 0.1 / 150 + 0.77
    if c < 500: return (c - 300) * 0.08 / 200 + 0.87
    if c < 1000: return (c - 500) * 0.1 / 500 + 0.95
    if c < 3000: return (c - 1000) * 0.1 / 2000 + 1.05
    return 1.15

def abr_f_temp(t):                     # [S98] G11 (Fig. 78b)
    if t < 15: return (t - 10) * 0.25 / 5 + 0.55
    if t < 20: return (t - 15) * 0.11 / 5 + 0.8
    if t < 25: return (t - 20) * 0.09 / 5 + 0.91
    if t < 30: return (t - 25) * 0.05 / 5 + 1
    return (t - 30) * 0.03 / 5 + 1.05

def abr_f_hrt(hrt_h):                  # [G09]/[MADE] H11 (Fig. 76): theoretical COD removal vs HRT
    h = hrt_h
    if h < 5: return h * 0.51 / 5
    if h < 10: return (h - 5) * 0.21 / 5 + 0.51
    if h < 20: return (h - 10) * 0.13 / 10 + 0.82
    return 0.95

# AF factors - [S98] Tab.25 F11..I11
def af_f_temp(t):                      # F11 (Fig. 72)
    if t < 20: return (t - 10) * 0.39 / 20 + 0.47
    if t < 25: return (t - 20) * 0.14 / 5 + 0.86
    if t < 30: return (t - 25) * 0.08 / 5 + 1
    return 1.1

def af_f_strength(cod_in):             # G11 (Fig. 73)
    if cod_in < 2000: return cod_in * 0.17 / 2000 + 0.87
    if cod_in < 3000: return (cod_in - 2000) * 0.02 / 1000 + 1.04
    return 1.06

def af_f_surface(s):                   # H11 (Fig. 74), specific surface m2/m3
    if s < 100: return (s - 50) * 0.1 / 50 + 0.9
    if s < 200: return (s - 100) * 0.06 / 100 + 1
    return 1.06

def af_f_hrt(h):                       # I11 (Fig. 71) as printed in [S98]/[MADE]
    if h < 12: return h * 0.16 / 12 + 0.44
    if h < 24: return (h - 12) * 0.07 / 12 + 0.6
    if h < 33: return (h - 24) * 0.03 / 9 + 0.67
    if h < 100: return (h - 33) * 0.09 / 67 + 0.7
    return 0.78

# HPGF - [S98] Tab.28
def hgf_hrt_factor(bod_rem):           # J5 (Fig. 84)
    f = bod_rem
    if f < 0.4: return f * 0.22 / 0.4
    if f < 0.75: return (f - 0.4) * 0.31 / 0.35 + 0.22
    if f < 0.8: return (f - 0.75) * 0.095 / 0.05 + 0.605
    if f < 0.85: return (f - 0.8) * 0.125 / 0.05 + 0.7
    if f < 0.9: return (f - 0.85) * 0.175 / 0.05 + 0.825
    return (f - 0.9) * 0.30 / 0.05 + 1.0

def hgf_hrt_days_90(t):                # K5 temperature part (Fig. 83): HRT days for 90 % BOD removal
    if t < 15: return 82 - (t - 10) * 37 / 5
    if t < 20: return 45 - (t - 15) * 31 / 5
    if t < 25: return 24 - (t - 20) * 11 / 5
    if t < 30: return 13 - (t - 25) * 6 / 5
    return 7

# ---------------------------------------------------------------- unit designs
def design(p):
    Q = p['flow']; qpk = Q / p['peak_hours']                       # [S98] C5 = A5/B5 (m3/h)
    COD, BOD, T, M, ss = p['cod'], p['bod'], p['temp'], p['desludge_months'], p['ss_cod']
    out = {'inputs': dict(p), 'q_peak_m3h': qpk}
    sr = sludge_rate(M)

    # --- 1. settler in front of the ABR (ABR spreadsheet, [S98] Tab.26 / [G09] Tab.28) ---
    h_s = p['settler_hrt_h']
    k5 = settler_cod_removal(ss, h_s); a12 = bod_cod_factor(k5)
    a11 = k5 * a12; cod1 = COD * (1 - k5); bod1 = BOD * (1 - a11)
    # G17 (volume part): sludge for M months + liquid for HRT at peak flow, sludge <= half volume
    v_sl = sr * (BOD - bod1) / 1000 * 30 * M * Q
    v_settler = max(v_sl + h_s * qpk, 2 * h_s * qpk)
    out['settler'] = dict(hrt_h=h_s, cod_removal=k5, bod_removal=a11, cod_out=cod1, bod_out=bod1,
                          sludge_l_per_g_bod=sr, sludge_m3=v_sl, liquid_m3=h_s * qpk, required_volume_m3=v_settler,
                          note="[S98] Tab.26 settler: required volume = max(sludge + HRT*Qpeak, 2*HRT*Qpeak)")
    # same tank as a stand-alone septic tank ([S98] Tab.23) with a longer HRT, for reference
    h_st = p['septic_hrt_h']
    h5 = settler_cod_removal(ss, h_st); bod_st = (1 - h5 * bod_cod_factor(h5)) * BOD
    v_st = max(sr * (BOD - bod_st) / 1000 * M * 30 * Q + qpk * h_st, 2 * Q * h_st / 24)
    out['septic_tank_reference'] = dict(hrt_h=h_st, cod_removal=h5, required_volume_m3_excl_scum=v_st,
                                        note="[S98] Tab.23 H11 without the +0.2*width*length scum allowance; HRT 12-24 h per Sasse")

    # --- 2. ABR ([S98] Tab.26 dimensions; [G09]/[MADE] performance) ---
    a = p['abr']
    n, Lc, W, D, shaft = a['chambers'], a['chamber_length'], a['width'], a['depth'], a['downflow_shaft']
    area = Lc * W
    v_up = qpk / area                                                  # F23
    vol = (shaft + Lc) * D * n * W                                     # H23
    hrt = vol / (Q / 24) / 1.05                                        # I23 (5 % for sludge)
    bod_load = bod1 * qpk * 24 / vol / 1000                            # J23 as in [S98] (uses peak flow)
    fo, fs, ft, fh = abr_f_overload(bod_load), abr_f_strength(bod1), abr_f_temp(T), abr_f_hrt(hrt)
    j11 = fo * fs * ft * fh * (n * 0.04 + 0.82) if n < 7 else fo * fs * ft * fh * 0.98   # [G09] J11
    j12 = min(j11, 0.95)                                               # [G09] J12 cap
    cod_abr_out = (1 - j12) * cod1                                     # K11
    tot_cod_rem = 1 - cod_abr_out / COD                                # A17
    k12 = bod_cod_factor(tot_cod_rem)                                  # K12
    # C17 per [G09]/[MADE]: BOD out = BOD into baffles * (1 - J12*K12). (The printed [S98] Tab.26
    # example gives 172 mg/l, which does not follow from its own formulas; [G09] form used here.)
    bod_abr_out = bod1 * (1 - j12 * k12)                               # C17
    tot_bod_rem = 1 - bod_abr_out / BOD
    req_area_1 = qpk / 1.0; req_area_2 = qpk / 2.0
    out['abr'] = dict(chambers=n, chamber_length=Lc, width=W, depth=D, upflow_area_m2=area,
                      upflow_velocity_mh=v_up, max_chamber_length_half_depth=D / 2,
                      volume_m3=vol, hrt_h=hrt, bod_load_kg_m3d=bod_load,
                      f_overload=fo, f_strength=fs, f_temp=ft, f_hrt=fh, cod_removal_abr=j12,
                      cod_out=cod_abr_out, bod_out=bod_abr_out, total_cod_removal=tot_cod_rem,
                      total_bod_removal=tot_bod_rem,
                      required_upflow_area_m2_at_1mh=req_area_1, required_upflow_area_m2_at_2mh=req_area_2,
                      checks={'upflow <= 1.0 m/h (BORDA current)': v_up <= 1.0,
                              'upflow <= 2.0 m/h (Sasse 1998)': v_up <= 2.0,
                              'chamber length <= half depth (Sasse)': Lc <= D / 2 + 1e-9,
                              'HRT >= 8 h in baffles (Sasse 2009 per MADE)': hrt >= 8,
                              'BOD load < 6 kg/m3.d (no overload factor)': bod_load < 6,
                              'chambers >= 4 (ASSUMPTION: usual BORDA practice 4-6)': n >= 4})

    # --- 3. AF after the ABR (AF spreadsheet [S98] Tab.25 performance, fed with ABR effluent) ---
    f = p['af']
    cod_in, bod_in = cod_abr_out, bod_abr_out
    nf, Lf, Wf, Df, hf, slab, voids, ssurf = f['chambers'], f['length'], f['width'], f['depth'], f['filter_height'], f['slab'], f['voids'], f['specific_surface']
    liquid = nf * Lf * Wf * (Df - hf * (1 - voids) - slab)
    hrt_af = liquid / (Q / 24)
    filt_vol = nf * Lf * Wf * hf
    F, G, H, I = af_f_temp(T), af_f_strength(cod_in), af_f_surface(ssurf), af_f_hrt(hrt_af)
    j = min(F * G * H * I * (1 + nf * 0.04), 0.98)                     # J11
    cod_af_out = cod_in * (1 - j)                                      # K11
    tot = 1 - cod_af_out / COD
    bod_af_out = (1 - tot * bod_cod_factor(tot)) * BOD
    org = cod_in * Q / 1000 / (filt_vol * voids)                       # K23: COD load on filter voids
    v_af = qpk / (Lf * Wf * voids)                                     # L23: up-flow in voids
    out['af'] = dict(chambers=nf, liquid_volume_m3=liquid, hrt_h=hrt_af, filter_volume_m3=filt_vol,
                     voids=voids, specific_surface=ssurf, f_temp=F, f_strength=G, f_surface=H, f_hrt=I,
                     cod_removal_af=j, cod_in=cod_in, cod_out=cod_af_out, bod_out=bod_af_out,
                     total_cod_removal=tot, cod_load_on_voids_kg_m3d=org, upflow_in_voids_mh=v_af,
                     liquid_needed_for_24h_m3=Q, filter_volume_needed_24h_m3=Q / (1 - (1 - voids)) if False else None,
                     checks={'HRT 24-48 h (Sasse Tab.25 guidance)': hrt_af >= 24,
                             'COD load on filter < 4.5 kg/m3.d (Tab.25)': org < 4.5,
                             'up-flow in voids < 2.0 m/h (Tab.25)': v_af < 2.0})
    out['af'].pop('filter_volume_needed_24h_m3')

    # --- 4. HPGF ([S98] Tab.28) ---
    g = p['hpgf']
    bod_g_in = bod_af_out; bod_g_out = g['bod_out_wanted']
    rem = max(0.0, 1 - bod_g_out / bod_g_in) if bod_g_in > 0 else 0
    hrt_d = hgf_hrt_factor(rem) * hgf_hrt_days_90(T)                   # K5
    ks = g['ks_m_per_d']; slope = g['slope']; depth = g['depth']
    xs = max(Q / ks / slope, Q * bod_g_in / g['max_bod_on_cross_section'])   # D11
    width_req = xs / depth                                             # E11
    area_bod = Q * bod_g_in / g['max_bod_load_area']                   # F11 (10 g BOD/m2.d)
    area_hrt = Q * hrt_d / depth                                       # F11 alt (HRT based)
    area_hyd = Q / g['max_hydraulic_load']                             # 0.1 m/d rule ([S98] text p.140)
    area_req = max(area_bod, area_hrt)
    out['hpgf'] = dict(bod_in=bod_g_in, bod_out_wanted=bod_g_out, bod_removal_needed=rem, hrt_days=hrt_d,
                       cross_section_m2=xs, width_required_m=width_req,
                       area_from_bod_load_m2=area_bod, area_from_hrt_m2=area_hrt,
                       area_from_hydraulic_load_m2=area_hyd, area_required_S98_m2=area_req,
                       length_required_m=area_req / width_req if width_req else None,
                       note="[S98] F11 = max(BOD-load area, HRT area); 0.1 m3/m2.d hydraulic limit is from the [S98] text")
    return out

# ---------------------------------------------------------------- comparison with drawn sizes
def compare(res, drawn):
    rows = []
    def add(unit, item, drawn_v, need_v, unit_s, rule, good_if='>=' ):
        if drawn_v is None or need_v is None: return
        ratio = drawn_v / need_v if need_v else float('inf')
        ok = (drawn_v >= need_v) if good_if == '>=' else (drawn_v <= need_v)
        flag = 'OK' if ok else ('UNDERSIZED' if good_if == '>=' else 'EXCEEDS LIMIT')
        if good_if == '>=' and ratio > 2.0: flag = 'OVERSIZED (>2x)'
        rows.append(dict(unit=unit, item=item, drawn=round(drawn_v, 3), required_or_limit=round(need_v, 3),
                         units=unit_s, ratio=round(ratio, 2), status=flag, rule=rule))
    s = drawn['settler']
    v_s = s['length'] * s['width'] * s['water_depth']
    add('Settler', 'liquid volume', v_s, res['settler']['required_volume_m3'], 'm3', 'S98 Tab.26 settler (HRT %.1f h + sludge %d months)' % (res['settler']['hrt_h'], res['inputs']['desludge_months']))
    add('Settler', 'volume vs stand-alone septic tank', v_s, res['septic_tank_reference']['required_volume_m3_excl_scum'], 'm3', 'S98 Tab.23 septic tank HRT %d h (reference only)' % res['septic_tank_reference']['hrt_h'])
    a = res['abr']
    add('ABR', 'up-flow velocity', a['upflow_velocity_mh'], 1.0, 'm/h', 'BORDA current max 1.0 m/h', '<=')
    add('ABR', 'up-flow velocity (Compendium)', a['upflow_velocity_mh'], 0.6, 'm/h', 'Tilley 2014 < 0.6 m/h', '<=')
    add('ABR', 'chamber length', a['chamber_length'], a['max_chamber_length_half_depth'], 'm', 'S98: length <= half depth', '<=')
    add('ABR', 'HRT', a['hrt_h'], 8.0, 'h', 'Sasse 2009 (via MADE): >= 8 h in baffles')
    add('ABR', 'number of chambers', a['chambers'], 4, 'No.', 'ASSUMPTION: BORDA practice 4-6 chambers')
    f = res['af']
    add('AF', 'HRT', f['hrt_h'], 24.0, 'h', 'S98 Tab.25: 24-48 h')
    add('AF', 'COD load on filter voids', f['cod_load_on_voids_kg_m3d'], 4.5, 'kg/m3.d', 'S98 Tab.25 < 4.5', '<=')
    add('AF', 'up-flow in voids', f['upflow_in_voids_mh'], 2.0, 'm/h', 'S98 Tab.25 < 2.0', '<=')
    g = res['hpgf']; h = drawn['hpgf']
    a_drawn = h['media_length'] * h['width']
    add('HPGF', 'surface area vs S98 (BOD load / HRT)', a_drawn, g['area_required_S98_m2'], 'm2', 'S98 Tab.28: max(10 g BOD/m2.d, HRT)')
    add('HPGF', 'surface area vs hydraulic load 0.1 m/d', a_drawn, g['area_from_hydraulic_load_m2'], 'm2', 'S98 p.140: ~100 l/m2.d')
    add('HPGF', 'cross-section width', h['width'], g['width_required_m'], 'm', 'S98 Tab.28 D11/E11 (150 g BOD/m2.d on cross-section, Ks/slope)')
    return rows

# ---------------------------------------------------------------- output
def write_xlsx(path, res, cmp_rows, assumptions):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook(); ws = wb.active; ws.title = 'Inputs'
    ws.append(['Parameter', 'Value', 'Source / status']); [setattr(c, 'font', Font(bold=True)) for c in ws[1]]
    for k, v in res['inputs'].items():
        if isinstance(v, dict):
            for k2, v2 in v.items(): ws.append([f'{k}.{k2}', v2, assumptions.get(f'{k}.{k2}', '')])
        else: ws.append([k, v, assumptions.get(k, '')])
    for unit in ('settler', 'septic_tank_reference', 'abr', 'af', 'hpgf'):
        w = wb.create_sheet(unit[:30]); w.append(['Quantity', 'Value']); [setattr(c, 'font', Font(bold=True)) for c in w[1]]
        for k, v in res[unit].items():
            if isinstance(v, dict):
                for k2, v2 in v.items(): w.append([f'CHECK: {k2}', 'PASS' if v2 else 'FAIL'])
            else: w.append([k, round(v, 4) if isinstance(v, float) else v])
        w.column_dimensions['A'].width = 48; w.column_dimensions['B'].width = 18
    if cmp_rows:
        w = wb.create_sheet('Drawn vs required')
        hdr = list(cmp_rows[0].keys()); w.append(hdr); [setattr(c, 'font', Font(bold=True)) for c in w[1]]
        red = PatternFill('solid', fgColor='F8CBAD'); green = PatternFill('solid', fgColor='C6E0B4'); amber = PatternFill('solid', fgColor='FFE699')
        for r in cmp_rows:
            w.append([r[h] for h in hdr])
            c = w.cell(row=w.max_row, column=hdr.index('status') + 1)
            c.fill = green if r['status'] == 'OK' else (amber if r['status'].startswith('OVER') else red)
        for col, wd in zip('ABCDEFGH', (10, 40, 10, 16, 9, 8, 16, 60)): w.column_dimensions[col].width = wd
    wb.save(path)

DEFAULTS = dict(flow=10.0, peak_hours=10, cod=1000, bod=500, temp=25, desludge_months=24, ss_cod=0.42,
                settler_hrt_h=2.0, septic_hrt_h=12,
                abr=dict(chambers=4, chamber_length=0.75, width=1.5, depth=1.5, downflow_shaft=0.25),
                af=dict(chambers=2, length=0.9, width=1.5, depth=1.5, filter_height=0.7, slab=0.075, voids=0.35, specific_surface=100),
                hpgf=dict(bod_out_wanted=30, ks_m_per_d=200, slope=0.01, depth=0.6, max_bod_on_cross_section=150,
                          max_bod_load_area=10, max_hydraulic_load=0.1))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--flow', type=float); ap.add_argument('--peak-hours', type=float)
    ap.add_argument('--cod', type=float); ap.add_argument('--bod', type=float); ap.add_argument('--temp', type=float)
    ap.add_argument('--desludge-months', type=float); ap.add_argument('--ss-cod', type=float)
    ap.add_argument('--settler-hrt', type=float); ap.add_argument('--config', help='JSON with any DEFAULTS keys (abr/af/hpgf geometry)')
    ap.add_argument('--drawn', help='JSON with drawn dimensions to compare'); ap.add_argument('--xlsx'); ap.add_argument('--json')
    a = ap.parse_args()
    p = json.loads(json.dumps(DEFAULTS))
    if a.config:
        for k, v in json.load(open(a.config)).items():
            if isinstance(v, dict) and k in p: p[k].update(v)
            else: p[k] = v
    for k in ('flow', 'peak_hours', 'cod', 'bod', 'temp', 'desludge_months', 'ss_cod'):
        if getattr(a, k) is not None: p[k] = getattr(a, k)
    if a.settler_hrt is not None: p['settler_hrt_h'] = a.settler_hrt
    assumptions = p.pop('_assumptions', {})
    res = design(p)
    rows = compare(res, json.load(open(a.drawn))) if a.drawn else []
    if a.xlsx: write_xlsx(a.xlsx, res, rows, assumptions)
    if a.json: json.dump(dict(result=res, comparison=rows), open(a.json, 'w'), indent=1, default=str)
    for r in rows: print(f"{r['unit']:8s} {r['item']:42s} drawn {r['drawn']:>8} vs {r['required_or_limit']:>8} {r['units']:8s} {r['status']}")
    if not rows: print(json.dumps(res, indent=1, default=str))

if __name__ == '__main__':
    main()
