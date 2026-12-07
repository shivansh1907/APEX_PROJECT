"""Apex pharmacy report engine.

Modules (in the order data flows through them):
  config.py         settings.json + pharmacy_master.csv
  loaders.py        read Excel exports (parallel, cached), recognise file type by columns
  prep.py           clean and combine into one dataset; build the shared context C
  compute.py        the calculations for each report -> pandas DataFrames
  excel_reports.py  write the four Excel workbooks from those DataFrames
  excel_style.py    Excel formatting helpers
  store.py          save cleaned data + report tables as Parquet for the dashboard
  pipeline.py       runs all of the above, with progress reporting
"""
from .common import EngineError
from .pipeline import run_pipeline

__all__ = ['run_pipeline', 'EngineError']
