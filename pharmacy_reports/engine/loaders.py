"""Reading Excel exports, caching them, and recognising what each file is.

Files are recognised by their columns, not their names:
  sales        has a "Bill Dt" column
  GRN          has a "Grn Dt" column
  non-moving   has "Ageing" and "OnHand Qty" columns
"""
import hashlib
import os
import pickle
from multiprocessing import Pool
import pandas as pd
from .common import log, EngineError

try:  # calamine (Rust) reads .xlsx 8-12x faster than openpyxl, with identical values
    import python_calamine  # noqa: F401
    EXCEL_ENGINE = 'calamine'
except ImportError:
    EXCEL_ENGINE = None  # pandas default (openpyxl / xlrd)

CACHE_VERSION = 'v2'  # bump when read_any changes what it returns, so old cache files are not reused


def read_any(path):
    ext = path.lower().rsplit('.', 1)[-1]
    frames = []
    if ext == 'xlsb':
        from pyxlsb import open_workbook
        with open_workbook(path) as wb:
            for i, name in enumerate(wb.sheets, 1):
                with wb.get_sheet(i) as sh:
                    rows = [[c.v for c in r] for r in sh.rows()]
                if len(rows) > 1:
                    df = pd.DataFrame(rows[1:], columns=[str(h).strip() for h in rows[0]])
                    df['_sheet'] = name
                    frames.append(df)
    else:
        for name, df in _read_excel_sheets(path).items():
            df.columns = [str(h).strip() for h in df.columns]
            if len(df):
                df['_sheet'] = name
                frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _read_excel_sheets(path):
    if EXCEL_ENGINE:
        try:
            return pd.read_excel(path, sheet_name=None, engine=EXCEL_ENGINE)
        except Exception:
            pass  # fall back to the default reader for anything calamine cannot open
    return pd.read_excel(path, sheet_name=None)


def file_hash(path):
    """Fingerprint of the file's contents. Uploads save a fresh copy of each file (new modified
    time), so the cache must be keyed by content, not by name + modified time."""
    h = hashlib.blake2b(digest_size=16)
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def load_cached(path, cache_dir):
    """Read a file, keeping a pickle copy keyed by its contents for fast re-runs and re-uploads.
    cache_dir None = file cache switched off (settings: keep_file_cache): just read the file."""
    if not cache_dir:
        return read_any(path)
    os.makedirs(cache_dir, exist_ok=True)
    key = f"{CACHE_VERSION}_{file_hash(path)}.pkl"
    cp = os.path.join(cache_dir, key)
    if os.path.exists(cp):
        with open(cp, 'rb') as f:
            return pickle.load(f)
    df = read_any(path)
    tmp = f'{cp}.{os.getpid()}.tmp'  # write then rename: two workers may read the same file at once
    with open(tmp, 'wb') as f:
        pickle.dump(df, f)
    os.replace(tmp, cp)
    return df


def _worker(a):
    path, cache_dir = a
    try:
        return path, load_cached(path, cache_dir), None
    except Exception as e:  # keep going, report later
        return path, None, repr(e)


def classify(df):
    cols = set(df.columns)
    if 'Bill Dt' in cols:
        return 'sales'
    if 'Grn Dt' in cols:
        return 'grn'
    if 'Ageing' in cols and 'OnHand Qty' in cols:
        return 'nm'
    return None


def is_excel(name):
    n = os.path.basename(name)
    return n.lower().endswith(('.xlsx', '.xls', '.xlsb')) and not n.startswith('~$')


