"""Phase 2 - next month's demand per item x pharmacy (see research/FORECAST_PLAN.md).

What happens on every run:
 1. Monthly panel: units sold per item x pharmacy x month (returns can't make demand negative).
 2. Champion / challenger backtest on the latest months (rolling origin, no peeking): random forest,
    XGBoost + bias correction and the 3-month moving average each forecast the last few months from
    the months before them. Every model is combined with both safety-stock rules (same % for all,
    forecast + z x sqrt(forecast)) and a stock simulation finds how much stock each needs to cover the
    target share of demand. The combination that needs the least stock wins this month.
 3. The winner is trained on all months and forecasts next month. Its backtest errors give the
    10th / 50th / 90th-percentile range and the safety stock by ABC class (conformal intervals:
    the errors are scaled the way the winning rule scales them - by the forecast or by its square root).
 4. The forecast is kept in data/forecasts/ so the next upload can score it against what really sold.

With too little history (or without scikit-learn) the 3-month moving average is used.
Item x pharmacy pairs that never sold are forecast 0 here (the research showed per-pharmacy forecasts
for them only add error); they show up at item level and are served by transfers.
"""
import glob
import os
import time
import warnings
from statistics import NormalDist

import numpy as np
import pandas as pd

from .common import log
from .config import ROOT

DAYS_PER_MONTH = 30.4375
MA3 = 'Moving average 3m'
RF = 'Random forest'
XGB = 'XGBoost + bias correction'
RULE_PCT, RULE_SQRT = 'Same % for all', 'Forecast + z x sqrt(forecast)'

DEFAULTS = {
    'enabled': True,
    'min_months_for_model': 6,     # fewer months of sales -> moving average
    'backtest_months': 3,          # months re-forecast each run to pick the champion and size the range
    'target_coverage': 0.90,       # champion = least stock that still covers this share of demand (value)
    'models': [RF, XGB],           # challengers; the moving average is always tested too
    'service_level': {'A': 0.98, 'B': 0.95, 'C': 0.90},
    'lead_time_days': 7,
    'review_period_days': 30,
    'pack_size': 1,
    'moq': 0,
    'default_shelf_life_months': 18,
    'max_share_of_shelf_life': 0.5,  # never order more than this share of shelf life's worth of sales
    'max_safety_stock_months': 2,    # safety stock at most this many months of forecast demand (lumpy items)
    'inputs_folder': 'po_inputs',    # optional CSVs: stock_on_hand, open_orders, item_terms
    'archive_folder': 'data/forecasts',
}


def forecast_settings(cfg):
    out = dict(DEFAULTS)
    out.update(cfg.get('forecast') or {})
    sl = dict(DEFAULTS['service_level'])
    sl.update(out.get('service_level') or {})
    out['service_level'] = sl
    return out


def item_code(sr):
    """Item codes as clean text ('12345', not '12345.0'), so sales, stock lists and CSVs join up."""
    def one(v):
        if isinstance(v, float):
            if np.isnan(v):
                return ''
            if v.is_integer():
                return str(int(v))
        return str(v).strip()
    u = pd.unique(sr)
    return sr.map({v: one(v) for v in u})


# ------------------------------------------------------------------ panel
def build_panel(s):
    """Y (series x months, units), D (selling days), info (one row per series), months, days in month."""
    d = pd.DataFrame({'pharmacy': s.Pharmacy.values, 'item_cd': item_code(s['Item Cd']).values,
                      'month': s.Month.values, 'qty': s.Qty.fillna(0).values, 'day': s.dt.dt.normalize().values})
    months = sorted(d.month.unique())
    Y = d.pivot_table(index=['pharmacy', 'item_cd'], columns='month', values='qty', aggfunc='sum', fill_value=0)
    Y = Y.reindex(columns=months, fill_value=0).clip(lower=0)
    sold = d[d.qty > 0]
    D = sold.groupby(['pharmacy', 'item_cd', 'month']).day.nunique().unstack(fill_value=0)
    D = D.reindex(index=Y.index, columns=months, fill_value=0)
    codes = item_code(s['Item Cd'])
    order = s.dt.argsort(kind='stable').values
    attr = pd.DataFrame({'item_cd': codes.values[order], 'item_name': s['Item Name'].values[order],
                         'group_name': s['Group Name'].values[order], 'class_name': s['Class Name'].values[order]})
    attr = attr.groupby('item_cd').last()
    pos = s['Sale Rate'] > 0
    price = s.loc[pos, 'Sale Rate'].groupby(codes[pos]).median()
    info = Y.index.to_frame(index=False)
    info = info.join(attr, on='item_cd')
    info['city'] = info.pharmacy.str.split(' | ', regex=False).str[0]
    info['price'] = info.item_cd.map(price).fillna(0).values
    dim = np.array([pd.Period(m).days_in_month for m in months], float)
    return Y.values.astype(float), D.values.astype(float), info, months, dim


