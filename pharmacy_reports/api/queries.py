"""Dashboard queries over a run's Parquet tables, using DuckDB (fast SQL on files, no server).

Every query takes the same optional filters: cities, pharmacies, ip_op ('IP' / 'OP'),
month_from, month_to ('YYYY-MM'). A filter is only applied where the table has that column.
"""
import json
import threading
from collections import OrderedDict
import os
import duckdb
from .paths import run_dir


class Filters:
    def __init__(self, cities=None, pharmacies=None, ip_op=None, month_from=None, month_to=None):
        self.cities = [c for c in (cities or []) if c]
        self.pharmacies = [p for p in (pharmacies or []) if p]
        self.ip_op = ip_op if ip_op in ('IP', 'OP') else None
        self.month_from = month_from or None
        self.month_to = month_to or None

    def where(self, cols, city='city', pharmacy='pharmacy', month='month', alt=None):
        """SQL WHERE clause + params for the columns this table has.
        alt: (city_col2, pharmacy_col2) - match either column (used for transfer from/to)."""
        sql, p = [], []
        for vals, c1, c2 in ((self.cities, city, alt and alt[0]), (self.pharmacies, pharmacy, alt and alt[1])):
            if vals and c1 in cols:
                ph = ','.join('?' * len(vals))
                if c2 and c2 in cols:
                    sql.append(f'({_q(c1)} IN ({ph}) OR {_q(c2)} IN ({ph}))')
                    p += vals + vals
                else:
                    sql.append(f'{_q(c1)} IN ({ph})')
                    p += vals
        if self.ip_op and 'ip_op' in cols:
            sql.append('ip_op = ?')
            p.append(self.ip_op)
        if month in cols:
            if self.month_from:
                sql.append(f'{_q(month)} >= ?')
                p.append(self.month_from)
            if self.month_to:
                sql.append(f'{_q(month)} <= ?')
                p.append(self.month_to)
        return (' WHERE ' + ' AND '.join(sql)) if sql else '', p


def _q(col):
    return '"' + col.replace('"', '""') + '"'


# Open runs, kept between requests: run id -> (meta.json change time, connection, meta, columns).
# Setting up the views reads every Parquet file's schema, which cost 100-300 ms per click before.
_OPEN = OrderedDict()
_OPEN_LOCK = threading.Lock()
_KEEP_OPEN = 4


def _opened(rid, folder, meta_path):
    stamp = os.path.getmtime(meta_path)
    with _OPEN_LOCK:
        hit = _OPEN.get(rid)
        if hit and hit[0] == stamp:
            _OPEN.move_to_end(rid)
            return hit[1:]
        with open(meta_path, encoding='utf-8') as f:
            meta = json.load(f)
        con = duckdb.connect()
        tables = {}
        for name in meta['tables']:
            path = os.path.join(folder, f'{name}.parquet').replace("'", "''")
            con.execute(f"CREATE VIEW {_q(name)} AS SELECT * FROM read_parquet('{path}')")
            tables[name] = [r[0] for r in con.execute(f'DESCRIBE {_q(name)}').fetchall()]
        if hit:
            hit[1].close()
        _OPEN[rid] = (stamp, con, meta, tables)
        while len(_OPEN) > _KEEP_OPEN:
            _OPEN.popitem(last=False)[1][1].close()
        return con, meta, tables


class RunData:
    """A run's tables as DuckDB views named after the Parquet files. Each request gets its own
    cursor on the run's kept connection, so requests running at the same time don't clash."""

    def __init__(self, rid):
        self.folder = os.path.join(run_dir(rid), 'tables')
        meta = os.path.join(self.folder, 'meta.json')
        if not os.path.exists(meta):
            raise FileNotFoundError('This run has no dashboard data (it may still be running or it failed).')
        base, self.meta, self.tables = _opened(rid, self.folder, meta)
        self.con = base.cursor()

    def close(self):
        self.con.close()

    def has(self, name):
        return name in self.tables

    def rows(self, sql, params=()):
        df = self.con.execute(sql, list(params)).fetchdf()
        return json.loads(df.to_json(orient='records', date_format='iso'))

    def one(self, sql, params=()):
        r = self.rows(sql, params)
        return r[0] if r else {}


