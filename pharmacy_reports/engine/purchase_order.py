"""Phase 2 - from next month's forecast to a suggested purchase order (FORECAST_PLAN.md section 4).

For each item x pharmacy with forecast demand:

    demand over (lead time + review period)        forecast x horizon (months)
  + safety stock (at most max_safety_stock_months) sized from the backtest errors so that the ABC class's
                                                   service level (A 98%, B 95%, C 90% by default) of demand
                                                   value would have been served (fill rate), scaled by the
                                                   winning rule
  = target stock
  - stock on hand - stock already on order
  - transfers in from pharmacies holding surplus   (same city first, earliest expiry first)
  = order, rounded up to pack size / minimum order quantity,
    capped so the stock can be sold within part of its shelf life,
    0 for items marked discontinued (flagged).

Stock on hand comes from stock_on_hand.csv when given; otherwise only the non-moving lists are known
(every other item is taken as 0 on hand, so the order is the full target - this is flagged).
Optional CSVs in the inputs folder (settings.json -> forecast.inputs_folder, default po_inputs/):
  stock_on_hand.csv   pharmacy or stock_point, item_cd, qty [, batch, expiry]
  open_orders.csv     pharmacy or stock_point, item_cd, qty
  item_terms.csv      item_cd [, lead_time_days, pack_size, moq, shelf_life_months, discontinued]
"""
import math
import os

import numpy as np
import pandas as pd

from .common import log
from .config import ROOT, load_master
from .forecast import DAYS_PER_MONTH, forecast_settings, item_code, quantile_at, scale
from .prep import to_dt


def _inputs_dir(fs):
    d = fs['inputs_folder']
    return d if os.path.isabs(d) else os.path.join(ROOT, d)


def _read_csv(folder, name, notes):
    p = os.path.join(folder, name)
    if not os.path.isfile(p):
        return None
    try:
        df = pd.read_csv(p, dtype=str).fillna('')
        df.columns = [c.strip().lower().replace(' ', '_') for c in df.columns]
        if 'item_cd' not in df.columns:
            notes.append(f'{name}: no item_cd column - file ignored.')
            return None
        df['item_cd'] = item_code(df.item_cd)
        notes.append(f'{name}: {len(df):,} rows used.')
        return df
    except Exception as e:
        notes.append(f'{name}: could not be read ({e}) - file ignored.')
        return None


def _with_pharmacy(df, name, notes):
    """CSV rows name the pharmacy as 'City | Pharmacy' or by stock point (mapped via pharmacy_master.csv)."""
    if 'pharmacy' in df.columns and df.pharmacy.str.contains(' | ', regex=False).any():
        return df
    if 'stock_point' in df.columns:
        master, _ = load_master()
        df = df.copy()
        df['pharmacy'] = df.stock_point.str.strip().map(lambda sp: f'{master[sp][0]} | {master[sp][1]}' if sp in master else None)
        bad = df.pharmacy.isna().sum()
        if bad:
            notes.append(f'{name}: {bad:,} rows with a stock point not in pharmacy_master.csv were skipped.')
        return df[df.pharmacy.notna()]
    notes.append(f'{name}: needs a "pharmacy" (City | Pharmacy) or "stock_point" column - file ignored.')
    return None


def _num(sr, default=0.0):
    return pd.to_numeric(sr, errors='coerce').fillna(default)


def stock_batches(C, fs, notes):
    """Stock on hand by batch: pharmacy, item_cd, batch, expiry, qty, source. Plus whether it is complete."""
    df = _read_csv(_inputs_dir(fs), 'stock_on_hand.csv', notes)
    if df is not None:
        df = _with_pharmacy(df, 'stock_on_hand.csv', notes)
    if df is not None and 'qty' in df.columns:
        out = pd.DataFrame({'pharmacy': df.pharmacy, 'item_cd': df.item_cd, 'batch': df.get('batch', ''),
                            'expiry': to_dt(df['expiry']) if 'expiry' in df.columns else pd.NaT, 'qty': _num(df.qty)})
        out['source'] = 'stock_on_hand.csv'
        return out[out.qty > 0], True
    nm = C.get('nm')
    if nm is None or nm.empty:
        notes.append('No stock on hand is known (no non-moving lists and no stock_on_hand.csv): every item is taken as 0 on hand.')
        return pd.DataFrame(columns=['pharmacy', 'item_cd', 'batch', 'expiry', 'qty', 'source']), False
    notes.append('Stock on hand is only known for items on the non-moving lists; every other item is taken as 0 on hand, '
                 'so its order is the full target stock. Add stock_on_hand.csv to net off real stock.')
    out = pd.DataFrame({'pharmacy': nm.Pharmacy, 'item_cd': item_code(nm['Item Cd']), 'batch': nm['Batch No'].astype(str),
                        'expiry': nm.Expiry, 'qty': pd.to_numeric(nm['OnHand Qty'], errors='coerce').fillna(0), 'source': 'Non-moving list'})
    return out[out.qty > 0], False