# ------------------------------------------------------------------ simple methods
def m_ma3(H):
    return H[:, -3:].mean(1)


def m_ses(H, a=0.3):
    level = H[:, 0].copy()
    for t in range(1, H.shape[1]):
        level = a * H[:, t] + (1 - a) * level
    return level


def m_tsb(H, a=0.1, b=0.1):
    prob = (H[:, 0] > 0).astype(float)
    size = np.where(H[:, 0] > 0, H[:, 0], np.nan)
    for t in range(1, H.shape[1]):
        y = H[:, t]
        nz = y > 0
        prob = b * nz + (1 - b) * prob
        size = np.where(nz, np.where(np.isnan(size), y, a * y + (1 - a) * size), size)
    return np.nan_to_num(prob * size)


def m_sba(H, a=0.1):
    n_s, n_t = H.shape
    z = np.full(n_s, np.nan)
    p = np.full(n_s, np.nan)
    q = np.ones(n_s)
    for t in range(n_t):
        y = H[:, t]
        nz = y > 0
        first = nz & np.isnan(z)
        z[first], p[first] = y[first], q[first]
        upd = nz & ~first
        z[upd] = a * y[upd] + (1 - a) * z[upd]
        p[upd] = a * q[upd] + (1 - a) * p[upd]
        q = np.where(nz, 1, q + 1)
    return np.where(np.isnan(z), 0, z / np.where(np.isnan(p), 1, p)) * (1 - a / 2)


# ------------------------------------------------------------------ features (same as the research backtest)
def features(Y, D, info, t, dim, cats):
    """Features for forecasting month t from months before t only."""
    H, DH = Y[:, :t], D[:, :t]
    n = len(Y)
    f = {}
    for L in range(1, 7):
        f[f'lag{L}'] = H[:, -L] if t >= L else np.full(n, np.nan)
    f['mean3'], f['mean6'], f['mean_all'] = H[:, -3:].mean(1), H[:, -6:].mean(1), H.mean(1)
    f['std6'] = H[:, -6:].std(1)
    f['max6'] = H[:, -6:].max(1)
    f['nz3'], f['nz6'], f['nz_all'] = (H[:, -3:] > 0).sum(1), (H[:, -6:] > 0).sum(1), (H > 0).mean(1)
    nz = H > 0
    last = np.where(nz.any(1), t - 1 - np.argmax(nz[:, ::-1], 1), 99)
    first = np.where(nz.any(1), np.argmax(nz, 1), t)
    f['since_last'], f['age'] = t - 1 - last, t - first
    f['days1'] = DH[:, -1]
    f['days3'] = DH[:, -3:].mean(1)
    f['dayshare1'] = DH[:, -1] / dim[t - 1]
    f['tsb'], f['sba'], f['ses'] = m_tsb(H), m_sba(H), m_ses(H)
    df = pd.DataFrame(f)
    g_item = pd.DataFrame(H[:, -3:], index=info.item_cd.values).groupby(level=0).transform('sum').values
    df['item_net_lag1'], df['item_net_mean3'] = g_item[:, -1], g_item.mean(1)
    df['item_pharmacies1'] = pd.Series(H[:, -1] > 0).groupby(info.item_cd.values).transform('sum').values
    df['pharm_total1'] = pd.Series(H[:, -1]).groupby(info.pharmacy.values).transform('sum').values
    df['price'] = info.price.values
    df['pharmacy'], df['group'], df['klass'] = cats
    df['days_in_month'] = dim[t] if t < len(dim) else DAYS_PER_MONTH
    df['month_of_year'] = t % 12
    return df