# ------------------------------------------------------------------ overview
def overview(rd, f):
    m = rd.meta
    out = {'label': m['label'], 'asof': m['asof']}
    k = {}
    w, p = f.where(rd.tables['sales'])
    s = rd.one(f"""SELECT SUM(sale_val) AS sales_value, SUM(discount) AS discount, COUNT(*) AS lines,
                   COUNT(DISTINCT item_cd) FILTER (WHERE qty > 0) AS items_sold,
                   SUM(sale_val) FILTER (WHERE anti_infective = 'Antibiotic') AS antibiotic_value,
                   SUM(sale_val) FILTER (WHERE category = 'Generic' AND group_name ILIKE '%DRUG%') AS generic_value,
                   SUM(sale_val) FILTER (WHERE category = 'Branded') AS branded_value
                   FROM sales{w}""", p)
    k.update(sales_value=s['sales_value'] or 0, discount=s['discount'] or 0, sales_lines=s['lines'], items_sold=s['items_sold'])
    sv = s['sales_value'] or 0
    k['antibiotic_share'] = (s['antibiotic_value'] or 0) / sv if sv else None
    gb = (s['generic_value'] or 0) + (s['branded_value'] or 0)
    k['generic_share'] = (s['generic_value'] or 0) / gb if gb else None

    monthly = rd.rows(f"""SELECT month, SUM(sale_val) AS sales_value,
                          SUM(sale_val) FILTER (WHERE ip_op = 'IP') AS ip_value,
                          SUM(sale_val) FILTER (WHERE ip_op = 'OP') AS op_value,
                          SUM(sale_val) FILTER (WHERE anti_infective = 'Antibiotic') AS antibiotic_value
                          FROM sales{w} GROUP BY month ORDER BY month""", p)
    labels = dict(zip(m['months'], m['month_labels']))
    for r in monthly:
        r['label'] = labels.get(r['month'], r['month'])
    out['monthly'] = monthly
    if len(monthly) >= 2 and monthly[-2]['sales_value']:
        k['last_month_change'] = monthly[-1]['sales_value'] / monthly[-2]['sales_value'] - 1
    else:
        k['last_month_change'] = None

    by_ph = {r['pharmacy']: r for r in rd.rows(f"""SELECT pharmacy, any_value(city) AS city, SUM(sale_val) AS sales_value
                                                    FROM sales{w} GROUP BY pharmacy""", p)}
    if rd.has('nm_detail'):
        w2, p2 = f.where(rd.tables['nm_detail'])
        n = rd.one(f"""SELECT SUM(value) AS idle_value, COUNT(*) AS idle_lines,
                       SUM(value) FILTER (WHERE days_to_expiry < 0) AS expired_value,
                       SUM(value) FILTER (WHERE days_to_expiry BETWEEN 0 AND 90) AS expiring_90_value,
                       SUM(value) FILTER (WHERE days_to_expiry BETWEEN 0 AND {int(m['settings']['near_expiry_days'])}) AS near_expiry_value
                       FROM nm_detail{w2}""", p2)
        k.update({kk: (v or 0) for kk, v in n.items()})
        for r in rd.rows(f'SELECT pharmacy, any_value(city) AS city, SUM(value) AS idle_value FROM nm_detail{w2} GROUP BY pharmacy', p2):
            by_ph.setdefault(r['pharmacy'], {'pharmacy': r['pharmacy'], 'city': r['city']})['idle_value'] = r['idle_value']
    if rd.has('transfer_plan'):
        w3, p3 = f.where(rd.tables['transfer_plan'], city='from_city', pharmacy='from_pharmacy', alt=('to_city', 'to_pharmacy'))
        t = rd.one(f"""SELECT SUM(value) AS transfer_value, COUNT(*) AS transfer_lines,
                       SUM(value) FILTER (WHERE type = 'Same city') AS transfer_same_city_value FROM transfer_plan{w3}""", p3)
        k.update({kk: (v or 0) for kk, v in t.items()})
    if rd.has('generic_savings'):
        k['generic_savings'] = rd.one('SELECT SUM(saving) AS v FROM generic_savings')['v'] or 0  # network-wide figure
    order = {ph: i for i, ph in enumerate(m['pharmacies'])}
    out['by_pharmacy'] = sorted(by_ph.values(), key=lambda r: order.get(r['pharmacy'], 999))
    city = {}
    for r in out['by_pharmacy']:
        c = city.setdefault(r.get('city') or 'Unmapped', {'city': r.get('city') or 'Unmapped', 'sales_value': 0, 'idle_value': 0})
        c['sales_value'] += r.get('sales_value') or 0
        c['idle_value'] += r.get('idle_value') or 0
    out['by_city'] = list(city.values())
    out['kpis'] = k
    return out


