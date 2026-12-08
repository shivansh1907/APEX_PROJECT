"""Paths and the two editable configuration files (settings.json, pharmacy_master.csv)."""
import json
import os
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the pharmacy_reports folder
SETTINGS_PATH = os.path.join(ROOT, 'settings.json')
MASTER_PATH = os.path.join(ROOT, 'pharmacy_master.csv')
CACHE_DIR = os.path.join(ROOT, '.cache')


def load_settings(path=SETTINGS_PATH):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def file_cache_dir(cfg=None):
    """The file cache folder, or None when settings.json has "keep_file_cache": false."""
    cfg = cfg if cfg is not None else load_settings()
    return CACHE_DIR if cfg.get('keep_file_cache', True) else None


def load_master(path=MASTER_PATH):
    """Returns ({stock point: (city, pharmacy)}, [stock points in file order])."""
    m = pd.read_csv(path, dtype=str).fillna('')
    return {r.StockPoint.strip(): (r.City.strip(), r.Pharmacy.strip()) for r in m.itertuples()}, list(m.StockPoint.str.strip())