def _model_makers(names):
    out = {}
    threads = max(1, (os.cpu_count() or 2))
    if RF in names:
        try:
            from sklearn.ensemble import RandomForestRegressor
            out[RF] = lambda: RandomForestRegressor(n_estimators=100, min_samples_leaf=5, max_features=0.5, n_jobs=threads, random_state=0)
        except ImportError:
            log('  scikit-learn is not installed - random forest skipped (pip install scikit-learn).')
    if XGB in names:
        try:
            import xgboost as xgb
            out[XGB] = lambda: xgb.XGBRegressor(
                objective='reg:tweedie', tweedie_variance_power=1.3, n_estimators=400, learning_rate=0.05, max_depth=6,
                subsample=0.8, colsample_bytree=0.8, min_child_weight=5, n_jobs=threads, verbosity=0, random_state=0)
        except ImportError:
            log('  xgboost is not installed - XGBoost skipped (pip install xgboost).')
    return out


class _Trainer:
    """Fits a model on all months before t (series that sold before) and forecasts month t."""

    def __init__(self, Y, D, info, dim):
        self.Y, self.D, self.info, self.dim = Y, D, info, dim
        self.cats = (info.pharmacy.astype('category').cat.codes.values, info.group_name.astype('category').cat.codes.values,
                     info.class_name.astype('category').cat.codes.values)
        self._f = {}

    def feats(self, t):
        if t not in self._f:
            self._f[t] = features(self.Y, self.D, self.info, t, self.dim, self.cats)
        return self._f[t]

    def fit_predict(self, make, t):
        starts = range(max(3, t - 12), t)  # up to 12 training months
        X = pd.concat([self.feats(m) for m in starts], ignore_index=True)
        y = np.concatenate([self.Y[:, m] for m in starts])
        keep = (X.nz_all > 0).values
        model = make()
        Xk = X[keep]
        model.fit(np.nan_to_num(Xk.values, nan=0.0), y[keep])
        Xt = self.feats(t)
        p = np.clip(model.predict(np.nan_to_num(Xt.values, nan=0.0)), 0, None)
        p[(Xt.nz_all == 0).values] = 0  # never sold here: 0 (covered at item level / by transfers)
        return p


def _bias_factor(oos, Y, price, months_before):
    have = [m for m in months_before if m in oos]
    if not have:
        return 1.0
    Fp = np.column_stack([oos[m] for m in have])
    Ap = Y[:, have]
    return float(np.clip((Ap * price[:, None]).sum() / max((Fp * price[:, None]).sum(), 1e-9), 0.7, 2.0))


# ------------------------------------------------------------------ scoring and stock simulation
def wape(F, A, w=None):
    w = np.ones_like(A) if w is None else w
    return float(np.abs(F - A).ravel().dot(w.ravel()) / max(A.ravel().dot(w.ravel()), 1e-9))


def bias(F, A, w=None):
    w = np.ones_like(A) if w is None else w
    return float((F - A).ravel().dot(w.ravel()) / max(A.ravel().dot(w.ravel()), 1e-9))


def simulate(F, A, W, target):
    """Stock carried over month to month: at the start of each month order up to target(F) in whole units
    (arriving at once); sales use the stock up to the month's demand. Returns
    (share of demand value covered, share of item-months with demand that ran out, stock held in months of demand)."""
    stock = np.zeros(len(F))
    held = covered = 0.0
    ran_out = months_with_demand = 0
    for k in range(A.shape[1]):
        stock = np.maximum(stock, np.ceil(target(F[:, k]) - 1e-9))
        held += (stock * W[:, k]).sum()
        sold = np.minimum(stock, A[:, k])
        ran_out += int(((A[:, k] > sold) & (A[:, k] > 0)).sum())
        months_with_demand += int((A[:, k] > 0).sum())
        covered += (sold * W[:, k]).sum()
        stock -= sold
    dem = max((A * W).sum(), 1e-9)
    return covered / dem, ran_out / max(months_with_demand, 1), held / dem


