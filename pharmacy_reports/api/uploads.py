"""Upload sessions: a set of files the user dropped in, recognised and checked before a run.

Layout on disk:
  data/uploads/<upload_id>/upload.json        file cards
  data/uploads/<upload_id>/main/<file>        sales, GRN, this month's non-moving lists
  data/uploads/<upload_id>/nm_prev/<file>     last month's non-moving lists (optional)
"""
import hashlib
import json
import os
import shutil
import threading
import uuid
from datetime import datetime
from engine.config import load_master
from engine.loaders import is_excel
from .paths import upload_dir

_lock = threading.Lock()
ROLES = ('main', 'nm_prev')


def _state_path(uid):
    return os.path.join(upload_dir(uid), 'upload.json')


def create():
    uid = datetime.now().strftime('u%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:6]
    os.makedirs(upload_dir(uid))
    st = dict(id=uid, created=datetime.now().isoformat(timespec='seconds'), files={})
    _write(uid, st)
    return st


def load(uid):
    p = _state_path(uid)
    if not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def _write(uid, st):
    tmp = _state_path(uid) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, _state_path(uid))


def file_id(role, name):
    return hashlib.md5(f'{role}/{name.lower()}'.encode()).hexdigest()[:12]


def clean_name(filename):
    """Browsers may send 'folder/sub/file.xlsx' for folder uploads; keep only the file name."""
    name = os.path.basename((filename or '').replace('\\', '/'))
    return name.strip() or None


def target_path(uid, role, name):
    d = os.path.join(upload_dir(uid), role)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def make_card(uid, role, name, size, info):
    """Turn loaders.inspect_file() output into a card for the upload screen."""
    master, _ = load_master()
    kind = info.get('kind')
    issues = []
    if info.get('error'):
        issues.append(info['error'])
    if role == 'nm_prev':
        if kind == 'nm':
            kind = 'nm_prev'
        elif kind is not None:
            issues.append('Added as a previous non-moving list, but this is a ' + {'sales': 'sales', 'grn': 'GRN'}[kind] + ' file. It will be used as that type.')
    sps = info.get('stock_points', [])
    pharmacies = sorted({f'{master[sp][0]} | {master[sp][1]}' for sp in sps if sp in master})
    unmapped = [sp for sp in sps if sp not in master]
    if unmapped:
        issues.append('Stock point not in pharmacy_master.csv: ' + ', '.join(unmapped))
    if kind and not info.get('rows'):
        issues.append('No usable rows found')
    status = 'error' if kind is None else ('warning' if issues else 'ok')
    return dict(id=file_id(role, name), name=name, role=role, size=size, kind=kind, rows=info.get('rows', 0),
                months=info.get('months', []), stock_points=sps, pharmacies=pharmacies, unmapped=unmapped,
                locations=info.get('locations', []), issues=issues, status=status,
                added=datetime.now().isoformat(timespec='seconds'))


def add_cards(uid, cards):
    with _lock:
        st = load(uid)
        for c in cards:
            st['files'][c['id']] = c
        _write(uid, st)
        return st


def remove_file(uid, fid):
    with _lock:
        st = load(uid)
        c = st['files'].pop(fid, None)
        if c:
            p = target_path(uid, c['role'], c['name'])
            if os.path.exists(p):
                os.remove(p)
            forget(uid, p)
        _write(uid, st)
        return c is not None


def delete_upload(uid):
    forget(uid)
    shutil.rmtree(upload_dir(uid), ignore_errors=True)


# ------------------------------------------------------------------ files kept in memory
# With "keep_file_cache": false nothing is written to the .cache folder. Each file is read once
# when it is uploaded and its data is kept here, in the server's memory, until the run finishes.
_mem = {}  # upload id -> {file path: DataFrame}
_mem_lock = threading.Lock()


def remember(uid, path, df):
    with _mem_lock:
        _mem.setdefault(uid, {})[os.path.normcase(os.path.abspath(path))] = df


def in_memory(uid):
    with _mem_lock:
        return dict(_mem.get(uid, {}))


def forget(uid, path=None):
    with _mem_lock:
        if path is None:
            _mem.pop(uid, None)
        elif uid in _mem:
            _mem[uid].pop(os.path.normcase(os.path.abspath(path)), None)


def summary(st):
    """Checklist for the upload screen: what is there, what is missing, can we run?"""
    master, order_sp = load_master()
    expected = []
    for sp in order_sp:
        k = f'{master[sp][0]} | {master[sp][1]}'
        if k not in expected:
            expected.append(k)
    files = list(st['files'].values())
    by = {k: [f for f in files if f['kind'] == k] for k in ('sales', 'grn', 'nm', 'nm_prev')}
    unrecognised = [f for f in files if f['kind'] is None]

    def covered(kind):
        return sorted({p for f in by[kind] for p in f['pharmacies']})

    sales_cov, nm_cov = covered('sales'), covered('nm')
    months = sorted({m for f in by['sales'] for m in f['months']})
    messages = []
    if not by['sales']:
        messages.append(dict(level='error', text='Add at least one sales file (it needs a "Bill Dt" column).'))
    if not by['grn']:
        messages.append(dict(level='warning', text='No GRN file: the purchase analysis will be skipped.'))
    if not by['nm']:
        messages.append(dict(level='warning', text='No non-moving lists: non-moving stock, transfers and near-expiry will be skipped.'))
    miss_sales = [p for p in expected if p not in sales_cov]
    if by['sales'] and miss_sales:
        messages.append(dict(level='warning', text=f'No sales file yet for {len(miss_sales)} pharmacies: ' + '; '.join(miss_sales)))
    miss_nm = [p for p in expected if p not in nm_cov]
    if by['nm'] and miss_nm:
        messages.append(dict(level='warning', text=f'No non-moving list yet for {len(miss_nm)} pharmacies: ' + '; '.join(miss_nm)))
    if unrecognised:
        messages.append(dict(level='error', text=f'{len(unrecognised)} file(s) not recognised and will be skipped.'))
    unm = sorted({u for f in files for u in f.get('unmapped', [])})
    if unm:
        messages.append(dict(level='warning', text='Stock points not in pharmacy_master.csv (shown as "Unmapped"): ' + ', '.join(unm)))
    return dict(
        expected_pharmacies=expected,
        counts={k: len(v) for k, v in by.items()} | {'unrecognised': len(unrecognised)},
        sales_pharmacies=sales_cov, nm_pharmacies=nm_cov, months=months,
        grn_locations=sorted({l for f in by['grn'] for l in f['locations']}),
        ready=bool(by['sales']), messages=messages)


def sources(uid):
    """Arguments for engine.run_pipeline: [(folder, is_previous_nm_list)]."""
    out = []
    for role, prev in (('main', False), ('nm_prev', True)):
        d = os.path.join(upload_dir(uid), role)
        if os.path.isdir(d) and any(is_excel(n) for n in os.listdir(d)):
            out.append((d, prev))
    return out