# ------------------------------------------------------------------ generic table browser
TABLE_FILTER_COLS = {'transfer_plan': dict(city='from_city', pharmacy='from_pharmacy', alt=('to_city', 'to_pharmacy'))}


def table(rd, name, f, limit=50, offset=0, sort=None, desc=True, search=None, eq=None):
    """eq: ['column:value', ...] exact-match filters (e.g. abc_class:A; repeat a column for any-of), only on columns the table has."""
    if not rd.has(name):
        raise KeyError(name)
    cols = rd.tables[name]
    w, p = f.where(cols, **TABLE_FILTER_COLS.get(name, {}))
    by_col = {}
    for e in eq or []:  # several values for one column = any of them
        c, _, v = e.partition(':')
        if c in cols and v:
            by_col.setdefault(c, []).append(v)
    for c, vals in by_col.items():
        w = (w + ' AND ' if w else ' WHERE ') + f'CAST({_q(c)} AS VARCHAR) IN ({",".join("?" * len(vals))})'
        p += vals
    if search:
        txt = [c for c in cols if c in ('item_cd', 'item_name', 'salt', 'pharmacy', 'city', 'class_name', 'group_name', 'manufacturer',
                                        'from_pharmacy', 'to_pharmacy', 'batch', 'form')]
        if txt:
            cond = ' OR '.join(f'CAST({_q(c)} AS VARCHAR) ILIKE ?' for c in txt)
            w = (w + ' AND ' if w else ' WHERE ') + f'({cond})'
            p += [f'%{search}%'] * len(txt)
    total = rd.one(f'SELECT COUNT(*) AS n FROM {_q(name)}{w}', p)['n']
    order = f' ORDER BY {_q(sort)} {"DESC" if desc else "ASC"} NULLS LAST' if sort in cols else ''
    limit = max(1, min(int(limit), 5000))
    rows = rd.rows(f'SELECT * FROM {_q(name)}{w}{order} LIMIT {limit} OFFSET {max(0, int(offset))}', p)
    return dict(table=name, columns=cols, total=total, limit=limit, offset=offset, rows=rows)


# ------------------------------------------------------------------ report tabs (one per Excel workbook)
def _ph_order(rd, rows, key='pharmacy'):
    order = {ph: i for i, ph in enumerate(rd.meta['pharmacies'])}
    return sorted(rows, key=lambda r: order.get(r.get(key), 999))


def report_moving(rd, f):
    """Report 1: ABC class (by value) and movement class (by frequency), per pharmacy and overall."""
    if not rd.has('item_pharmacy'):
        return {'available': False}
    cols = rd.tables['item_pharmacy']
    if 'abc_class' not in cols:  # run made before v4: classes were value-based Fast / Medium / Slow
        return {'available': True, 'v4': False}
    w, p = f.where(cols)
    per = _ph_order(rd, rd.rows(f"""SELECT pharmacy, any_value(city) AS city,
        COUNT(*) FILTER (WHERE total_qty <> 0) AS items, SUM(value) AS value,
        COUNT(*) FILTER (WHERE abc_class = 'A') AS a, COUNT(*) FILTER (WHERE abc_class = 'B') AS b, COUNT(*) FILTER (WHERE abc_class = 'C') AS c,
        COUNT(*) FILTER (WHERE movement_class = 'Fast') AS fast, COUNT(*) FILTER (WHERE movement_class = 'Medium') AS medium,
        COUNT(*) FILTER (WHERE movement_class = 'Slow') AS slow, COUNT(*) FILTER (WHERE movement_class = 'Non-moving') AS non_moving,
        COUNT(*) FILTER (WHERE trend_flag = 'Declining') AS declining, COUNT(*) FILTER (WHERE trend_flag = 'Rising') AS rising,
        COUNT(*) FILTER (WHERE trend_flag = 'Stopped') AS stopped
        FROM item_pharmacy{w} GROUP BY pharmacy""", p))
    # network-wide classes from item_overall; with a city / pharmacy filter, the within-pharmacy classes
    filtered = bool(f.cities or f.pharmacies)
    src, w2, p2 = ('item_pharmacy', w, p) if filtered else ('item_overall', '', [])
    matrix = rd.rows(f"""SELECT abc_class, movement_class, COUNT(*) AS items, SUM(value) AS value
                         FROM {src}{w2} GROUP BY ALL""", p2)
    trend = rd.rows(f'SELECT trend_flag, COUNT(*) AS items, SUM(value) AS value FROM {src}{w2} GROUP BY trend_flag', p2)
    pdays = sum(_days_in_month(m) for m in rd.meta['months'])
    s = rd.meta['settings']
    return {'available': True, 'v4': True, 'scope': 'pharmacy' if filtered else 'overall', 'by_pharmacy': per, 'matrix': matrix,
            'trend': trend, 'period_days': pdays, 'fast_min': s.get('movement_fast_min_day_share', 0.5),
            'medium_min': s.get('movement_medium_min_day_share', 0.1), 'declining': rd.one('SELECT COUNT(*) AS n FROM declining')['n'] if rd.has('declining') else 0}


