"""Runs the whole job: read -> prepare -> data check -> compute + write each report -> store.

Used by both the command line (pharmacy_reports.py) and the web API (api/).
`progress(stage, pct, message)` is called as work advances; pct runs 0-100.
"""
import os
import time
import traceback
from .common import log, set_log_sink, EngineError
from .config import load_settings, load_master, CACHE_DIR
from .loaders import scan_inputs
from .prep import build_context
from .compute import compute_nm, compute_fastslow, compute_ab_gb, compute_purchase_salt
from .excel_reports import write_nm, write_fastslow, write_ab_gb, write_purchase_salt

# (key, display name, compute, write). Order matches the original tool.
REPORTS = [
    ('nm', 'Reports 2 and 3 (non-moving, transfer, near-expiry)', compute_nm, write_nm),
    ('fastslow', 'Report 1 (ABC and fast/slow moving)', compute_fastslow, write_fastslow),
    ('ab_gb', 'Reports 6 and 14 (antibiotic, generic vs branded)', compute_ab_gb, write_ab_gb),
    ('purchase_salt', 'Reports 4 and 5 (purchase, salt-wise)', compute_purchase_salt, write_purchase_salt),
]


def default_workers():
    return max(1, min(4, (os.cpu_count() or 2)))


def run_pipeline(sources, output_dir, months=None, asof=None, label=None, nm_label=None,
                 workers=None, cache_dir=CACHE_DIR, store_dir=None, progress=None, on_log=None):
    """sources: a folder, or a list of (folder_or_file, is_previous_nm_list) pairs.
    store_dir: if given, the cleaned data and report tables are saved there as Parquet for the dashboard.
    Returns a summary dict. Raises EngineError for input problems that stop the run."""
    t0 = time.time()
    token = set_log_sink(on_log) if on_log else None
    prog = progress or (lambda stage, pct, msg: None)
    try:
        cfg = load_settings()
        master, order_sp = load_master()
        os.makedirs(output_dir, exist_ok=True)
        os.makedirs(cache_dir, exist_ok=True)

        prog('reading', 2, 'Reading files')
        found, problems = scan_inputs(
            sources, cache_dir, workers or default_workers(),
            on_file=lambda i, n, rel, err: prog('reading', 2 + int(38 * i / n), f'Read {i} of {n}: {rel}'))

        prog('preparing', 42, 'Cleaning and combining data')
        C, lines = build_context(found, problems, cfg, master, order_sp, output_dir,
                                 months=months, asof=asof, label=label, nm_label=nm_label)
        dc_path = os.path.join(output_dir, f'Data_Check_{C["tag"]}.txt')
        with open(dc_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        log('\n'.join(lines))

        done, failed, results = [], [], {}
        for i, (key, name, compute, write) in enumerate(REPORTS):
            prog('reports', 50 + i * 11, f'Building {name}')
            log(f'Building {name} ...')
            try:
                d = compute(C)
                results[key] = d
                p = write(C, d)
                if p:
                    done.append(p)
                    log(f'  saved {os.path.basename(p)}')
                elif key == 'nm':
                    log('  Non-moving files not found - reports 2 and 3 skipped.')
            except Exception:
                failed.append(name)
                log('  FAILED:\n' + traceback.format_exc())

        stored = []
        if store_dir:
            prog('storing', 95, 'Saving data for the dashboard')
            from .store import save_run_tables
            try:
                stored = save_run_tables(C, results, store_dir)
            except Exception:
                failed.append('Dashboard data')
                log('  FAILED saving dashboard data:\n' + traceback.format_exc())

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
