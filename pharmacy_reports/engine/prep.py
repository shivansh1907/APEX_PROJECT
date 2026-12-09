"""Cleaning the raw exports into one consistent dataset, and building the shared context
that every report uses."""
import numpy as np
import pandas as pd
from .common import EP, SALES_NUM, GRN_NUM, EngineError, month_labels


def to_dt(series):
    if pd.api.types.is_datetime64_any_dtype(series):
        return pd.to_datetime(series, errors='coerce')
    num = pd.to_numeric(series, errors='coerce')
    num = num.where((num > 1) & (num < 80000))  # valid Excel date serials only (1900-2118)
    out = EP + pd.to_timedelta(num, unit='D')
    if num.isna().any():
        alt = pd.to_datetime(series, errors='coerce')
        out = out.where(num.notna(), alt)
    return out


def prep_sales(frames, master, cfg, months, warn):
    """months: list of 'YYYY-MM' to force, or None to use every month with enough rows."""
    s = pd.concat(frames, ignore_index=True)
    if 'stp' in s.columns:
        if 'Stock Point' not in s.columns:
            s['Stock Point'] = np.nan
        s['Stock Point'] = s['Stock Point'].fillna(s['stp'])
        s = s.drop(columns='stp')
    for c in SALES_NUM:
        s[c] = pd.to_numeric(s[c], errors='coerce') if c in s.columns else np.nan
    s['dt'] = to_dt(s['Bill Dt'])
    s = s[s.dt.notna() & s['Stock Point'].notna()].copy()
    s['Month'] = s.dt.dt.strftime('%Y-%m')
    cnt = s.Month.value_counts()
    if months:
        keep = [m for m in months if m in cnt.index]
        if not keep:
            raise EngineError(f'None of the months {months} are in the sales data (found: {sorted(cnt.index)}).')
    else:
        keep = sorted(cnt[cnt >= cfg['min_month_share_of_largest'] * cnt.max()].index)
    dropped = s[~s.Month.isin(keep)]
    s = s[s.Month.isin(keep)].copy()
    s['Cat'] = np.where(s['Bill Type'].astype(str).str.upper().str.startswith('IP'), 'IP', 'OP')
    # map once per distinct stock point (fast)
    uniq = s['Stock Point'].astype(str).unique()
    mp = {u: (master[u] if u in master else ('Unmapped', u)) for u in uniq}
    for u in uniq:
        if u not in master:
            warn.add(u)
    s['City'] = s['Stock Point'].astype(str).map(lambda x: mp[x][0])
    s['Pharm'] = s['Stock Point'].astype(str).map(lambda x: mp[x][1])
    s['Pharmacy'] = s['City'] + ' | ' + s['Pharm']
    s['Net'] = s['Sale Val'] - s['Discount'].fillna(0)
    for col in ('Item Cd', 'Item Name', 'Group Name', 'Generic Name', 'Form Name', 'Class Name', 'Batch#', 'Admn#'):
        if col not in s.columns:
            s[col] = np.nan
    return s, keep, len(dropped)


def prep_grn(frames, cfg, months):
    g = pd.concat(frames, ignore_index=True)
    for c in GRN_NUM:
        g[c] = pd.to_numeric(g[c], errors='coerce') if c in g.columns else np.nan
    g['grn'] = to_dt(g['Grn Dt'])
    g['po'] = to_dt(g['PO Dt'])
    g = g[g.grn.notna()].copy()
    g['Location'] = g['Location'].astype(str).str.strip().str.upper()
    cmap = {k.upper(): v for k, v in cfg['grn_location_to_city'].items()}
    g['City'] = g['Location'].map(lambda x: cmap.get(x, x))
    g['Month'] = g.grn.dt.strftime('%Y-%m')
    g['BonusUnits'] = g['Qty Bonus'].fillna(0) * g['Packing'].fillna(1)
    outside = (~g.Month.isin(months)).sum()
    g = g[g.Month.isin(months)].copy()
    return g, int(outside)


