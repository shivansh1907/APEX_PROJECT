"""Save a run's cleaned data and report tables as Parquet files for the dashboard.

Excel works some values out with live formulas (trend flags, ABC class, days to expiry...).
The dashboard has no Excel, so the same rules are applied here in Python, with the same
thresholds from settings.json. Column names are snake_case so the API/frontend can use them
directly. Fact tables (sales, grn) keep one row per line so DuckDB can filter them any way.
"""
import json
import os
import numpy as np
import pandas as pd
from .common import halves


# ------------------------------------------------------------------ helpers
def _clean_for_parquet(df):
    """Parquet needs one type per column; Excel exports mix numbers and text in ID columns."""
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == object:
            col = df[c]
            missing = col.isna()
            # whole-column work (was one Python call per value): text columns are kept as they are,
            # mixed ones are turned into text; blanks stay empty
            if pd.api.types.infer_dtype(col, skipna=True) != 'string':
                col = col.astype(str)
            df[c] = col.where(~missing, None)
    return df


def _save(df, folder, name, saved):
    path = os.path.join(folder, f'{name}.parquet')
    _clean_for_parquet(df.reset_index(drop=True)).to_parquet(path, index=False)
    saved.append(name)


def trend_flag(earlier, later, thr):
    """Same rule as the Excel formula: New / Stopped / Declining / Rising / Stable / '-'."""
    e = np.asarray(earlier, dtype=float)
    a = np.asarray(later, dtype=float)
    with np.errstate(divide='ignore', invalid='ignore'):
        t = np.where(e > 0, a / e - 1, np.nan)
    flag = np.select(
        [(e <= 0) & (a <= 0), e <= 0, a <= 0, t <= -thr, t >= thr],
        ['-', 'New', 'Stopped', 'Declining', 'Rising'], default='Stable')
    return t, flag


def expiry_bucket(days):
    d = pd.Series(days, dtype='float')
    return np.select([d.isna(), d < 0, d <= 90, d <= 180, d <= 365],
                     ['No expiry', '1 Expired', '2 Within 90 days', '3 91-180 days', '4 181-365 days'],
                     default='5 Over 365 days')


def abc_class(cum):
    """ABC class by value: A = first 80% of cumulative value, B = next 15%, C = the rest."""
    return np.where(cum <= 0.8, 'A', np.where(cum <= 0.95, 'B', 'C'))