def _days_in_month(m):
    import calendar
    y, mo = map(int, m.split('-'))
    return calendar.monthrange(y, mo)[1]


def report_idle(rd, f):
    """Reports 2 + 3: non-moving stock, transfer plan, near-expiry."""
    if not rd.has('nm_detail'):
        return {'available': False}
    near = int(rd.meta['settings']['near_expiry_days'])
    w, p = f.where(rd.tables['nm_detail'])
    k = rd.one(f"""SELECT SUM(value) AS idle_value, COUNT(*) AS idle_lines, COUNT(DISTINCT item_cd) AS items,
                   SUM(value) FILTER (WHERE days_to_expiry < 0) AS expired_value,
                   SUM(value) FILTER (WHERE days_to_expiry BETWEEN 0 AND {near}) AS near_expiry_value,
                   COUNT(*) FILTER (WHERE days_to_expiry BETWEEN 0 AND {near}) AS near_expiry_lines FROM nm_detail{w}""", p)
    per = _ph_order(rd, rd.rows(f"""SELECT pharmacy, any_value(city) AS city, COUNT(*) AS lines, SUM(value) AS value,
                   SUM(value) FILTER (WHERE days_to_expiry < 0) AS expired_value,
                   SUM(value) FILTER (WHERE days_to_expiry BETWEEN 0 AND {near}) AS near_expiry_value,
                   SUM(value) FILTER (WHERE transfer_option IN ('Same city', 'Other city')) AS transferable_value
                   FROM nm_detail{w} GROUP BY pharmacy""", p))
    buckets = rd.rows(f'SELECT expiry_bucket AS bucket, COUNT(*) AS lines, SUM(value) AS value FROM nm_detail{w} GROUP BY 1 ORDER BY 1', p)
    options = rd.rows(f'SELECT transfer_option AS option, COUNT(*) AS lines, SUM(value) AS value FROM nm_detail{w} GROUP BY 1 ORDER BY value DESC NULLS LAST', p)
    t = {}
    if rd.has('transfer_plan'):
        w3, p3 = f.where(rd.tables['transfer_plan'], **TABLE_FILTER_COLS['transfer_plan'])
        t = rd.one(f"""SELECT SUM(value) AS transfer_value, COUNT(*) AS transfer_lines,
                       SUM(value) FILTER (WHERE type = 'Same city') AS same_city_value FROM transfer_plan{w3}""", p3)
    return {'available': True, 'near_expiry_days': near, 'kpis': {kk: (v or 0) for kk, v in (k | t).items()},
            'by_pharmacy': per, 'buckets': buckets, 'options': options}