def shelf_life_months(C, fs):
    """Median months from GRN date to expiry, per item (used to cap orders)."""
    g = C.get('g')
    if g is None or g.empty or 'Exp Dt' not in g.columns:
        return pd.Series(dtype=float)
    exp = to_dt(g['Exp Dt'])
    m = (exp - g.grn).dt.days / DAYS_PER_MONTH
    ok = m > 0
    return m[ok].groupby(item_code(g.loc[ok, 'Item Cd'])).median()


def make_po(C, F):
    """F = forecast.make_forecast(C). Returns the PO, the transfer-first plan and the central PO by item."""
    cfg = C['cfg']
    fs = forecast_settings(cfg)
    info, fc = F['info'], F['fc'].copy()
    notes = []
    asof = C['asof']
    rule, q = info['rule'], info['quantiles']
    sl = fs['service_level']

    # ---- terms per item: lead time, pack, MOQ, shelf life, discontinued
    terms = _read_csv(_inputs_dir(fs), 'item_terms.csv', notes)
    t = pd.DataFrame({'item_cd': fc.item_cd.unique()})
    for col, dflt in (('lead_time_days', fs['lead_time_days']), ('pack_size', fs['pack_size']), ('moq', fs['moq'])):
        t[col] = float(dflt)
        if terms is not None and col in terms.columns:
            v = _num(terms.set_index('item_cd')[col], np.nan).groupby(level=0).first()
            t[col] = t.item_cd.map(v).fillna(float(dflt))
    t['pack_size'] = t.pack_size.clip(lower=1)
    life = shelf_life_months(C, fs)
    t['shelf_life_months'] = t.item_cd.map(life)
    if terms is not None and 'shelf_life_months' in terms.columns:
        v = _num(terms.set_index('item_cd').shelf_life_months, np.nan).groupby(level=0).first()
        t['shelf_life_months'] = t.item_cd.map(v).fillna(t.shelf_life_months)
    t['shelf_life_months'] = t.shelf_life_months.fillna(float(fs['default_shelf_life_months']))
    t['discontinued'] = False
    if terms is not None and 'discontinued' in terms.columns:
        v = terms.set_index('item_cd').discontinued.str.strip().str.lower().isin(['1', 'y', 'yes', 'true', 'x']).groupby(level=0).any()
        t['discontinued'] = t.item_cd.map(v).fillna(False).astype(bool)
    fc = fc.merge(t, on='item_cd', how='left')

    # ---- target stock = demand over lead time + review period, plus safety stock at the ABC service level
    H = (fc.lead_time_days + float(fs['review_period_days'])) / DAYS_PER_MONTH
    fc['horizon_months'] = H
    fc['horizon_demand'] = fc.forecast_qty * H
    level = fc.abc_class.map(lambda c: float(sl.get(c, sl['C'])))
    z = quantile_at(q, fc.forecast_qty.values, level.values, key='fill:')
    # errors over H months: sqrt rule scales with sqrt(demand over H); % rule with forecast x sqrt(H)
    sc = np.sqrt(np.maximum(fc.horizon_demand, 0.25)) if rule != 'Same % for all' else scale(fc.forecast_qty, rule) * np.sqrt(H)
    fc['service_level'] = level
    ss = np.maximum(z * sc, 0)
    cap_ss = fc.forecast_qty * float(fs['max_safety_stock_months'])
    fc['safety_capped'] = ss > cap_ss + 1e-9
    fc['safety_stock'] = np.where(fc.forecast_qty > 0, np.minimum(ss, cap_ss), 0)
    fc['target_stock'] = fc.horizon_demand + fc.safety_stock

    # ---- stock on hand and on order
    batches, complete = stock_batches(C, fs, notes)
    if len(batches):
        batches = batches.copy()
        batches['days_to_expiry'] = (batches.expiry - asof).dt.days
        usable = batches.days_to_expiry.isna() | (batches.days_to_expiry > 0)
        on_hand = batches[usable].groupby(['pharmacy', 'item_cd']).qty.sum()
    else:
        on_hand = pd.Series(dtype=float)
    key = pd.MultiIndex.from_arrays([fc.pharmacy, fc.item_cd])
    fc['on_hand'] = on_hand.reindex(key).fillna(0).values
    oo = _read_csv(_inputs_dir(fs), 'open_orders.csv', notes)
    if oo is not None:
        oo = _with_pharmacy(oo, 'open_orders.csv', notes)
    if oo is not None and 'qty' in oo.columns:
        on_order = _num(oo.qty).groupby([oo.pharmacy, oo.item_cd]).sum()
        fc['on_order'] = on_order.reindex(key).fillna(0).values
    else:
        fc['on_order'] = 0.0
        notes.append('Open purchase orders are not known (no open_orders.csv): nothing is taken as already on order.')
    fc['need'] = np.maximum(fc.target_stock - fc.on_hand - fc.on_order, 0)

    # ---- transfers first: surplus = stock beyond the holder's own target, sent to pharmacies that need it
    plan = _transfers(fc, batches, cfg, asof)
    tin = plan.groupby(['to_pharmacy', 'item_cd']).qty.sum() if len(plan) else pd.Series(dtype=float)
    fc['transfer_in'] = tin.reindex(key).fillna(0).values
    tout = plan.groupby(['from_pharmacy', 'item_cd']).qty.sum() if len(plan) else pd.Series(dtype=float)
    fc['transfer_out'] = tout.reindex(key).fillna(0).values

    # ---- order quantity
    net = np.maximum(fc.need - fc.transfer_in, 0)
    fc['net_need'] = net
    pack, moq = fc.pack_size.values, fc.moq.values
    qty = np.where(net > 1e-9, np.maximum(np.ceil(net / pack - 1e-9) * pack, moq), 0)
    cap_units = fc.forecast_qty * fc.shelf_life_months * float(fs['max_share_of_shelf_life']) - fc.on_hand - fc.on_order - fc.transfer_in
    cap = np.maximum(np.floor(np.maximum(cap_units, 0) / pack) * pack, 0)
    capped = (qty > cap) & (qty > 0)
    qty = np.where(capped, cap, qty)
    status = np.select(
        [fc.discontinued & (net > 1e-9), capped & (qty <= 0), capped, qty > 0, (fc.need > 1e-9) & (fc.transfer_in > 0), fc.need <= 1e-9],
        ['Discontinued - check', 'Not ordered: sells too slowly for shelf life', 'Order (capped by shelf life)', 'Order',
         'Covered by transfer', 'Enough stock'], default='No order')
    qty = np.where(fc.discontinued, 0, qty)
    fc['suggested_qty'] = qty
    fc['cap_qty'] = cap
    fc['order_value'] = qty * fc.rate
    fc['status'] = status
    keep = (fc.forecast_qty > 0) & ((fc.suggested_qty > 0) | (fc.transfer_in > 0) | (fc.need > 0) | fc.discontinued)
    po_idx = fc.index[keep]
    po = fc[keep].copy()
    po = po.sort_values(['pharmacy', 'order_value'], ascending=[True, False]).reset_index(drop=True)
    po.insert(0, 'line_id', np.arange(1, len(po) + 1))
    cols = ['line_id', 'pharmacy', 'city', 'item_cd', 'item_name', 'group_name', 'class_name', 'abc_class', 'forecast_qty', 'p10_qty', 'p90_qty',
            'horizon_months', 'horizon_demand', 'service_level', 'safety_stock', 'target_stock', 'on_hand', 'on_order', 'transfer_in',
            'net_need', 'pack_size', 'moq', 'shelf_life_months', 'cap_qty', 'suggested_qty', 'rate', 'order_value', 'status']
    po = po[cols]

    by_item = po[po.suggested_qty > 0].groupby('item_cd').agg(
        item_name=('item_name', 'first'), group_name=('group_name', 'first'), pharmacies=('pharmacy', 'nunique'),
        forecast_qty=('forecast_qty', 'sum'), on_hand=('on_hand', 'sum'), transfer_in=('transfer_in', 'sum'),
        suggested_qty=('suggested_qty', 'sum'), rate=('rate', 'first'), order_value=('order_value', 'sum'))
    by_item = by_item.sort_values('order_value', ascending=False).reset_index()

    summary = dict(
        lines=int((po.suggested_qty > 0).sum()), items=int(po.loc[po.suggested_qty > 0, 'item_cd'].nunique()),
        order_value=float(po.order_value.sum()), order_units=float(po.suggested_qty.sum()),
        transfer_lines=int(len(plan)), transfer_value=float(plan.value.sum()) if len(plan) else 0.0,
        transfer_units=float(plan.qty.sum()) if len(plan) else 0.0,
        capped_lines=int(po.status.str.startswith(('Order (capped', 'Not ordered')).sum()),
        discontinued_lines=int((po.status == 'Discontinued - check').sum()),
        stock_complete=complete, safety_value=float((po.safety_stock * po.rate).sum()),
        demand_value=float((po.horizon_demand * po.rate).sum()), safety_capped_lines=int(fc.loc[po_idx, 'safety_capped'].sum()), horizon_days=float(fs['lead_time_days']) + float(fs['review_period_days']))
    log(f'  purchase order: {summary["lines"]:,} lines, Rs {summary["order_value"]:,.0f} at sale rate; '
        f'{summary["transfer_lines"]:,} transfers first (Rs {summary["transfer_value"]:,.0f})')
    return dict(po=po, by_item=by_item, transfers=plan, summary=summary, notes=notes)


