"""Forecast backtest: which method best predicts next month's demand per item x pharmacy?

    python research/forecast_backtest.py <run folder with tables/sales.parquet> [--out research/results]

How the data is split (rolling origin, no peeking at the future):
  For each test month T = the last 6 months, every method only sees the months before T,
  forecasts month T, and is scored against what actually sold in T. Machine-learning models are
  re-trained at every step on the months before T. So with Jan-Dec data:
     train Jan-Jun -> test Jul,  train Jan-Jul -> test Aug,  ...,  train Jan-Nov -> test Dec.

Scored on units (WAPE, bias) and on value (units x median sale rate), overall and by demand pattern
(smooth / erratic / intermittent / lumpy) and by ABC class; also on the 3-month total (what a
purchase order must cover), against a 'best possible' reference (a forecast that knows each series'
true average: what it still gets wrong is chance), and in a stock simulation with stock carried
over month to month (how often stock runs out and how much stock is held).
"""
import argparse
import os
import time
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings('ignore')
TEST_MONTHS = 6


# ------------------------------------------------------------------ data
def load_panel(run):
    s = pd.read_parquet(os.path.join(run, 'tables', 'sales.parquet'),
                        columns=['date', 'month', 'pharmacy', 'item_cd', 'group_name', 'class_name', 'qty', 'sale_rate'])
    s['key'] = s.pharmacy + '||' + s.item_cd.astype(str)
    months = sorted(s.month.unique())
    Y = s.pivot_table(index='key', columns='month', values='qty', aggfunc='sum', fill_value=0).reindex(columns=months, fill_value=0)
    Y = Y.clip(lower=0)  # returns can make a month negative; demand can't be
    sold = s[s.qty > 0]
    D = sold.groupby(['key', 'month']).date.nunique().unstack(fill_value=0).reindex(index=Y.index, columns=months, fill_value=0)
    info = s.drop_duplicates('key').set_index('key').loc[Y.index, ['pharmacy', 'item_cd', 'group_name', 'class_name']]
    price = s[s.sale_rate > 0].groupby('item_cd').sale_rate.median()
    info['price'] = info.item_cd.map(price).fillna(0).values
    dim = np.array([pd.Period(m).days_in_month for m in months], float)
    return Y.values.astype(float), D.values.astype(float), info, months, dim


# ------------------------------------------------------------------ statistical methods
# Each takes the history H (series x months seen so far) and returns next month's forecast.
def m_naive(H): return H[:, -1]
def m_ma3(H): return H[:, -3:].mean(1)
def m_ma6(H): return H[:, -6:].mean(1)
def m_mean(H): return H.mean(1)


def m_ses(H, a=0.3):
    level = H[:, 0].copy()
    for t in range(1, H.shape[1]):
        level = a * H[:, t] + (1 - a) * level
    return level


def m_holt_damped(H, a=0.3, b=0.1, phi=0.9):
    level, trend = H[:, 0].copy(), np.zeros(len(H))
    for t in range(1, H.shape[1]):
        prev = level
        level = a * H[:, t] + (1 - a) * (level + phi * trend)
        trend = b * (level - prev) + (1 - b) * phi * trend
    return np.maximum(level + phi * trend, 0)


def m_theta(H, a=0.3):
    n = H.shape[1]
    x = np.arange(n) - (n - 1) / 2
    slope = (H * x).sum(1) / (x ** 2).sum()
    return np.maximum(m_ses(H, a) + 0.5 * slope, 0)


def _croston(H, a=0.1, variant='croston'):
    n_s, n_t = H.shape
    z = np.full(n_s, np.nan); p = np.full(n_s, np.nan); q = np.ones(n_s)
    for t in range(n_t):
        y = H[:, t]; nz = y > 0
        first = nz & np.isnan(z)
        z[first], p[first] = y[first], q[first]
        upd = nz & ~first
        z[upd] = a * y[upd] + (1 - a) * z[upd]
        p[upd] = a * q[upd] + (1 - a) * p[upd]
        q = np.where(nz, 1, q + 1)
    f = np.where(np.isnan(z), 0, z / np.where(np.isnan(p), 1, p))
    return f * (1 - a / 2) if variant == 'sba' else f


