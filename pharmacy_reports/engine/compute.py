"""Calculations for each report. Each compute_* function takes the prepared context C
and returns plain pandas DataFrames, so the same numbers can feed the Excel writers
(excel_reports.py) and the dashboard (store.py)."""
import math
import numpy as np
import pandas as pd
from .common import log, halves


# ------------------------------------------------------------------ REPORT 2 + 3
def compute_nm(C):
    """Non-moving stock valuation, transfer options and the suggested transfer plan."""
    s, g, nm, nmp, cfg = C['s'], C['g'], C['nm'], C['nm_prev'], C['cfg']
    if nm is None or nm.empty:
        log('  Non-moving files not found - reports 2 and 3 skipped.')
        return None
    months, ML, order, AS = C['months'], C['ML'], C['order'], C['asof']
    latest = months[-1]
    n_m = len(months)
    j = nm.copy()
    if nmp is not None and not nmp.empty:
        prev = set(zip(nmp.Pharmacy, nmp.Barcode))
        j['Also'] = ['Yes' if (p, b) in prev else 'No' for p, b in zip(j.Pharmacy, j.Barcode)]
    else:
        j['Also'] = 'n/a'
    r1 = s[s['Sale Rate'] > 0].groupby('Item Cd')['Sale Rate'].median()
    r2 = g[g['Sale Rate'] > 0].groupby('Item Cd')['Sale Rate'].median() if g is not None and len(g) else pd.Series(dtype=float)
    j['Rate'] = j['Item Cd'].map(r1)
    j['RateSrc'] = np.where(j.Rate.notna(), 'Sales (median)', '')
    fb = j['Item Cd'].map(r2)
    m2 = j.Rate.isna() & fb.notna()
    j.loc[m2, 'Rate'] = fb[m2]
    j.loc[m2, 'RateSrc'] = 'GRN (median)'
    j['RateSrc'] = j['RateSrc'].replace('', 'No rate found')
    dq = s.groupby(['Item Cd', 'Pharmacy']).Qty.sum().clip(lower=0)
    dq = (dq[dq > 0] / n_m)
    lastm = s[s.Month == latest].groupby(['Item Cd', 'Pharmacy']).Qty.sum()
    moved = set(lastm[lastm > 0].index)
    dem = {}
    for (it, ph), v in dq.items():
        dem.setdefault(it, []).append((ph, v))
    cityof = lambda ph: ph.split(' | ')[0]

    def best(it, ph, same):
        c = [(p, v) for p, v in dem.get(it, []) if p != ph and ((cityof(p) == cityof(ph)) == same)]
        return max(c, key=lambda x: x[1]) if c else (None, None)
    out = []
    for ph, it in zip(j.Pharmacy, j['Item Cd']):
        a = best(it, ph, True)
        b = best(it, ph, False)
        out.append((a[0], a[1], b[0], b[1], (it, ph) in moved))
    o = pd.DataFrame(out, index=j.index, columns=['SCP', 'SCD', 'OCP', 'OCD', 'Moved'])
    for c in o.columns:
        j[c] = o[c]

    def opt(r):
        if pd.notna(r.Expiry) and r.Expiry < AS:
            return 'Expired'
        if r.Moved:
            return 'Already moved in latest month'
        if pd.notna(r.SCP):
            return 'Same city'
        if pd.notna(r.OCP):
            return 'Other city'
        return 'No demand elsewhere'
    j['Option'] = j.apply(opt, axis=1)
    j['Moved'] = np.where(j.Moved, 'Yes', 'No')
    j['po'] = j.Pharmacy.map({p: i for i, p in enumerate(order)}).fillna(999)
    j = j.sort_values(['po', 'Expiry']).reset_index(drop=True)
    COVER = cfg['transfer_cover_months']
    need = {(it, ph): math.ceil(v * COVER) for it, L_ in dem.items() for ph, v in L_}
    cand = j[(j.Option.isin(['Same city', 'Other city'])) & (j['OnHand Qty'] > 0) &
             ((j.Expiry - AS).dt.days > cfg['transfer_min_days_to_expiry'])].copy()
    cand['val'] = cand['OnHand Qty'] * cand['Rate'].fillna(0)
    cand = cand.sort_values(['Expiry', 'val'], ascending=[True, False])
    plan = []
    for _, r in cand.iterrows():
        left = r['OnHand Qty']
        while left > 0:
            opts = [(p, v) for p, v in dem.get(r['Item Cd'], []) if p != r.Pharmacy and need.get((r['Item Cd'], p), 0) > 0]
            if not opts:
                break
            same = [x for x in opts if cityof(x[0]) == cityof(r.Pharmacy)]
            p, v = max(same or opts, key=lambda x: x[1])
            q = min(left, need[(r['Item Cd'], p)])
            need[(r['Item Cd'], p)] -= q
            left -= q
            plan.append(dict(From=r.Pharmacy, To=p, Type='Same city' if cityof(p) == cityof(r.Pharmacy) else 'Inter-city',
                             Item=r['Item Cd'], Name=r['Item Name'], Group=r['Group Name'], Class=r['Class Name'], Batch=r['Batch No'],
                             Expiry=r.Expiry, Avail=r['OnHand Qty'], RecvDem=round(v, 1), Qty=q, Rate=r.Rate, Src=r.RateSrc))
    plan = pd.DataFrame(plan, columns=['From', 'To', 'Type', 'Item', 'Name', 'Group', 'Class', 'Batch', 'Expiry', 'Avail', 'RecvDem', 'Qty', 'Rate', 'Src'])
    if len(plan):
        plan = plan.sort_values(['Expiry']).reset_index(drop=True)
    return dict(j=j, plan=plan, COVER=COVER)