def scan_inputs(inp, cache_dir, workers, on_file=None, preloaded=None):
    """inp: a folder, or a list of (folder_or_file, is_previous_nm_list) pairs.
    on_file(done, total, relative_path, error) is called after each file is read.
    preloaded: {path: DataFrame} already read (kept in memory at upload when the file cache is off)."""
    roots = [(inp, False)] if isinstance(inp, str) else list(inp)
    files = []
    prev_flag = {}
    for root_, is_prev in roots:
        cands = []
        if os.path.isfile(root_):
            cands = [root_]
        else:
            for root, _, names in os.walk(root_, followlinks=True):
                for n in names:
                    cands.append(os.path.join(root, n))
        for pth in cands:
            if is_excel(pth):
                if pth not in prev_flag:
                    files.append(pth)
                prev_flag[pth] = prev_flag.get(pth, False) or is_prev
    inp = os.path.commonpath([os.path.dirname(f) for f in files]) if files else '.'
    files.sort()
    if not files:
        raise EngineError(f'No Excel files found in {inp}. Put the month\'s exports there and run again.')
    log(f'Reading {len(files)} files (large files can take a few minutes the first time)...')
    res = []
    pre = {os.path.normcase(os.path.abspath(k)): v for k, v in (preloaded or {}).items()}

    def got(path, df, err):
        res.append((path, df, err))
        log(f'  read {os.path.relpath(path, inp)}' + (f'  FAILED: {err}' if err else ''))
        if on_file:
            on_file(len(res), len(files), os.path.relpath(path, inp), err)

    to_read = []
    for f in files:
        df = pre.get(os.path.normcase(os.path.abspath(f)))
        if df is not None:
            got(f, df, None)
        else:
            to_read.append(f)
    if to_read:
        with Pool(min(workers, len(to_read))) as pool:
            for path, df, err in pool.imap_unordered(_worker, [(f, cache_dir) for f in to_read]):
                got(path, df, err)
    out = {'sales': [], 'grn': [], 'nm': [], 'nm_prev': []}
    problems = []
    for path, df, err in sorted(res, key=lambda x: x[0]):
        rel = os.path.relpath(path, inp)
        if err or df is None:
            problems.append(f'{rel}: could not be read ({err})')
            continue
        kind = classify(df.rename(columns={'stp': 'Stock Point'}) if 'stp' in df.columns else df)
        if kind is None:
            problems.append(f'{rel}: columns not recognised, file skipped')
            continue
        df = df.copy()
        df['_file'] = rel
        if kind == 'nm' and (prev_flag.get(path) or 'previous' in rel.lower().replace('\\', '/')):
            out['nm_prev'].append(df)
        else:
            out[kind].append(df)
    return out, problems


def inspect_file(path, cache_dir, return_data=False):
    """Quick description of one uploaded file for the upload screen. Also warms the cache,
    so the full run later does not need to read it again. Safe to run in a worker process.
    return_data: also hand back the data itself -> (info, DataFrame or None); used when the file
    cache is off, so the server keeps it in memory until the run instead of on disk."""
    if return_data:
        info, df = _inspect(path, cache_dir)
        return info, (df if not info['error'] else None)
    return _inspect(path, cache_dir)[0]


def _inspect(path, cache_dir):
    from .prep import to_dt
    info = {'kind': None, 'rows': 0, 'stock_points': [], 'months': [], 'locations': [], 'error': None}
    try:
        df = load_cached(path, cache_dir)
    except Exception as e:
        info['error'] = f'Could not be read: {e!r}'
        return info, None
    raw = df
    if 'stp' in df.columns:
        df = df.rename(columns={'stp': 'Stock Point'}) if 'Stock Point' not in df.columns else df
    kind = classify(df)
    info['kind'] = kind
    if kind is None:
        info['error'] = 'Columns not recognised (needs "Bill Dt" for sales, "Grn Dt" for GRN, or "Ageing" + "OnHand Qty" for non-moving)'
        return info, raw
    if kind == 'sales':
        dt = to_dt(df['Bill Dt'])
        ok = dt.notna()
        info['rows'] = int(ok.sum())
        info['months'] = sorted(dt[ok].dt.strftime('%Y-%m').unique().tolist())
        info['stock_points'] = sorted(df.loc[ok, 'Stock Point'].dropna().astype(str).str.strip().unique().tolist())
    elif kind == 'grn':
        dt = to_dt(df['Grn Dt'])
        ok = dt.notna()
        info['rows'] = int(ok.sum())
        info['months'] = sorted(dt[ok].dt.strftime('%Y-%m').unique().tolist())
        if 'Location' in df.columns:
            info['locations'] = sorted(df.loc[ok, 'Location'].dropna().astype(str).str.strip().str.upper().unique().tolist())
    else:
        ok = df['Item Cd'].notna() if 'Item Cd' in df.columns else pd.Series(True, index=df.index)
        info['rows'] = int(ok.sum())
        if 'StockPoint Name' in df.columns:
            info['stock_points'] = sorted(df.loc[ok, 'StockPoint Name'].dropna().astype(str).str.strip().unique().tolist())
    return info, raw