def m_croston(H): return _croston(H, 0.1)
def m_sba(H): return _croston(H, 0.1, 'sba')


def m_tsb(H, a=0.1, b=0.1):
    prob = (H[:, :1] > 0).astype(float)[:, 0]
    size = np.where(H[:, 0] > 0, H[:, 0], np.nan)
    for t in range(1, H.shape[1]):
        y = H[:, t]; nz = y > 0
        prob = b * nz + (1 - b) * prob
        size = np.where(nz, np.where(np.isnan(size), y, a * y + (1 - a) * size), size)
    return np.nan_to_num(prob * size)


def m_adida(H, k=3):
    """Aggregate to 3-month buckets, forecast the bucket with SES, spread back over the months."""
    n = H.shape[1] // k * k
    B = H[:, -n:].reshape(len(H), -1, k).sum(2)
    return m_ses(B, 0.3) / k


STAT = {'Naive (last month)': m_naive, 'Moving average 3m': m_ma3, 'Moving average 6m': m_ma6, 'Mean of all months': m_mean,
        'Simple exp. smoothing': m_ses, 'Holt damped trend': m_holt_damped, 'Theta': m_theta,
        'Croston': m_croston, 'Croston-SBA': m_sba, 'TSB': m_tsb, 'ADIDA (3m buckets)': m_adida}


# ------------------------------------------------------------------ machine-learning features
def features(Y, D, info, t, dim):
    """Features for forecasting month t from months < t only."""
    H, DH = Y[:, :t], D[:, :t]
    f = {}
    for L in range(1, 7):
        f[f'lag{L}'] = H[:, -L] if t >= L else np.full(len(Y), np.nan)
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
    # network demand for the same item and size of the pharmacy
    g_item = pd.DataFrame(H[:, -3:], index=info.item_cd.values).groupby(level=0).transform('sum').values
    df['item_net_lag1'], df['item_net_mean3'] = g_item[:, -1], g_item.mean(1)
    df['item_pharmacies1'] = pd.Series(H[:, -1] > 0).groupby(info.item_cd.values).transform('sum').values
    df['pharm_total1'] = pd.Series(H[:, -1]).groupby(info.pharmacy.values).transform('sum').values
    df['price'] = info.price.values
    df['pharmacy'] = info.pharmacy.astype('category').cat.codes.values
    df['group'] = info.group_name.astype('category').cat.codes.values
    df['klass'] = info.class_name.astype('category').cat.codes.values
    df['days_in_month'] = dim[t]
    df['month_of_year'] = t % 12
    return df


def ml_models():
    out = {}
    try:
        import xgboost as xgb
        out['XGBoost (Tweedie, global)'] = lambda: xgb.XGBRegressor(
            objective='reg:tweedie', tweedie_variance_power=1.3, n_estimators=400, learning_rate=0.05, max_depth=6,
            subsample=0.8, colsample_bytree=0.8, min_child_weight=5, n_jobs=4, verbosity=0)
    except ImportError:
        pass
    try:
        from catboost import CatBoostRegressor
        out['CatBoost (Tweedie, global)'] = lambda: CatBoostRegressor(
            loss_function='Tweedie:variance_power=1.3', iterations=500, learning_rate=0.08, depth=6, verbose=0, thread_count=4)
    except ImportError:
        pass
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import PoissonRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    out['Hist. gradient boosting (Poisson)'] = lambda: HistGradientBoostingRegressor(loss='poisson', max_iter=300, learning_rate=0.05)
    out['Random forest'] = lambda: make_pipeline(SimpleImputer(strategy='constant', fill_value=0),
                                                 RandomForestRegressor(n_estimators=200, min_samples_leaf=5, n_jobs=4, max_features=0.5))
    out['Poisson regression (linear)'] = lambda: make_pipeline(SimpleImputer(strategy='constant', fill_value=0), StandardScaler(),
                                                               PoissonRegressor(alpha=1e-3, max_iter=300))
    return out


