"""Dashboard queries over a run's Parquet tables, using DuckDB (fast SQL on files, no server).

Every query takes the same optional filters: cities, pharmacies, ip_op ('IP' / 'OP'),
month_from, month_to ('YYYY-MM'). A filter is only applied where the table has that column.
"""
import json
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


class RunData:
    """Opens a run's tables as DuckDB views named after the Parquet files."""

    def __init__(self, rid):
        self.folder = os.path.join(run_dir(rid), 'tables')
        meta = os.path.join(self.folder, 'meta.json')
        if not os.path.exists(meta):
            raise FileNotFoundError('This run has no dashboard data (it may still be running or it failed).')
        with open(meta, encoding='utf-8') as f:
            self.meta = json.load(f)
        self.con = duckdb.connect()
        self.tables = {}
        for name in self.meta['tables']:
            path = os.path.join(self.folder, f'{name}.parquet').replace("'", "''")
            self.con.execute(f"CREATE VIEW {_q(name)} AS SELECT * FROM read_parquet('{path}')")
            self.tables[name] = [r[0] for r in self.con.execute(f'DESCRIBE {_q(name)}').fetchall()]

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


def table(rd, name, f, limit=50, offset=0, sort=None, desc=True, search=None):
    if not rd.has(name):
        raise KeyError(name)
    cols = rd.tables[name]
    w, p = f.where(cols, **TABLE_FILTER_COLS.get(name, {}))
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