def stock_needed(F, A, W, goal):
    """Least stock (months of demand) each safety-stock rule needs to cover `goal` of demand value."""
    out = {}
    for rule, grid, make in ((RULE_PCT, np.round(np.arange(0, 5.01, 0.05), 2), lambda c: (lambda f: f * (1 + c))),
                             (RULE_SQRT, np.round(np.arange(0, 4.01, 0.1), 2), lambda z: (lambda f: f + z * np.sqrt(f)))):
        best = None
        for k in grid:  # coverage only grows with k: the first k that reaches the goal needs the least stock
            cov, ro, held = simulate(F, A, W, make(k))
            if cov >= goal:
                best = dict(setting=float(k), covered=cov, ran_out=ro, held=held)
                break
        out[rule] = best
    return out


def scale(F, rule):
    """How each rule expects errors to grow with the forecast."""
    F = np.maximum(np.asarray(F, float), 0.25)
    return F if rule == RULE_PCT else np.sqrt(F)


BANDS = (1.0, 5.0, 20.0)  # forecast size bands (units / month) for the error quantiles


def band(F):
    """Size band of each forecast: errors of a 0.3-unit forecast behave differently from a 300-unit one."""
    return np.digitize(np.asarray(F, float), BANDS).astype(str)


def _fill_k(F, A, w, sc, goal):
    """Smallest k so that stocking F + k x scale serves `goal` of the demand value (fill rate) in the backtest."""
    dem = max((A * w).sum(), 1e-9)
    fill = lambda k: (np.minimum(A, np.maximum(F + k * sc, 0)) * w).sum() / dem
    lo, hi = -1.0, 1.0
    while fill(hi) < goal and hi < 200:
        hi *= 2
    if fill(hi) < goal:
        return hi
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if fill(mid) >= goal else (mid, hi)
    return hi


def residual_quantiles(F, A, rule, levels, w, fill_levels=()):
    """Conformal quantiles of the scaled backtest errors (A - F) / scale(F), overall and per forecast size band,
    for the forecast range; and, per service level, the k that serves that share of demand value (fill rate)
    for the safety stock. Keys: '0.1', '0.9', ... and 'fill:0.98', ..."""
    sc = scale(F, rule)
    r = ((A - F) / sc).ravel()
    b = band(F).ravel()
    W = np.broadcast_to(w[:, None], F.shape).ravel()
    ok = (F.ravel() > 0) | (A.ravel() > 0)
    out = {}
    for k in ['all'] + [str(i) for i in range(len(BANDS) + 1)]:
        m = ok if k == 'all' else ok & (b == k)
        if m.sum() < 30:
            m = ok
        if not m.any():
            out[k] = {str(q): NormalDist().inv_cdf(q) for q in levels}
            continue
        out[k] = {str(q): float(np.quantile(r[m], q)) for q in levels}
        for g in fill_levels:
            out[k][f'fill:{g}'] = float(_fill_k(F.ravel()[m], A.ravel()[m], W[m], sc.ravel()[m], g))
    return out


def quantile_at(q, F, levels, key=''):
    """Scaled-error quantile (key '') or fill-rate k (key 'fill:') for each forecast at its own level."""
    bs = band(F)
    lv = np.broadcast_to(np.asarray(levels, float), bs.shape)
    def one(b, l):
        k = f'{key}{l}'
        return q.get(b, q['all']).get(k, q['all'].get(k, NormalDist().inv_cdf(l)))
    return np.array([one(b, l) for b, l in zip(bs, lv)])