# ------------------------------------------------------------------ REPORT 1
def movement_class(net_qty, days, pdays, fast_min, medium_min):
    """Movement by frequency: share of days in the period with at least one sale.
    Non-moving = no net sales (net qty <= 0) or no selling day."""
    q = np.asarray(net_qty, dtype=float)
    d = np.asarray(days, dtype=float)
    share = d / pdays if pdays else np.zeros_like(d)
    return np.select([(q <= 0) | (d == 0), share >= fast_min, share >= medium_min],
                     ['Non-moving', 'Fast', 'Medium'], default='Slow')


def compute_fastslow(C):
    """Report 1: item x pharmacy and item-overall tables with ABC class (by value) and
    movement class (by frequency of selling days), plus declining items."""
    s, cfg, months, ML, order = C['s'], C['cfg'], C['months'], C['ML'], C['order']
    n = len(months)
    ear, lat = halves(n)
    h = len(ear)
    attr = s.sort_values('dt').groupby('Item Cd').agg(Name=('Item Name', 'last'), Group=('Group Name', 'last'), Cls=('Class Name', 'last'))
    q = s.pivot_table(index=['Pharmacy', 'Item Cd'], columns='Month', values='Qty', aggfunc='sum', fill_value=0).reindex(columns=months, fill_value=0)
    v = s.groupby(['Pharmacy', 'Item Cd'])['Sale Val'].sum().rename('Val')
    # selling days: distinct calendar dates with a sale line (Qty > 0); returns never add a day
    sold = s.loc[s.Qty > 0, ['Pharmacy', 'Item Cd']].assign(_d=s.loc[s.Qty > 0, 'dt'].dt.normalize())
    ip_days = sold.groupby(['Pharmacy', 'Item Cd'])['_d'].nunique().rename('Days')
    ov_days = sold.groupby('Item Cd')['_d'].nunique().rename('Days')
    PDAYS = int(sum(pd.Period(m).days_in_month for m in months))
    FASTT = float(cfg.get('movement_fast_min_day_share', 0.50))
    MEDT = float(cfg.get('movement_medium_min_day_share', 0.10))
    ip = q.join(v).reset_index()
    ip = ip[(ip[months].sum(axis=1) != 0) | (ip.Val != 0)].copy().join(attr, on='Item Cd')
    ip = ip.join(ip_days, on=['Pharmacy', 'Item Cd'])
    ip['Days'] = ip['Days'].fillna(0).astype(int)
    ip['City'] = ip.Pharmacy.str.split(' | ', regex=False).str[0]
    ip = ip.sort_values(['Pharmacy', 'Val'], ascending=[True, False]).reset_index(drop=True)
    pos = ip.Val.clip(lower=0)
    cum = pos.groupby(ip.Pharmacy).cumsum() / pos.groupby(ip.Pharmacy).transform('sum').clip(lower=1)
    ip['Class'] = np.where(cum <= 0.80, 'A', np.where(cum <= 0.95, 'B', 'C'))  # ABC class by value
    ip.loc[ip.Val <= 0, 'Class'] = 'C'
    ip['Move'] = movement_class(ip[months].sum(axis=1), ip.Days, PDAYS, FASTT, MEDT)
    ip['po'] = ip.Pharmacy.map({p: i for i, p in enumerate(order)}).fillna(999)
    ip = ip.sort_values(['po', 'Val'], ascending=[True, False]).reset_index(drop=True)
    oq = s.pivot_table(index='Item Cd', columns='Month', values='Qty', aggfunc='sum', fill_value=0).reindex(columns=months, fill_value=0)
    ov = s.groupby('Item Cd')['Sale Val'].sum().rename('Val')
    npharm = s.groupby('Item Cd')['Pharmacy'].nunique().rename('Pharm')
    ov = oq.join(ov).join(npharm).join(attr).join(ov_days).reset_index().sort_values('Val', ascending=False).reset_index(drop=True)
    ov['Days'] = ov['Days'].fillna(0).astype(int)
    ov['Move'] = movement_class(ov[months].sum(axis=1), ov.Days, PDAYS, FASTT, MEDT)
    pm = s.pivot_table(index='Pharmacy', columns='Month', values='Sale Val', aggfunc='sum', fill_value=0).reindex(index=order, columns=months, fill_value=0)
    if h:
        dec = ov.copy()
        dec['f'] = dec[[months[i] for i in ear]].sum(axis=1)
        dec['l'] = dec[[months[i] for i in lat]].sum(axis=1)
        dec = dec[(dec.f > 0) & (dec.Val >= cfg['declining_min_value']) & (dec.l / dec.f - 1 <= -cfg['declining_min_drop'])].sort_values('Val', ascending=False)
    else:
        dec = ov.iloc[0:0]
    return dict(ip=ip, ov=ov, pm=pm, dec=dec, PDAYS=PDAYS, FASTT=FASTT, MEDT=MEDT)


