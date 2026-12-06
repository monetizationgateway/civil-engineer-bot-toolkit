#!/usr/bin/env python3
"""schedule_io.py - MS Project XML (MSPDI) write/read, and Primavera P6 XER write (minimal) / read (xerparser).
MS Project: File > Open accepts .xml (MSPDI); Primavera P6: Import XER. ProjectLibre also opens MSPDI.
MPXJ (reads .mpp, .xer, .pp etc.) needs Java - not installed on the box (java missing) so not tested.
NOT tested in MS Project or P6; xerparser parse of our XER is tested.
"""
import datetime as dt
from lxml import etree

NS = 'http://schemas.microsoft.com/project'

def example_tasks():
    """Indicative construction sequence for a small building (durations ASSUMED, working days). Tuple = (id, name, days, predecessors)."""
    return [(1, 'Site clearing and setting out', 2, []), (2, 'Excavation and footings', 5, [1]), (3, 'Foundation walls and slab', 6, [2]),
            (4, 'Framing', 10, [3]), (5, 'Roof framing and sheathing', 5, [4]), (6, 'Windows, doors, exterior', 7, [5]),
            (7, 'Rough-in plumbing, electrical, HVAC', 8, [5]), (8, 'Insulation and drywall', 8, [6, 7]), (9, 'Finishes and trim', 10, [8]),
            (10, 'Punch list and final inspection', 2, [9])]

def cpm(tasks):
    es = {}
    for tid, name, d, pred in tasks: es[tid] = max([es[p] + dd for p, dd in ((p, next(t[2] for t in tasks if t[0] == p)) for p in pred)] or [0])
    return es, max(es[t[0]] + t[2] for t in tasks)

def _wd(start, n):
    d = start
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() != 6: n -= 1                 # 6-day week, Sunday off (ASSUMED; change for a 5-day week)
    return d

def write_mspdi(tasks, path, start=dt.date(2027, 1, 4)):
    es, total = cpm(tasks)
    E = lambda p, t, txt=None: (lambda x: (setattr(x, 'text', str(txt)) if txt is not None else None, x)[1])(etree.SubElement(p, '{%s}%s' % (NS, t)))
    r = etree.Element('{%s}Project' % NS, nsmap={None: NS})
    E(r, 'Name', 'Example building'); E(r, 'StartDate', f'{start}T08:00:00'); E(r, 'MinutesPerDay', 480)
    ts = E(r, 'Tasks')
    for tid, name, d, pred in tasks:
        t = E(ts, 'Task'); E(t, 'UID', tid); E(t, 'ID', tid); E(t, 'Name', name)
        s = _wd(start, es[tid]) if es[tid] else start; f = _wd(s, d - 1) if d > 1 else s
        E(t, 'Start', f'{s}T08:00:00'); E(t, 'Finish', f'{f}T17:00:00'); E(t, 'Duration', f'PT{d * 8}H0M0S'); E(t, 'DurationFormat', 7)
        for p in pred:
            pl = E(t, 'PredecessorLink'); E(pl, 'PredecessorUID', p); E(pl, 'Type', 1)
    etree.ElementTree(r).write(path, pretty_print=True, xml_declaration=True, encoding='UTF-8')
    return total

def read_mspdi(path):
    t = etree.parse(path); ns = {'p': NS}
    out = []
    for x in t.iterfind('.//p:Task', ns):
        g = lambda k: (x.findtext(f'p:{k}', namespaces=ns))
        out.append(dict(uid=int(g('UID')), name=g('Name'), start=g('Start'), finish=g('Finish'),
                        hours=float(g('Duration')[2:].split('H')[0]), preds=[int(p.findtext('p:PredecessorUID', namespaces=ns)) for p in x.iterfind('p:PredecessorLink', ns)]))
    return out

