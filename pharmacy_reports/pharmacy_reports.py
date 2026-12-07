#!/usr/bin/env python3
"""
Apex Hospital pharmacy monthly reports - runs fully offline.

Put the month's exports in the "input" folder (any sub-folders are fine), run this
script, and the Excel reports appear in the "output" folder. The script makes no
network connections and sends no data anywhere.

Files are recognised by their columns, not their names:
  sales        has a "Bill Dt" column
  GRN          has a "Grn Dt" column
  non-moving   has "Ageing" and "OnHand Qty" columns
Non-moving files inside a folder whose name contains "previous" are treated as the
previous month's list (used to show stock that stays non-moving).

The logic lives in the engine/ package; this file is the command-line entry point.
"""
import os
import sys
import argparse
from engine import run_pipeline, EngineError
from engine.config import ROOT
from engine.pipeline import default_workers


def main():
    ap = argparse.ArgumentParser(description='Apex pharmacy monthly reports (runs fully offline).')
    ap.add_argument('--input', default=os.path.join(ROOT, 'input'))
    ap.add_argument('--output', default=os.path.join(ROOT, 'output'))
    ap.add_argument('--sales', nargs='*', default=None, help='Sales folder(s) or file(s)')
    ap.add_argument('--grn', nargs='*', default=None, help='GRN folder or file')
    ap.add_argument('--nm', nargs='*', default=None, help='This month non-moving folder(s)/file(s)')
    ap.add_argument('--nm-prev', nargs='*', default=None, help='Previous non-moving folder(s)/file(s)')
    ap.add_argument('--months', nargs='*', default=None, help='Force months, e.g. --months 2026-09')
    ap.add_argument('--label', default=None)
    ap.add_argument('--nm-label', default=None)
    ap.add_argument('--asof', default=None, help='As-of date YYYY-MM-DD (default: last sales date)')
    ap.add_argument('--workers', type=int, default=default_workers())
    ap.add_argument('--store', default=None, help='Also save dashboard data (Parquet) to this folder')
    opts = ap.parse_args()
    os.makedirs(opts.input, exist_ok=True)
    if opts.sales or opts.grn or opts.nm or opts.nm_prev:
        sources = [(x, False) for x in (opts.sales or []) + (opts.grn or []) + (opts.nm or [])] + [(x, True) for x in (opts.nm_prev or [])]
    else:
        sources = opts.input
    try:
        run_pipeline(sources, opts.output, months=opts.months, asof=opts.asof, label=opts.label,
                     nm_label=opts.nm_label, workers=opts.workers, store_dir=opts.store)
    except EngineError as e:
        sys.exit(str(e))


if __name__ == '__main__':
    main()