def prep_nm(frames, master, warn):
    n = pd.concat(frames, ignore_index=True)
    n['Barcode'] = pd.to_numeric(n['Barcode'], errors='coerce')
    n['OnHand Qty'] = pd.to_numeric(n['OnHand Qty'], errors='coerce')
    n['Expiry'] = to_dt(n['Expiry DT'])
    n['LastGRN'] = to_dt(n['Last GRN Date']) if 'Last GRN Date' in n.columns else pd.NaT
    uniq = n['StockPoint Name'].astype(str).unique()
    mp = {u: (master[u] if u in master else ('Unmapped', u)) for u in uniq}
    for u in uniq:
        if u not in master:
            warn.add(u)
    n['City'] = n['StockPoint Name'].astype(str).map(lambda x: mp[x][0])
    n['Pharmacy'] = n['City'] + ' | ' + n['StockPoint Name'].astype(str).map(lambda x: mp[x][1])
    return n



def build_context(found, problems, cfg, master, order_sp, outdir, months=None, asof=None, label=None, nm_label=None):
    """Clean all inputs and return (C, data_check_lines). C is the dict every report reads."""
    if not found['sales']:
        raise EngineError('No sales files recognised. Sales files must have a "Bill Dt" column.')
    warn = set()
    s, months, ndrop = prep_sales(found['sales'], master, cfg, months, warn)
    ML = month_labels(months)
    g, outside = (prep_grn(found['grn'], cfg, months) if found['grn'] else (None, 0))
    nm = prep_nm(found['nm'], master, warn) if found['nm'] else None
    nmp = prep_nm(found['nm_prev'], master, warn) if found['nm_prev'] else None
    order = []
    for sp in order_sp:
        c, p = master[sp]
        k = f'{c} | {p}'
        if k not in order:
            order.append(k)
    order += sorted(set(s.Pharmacy) - set(order))
    cities = []
    for sp in order_sp:
        if master[sp][0] not in cities:
            cities.append(master[sp][0])
    asof = pd.Timestamp(asof) if asof else s.dt.max().normalize()
    label = label or (ML[0] if len(ML) == 1 else f'{ML[0]} to {ML[-1]}')
    tag = months[0] if len(months) == 1 else f'{months[0]}_to_{months[-1]}'
    nm_label = nm_label or ('not supplied' if nm is None else 'as supplied')
    C = dict(s=s, g=g, nm=nm, nm_prev=nmp, cfg=cfg, months=months, ML=ML, order=order, asof=asof,
             label=label, nm_label=nm_label, cities=cities, outdir=outdir, tag=tag)
    # data-check log
    lines = ['DATA CHECK', f'Run date: {pd.Timestamp.now():%Y-%m-%d %H:%M}', '',
             f'Sales files: {len(found["sales"])}   GRN files: {len(found["grn"])}   Non-moving files: {len(found["nm"])}   Previous non-moving files: {len(found["nm_prev"])}',
             f'Months used: {", ".join(months)}', f'Sales rows used: {len(s):,}   rows in other (dropped) months: {ndrop:,}',
             f'Last sales date (as-of): {asof:%Y-%m-%d}']
    if g is not None:
        lines.append(f'GRN rows used: {len(g):,}   GRN rows dated outside the months: {outside:,}')
    seen = set(s.Pharmacy)
    miss = [p for p in order if p not in seen]
    if miss:
        lines.append('Pharmacies with NO sales in the data: ' + '; '.join(miss))
    if warn:
        lines.append('Stock points not in pharmacy_master.csv (add them): ' + '; '.join(sorted(warn)))
    for p in problems:
        lines.append('Problem: ' + p)
    C['warnings'] = dict(missing_pharmacies=miss, unmapped_stock_points=sorted(warn), problems=list(problems))
    return C, lines