def abc_within(values, groups):
    """ABC class within each group (pharmacy), the same rule as Report 1: A = first 80% of value."""
    df = pd.DataFrame({'v': values, 'g': groups})
    df = df.sort_values(['g', 'v'], ascending=[True, False])
    tot = df.groupby('g').v.transform('sum').replace(0, np.nan)
    cum = df.groupby('g').v.cumsum() / tot
    lab = np.where(cum <= 0.8, 'A', np.where(cum <= 0.95, 'B', 'C'))
    lab = np.where(df.v.values <= 0, 'C', lab)
    return pd.Series(lab, index=df.index).reindex(range(len(values))).values


# ------------------------------------------------------------------ main
def make_forecast(C):
    """Returns a dict with the forecast table, backtest results, the winning model and rule, and the
    accuracy of the forecast an earlier run made for a month that is now in the data."""
    cfg = C['cfg']
    fs = forecast_settings(cfg)
    t0 = time.time()
    Y, D, info, months, dim = build_panel(C['s'])
    n_s, n_t = Y.shape
    price = info.price.values
    target_month = str(pd.Period(months[-1]) + 1)
    notes = []
    log(f'  forecast: {n_s:,} item x pharmacy series, {n_t} months ({months[0]}..{months[-1]}); forecasting {target_month}')
    last_days = C['s'].dt.max().day
    if last_days < dim[-1] - 2:
        notes.append(f'The last month ({months[-1]}) only has sales up to day {last_days}; its demand looks low, so the forecast may be too low.')

    makers = _model_makers(fs['models']) if n_t >= fs['min_months_for_model'] else {}
    if n_t < fs['min_months_for_model']:
        notes.append(f'Only {n_t} months of sales: the 3-month moving average is used (a model needs {fs["min_months_for_model"]}).')
    tr = _Trainer(Y, D, info, dim)

    # ---- champion / challenger backtest on the last B months
    B = int(min(fs['backtest_months'], n_t - 4 if makers else n_t - 1))
    tests = list(range(n_t - B, n_t)) if B >= 1 else []
    preds, oos, timing = {}, {}, {}
    if tests:
        preds[MA3] = np.column_stack([m_ma3(Y[:, :t]) for t in tests])
        for name, make in makers.items():
            t1 = time.time()
            need = tests if name != XGB else sorted(set(range(max(4, tests[0] - 2), n_t)))
            out = {t: tr.fit_predict(make, t) for t in need}
            if name == XGB:
                oos[name] = out
                preds[name] = np.column_stack([out[t] * _bias_factor(out, Y, price, [t - 2, t - 1]) for t in tests])
            else:
                preds[name] = np.column_stack([out[t] for t in tests])
            timing[name] = time.time() - t1
            log(f'  forecast backtest: {name} {timing[name]:.0f}s')

    hist = Y[:, :tests[0]].sum(1) > 0 if tests else Y.sum(1) > 0
    abc_hist = abc_within((Y[:, :tests[0]] if tests else Y).sum(1) * price, info.pharmacy.values)
    rows = []
    goal = float(fs['target_coverage'])
    if tests:
        A = Y[:, tests]
        W = np.repeat(price[:, None], len(tests), 1)
        Ah, Wh = A[hist], W[hist]
        for name, F in preds.items():
            r = {'method': name, 'value_wape': wape(F, A, W), 'units_wape': wape(F, A), 'bias': bias(F, A, W),
                 'value_wape_sold_before': wape(F[hist], Ah, Wh)}
            for c in 'ABC':
                m = abc_hist == c
                r[f'class_{c.lower()}_wape'] = wape(F[m], A[m], W[m]) if m.any() else None
            need = stock_needed(F[hist], Ah, Wh, goal)
            for rule, res in need.items():
                rows.append(r | {'rule': rule, 'reaches_goal': res is not None,
                                 'setting': None if res is None else res['setting'],
                                 'stock_months': None if res is None else res['held'],
                                 'ran_out': None if res is None else res['ran_out'],
                                 'seconds': round(timing.get(name, 0), 1)})
    bt = pd.DataFrame(rows)
    if len(bt):
        ok = bt[bt.reaches_goal]
        if len(ok):
            win = ok.sort_values(['stock_months', 'value_wape']).iloc[0]
        else:
            win = bt[bt.rule == RULE_SQRT].sort_values('value_wape').iloc[0]
            notes.append(f'No method reached {goal:.0%} coverage in the backtest; the most accurate one is used.')
        champion, rule = win.method, win.rule
        bt['champion'] = (bt.method == champion) & (bt.rule == rule)
        bt = bt.sort_values(['reaches_goal', 'stock_months', 'value_wape'], ascending=[False, True, True]).reset_index(drop=True)
    else:
        champion, rule = MA3, RULE_SQRT
        notes.append('Too few months for a backtest: the forecast range uses a normal approximation.')
    log(f'  forecast champion: {champion} with "{rule}"')

    # ---- final forecast for next month: the champion trained on every month
    factor = 1.0
    if champion == MA3:
        F = m_ma3(Y)
    else:
        F = tr.fit_predict(makers[champion], n_t)
        if champion == XGB:
            factor = _bias_factor(oos.get(XGB, {}), Y, price, [n_t - 2, n_t - 1])
            F = F * factor

    # ---- range and safety-stock quantiles from the champion's backtest errors
    sl = fs['service_level']
    levels = [0.1, 0.5, 0.9]
    fills = sorted({float(v) for v in sl.values()})
    if tests:
        Fb = preds[champion][hist]
        q = residual_quantiles(Fb, Y[:, tests][hist], rule, levels, price[hist], fills)
    else:
        q = {'all': {str(l): NormalDist().inv_cdf(l) for l in levels + fills}}
    abc_now = abc_within(Y.sum(1) * price, info.pharmacy.values)
    sc = scale(F, rule)
    p10 = np.maximum(F + quantile_at(q, F, 0.1) * sc, 0)
    p50 = np.maximum(F + quantile_at(q, F, 0.5) * sc, 0)
    p90 = np.maximum(F + quantile_at(q, F, 0.9) * sc, 0)
    zero = F <= 0
    p10[zero] = p50[zero] = p90[zero] = 0

    last3 = Y[:, -3:].mean(1)
    fc = pd.DataFrame({
        'pharmacy': info.pharmacy, 'city': info.city, 'item_cd': info.item_cd, 'item_name': info.item_name,
        'group_name': info.group_name, 'class_name': info.class_name, 'abc_class': abc_now,
        'last_month_qty': Y[:, -1], 'avg_3m_qty': last3, 'months_with_sales': (Y > 0).sum(1),
        'forecast_qty': F, 'p10_qty': p10, 'p50_qty': p50, 'p90_qty': p90,
        'rate': price, 'forecast_value': F * price, 'change_vs_3m': np.where(last3 > 0, F / np.where(last3 > 0, last3, 1) - 1, np.nan),
    })
    fc = fc[(fc.forecast_qty > 0) | (fc.last_month_qty > 0) | (fc.avg_3m_qty > 0)].reset_index(drop=True)
    fc = fc.sort_values(['pharmacy', 'forecast_value'], ascending=[True, False]).reset_index(drop=True)

    by_item = fc.groupby('item_cd').agg(item_name=('item_name', 'first'), group_name=('group_name', 'first'),
                                        pharmacies=('pharmacy', 'nunique'), forecast_qty=('forecast_qty', 'sum'),
                                        avg_3m_qty=('avg_3m_qty', 'sum'), forecast_value=('forecast_value', 'sum'))
    by_item = by_item.sort_values('forecast_value', ascending=False).reset_index()

    accuracy = score_previous(fs, Y, info, months)
    info_out = dict(target_month=target_month, champion=champion, rule=rule, bias_factor=round(factor, 3),
                    backtest_months=[months[t] for t in tests], quantiles=q, history_months=n_t,
                    series=int(n_s), forecast_series=int((F > 0).sum()), seconds=round(time.time() - t0, 1),
                    notes=notes, settings=fs, coverage_goal=goal,
                    forecast_value=float((F * price).sum()), avg_3m_value=float((last3 * price).sum()))
    archive(fs, fc, info_out)
    log(f'  forecast done in {info_out["seconds"]:.0f}s: {info_out["forecast_series"]:,} series with demand')
    return dict(fc=fc, by_item=by_item, backtest=bt, info=info_out, accuracy=accuracy)