# ------------------------------------------------------------------ main
def save_run_tables(C, R, folder):
    """C = context from prep.build_context, R = {report key: compute_* result}. Returns table names."""
    os.makedirs(folder, exist_ok=True)
    cfg, months = C['cfg'], C['months']
    ear, lat = halves(len(months))
    em, lm = [months[i] for i in ear], [months[i] for i in lat]
    thr = cfg['trend_threshold']
    saved = []

    # ---- sales fact
    s = C['s']
    ab, oth = set(cfg['antibiotic_classes']), set(cfg['other_antiinfective_classes'])
    gmap = cfg['group_category']
    sales = pd.DataFrame({
        'date': s.dt.dt.normalize(), 'month': s.Month, 'city': s.City, 'pharmacy': s.Pharmacy, 'stock_point': s['Stock Point'].astype(str),
        'ip_op': s.Cat, 'bill_type': s['Bill Type'], 'admission': s['Admn#'], 'item_cd': s['Item Cd'], 'item_name': s['Item Name'],
        'group_name': s['Group Name'], 'salt': s['Generic Name'], 'form': s['Form Name'], 'class_name': s['Class Name'],
        'manufacturer': s['Manufacturer'] if 'Manufacturer' in s.columns else None, 'batch': s['Batch#'],
        'qty': s.Qty, 'sale_rate': s['Sale Rate'], 'sale_val': s['Sale Val'], 'discount': s.Discount.fillna(0), 'net': s.Net,
        'anti_infective': np.where(s['Class Name'].isin(ab), 'Antibiotic', np.where(s['Class Name'].isin(oth), 'Other anti-infective', '')),
        'category': s['Group Name'].map(gmap).fillna('Other'),
    })
    _save(sales, folder, 'sales', saved)

    # ---- grn fact
    g = C['g']
    if g is not None and len(g):
        grn = pd.DataFrame({
            'grn_date': g.grn.dt.normalize(), 'month': g.Month, 'city': g.City, 'location': g.Location, 'grn_no': g['Grn#'],
            'item_cd': g['Item Cd'], 'item_name': g['Item Name'], 'group_name': g['Item L1'], 'class_name': g['Item Class'],
            'manufacturer': g['Manufacturer'], 'batch': g['Batch#'], 'qty': g.Qty, 'bonus_units': g.BonusUnits,
            'sale_rate': g['Sale Rate'], 'sale_value': g['Sale Value']})
        _save(grn, folder, 'grn', saved)

    # ---- non-moving, transfer plan (reports 2 + 3)
    d = R.get('nm')
    if d is not None:
        j, plan = d['j'], d['plan']
        days = (j.Expiry.dt.normalize() - C['asof']).dt.days
        value = j['OnHand Qty'] * j.Rate.round(2)
        nmd = pd.DataFrame({
            'pharmacy': j.Pharmacy, 'city': j.City, 'item_cd': j['Item Cd'], 'item_name': j['Item Name'], 'group_name': j['Group Name'],
            'salt': j['Generic Name'], 'form': j['Form Name'], 'class_name': j['Class Name'], 'batch': j['Batch No'],
            'barcode': j.Barcode.astype('Int64'), 'expiry': j.Expiry.dt.normalize(), 'days_to_expiry': days, 'expiry_bucket': expiry_bucket(days),
            'qty': j['OnHand Qty'], 'rate': j.Rate.round(2), 'rate_source': j.RateSrc, 'value': value,
            'last_grn': j.LastGRN.dt.normalize() if 'LastGRN' in j else pd.NaT, 'ageing': j.Ageing,
            'also_previous': j.Also, 'sold_latest_month': j.Moved, 'same_city_demand': j.SCD.round(1), 'same_city_pharmacy': j.SCP,
            'other_city_demand': j.OCD.round(1), 'other_city_pharmacy': j.OCP, 'transfer_option': j.Option})
        _save(nmd, folder, 'nm_detail', saved)
        cityof = lambda p: p.split(' | ')[0] if isinstance(p, str) else None
        tp = pd.DataFrame({
            'from_pharmacy': plan.From, 'from_city': plan.From.map(cityof), 'to_pharmacy': plan.To, 'to_city': plan.To.map(cityof),
            'type': plan.Type, 'item_cd': plan.Item, 'item_name': plan.Name, 'group_name': plan.Group, 'class_name': plan.Class,
            'batch': plan.Batch, 'expiry': plan.Expiry.dt.normalize() if len(plan) else plan.Expiry,
            'days_to_expiry': ((plan.Expiry.dt.normalize() - C['asof']).dt.days) if len(plan) else plan.Expiry,
            'qty_available': plan.Avail, 'receiver_monthly_demand': plan.RecvDem, 'qty': plan.Qty,
            'rate': plan.Rate.round(2) if len(plan) else plan.Rate, 'rate_source': plan.Src})
        tp['value'] = tp.qty * tp.rate
        _save(tp, folder, 'transfer_plan', saved)

    # ---- fast / slow (report 1)
    d = R.get('fastslow')
    if d is not None:
        ip, ov, dec, pdays = d['ip'], d['ov'], d['dec'], d['PDAYS']
        e, a = ip[em].sum(axis=1), ip[lm].sum(axis=1)
        t, f = trend_flag(e, a, thr) if ear else (np.full(len(ip), np.nan), np.full(len(ip), 'n/a (1 month)'))
        tot = ip[months].sum(axis=1)
        _save(pd.DataFrame({
            'pharmacy': ip.Pharmacy, 'city': ip.City, 'item_cd': ip['Item Cd'], 'item_name': ip.Name, 'group_name': ip.Group,
            'class_name': ip.Cls, 'total_qty': tot, 'avg_monthly_qty': tot / len(months), 'months_with_sales': (ip[months] > 0).sum(axis=1),
            'value': ip.Val.round(2), 'earlier_qty': e, 'later_qty': a, 'trend': t, 'trend_flag': f, 'abc_class': ip.Class,
            'days_with_sales': ip.Days, 'day_share': ip.Days / pdays, 'avg_daily_units': tot / pdays, 'movement_class': ip.Move}),
            folder, 'item_pharmacy', saved)
        e, a = ov[em].sum(axis=1), ov[lm].sum(axis=1)
        t, f = trend_flag(e, a, thr) if ear else (np.full(len(ov), np.nan), np.full(len(ov), 'n/a (1 month)'))
        val = ov.Val.round(2)
        share = val / val.sum() if val.sum() else val * 0
        cum = share.cumsum()
        otot = ov[months].sum(axis=1)
        _save(pd.DataFrame({
            'rank': np.arange(1, len(ov) + 1), 'item_cd': ov['Item Cd'], 'item_name': ov.Name, 'group_name': ov.Group, 'class_name': ov.Cls,
            'pharmacies': ov.Pharm, 'total_qty': otot, 'value': val, 'share': share, 'cum_share': cum, 'abc_class': abc_class(cum),
            'days_with_sales': ov.Days, 'day_share': ov.Days / pdays, 'avg_daily_units': otot / pdays, 'movement_class': ov.Move,
            'earlier_qty': e, 'later_qty': a, 'trend': t, 'trend_flag': f}),
            folder, 'item_overall', saved)
        if len(dec):
            e, a = dec[em].sum(axis=1), dec[lm].sum(axis=1)
            dd = pd.DataFrame({'item_cd': dec['Item Cd'], 'item_name': dec.Name, 'group_name': dec.Group, 'class_name': dec.Cls,
                               'earlier_qty': e, 'later_qty': a, 'change': a / e - 1, 'value': dec.Val.round(0)})
        else:
            dd = pd.DataFrame(columns=['item_cd', 'item_name', 'group_name', 'class_name', 'earlier_qty', 'later_qty', 'change', 'value'])
        _save(dd, folder, 'declining', saved)

    # ---- antibiotic + generic/branded (reports 6 + 14)
    d = R.get('ab_gb')
    if d is not None:
        admt, top, pw = d['admt'], d['top'], d['pw']
        adm = pd.DataFrame({'pharmacy': admt.Pharmacy, 'admissions': admt.AdmAll, 'admissions_with_antibiotic': admt.AdmAB,
                            'antibiotic_qty': admt.Q, 'antibiotic_value': admt.V})
        with np.errstate(divide='ignore', invalid='ignore'):
            adm['pct_with_antibiotic'] = np.where(adm.admissions > 0, adm.admissions_with_antibiotic / adm.admissions, np.nan)
            adm['units_per_admission'] = np.where(adm.admissions_with_antibiotic > 0, adm.antibiotic_qty / adm.admissions_with_antibiotic, np.nan)
            adm['value_per_admission'] = np.where(adm.admissions_with_antibiotic > 0, adm.antibiotic_value / adm.admissions_with_antibiotic, np.nan)
        _save(adm, folder, 'antibiotic_admissions', saved)
        _save(pd.DataFrame({'rank': np.arange(1, len(top) + 1), 'item_cd': top['Item Cd'], 'item_name': top.Name, 'class_name': top.Cls,
                            'form': top.Form, 'salt': top.Gen, 'pharmacies': top.Pharm, 'qty': top.Qty, 'value': top.Val.round(0)}),
              folder, 'antibiotic_top', saved)
        cap = cfg['savings_rate_gap_cap']
        rb, rg = pw.VB / pw.QB, pw.VG / pw.QG
        gap = 1 - rg / rb
        counted = gap <= cap
        _save(pd.DataFrame({'salt': pw['Generic Name'], 'form': pw['Form Name'], 'branded_qty': pw.QB, 'branded_value': pw.VB.round(0),
                            'branded_rate': rb, 'generic_qty': pw.QG, 'generic_value': pw.VG.round(0), 'generic_rate': rg,
                            'rate_gap': gap, 'counted': counted, 'saving': np.where(counted, (rb - rg) * pw.QB, 0.0)}),
              folder, 'generic_savings', saved)

    # ---- purchase + salt (reports 4 + 5)
    d = R.get('purchase_salt')
    if d is not None:
        if d['have_grn']:
            ti, mf = d['ti'], d['mf']
            _save(pd.DataFrame({'rank': np.arange(1, len(ti) + 1), 'item_cd': ti['Item Cd'], 'item_name': ti.Name, 'group_name': ti.Grp,
                                'class_name': ti.Cls, 'value': ti.Val, 'qty': ti.Qty, 'bonus_units': ti.Bonus, 'lines': ti.Lines,
                                'months': ti.Months, 'rate_earlier': ti.R1, 'rate_later': ti.R2,
                                'rate_change': np.where(ti.R1 > 0, ti.R2 / ti.R1 - 1, np.nan)}), folder, 'grn_top_items', saved)
            tv = C['g']['Sale Value'].sum()
            _save(pd.DataFrame({'rank': np.arange(1, len(mf) + 1), 'manufacturer': mf.Manufacturer, 'items': mf.Items, 'lines': mf.Lines,
                                'qty': mf.Qty, 'bonus_units': mf.Bonus, 'bonus_pct': np.where(mf.Qty > 0, mf.Bonus / mf.Qty, 0),
                                'value': mf.Val, 'share': mf.Val / tv if tv else 0}), folder, 'grn_manufacturers', saved)
        sa = d['sa']
        val = sa.Val
        share = val / val.sum() if val.sum() else val * 0
        e, a = sa[em].sum(axis=1), sa[lm].sum(axis=1)
        _save(pd.DataFrame({'rank': np.arange(1, len(sa) + 1), 'salt': sa['Generic Name'], 'form': sa.Form, 'class_name': sa.Cls,
                            'items': sa.Items, 'pharmacies': sa.Pharm, 'qty': sa.Qty, 'value': val, 'discount': sa.Disc,
                            'discount_pct': np.where(val > 0, sa.Disc / val, 0), 'ip_value': sa['IP'], 'op_value': sa['OP'],
                            'share': share, 'cum_share': share.cumsum(),
                            'trend': np.where(e > 0, a / e - 1, np.nan) if ear else np.nan}), folder, 'salt_summary', saved)

    # ---- Phase 2: forecast, purchase order, transfers first, accuracy
    forecast_meta = None
    d = R.get('forecast')
    if d is not None:
        Fc, P = d['F'], d['P']
        _save(Fc['fc'], folder, 'forecast', saved)
        _save(Fc['by_item'], folder, 'forecast_by_item', saved)
        _save(P['po'], folder, 'po_suggested', saved)
        _save(P['by_item'], folder, 'po_by_item', saved)
        tr = P['transfers'].copy()
        if len(tr):
            tr['expiry'] = pd.to_datetime(tr.expiry).dt.normalize()
        _save(tr, folder, 'transfer_first', saved)
        if len(Fc['backtest']):
            _save(Fc['backtest'], folder, 'forecast_backtest', saved)
        acc = Fc['accuracy']
        if acc:
            _save(acc['rows'], folder, 'forecast_accuracy', saved)
        forecast_meta = {k: v for k, v in Fc['info'].items()} | {
            'po': P['summary'], 'po_notes': P['notes'],
            'accuracy': None if not acc else {k: v for k, v in acc.items() if k != 'rows'}}

    # ---- run metadata
    master_city = {p: p.split(' | ')[0] for p in C['order']}
    meta = dict(months=months, month_labels=C['ML'], earlier_months=em, later_months=lm, pharmacies=C['order'],
                cities=C['cities'], pharmacy_city=master_city, asof=str(C['asof'].date()), label=C['label'], tag=C['tag'],
                nm_label=C['nm_label'], settings=cfg, warnings=C.get('warnings', {}), tables=saved, forecast=forecast_meta,
                counts=dict(sales_rows=int(len(s)), grn_rows=int(len(g)) if g is not None else 0,
                            nm_rows=int(len(C['nm'])) if C['nm'] is not None else 0))
    with open(os.path.join(folder, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, indent=2, default=str)
    return saved