# ------------------------------------------------------------------ scoring
def pattern(H):
    """Syntetos-Boylan demand pattern from the history: ADI = avg gap between sales, CV2 of sizes."""
    nz = H > 0
    cnt = nz.sum(1)
    adi = np.where(cnt > 0, H.shape[1] / np.maximum(cnt, 1), np.inf)
    sizes = np.where(nz, H, np.nan)
    with np.errstate(all='ignore'):
        cv2 = (np.nanstd(sizes, 1) / np.nanmean(sizes, 1)) ** 2
    cv2 = np.nan_to_num(cv2)
    lab = np.where(cnt == 0, 'No sales yet', np.where(adi < 1.32, np.where(cv2 < 0.49, 'Smooth', 'Erratic'),
                                                     np.where(cv2 < 0.49, 'Intermittent', 'Lumpy')))
    return lab


def abc(values):
    order = np.argsort(-values)
    cum = np.cumsum(values[order]) / max(values.sum(), 1e-9)
    lab = np.empty(len(values), object)
    lab[order] = np.where(cum <= 0.8, 'A', np.where(cum <= 0.95, 'B', 'C'))
    lab[values <= 0] = 'C'
    return lab


def wape(F, A, w=None):
    w = np.ones_like(A) if w is None else w
    return np.abs(F - A).dot(w) / max(A.dot(w), 1e-9)