def write_xer(tasks, path, start=dt.date(2027, 1, 4)):
    """Minimal XER (tab-separated ERMHDR / %T / %F / %R / %E) containing the tables and fields that a P6 export
    carries for projects, WBS, calendar, schedule options, activities and relationships (field names from P6 exports)."""
    es, total = cpm(tasks); now = f'{start} 08:00'; rows = []
    def T(name, recs):
        rows.append(f'%T\t{name}'); rows.append('%F\t' + '\t'.join(recs[0].keys()))
        rows.extend('%R\t' + '\t'.join(str(v) for v in r.values()) for r in recs)
    rows.append('ERMHDR\t19.12\t2027-01-01\tProject\tadmin\tadmin\tdbxDatabaseNoName\tProject Management\tUSD')
    T('CURRTYPE', [dict(curr_id=1, decimal_digit_cnt=2, curr_symbol='$', decimal_symbol='.', digit_group_symbol=',', pos_curr_fmt_type='#1.1',
                        neg_curr_fmt_type='(#1.1)', curr_type='US Dollar', curr_short_name='USD', group_digit_cnt=3, base_exch_rate=1)])
    T('CALENDAR', [dict(clndr_id=1, default_flag='Y', clndr_name='6-day week (ASSUMED)', proj_id='', base_clndr_id='', last_chng_date=now,
                        clndr_type='CA_Base', day_hr_cnt=8, week_hr_cnt=48, month_hr_cnt=208, year_hr_cnt=2496, rsrc_private='N', clndr_data='')])
    end = f'{_wd(start, total)} 17:00'
    T('PROJECT', [dict(proj_id=1, proj_short_name='EXAMPLE', clndr_id=1, add_date=now, export_flag='Y', last_fin_dates_id='', last_recalc_date=now,
                       last_schedule_date=now, plan_start_date=now, plan_end_date=end, scd_end_date=end)])
    T('SCHEDOPTIONS', [dict(schedoptions_id=1, proj_id=1, sched_outer_depend_type='SD_Both', sched_open_critical_flag='N', sched_lag_early_start_flag='Y',
                            sched_retained_logic='Y', sched_setplantoforecast='N', sched_float_type='FT_FF', sched_calendar_on_relationship_lag='rcal_Predecessor',
                            sched_use_expect_end_flag='Y', sched_progress_override='N', max_multiple_longest_path=10, sched_use_project_end_date_for_float='N',
                            use_total_float_multiple_longest_paths='N')])
    T('PROJWBS', [dict(wbs_id=1, proj_id=1, obs_id=1, seq_num=0, proj_node_flag='Y', status_code='WS_Open', wbs_short_name='EXAMPLE',
                       wbs_name='Example building', parent_wbs_id='')])
    trecs = []
    for tid, name, d, pred in tasks:
        s = _wd(start, es[tid]) if es[tid] else start; f = _wd(s, d - 1) if d > 1 else s
        S, F = f'{s} 08:00', f'{f} 17:00'
        trecs.append(dict(task_id=tid, proj_id=1, wbs_id=1, clndr_id=1, phys_complete_pct=0, task_code=f'A{tid * 10}', task_name=name, task_type='TT_Task',
                          duration_type='DT_FixedDUR2', status_code='TK_NotStart', complete_pct_type='CP_Drtn', total_float_hr_cnt=0, free_float_hr_cnt=0,
                          remain_drtn_hr_cnt=d * 8, act_work_qty=0, target_work_qty=0, target_drtn_hr_cnt=d * 8, target_equip_qty=0, act_equip_qty=0,
                          cstr_date='', act_start_date='', act_end_date='', late_start_date=S, late_end_date=F, expect_end_date='', early_start_date=S,
                          early_end_date=F, restart_date=S, reend_date=F, target_start_date=S, target_end_date=F, rem_late_start_date=S, rem_late_end_date=F,
                          cstr_type='', suspend_date='', resume_date='', float_path='', float_path_order='', cstr_date2='', cstr_type2='', driving_path_flag='N',
                          create_date=now, update_date=now))
    T('TASK', trecs)
    preds = [dict(task_pred_id=k, task_id=tid, pred_task_id=p, proj_id=1, pred_proj_id=1, pred_type='PR_FS', lag_hr_cnt=0, float_path='', aref='', arls='')
             for k, (tid, p) in enumerate(((t[0], p) for t in tasks for p in t[3]), 1)]
    T('TASKPRED', preds); rows.append('%E')
    open(path, 'w', encoding='cp1252').write('\n'.join(rows) + '\n')
    return total