# ------------------------------------------------------------------ monthly loop: keep forecasts, score them later
def _archive_dir(fs):
    d = fs['archive_folder']
    return d if os.path.isabs(d) else os.path.join(ROOT, d)


def archive(fs, fc, info):
    try:
        d = _archive_dir(fs)
        os.makedirs(d, exist_ok=True)
        keep = fc[['pharmacy', 'item_cd', 'item_name', 'abc_class', 'forecast_qty', 'p10_qty', 'p90_qty', 'rate']].copy()
        keep['model'] = info['champion']
        keep['made_from'] = info['backtest_months'][-1] if info['backtest_months'] else ''
        keep.to_parquet(os.path.join(d, f'forecast_{info["target_month"]}.parquet'), index=False)
    except Exception as e:  # never stop the run for this
        log(f'  could not keep the forecast for next month\'s accuracy check: {e}')


def score_previous(fs, Y, info, months):
    """The forecast an earlier run made for a month that is now in the data, against what sold."""
    d = _archive_dir(fs)
    have = {os.path.basename(p)[9:16]: p for p in glob.glob(os.path.join(d, 'forecast_????-??.parquet'))}
    done = [m for m in months if m in have]
    if not done:
        return None
    m = done[-1]
    try:
        old = pd.read_parquet(have[m])
    except Exception as e:
        log(f'  could not read the earlier forecast for {m}: {e}')
        return None
    actual = pd.DataFrame({'pharmacy': info.pharmacy, 'item_cd': info.item_cd, 'actual_qty': Y[:, months.index(m)],
                           'rate_now': info.price, 'name_now': info.item_name})
    j = old.merge(actual, on=['pharmacy', 'item_cd'], how='outer')
    j['forecast_qty'] = j.forecast_qty.fillna(0)
    j['actual_qty'] = j.actual_qty.fillna(0)
    j['rate'] = j.rate.fillna(j.rate_now).fillna(0)
    j['item_name'] = j.item_name.fillna(j.name_now)
    j = j[(j.forecast_qty > 0) | (j.actual_qty > 0)].copy()
    j['error_qty'] = j.forecast_qty - j.actual_qty
    j['in_range'] = (j.actual_qty >= j.p10_qty.fillna(0).round() - 1e-9) & (j.actual_qty <= np.ceil(j.p90_qty.fillna(0)) + 1e-9)
    j['forecast_value'] = j.forecast_qty * j.rate
    j['actual_value'] = j.actual_qty * j.rate
    j['abc_class'] = j.abc_class.fillna('New')

    def summ(g):
        F, A, ww = g.forecast_qty.values, g.actual_qty.values, g.rate.values
        return dict(lines=int(len(g)), forecast_value=float((F * ww).sum()), actual_value=float((A * ww).sum()),
                    value_wape=wape(F, A, ww), bias=bias(F, A, ww), in_range=float(g.in_range.mean()) if len(g) else None)

    out = dict(month=m, model=str(old.model.iloc[0]) if 'model' in old and len(old) else '',
               overall=summ(j), by_pharmacy=[{'pharmacy': p} | summ(g) for p, g in j.groupby('pharmacy')],
               by_class=[{'abc_class': c} | summ(g) for c, g in j.groupby('abc_class')])
    out['overall']['units_wape'] = wape(j.forecast_qty.values, j.actual_qty.values)
    rows = j[['pharmacy', 'item_cd', 'item_name', 'abc_class', 'forecast_qty', 'p10_qty', 'p90_qty', 'actual_qty', 'error_qty',
              'in_range', 'rate', 'forecast_value', 'actual_value']].copy()
    rows['abs_error_value'] = (rows.error_qty.abs() * rows.rate)
    out['rows'] = rows.sort_values('abs_error_value', ascending=False).reset_index(drop=True)
    log(f'  forecast for {m} scored against actual sales: value WAPE {out["overall"]["value_wape"]:.0%}, bias {out["overall"]["bias"]:+.0%}')
    return out


warnings.filterwarnings('ignore', category=UserWarning, module='sklearn')