def report_purchase_salt(rd, f):
    """Reports 4 + 5: purchases (GRN) and salt-wise sales."""
    out = {'available': True, 'have_grn': rd.has('grn')}
    if rd.has('grn'):
        w, p = f.where(rd.tables['grn'])
        out['kpis'] = rd.one(f"""SELECT SUM(sale_value) AS value, COUNT(*) AS lines, COUNT(DISTINCT grn_no) AS grns,
                                 COUNT(DISTINCT item_cd) AS items, SUM(qty) AS qty, SUM(bonus_units) AS bonus_units FROM grn{w}""", p)
        out['by_city'] = rd.rows(f"""SELECT city, SUM(sale_value) AS value, COUNT(DISTINCT grn_no) AS grns, COUNT(*) AS lines,
                                     SUM(bonus_units) AS bonus_units FROM grn{w} GROUP BY city ORDER BY value DESC""", p)
        out['by_month'] = rd.rows(f'SELECT month, SUM(sale_value) AS value FROM grn{w} GROUP BY month ORDER BY month', p)
        out['by_group'] = rd.rows(f'SELECT COALESCE(group_name, \'(none)\') AS group_name, SUM(sale_value) AS value, COUNT(*) AS lines FROM grn{w} GROUP BY 1 ORDER BY value DESC', p)
    if rd.has('salt_summary'):
        out['salt_kpis'] = rd.one("""SELECT COUNT(*) AS salts, SUM(value) AS value,
                                     COUNT(*) FILTER (WHERE cum_share <= 0.8) AS salts_80 FROM salt_summary""")
    w, p = f.where(rd.tables['sales'])
    out['top_salts'] = rd.rows(f"""SELECT salt, SUM(sale_val) AS value, SUM(qty) AS qty, COUNT(DISTINCT item_cd) AS items
                                   FROM sales{w} {'AND' if w else 'WHERE'} salt IS NOT NULL GROUP BY salt ORDER BY value DESC LIMIT 15""", p)
    return out


def report_clinical(rd, f):
    """Reports 6 + 14: antibiotic usage and generic vs branded."""
    w, p = f.where(rd.tables['sales'])
    per = _ph_order(rd, rd.rows(f"""SELECT pharmacy, any_value(city) AS city, SUM(sale_val) AS sales_value,
        SUM(sale_val) FILTER (WHERE anti_infective = 'Antibiotic') AS antibiotic_value,
        SUM(sale_val) FILTER (WHERE anti_infective = 'Other anti-infective') AS other_ai_value,
        SUM(sale_val) FILTER (WHERE category = 'Generic' AND group_name ILIKE '%DRUG%') AS generic_value,
        SUM(sale_val) FILTER (WHERE category = 'Branded') AS branded_value
        FROM sales{w} GROUP BY pharmacy""", p))
    adm = {}
    if rd.has('antibiotic_admissions'):
        w2, p2 = f.where(rd.tables['antibiotic_admissions'])
        adm = {r['pharmacy']: r for r in rd.rows(f'SELECT * FROM antibiotic_admissions{w2}', p2)}
    for r in per:
        a = adm.get(r['pharmacy'], {})
        r.update(admissions=a.get('admissions'), admissions_with_antibiotic=a.get('admissions_with_antibiotic'),
                 pct_with_antibiotic=a.get('pct_with_antibiotic'), value_per_admission=a.get('value_per_admission'))
    tot = lambda k: sum((r.get(k) or 0) for r in per)
    sv, gb = tot('sales_value'), tot('generic_value') + tot('branded_value')
    adm_all, adm_ab = tot('admissions'), tot('admissions_with_antibiotic')
    k = dict(sales_value=sv, antibiotic_value=tot('antibiotic_value'), antibiotic_share=tot('antibiotic_value') / sv if sv else None,
             other_ai_value=tot('other_ai_value'), admissions=adm_all, admissions_with_antibiotic=adm_ab,
             pct_with_antibiotic=adm_ab / adm_all if adm_all else None, generic_value=tot('generic_value'), branded_value=tot('branded_value'),
             generic_share=tot('generic_value') / gb if gb else None)
    if rd.has('generic_savings'):
        s = rd.one('SELECT SUM(saving) AS saving, COUNT(*) FILTER (WHERE counted) AS pairs FROM generic_savings')
        k.update(generic_savings=s['saving'] or 0, savings_pairs=s['pairs'])
    classes = rd.rows(f"""SELECT class_name, anti_infective, SUM(sale_val) AS value, SUM(qty) AS qty
                          FROM sales{w} {'AND' if w else 'WHERE'} anti_infective <> '' GROUP BY ALL ORDER BY value DESC""", p)
    return {'available': True, 'kpis': k, 'by_pharmacy': per, 'classes': classes}


REPORTS = {'moving': report_moving, 'idle': report_idle, 'purchase_salt': report_purchase_salt, 'clinical': report_clinical}
