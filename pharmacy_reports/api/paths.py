"""Where the web app keeps its files. Everything stays inside the pharmacy_reports folder."""
import os
import re
from engine.config import ROOT, CACHE_DIR  # noqa: F401

DATA_DIR = os.path.join(ROOT, 'data')
UPLOADS_DIR = os.path.join(DATA_DIR, 'uploads')
RUNS_DIR = os.path.join(DATA_DIR, 'runs')
FRONTEND_DIST = os.path.join(ROOT, 'frontend', 'dist')

_ID = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


def safe_id(x):
    """IDs come from URLs; only allow simple names so they can't point outside our folders."""
    if not isinstance(x, str) or not _ID.match(x):
        raise ValueError('bad id')
    return x


def upload_dir(uid):
    return os.path.join(UPLOADS_DIR, safe_id(uid))


def run_dir(rid):
    return os.path.join(RUNS_DIR, safe_id(rid))


for d in (UPLOADS_DIR, RUNS_DIR):
    os.makedirs(d, exist_ok=True)