# ------------------------------------------------------------------ REPORT 6 + 14
def compute_ab_gb(C):
    """Antibiotic usage and generic vs branded tables, plus the substitution savings pairs."""
    s, cfg, months, ML, order = C['s'], C['cfg'], C['months'], C['ML'], C['order']
    n = len(months)
    ear, lat = halves(n)
    h = len(ear)
    AB = set(cfg['antibiotic_classes'])
    OTH = set(cfg['other_antiinfective_classes'])
    s = s.copy()
    s['AI'] = np.where(s['Class Name'].isin(AB), 'Antibiotic', np.where(s['Class Name'].isin(OTH), 'Other anti-infective', ''))
    a = s[s.AI != ''].copy()
    abd = a.groupby(['Pharmacy', 'City', 'Month', 'Cat', 'AI', 'Class Name']).agg(Qty=('Qty', 'sum'), Val=('Sale Val', 'sum')).reset_index()
    tot = s.groupby(['Pharmacy', 'Month', 'Cat']).agg(Val=('Sale Val', 'sum')).reset_index()
    ipd = s[s.Cat == 'IP']
    adm = ipd.groupby('Pharmacy')['Admn#'].nunique().rename('AdmAll')
    abip = a[(a.Cat == 'IP') & (a.AI == 'Antibiotic') & (a.Qty > 0)].groupby('Pharmacy')['Admn#'].nunique().rename('AdmAB')
    abv = a[(a.Cat == 'IP') & (a.AI == 'Antibiotic')].groupby('Pharmacy').agg(Q=('Qty', 'sum'), V=('Sale Val', 'sum'))
    admt = pd.concat([adm, abip, abv], axis=1).reindex(order).fillna(0).reset_index().rename(columns={'index': 'Pharmacy'})
    aa = a[a.AI == 'Antibiotic']
    top = aa.groupby('Item Cd').agg(Name=('Item Name', 'last'), Cls=('Class Name', 'last'), Form=('Form Name', 'last'), Gen=('Generic Name', 'last'),
                                    Pharm=('Pharmacy', 'nunique'), Qty=('Qty', 'sum'), Val=('Sale Val', 'sum')).reset_index().sort_values('Val', ascending=False).head(50)
    tq = aa.pivot_table(index='Item Cd', columns='Month', values='Qty', aggfunc='sum', fill_value=0).reindex(columns=months, fill_value=0) if len(aa) else pd.DataFrame(columns=months)
    top = top.join(tq, on='Item Cd')
    gbd = s.groupby(['Pharmacy', 'Month', 'Group Name']).agg(Qty=('Qty', 'sum'), Val=('Sale Val', 'sum')).reset_index()
    GMAP = cfg['group_category']
    gen_groups = [k for k, v in GMAP.items() if v == 'Generic' and 'DRUG' in k.upper()]
    brand_groups = [k for k, v in GMAP.items() if v == 'Branded']
    sv = s[s['Group Name'].isin(gen_groups + brand_groups)].copy()
    sv['T'] = np.where(sv['Group Name'].isin(gen_groups), 'G', 'B')
    pv = sv.groupby(['Generic Name', 'Form Name', 'T']).agg(Q=('Qty', 'sum'), V=('Sale Val', 'sum')).reset_index()
    if len(pv):
        pw = pv.pivot_table(index=['Generic Name', 'Form Name'], columns='T', values=['Q', 'V'], aggfunc='sum')
        pw.columns = [a_ + b_ for a_, b_ in pw.columns]
        pw = pw.dropna().reset_index()
    else:
        pw = pd.DataFrame(columns=['Generic Name', 'Form Name', 'QB', 'QG', 'VB', 'VG'])
    minq = max(100 * n // 6, 20)
    pw = pw[(pw.QB >= minq) & (pw.QG >= minq)].copy()
    pw['RB'] = pw.VB / pw.QB
    pw['RG'] = pw.VG / pw.QG
    pw = pw[(pw.RG > 0) & (pw.RB > pw.RG)].copy()
    pw['Save'] = (pw.RB - pw.RG) * pw.QB
    pw = pw.sort_values('Save', ascending=False).reset_index(drop=True)
    return dict(s=s, AB=AB, GMAP=GMAP, abd=abd, tot=tot, admt=admt, top=top, gbd=gbd, pw=pw)


# ------------------------------------------------------------------ REPORT 4 + 5
def compute_purchase_salt(C):
    """GRN (purchase) tables by city / item / manufacturer, and salt-wise sales tables."""
    s, g, cfg, months, ML, order = C['s'], C['g'], C['cfg'], C['months'], C['ML'], C['order']
    n = len(months)
    ear, lat = halves(n)
    h = len(ear)
    have_grn = g is not None and len(g) > 0
    cities = C['cities']
    gcities = cm = grncnt = ti = mf = None
    if have_grn:
        gcities = [c for c in cities if c in set(g.City)] + sorted(set(g.City) - set(cities))
        cm = g.groupby(['City', 'Month', 'Item L1']).agg(Lines=('Qty', 'size'), Qty=('Qty', 'sum'), Bonus=('BonusUnits', 'sum'), Val=('Sale Value', 'sum')).reset_index()
        grncnt = g.groupby(['City', 'Month'])['Grn#'].nunique().rename('GRNs').reset_index()
        ti = g.groupby('Item Cd').agg(Name=('Item Name', 'last'), Grp=('Item L1', 'last'), Cls=('Item Class', 'last'), Qty=('Qty', 'sum'), Bonus=('BonusUnits', 'sum'),
                                      Val=('Sale Value', 'sum'), Months=('Month', 'nunique'), Lines=('Qty', 'size')).reset_index().sort_values('Val', ascending=False).head(100).reset_index(drop=True)
        ci = g.pivot_table(index='Item Cd', columns='City', values='Sale Value', aggfunc='sum', fill_value=0).reindex(columns=gcities, fill_value=0)
        ti = ti.join(ci, on='Item Cd')
        gg = g[g['Item Cd'].isin(ti['Item Cd'])].copy()
        gg['E'] = gg.Month.isin([months[i] for i in ear])
        gg['Lt'] = gg.Month.isin([months[i] for i in lat])
        def rate(df, flag):
            d = df[df[flag]]
            tq = d.groupby('Item Cd').Qty.sum()
            tv = d.groupby('Item Cd')['Sale Value'].sum()
            return (tv / tq.replace(0, np.nan))
        ti['R1'] = ti['Item Cd'].map(rate(gg, 'E')) if h else np.nan
        ti['R2'] = ti['Item Cd'].map(rate(gg, 'Lt')) if h else np.nan
        mf = g.groupby('Manufacturer').agg(Items=('Item Cd', 'nunique'), Lines=('Qty', 'size'), Qty=('Qty', 'sum'), Bonus=('BonusUnits', 'sum'), Val=('Sale Value', 'sum')).reset_index().sort_values('Val', ascending=False).head(50).reset_index(drop=True)
    sales_city = s.groupby(['City'])['Sale Val'].sum()
    # salt
    sa = s.groupby('Generic Name').agg(Items=('Item Cd', 'nunique'), Pharm=('Pharmacy', 'nunique'), Qty=('Qty', 'sum'), Val=('Sale Val', 'sum'), Disc=('Discount', 'sum'),
                                       Cls=('Class Name', lambda x: (x.dropna().mode().iat[0] if len(x.dropna()) else '')),
                                       Form=('Form Name', lambda x: (x.dropna().mode().iat[0] if len(x.dropna()) else ''))).reset_index()
    sip = s.pivot_table(index='Generic Name', columns='Cat', values='Sale Val', aggfunc='sum', fill_value=0).reindex(columns=['IP', 'OP'], fill_value=0)
    smv = s.pivot_table(index='Generic Name', columns='Month', values='Sale Val', aggfunc='sum', fill_value=0).reindex(columns=months, fill_value=0)
    sa = sa.join(sip, on='Generic Name').join(smv, on='Generic Name').sort_values('Val', ascending=False).reset_index(drop=True)
    top25 = sa.head(25)['Generic Name'].tolist()
    spm = s[s['Generic Name'].isin(top25)].pivot_table(index='Generic Name', columns='Pharmacy', values='Sale Val', aggfunc='sum', fill_value=0).reindex(index=top25, columns=order, fill_value=0)
    return dict(have_grn=have_grn, gcities=gcities, cm=cm, grncnt=grncnt, ti=ti, mf=mf,
                sales_city=sales_city, sa=sa, top25=top25, spm=spm)


# ------------------------------------------------------------------ PHASE 2: forecast + purchase order
def compute_forecast(C):
    """Next month's demand per item x pharmacy, the suggested purchase order and the transfers to make
    before buying (engine/forecast.py, engine/purchase_order.py). None when switched off in settings."""
    from .forecast import forecast_settings, make_forecast
    from .purchase_order import make_po
    if not forecast_settings(C['cfg'])['enabled']:
        log('  Forecast switched off in settings.json (forecast.enabled) - skipped.')
        return None
    if len(C['months']) < 2:
        log('  Forecast needs at least 2 months of sales - skipped.')
        return None
    F = make_forecast(C)
    P = make_po(C, F)
    return dict(F=F, P=P)
