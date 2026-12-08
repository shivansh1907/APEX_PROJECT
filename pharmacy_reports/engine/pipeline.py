"""Runs the whole job: read -> prepare -> data check -> compute + write each report -> store.

Used by both the command line (pharmacy_reports.py) and the web API (api/).
`progress(stage, pct, message)` is called as work advances; pct runs 0-100.
"""
import os
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from .common import log, set_log_sink, EngineError
from .config import load_settings, load_master, file_cache_dir
from .loaders import scan_inputs
from .prep import build_context
from .compute import compute_nm, compute_fastslow, compute_ab_gb, compute_purchase_salt, compute_forecast
from .excel_reports import write_nm, write_fastslow, write_ab_gb, write_purchase_salt
from .excel_forecast import write_forecast

# (key, display name, compute, write). Order matches the original tool.
REPORTS = [
    ('nm', 'Reports 2 and 3 (non-moving, transfer, near-expiry)', compute_nm, write_nm),
    ('fastslow', 'Report 1 (ABC and fast/slow moving)', compute_fastslow, write_fastslow),
    ('ab_gb', 'Reports 6 and 14 (antibiotic, generic vs branded)', compute_ab_gb, write_ab_gb),
    ('purchase_salt', 'Reports 4 and 5 (purchase, salt-wise)', compute_purchase_salt, write_purchase_salt),
    ('forecast', 'Demand forecast and purchase order (Phase 2)', compute_forecast, write_forecast),
]


# The only parts of the run context the Excel writers read. Sending just these to the writer
# processes (not the full sales data) keeps the hand-over quick.
_WRITER_KEYS = ('label', 'nm_label', 'outdir', 'tag', 'order', 'months', 'cfg', 'ML', 'cities', 'asof')


def _write_one(key, C_small, d):
    """Runs in a separate process: writes one workbook. Returns (key, path, error_text)."""
    try:
        write = next(w for k, _, _, w in REPORTS if k == key)
        return key, write(C_small, d), None
    except Exception:
        return key, None, traceback.format_exc()


_FILE_PREFIX = {'nm': 'Report_2_3_', 'fastslow': 'Report_1_', 'ab_gb': 'Report_6_14_', 'purchase_salt': 'Report_4_5_',
                'forecast': 'Report_Forecast_PO_'}


def default_workers():
    return max(1, min(4, (os.cpu_count() or 2)))


def run_pipeline(sources, output_dir, months=None, asof=None, label=None, nm_label=None,
                 workers=None, cache_dir='auto', store_dir=None, progress=None, on_log=None, preloaded=None):
    """sources: a folder, or a list of (folder_or_file, is_previous_nm_list) pairs.
    store_dir: if given, the cleaned data and report tables are saved there as Parquet for the dashboard.
    cache_dir: folder for the file cache; None = no file cache; 'auto' = as settings.json keep_file_cache says.
    preloaded: {path: DataFrame} for files already read (kept in memory by the web app).
    Returns a summary dict. Raises EngineError for input problems that stop the run."""
    t0 = time.time()
    token = set_log_sink(on_log) if on_log else None
    prog = progress or (lambda stage, pct, msg: None)
    try:
        cfg = load_settings()
        master, order_sp = load_master()
        if cache_dir == 'auto':
            cache_dir = file_cache_dir(cfg)
        os.makedirs(output_dir, exist_ok=True)
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)

        prog('reading', 2, 'Reading files')
        found, problems = scan_inputs(
            sources, cache_dir, workers or default_workers(),
            on_file=lambda i, n, rel, err: prog('reading', 2 + int(38 * i / n), f'Read {i} of {n}: {rel}'),
            preloaded=preloaded)

        prog('preparing', 42, 'Cleaning and combining data')
        C, lines = build_context(found, problems, cfg, master, order_sp, output_dir,
                                 months=months, asof=asof, label=label, nm_label=nm_label)
        dc_path = os.path.join(output_dir, f'Data_Check_{C["tag"]}.txt')
        with open(dc_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        log('\n'.join(lines))

        done, failed, results = [], [], {}
        names = {k: n for k, n, _, _ in REPORTS}
        # 1. work out every report's numbers (pandas; quick)
        for i, (key, name, compute, _) in enumerate(REPORTS):
            prog('reports', 45 + i * 3, f'Working out {name}')
            log(f'Working out {name} ...')
            try:
                results[key] = compute(C)
                if results[key] is None and key == 'forecast':
                    del results[key]
            except Exception:
                failed.append(name)
                log('  FAILED:\n' + traceback.format_exc())

        # 2. write the workbooks, all at the same time in separate processes (writing .xlsx is slow,
        #    pure-Python work, so threads would not help). Meanwhile this process saves the dashboard data.
        C_small = {k: C.get(k) for k in _WRITER_KEYS}
        todo = [k for k, _, _, _ in REPORTS if k in results]
        written = {}

        def record(key, path, err):
            written[key] = True
            if err:
                failed.append(names[key])
                log(f'  FAILED writing {names[key]}:\n' + err)
            elif path:
                done.append(path)
                log(f'  saved {os.path.basename(path)}')
            elif key == 'nm':
                log('  Non-moving files not found - reports 2 and 3 skipped.')
            elif key == 'forecast':
                log('  Forecast skipped.')
            prog('reports', 60 + int(33 * len(written) / max(1, len(todo))), f'Excel workbooks: {len(written)} of {len(todo)} written')

        n_proc = min(len(todo), workers or default_workers())
        pool = None
        if n_proc > 1:
            try:
                pool = ProcessPoolExecutor(max_workers=n_proc)
            except Exception:
                log('  Could not start writer processes; writing one at a time.')
        prog('reports', 58, f'Writing {len(todo)} Excel workbooks' + (' at the same time' if pool else ''))
        futures = {pool.submit(_write_one, k, C_small, results[k]): k for k in todo} if pool else {}

        stored = []
        try:
            if store_dir:
                log('Saving data for the dashboard ...')
                from .store import save_run_tables
                try:
                    stored = save_run_tables(C, results, store_dir)
                except Exception:
                    failed.append('Dashboard data')
                    log('  FAILED saving dashboard data:\n' + traceback.format_exc())
            if pool:
                for fu in as_completed(futures):
                    try:
                        record(*fu.result())
                    except Exception:  # the writer process itself died
                        k = futures[fu]
                        record(k, None, traceback.format_exc())
            else:
                for k in todo:
                    record(*_write_one(k, C_small, results[k]))
        finally:
            if pool:
                pool.shutdown(wait=True, cancel_futures=True)
        rank = {_FILE_PREFIX[k]: i for i, (k, _, _, _) in enumerate(REPORTS)}
        done.sort(key=lambda p: next((i for pre, i in rank.items() if os.path.basename(p).startswith(pre)), 9))

        secs = time.time() - t0
        log(f'Done in {secs:.0f}s. {len(done)} workbook(s) in {output_dir}')
        prog('done', 100, 'Finished' if not failed else 'Finished with problems')
        return dict(reports=done, failed=failed, data_check=lines, data_check_path=dc_path,
                    months=C['months'], tag=C['tag'], label=C['label'], asof=str(C['asof'].date()),
                    warnings=C['warnings'], tables=stored, seconds=round(secs, 1))
    finally:
        if token is not None:
            from .common import _log_sink
            _log_sink.reset(token)


__all__ = ['run_pipeline', 'EngineError', 'REPORTS']