def _transfers(fc, batches, cfg, asof):
    cols = ['from_pharmacy', 'from_city', 'to_pharmacy', 'to_city', 'type', 'item_cd', 'item_name', 'batch', 'expiry',
            'days_to_expiry', 'qty', 'rate', 'value', 'receiver_forecast', 'receiver_need']
    if not len(batches):
        return pd.DataFrame(columns=cols)
    min_days = int(cfg.get('transfer_min_days_to_expiry', 30))
    tgt = fc.set_index(['pharmacy', 'item_cd']).target_stock
    b = batches[(batches.days_to_expiry.isna()) | (batches.days_to_expiry > min_days)].copy()
    b['own_target'] = tgt.reindex(pd.MultiIndex.from_arrays([b.pharmacy, b.item_cd])).fillna(0).values
    need = fc[fc.need > 0].set_index(['pharmacy', 'item_cd'])
    if not len(need) or not len(b):
        return pd.DataFrame(columns=cols)
    b = b[b.item_cd.isin(need.index.get_level_values(1))]
    # the holder keeps its own target, from the latest-expiring batches; the earliest-expiring ones go first
    b = b.sort_values(['pharmacy', 'item_cd', 'expiry'], ascending=[True, True, False], na_position='first')
    keep_left = {}
    surplus = []
    for r in b.itertuples(index=False):
        k = (r.pharmacy, r.item_cd)
        left = keep_left.setdefault(k, math.ceil(r.own_target - 1e-9))
        kept = min(left, r.qty)
        keep_left[k] = left - kept
        if r.qty - kept > 0:
            surplus.append((r.pharmacy, r.item_cd, r.batch, r.expiry, r.days_to_expiry, float(math.floor(r.qty - kept))))
    if not surplus:
        return pd.DataFrame(columns=cols)
    sp = pd.DataFrame(surplus, columns=['pharmacy', 'item_cd', 'batch', 'expiry', 'days', 'qty']).sort_values('expiry', na_position='last')
    cityof = lambda p: p.split(' | ')[0]
    want = {k: math.floor(v + 1e-9) for k, v in need.need.items()}
    by_item = {}
    for (p, it), v in want.items():
        if v > 0:
            by_item.setdefault(it, []).append(p)
    out = []
    names = fc.drop_duplicates('item_cd').set_index('item_cd')
    for r in sp.itertuples(index=False):
        left = r.qty
        takers = by_item.get(r.item_cd, [])
        while left > 0:
            opts = [p for p in takers if p != r.pharmacy and want.get((p, r.item_cd), 0) > 0]
            if not opts:
                break
            same = [p for p in opts if cityof(p) == cityof(r.pharmacy)]
            p = max(same or opts, key=lambda x: want[(x, r.item_cd)])
            qn = min(left, want[(p, r.item_cd)])
            want[(p, r.item_cd)] -= qn
            left -= qn
            rate = float(names.rate.get(r.item_cd, 0))
            out.append(dict(from_pharmacy=r.pharmacy, from_city=cityof(r.pharmacy), to_pharmacy=p, to_city=cityof(p),
                            type='Same city' if cityof(p) == cityof(r.pharmacy) else 'Inter-city', item_cd=r.item_cd,
                            item_name=names.item_name.get(r.item_cd), batch=r.batch, expiry=r.expiry, days_to_expiry=r.days,
                            qty=qn, rate=rate, value=qn * rate, receiver_forecast=float(need.forecast_qty.get((p, r.item_cd), 0)),
                            receiver_need=float(need.need.get((p, r.item_cd), 0))))
    return pd.DataFrame(out, columns=cols)