def bias(F, A, w=None):
    w = np.ones_like(A) if w is None else w
    return (F - A).dot(w) / max(A.dot(w), 1e-9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results'))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    Y, D, info, months, dim = load_panel(a.run)
    n_s, n_t = Y.shape
    tests = list(range(n_t - TEST_MONTHS, n_t))
    print(f'{n_s:,} item x pharmacy series, months {months[0]}..{months[-1]}; test months: {[months[t] for t in tests]}')
    price = info.price.values

    preds = {}  # method -> array (series x test months)
    timing = {}
    for name, fn in STAT.items():
        t0 = time.time()
        preds[name] = np.column_stack([fn(Y[:, :t]) for t in tests])
        timing[name] = time.time() - t0

    feats = {t: features(Y, D, info, t, dim) for t in range(3, n_t)}

    def fit_predict(make, t, horizon=1):
        """Train on months before t (only targets fully known before t) and forecast month t.
        horizon=3: the target is the total of 3 months, so the forecast is a 3-month total."""
        last = t - horizon  # last target start month whose whole window is before t
        Xtr = pd.concat([feats[m] for m in range(3, last + 1)])
        ytr = np.concatenate([Y[:, m:m + horizon].sum(1) for m in range(3, last + 1)])
        # train only on series that sold before. New listings (never sold at this pharmacy) are
        # forecast as 0 here: tested, predicting them from other pharmacies' sales made it worse
        # (value WAPE on new listings 119% vs 100% for 0). Handle them at item / network level.
        keep = (Xtr.nz_all > 0).values
        model = make()
        model.fit(Xtr[keep], ytr[keep])
        p = np.clip(model.predict(feats[t]), 0, None)
        p[(feats[t].nz_all == 0).values] = 0
        return p

    # Bias correction needs out-of-sample forecasts for the 2 months before each test month,
    # so these models also forecast May and Jun (calibration only, not scored).
    CALIB = 2
    oos = {}
    models = ml_models()
    for name, make in models.items():
        t0 = time.time()
        calib = name.startswith(('XGBoost', 'Random forest'))
        months_ = list(range(tests[0] - CALIB, n_t)) if calib else tests
        out = {t: fit_predict(make, t) for t in months_}
        preds[name] = np.column_stack([out[t] for t in tests])
        if calib:
            oos[name] = out
        timing[name] = time.time() - t0
        print(f'  {name}: {timing[name]:.0f}s')

    # Improvement 1 - bias correction. Before forecasting month t, compare the model's forecasts for
    # the 2 previous months with what actually sold (value-weighted) and scale by that ratio
    # (kept between 0.7 and 2). Uses only months before t.
    for name, out in oos.items():
        cols = []
        for t in tests:
            past = [t - 2, t - 1]
            Fp = np.column_stack([out[m] for m in past]); Ap = Y[:, past]
            factor = np.clip((Ap * price[:, None]).sum() / max((Fp * price[:, None]).sum(), 1e-9), 0.7, 2.0)
            cols.append(out[t] * factor)
        preds[f'{name} + bias correction'] = np.column_stack(cols)
        timing[f'{name} + bias correction'] = timing[name]

    # Improvement 2 - XGBoost trained directly on 3-month totals (what a purchase order must cover),
    # instead of 3 x a 1-month forecast. Stored as a monthly rate (total / 3).
    xgb_name = next((n for n in models if n.startswith('XGBoost')), None)
    if xgb_name:
        t0 = time.time()
        name = 'XGBoost trained on 3-month totals'
        preds[name] = np.column_stack([fit_predict(models[xgb_name], t, horizon=3) / 3 for t in tests])
        timing[name] = time.time() - t0
        print(f'  {name}: {timing[name]:.0f}s')

    ml_names = list(models)
    if len(ml_names) >= 2:
        preds['Ensemble (XGBoost + CatBoost + TSB)'] = np.mean([preds[n] for n in ml_names[:2]] + [preds['TSB']], 0)

    A = Y[:, tests]
    first_hist = Y[:, :tests[0]]
    pat = pattern(first_hist)
    cls = abc(first_hist.sum(1) * price)
    W = np.repeat(price[:, None], len(tests), 1)
    hist = pat != 'No sales yet'
    items = info.item_cd.values
    A_item = pd.DataFrame(A * W).groupby(items).sum().values

    # Reference, not a real method: a forecast that already knows each series' true average demand
    # over the test months. What it still gets wrong is pure month-to-month chance, so its error is
    # about the lowest any method could reach on this data.
    BEST = 'Best possible (knows the true average)'
    preds[BEST] = np.repeat(A.mean(1, keepdims=True), len(tests), 1)

    # 3-month total: from each origin (start of Jul, Aug, Sep, Oct) forecast the next 3 months
    # together and compare with what sold in those 3 months. The methods give a per-month rate,
    # so the 3-month forecast is 3 x the first month's forecast.
    n3 = len(tests) - 2
    A3 = np.column_stack([A[:, k:k + 3].sum(1) for k in range(n3)])
    W3 = W[:, :n3]

    rows = []
    for name, F in preds.items():
        F_item = pd.DataFrame(F * W).groupby(items).sum().values
        F3 = 3 * F[:, :n3]
        r = {'Method': name, 'Units WAPE': wape(F.ravel(), A.ravel()), 'Value WAPE': wape(F.ravel(), A.ravel(), W.ravel()),
             '3-month value WAPE': wape(F3.ravel(), A3.ravel(), W3.ravel()),
             'Value WAPE (sold before)': wape(F[hist].ravel(), A[hist].ravel(), W[hist].ravel()),
             '3-month value WAPE (sold before)': wape(F3[hist].ravel(), A3[hist].ravel(), W3[hist].ravel()),
             'Value WAPE (new listings)': wape(F[~hist].ravel(), A[~hist].ravel(), W[~hist].ravel()),
             'Value WAPE (item, all pharmacies)': wape(F_item.ravel(), A_item.ravel()),
             'Bias (value)': bias(F.ravel(), A.ravel(), W.ravel()), 'Seconds': round(timing.get(name, 0), 1)}
        for seg in ['Smooth', 'Erratic', 'Intermittent', 'Lumpy']:
            m = pat == seg
            r[f'{seg} WAPE'] = wape(F[m].ravel(), A[m].ravel(), W[m].ravel())
        for c in 'ABC':
            m = cls == c
            r[f'Class {c} WAPE'] = wape(F[m].ravel(), A[m].ravel(), W[m].ravel())
        rows.append(r)
    res = pd.DataFrame(rows).sort_values('Value WAPE').reset_index(drop=True)
    res.index += 1
    # how much of the possible improvement over the 3-month moving average each method achieves
    base, best = res.set_index('Method').loc['Moving average 3m'], res.set_index('Method').loc[BEST]
    for col in ('Value WAPE', '3-month value WAPE'):
        res[f'Share of possible gain ({col})'] = (base[col] - res[col]) / (base[col] - best[col])

    # Stock simulation with stock carried over, for item x pharmacy pairs that sold before the test.
    # Start of each month: order up to target = forecast x (1 + extra cover), in whole units
    # (assumes the order arrives at once; lead time is not known yet). Sales use the stock up to the
    # month's actual demand; what is left carries over to the next month.
    Ah, Wh, cls_h = A[hist], W[hist], cls[hist]
    dem_total = (Ah * Wh).sum()

    def simulate(F, extra):
        """extra(F_month) -> target stock in units for that month. Returns
        (demand covered, share of item-months that ran out, stock held in months of demand,
         demand covered per ABC class)."""
        Fh = F[hist]
        stock = np.zeros(len(Fh))
        held = 0.0
        ran_out = demand_months = 0
        cov_val = np.zeros(len(Fh))
        for k in range(Ah.shape[1]):
            stock = np.maximum(stock, np.ceil(extra(Fh[:, k]) - 1e-9))
            held += (stock * Wh[:, k]).sum()
            sold = np.minimum(stock, Ah[:, k])
            ran_out += ((Ah[:, k] > sold) & (Ah[:, k] > 0)).sum()
            demand_months += (Ah[:, k] > 0).sum()
            cov_val += sold * Wh[:, k]
            stock -= sold
        per_cls = {c: cov_val[cls_h == c].sum() / max((Ah[cls_h == c] * Wh[cls_h == c]).sum(), 1e-9) for c in 'ABC'}
        return cov_val.sum() / dem_total, ran_out / max(demand_months, 1), held / dem_total, per_cls

    # Safety-stock rules compared (improvement 3):
    #   percent  - target = forecast x (1 + p), the same p for every item (the rule used so far)
    #   sqrt     - target = forecast + z x sqrt(forecast): the usual rule for count demand; gives
    #              relatively more buffer to slow items, whose sales swing most
    #   sqrt/ABC - like sqrt, but a separate z for A, B and C items, chosen as the cheapest
    #              combination (least stock) that still reaches the overall goal
    pct_grid = np.round(np.arange(0, 5.01, 0.05), 2)
    z_grid = np.round(np.arange(0, 4.01, 0.1), 2)
    z_cls_grid = np.round(np.arange(0, 4.01, 0.25), 2)
    cls_of = cls_h

    def by_class(zA, zB, zC):
        z = np.where(cls_of == 'A', zA, np.where(cls_of == 'B', zB, zC))
        return lambda f: f + z * np.sqrt(f)

    sim_methods = list(dict.fromkeys(
        [n for n in res.Method if n != BEST][:6] +
        [n for n in ('XGBoost (Tweedie, global) + bias correction', 'Random forest + bias correction',
                     'XGBoost trained on 3-month totals', 'Moving average 3m', 'TSB') if n in preds] + [BEST]))
    sim, need = [], []
    for name in sim_methods:
        F = preds[name]
        runs_p = {c: simulate(F, lambda f, c=c: f * (1 + c)) for c in pct_grid}
        runs_z = {z: simulate(F, lambda f, z=z: f + z * np.sqrt(f)) for z in z_grid}
        for c in (0.0, 0.25, 0.5, 1.0):
            cov, out, held, _ = runs_p[c]
            sim.append({'Method': name, 'Rule': f'forecast + {c:.0%}', 'Demand covered (value)': cov,
                        'Ran out (share of item-months with demand)': out, 'Average stock held (months of demand)': held})
        for goal in (0.90, 0.95):
            for rule, runs, label in (('Same % for all', runs_p, lambda c: f'+{c:.0%}'),
                                      ('Forecast + z x sqrt(forecast)', runs_z, lambda z: f'z = {z}')):
                ok = [k for k in runs if runs[k][0] >= goal]
                if ok:
                    k = min(ok, key=lambda k: runs[k][2])
                    cov, out, held, pc_ = runs[k]
                    need.append({'Method': name, 'Goal': f'{goal:.0%}', 'Safety-stock rule': rule, 'Setting': label(k),
                                 'Average stock held (months of demand)': held, 'Ran out (share of item-months with demand)': out,
                                 'Covered A / B / C': ' / '.join(f'{pc_[c]:.0%}' for c in 'ABC')})
                else:
                    need.append({'Method': name, 'Goal': f'{goal:.0%}', 'Safety-stock rule': rule, 'Setting': 'not reached'})
            # separate z per ABC class: search the grid for the least stock that reaches the goal.
            # Start from the uniform z that reaches it and try lowering / raising each class.
            best_ = None
            for zA in z_cls_grid:
                for zB in z_cls_grid:
                    # for given zA, zB the stock grows with zC, so take the smallest zC that reaches the goal
                    lo, hi = 0, len(z_cls_grid) - 1
                    r_hi = simulate(F, by_class(zA, zB, z_cls_grid[hi]))
                    if r_hi[0] < goal:
                        continue
                    while lo < hi:
                        mid = (lo + hi) // 2
                        r = simulate(F, by_class(zA, zB, z_cls_grid[mid]))
                        if r[0] >= goal:
                            hi, r_hi = mid, r
                        else:
                            lo = mid + 1
                    if best_ is None or r_hi[2] < best_[1][2]:
                        best_ = ((zA, zB, z_cls_grid[hi]), r_hi)
            if best_:
                (zA, zB, zC), (cov, out, held, pc_) = best_
                need.append({'Method': name, 'Goal': f'{goal:.0%}', 'Safety-stock rule': 'Forecast + z x sqrt(forecast), z by ABC class',
                             'Setting': f'z A {zA} / B {zB} / C {zC}', 'Average stock held (months of demand)': held,
                             'Ran out (share of item-months with demand)': out, 'Covered A / B / C': ' / '.join(f'{pc_[c]:.0%}' for c in 'ABC')})
        print(f'  stock simulation: {name} done')
    sim, need = pd.DataFrame(sim), pd.DataFrame(need)

    seg_counts = pd.Series(pat).value_counts()
    seg_val = pd.Series(A.sum(1) * price).groupby(pat).sum() / (A.sum(1) * price).sum()
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
    pc = '{:.1%}'.format
    fmt = {c: pc for c in res.columns if 'WAPE' in c or 'Bias' in c or 'Share' in c}
    print('\nDemand patterns (from the months before the test):')
    print(pd.DataFrame({'series': seg_counts, 'share of test-period value': seg_val}).to_string())
    print('\nRanking (lower WAPE = better; value-weighted is what matters for purchase money):')
    show = ['Method', 'Value WAPE', '3-month value WAPE', 'Value WAPE (sold before)', '3-month value WAPE (sold before)',
            'Value WAPE (item, all pharmacies)', 'Class A WAPE', 'Bias (value)',
            'Share of possible gain (Value WAPE)', 'Share of possible gain (3-month value WAPE)']
    print(res[show].to_string(formatters=fmt))
    sf = {'Demand covered (value)': pc, 'Ran out (share of item-months with demand)': pc, 'Average stock held (months of demand)': '{:.2f}'.format}
    print('\nStock simulation (stock carried over month to month; pairs that sold before the test):')
    print(sim.to_string(index=False, formatters=sf))
    print('\nStock needed to cover 90% / 95% of demand, by method and safety-stock rule (less stock = better):')
    print(need.to_string(index=False, formatters=sf))
    res.to_csv(os.path.join(a.out, 'ranking.csv'), index_label='Rank')
    sim.to_csv(os.path.join(a.out, 'stock_simulation.csv'), index=False)
    need.to_csv(os.path.join(a.out, 'stock_needed.csv'), index=False)
    pd.DataFrame({'series': seg_counts, 'value_share': seg_val}).to_csv(os.path.join(a.out, 'demand_patterns.csv'))

if __name__ == '__main__':
    main()
