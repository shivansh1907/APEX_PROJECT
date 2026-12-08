"""Apex Pharmacy Dashboard - web API (FastAPI). Runs on this computer only (127.0.0.1).

Start it with:  python run_server.py      then open http://127.0.0.1:8000/docs to try the API.

Flow:
  POST /api/uploads                         start an upload session
  POST /api/uploads/{id}/files              add files (drag & drop); each is recognised and checked
  GET  /api/uploads/{id}                    file cards + checklist (ready to run?)
  POST /api/uploads/{id}/process            start a run -> run_id
  GET  /api/runs/{run_id}/events            live progress (Server-Sent Events)
  GET  /api/runs/{run_id}/overview          dashboard numbers (with filters)
  GET  /api/runs/{run_id}/tables/{name}     any report table, paged / sorted / searched
  GET  /api/runs/{run_id}/reports/{file}    download an Excel workbook
  GET  /api/runs/{run_id}/forecast/po       purchase-order lines (to edit)
  POST /api/runs/{run_id}/forecast/po/export  the purchase order with edited quantities, as .xlsx or .csv
"""
import asyncio
import json
import os
from concurrent.futures import ProcessPoolExecutor
from contextlib import asynccontextmanager
import io
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
import pandas as pd
from pydantic import BaseModel

from engine.config import load_settings, load_master, file_cache_dir
from engine.loaders import inspect_file, is_excel
from . import uploads, queries
from .jobs import jobs
from .paths import FRONTEND_DIST, run_dir, safe_id

_inspect_pool: Optional[ProcessPoolExecutor] = None

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _code_stamp():
    """Latest change time of the server's Python code. If it moves after start-up, the running
    server is older than the code on disk and must be restarted."""
    t = 0.0
    for sub in ('api', 'engine'):
        d = os.path.join(_HERE, sub)
        for n in os.listdir(d):
            if n.endswith('.py'):
                t = max(t, os.path.getmtime(os.path.join(d, n)))
    return t


_STARTED_CODE = _code_stamp()


@asynccontextmanager
async def lifespan(app):
    global _inspect_pool
    _inspect_pool = ProcessPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 2)))
    yield
    _inspect_pool.shutdown(cancel_futures=True)


app = FastAPI(title='Apex Pharmacy Dashboard API', version='1.0', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'],
                   allow_methods=['*'], allow_headers=['*'])


def _bad_id(x):
    try:
        return safe_id(x)
    except ValueError:
        raise HTTPException(404, 'Not found')


def _upload_or_404(uid):
    st = uploads.load(_bad_id(uid))
    if st is None:
        raise HTTPException(404, 'Upload not found')
    return st


def _filters(city, pharmacy, ip_op, month_from, month_to):
    return queries.Filters(city, pharmacy, ip_op, month_from, month_to)


def _open_run(rid):
    _bad_id(rid)
    try:
        return queries.RunData(rid)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))


# ------------------------------------------------------------------ general
@app.get('/api/health')
def health():
    return {'ok': True, 'code_changed': _code_stamp() > _STARTED_CODE}


@app.get('/api/settings')
def get_settings():
    master, order = load_master()
    return {'settings': load_settings(),
            'master': [{'stock_point': sp, 'city': master[sp][0], 'pharmacy': master[sp][1]} for sp in order]}


# ------------------------------------------------------------------ uploads
@app.post('/api/uploads')
def new_upload():
    st = uploads.create()
    return st | {'summary': uploads.summary(st)}


@app.get('/api/uploads/{uid}')
def get_upload(uid: str):
    st = _upload_or_404(uid)
    return st | {'summary': uploads.summary(st)}


@app.delete('/api/uploads/{uid}')
def delete_upload(uid: str):
    _upload_or_404(uid)
    uploads.delete_upload(uid)
    return {'deleted': uid}


@app.post('/api/uploads/{uid}/files')
async def add_files(uid: str, files: List[UploadFile] = File(...), role: str = Form('main')):
    """role: 'main' (sales, GRN, this month's non-moving) or 'nm_prev' (last month's non-moving lists).
    File types are recognised from their columns, so one drop can mix sales, GRN and non-moving files."""
    _upload_or_404(uid)
    if role not in uploads.ROLES:
        raise HTTPException(400, f'role must be one of {uploads.ROLES}')
    saved, skipped = [], []
    for f in files:
        name = uploads.clean_name(f.filename)
        if not name or not is_excel(name):
            skipped.append({'name': f.filename, 'reason': 'Not an Excel file (.xlsx, .xls, .xlsb)'})
            continue
        path = uploads.target_path(uid, role, name)
        size = 0
        with open(path, 'wb') as out:
            while chunk := await f.read(1 << 20):
                out.write(chunk)
                size += len(chunk)
        saved.append((name, path, size))
    loop = asyncio.get_running_loop()
    cache = file_cache_dir()
    keep_in_memory = cache is None  # file cache off: hold the data in memory until the run instead
    got = await asyncio.gather(*[loop.run_in_executor(_inspect_pool, inspect_file, path, cache, keep_in_memory)
                                 for _, path, _ in saved])
    infos = []
    for (_, path, _), g in zip(saved, got):
        if keep_in_memory:
            info, df = g
            if df is not None:
                uploads.remember(uid, path, df)
        else:
            info = g
        infos.append(info)
    cards = [uploads.make_card(uid, role, name, size, info) for (name, _, size), info in zip(saved, infos)]
    st = uploads.add_cards(uid, cards)
    return {'added': cards, 'skipped': skipped, 'summary': uploads.summary(st)}


@app.delete('/api/uploads/{uid}/files/{fid}')
def remove_file(uid: str, fid: str):
    _upload_or_404(uid)
    if not uploads.remove_file(uid, _bad_id(fid)):
        raise HTTPException(404, 'File not found')
    return {'summary': uploads.summary(uploads.load(uid))}


class ProcessOptions(BaseModel):
    months: Optional[List[str]] = None   # e.g. ["2026-10"]; empty = every month in the sales files
    asof: Optional[str] = None           # YYYY-MM-DD; empty = last sales date
    label: Optional[str] = None


@app.post('/api/uploads/{uid}/process')
def process(uid: str, opts: ProcessOptions):
    st = _upload_or_404(uid)
    if not uploads.summary(st)['ready']:
        raise HTTPException(400, 'Add at least one sales file before running.')
    rid = jobs.submit(uid, uploads.sources(uid), months=opts.months or None, asof=opts.asof, label=opts.label,
                      preloaded=uploads.in_memory(uid))
    return {'run_id': rid}


# ------------------------------------------------------------------ runs
@app.get('/api/runs')
def list_runs():
    return jobs.list()


@app.get('/api/runs/{rid}')
def get_run(rid: str):
    st = jobs.get(_bad_id(rid))
    if st is None:
        raise HTTPException(404, 'Run not found')
    return st


@app.get('/api/runs/{rid}/events')
async def run_events(rid: str):
    """Server-Sent Events: one JSON message per change (status, stage, pct, message, new log lines)."""
    if jobs.get(_bad_id(rid)) is None:
        raise HTTPException(404, 'Run not found')

    async def stream():
        version, sent = -1, 0
        while True:
            st = jobs.get(rid)
            if st.get('version', 0) != version or st['status'] not in ('queued', 'running'):
                version = st.get('version', 0)
                off = st.get('log_offset', 0)
                new = st['log'][max(0, sent - off):]
                sent = off + len(st['log'])
                msg = {k: st.get(k) for k in ('id', 'status', 'stage', 'pct', 'message', 'error')} | {'log': new}
                yield f'data: {json.dumps(msg, default=str)}\n\n'
            if st['status'] not in ('queued', 'running'):
                break
            await asyncio.sleep(0.4)

    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache'})


@app.get('/api/runs/{rid}/data-check')
def data_check(rid: str):
    st = get_run(rid)
    res = st.get('result') or {}
    return {'lines': res.get('data_check', []), 'warnings': res.get('warnings', {}), 'failed': res.get('failed', []),
            'status': st['status'], 'error': st.get('error')}


@app.get('/api/runs/{rid}/reports')
def list_reports(rid: str):
    d = os.path.join(run_dir(_bad_id(rid)), 'reports')
    if not os.path.isdir(d):
        raise HTTPException(404, 'Run not found')
    return [{'name': n, 'size': os.path.getsize(os.path.join(d, n))} for n in sorted(os.listdir(d))]


@app.get('/api/runs/{rid}/reports/{name}')
def download_report(rid: str, name: str):
    d = os.path.join(run_dir(_bad_id(rid)), 'reports')
    if not os.path.isdir(d) or name not in os.listdir(d):  # only files that really are in the folder
        raise HTTPException(404, 'Report not found')
    return FileResponse(os.path.join(d, name), filename=name)


@app.get('/api/runs/{rid}/filters')
def run_filters(rid: str):
    rd = _open_run(rid)
    try:
        m = rd.meta
        return {k: m[k] for k in ('months', 'month_labels', 'cities', 'pharmacies', 'pharmacy_city', 'asof', 'label', 'tables', 'counts')}
    finally:
        rd.close()


@app.get('/api/runs/{rid}/overview')
def run_overview(rid: str, city: Optional[List[str]] = Query(None), pharmacy: Optional[List[str]] = Query(None),
                 ip_op: Optional[str] = None, month_from: Optional[str] = None, month_to: Optional[str] = None):
    rd = _open_run(rid)
    try:
        return queries.overview(rd, _filters(city, pharmacy, ip_op, month_from, month_to))
    finally:
        rd.close()


@app.get('/api/runs/{rid}/report/{key}')
def run_report(rid: str, key: str, city: Optional[List[str]] = Query(None), pharmacy: Optional[List[str]] = Query(None),
               ip_op: Optional[str] = None, month_from: Optional[str] = None, month_to: Optional[str] = None):
    """Summary numbers for one report tab: moving (Report 1), idle (2+3), purchase_salt (4+5), clinical (6+14),
    forecast (Phase 2: forecast, purchase order, transfers first, accuracy)."""
    if key not in queries.REPORTS:
        raise HTTPException(404, f'Unknown report "{key}". Use one of: {", ".join(queries.REPORTS)}')
    rd = _open_run(rid)
    try:
        return queries.REPORTS[key](rd, _filters(city, pharmacy, ip_op, month_from, month_to))
    finally:
        rd.close()


@app.get('/api/runs/{rid}/tables/{name}')
def run_table(rid: str, name: str, limit: int = 50, offset: int = 0, sort: Optional[str] = None, desc: bool = True,
              search: Optional[str] = None, city: Optional[List[str]] = Query(None), pharmacy: Optional[List[str]] = Query(None),
              ip_op: Optional[str] = None, month_from: Optional[str] = None, month_to: Optional[str] = None,
              eq: Optional[List[str]] = Query(None)):
    rd = _open_run(rid)
    try:
        return queries.table(rd, name, _filters(city, pharmacy, ip_op, month_from, month_to), limit, offset, sort, desc, search, eq)
    except KeyError:
        raise HTTPException(404, f'No table "{name}" in this run. Available: {", ".join(rd.tables)}')
    finally:
        rd.close()


# ------------------------------------------------------------------ Phase 2: purchase order
@app.get('/api/runs/{rid}/forecast/po')
def forecast_po(rid: str, city: Optional[List[str]] = Query(None), pharmacy: Optional[List[str]] = Query(None), all_lines: bool = False):
    rd = _open_run(rid)
    try:
        df = queries.po_lines(rd, _filters(city, pharmacy, None, None, None), only_ordered=not all_lines)
    except KeyError:
        raise HTTPException(404, 'This run has no purchase order (the forecast was not made).')
    finally:
        rd.close()
    return {'rows': json.loads(df.to_json(orient='records')), 'total': len(df)}


class PoExport(BaseModel):
    format: str = 'xlsx'                     # 'xlsx' or 'csv'
    edits: Dict[str, float] = {}             # line_id -> order quantity typed by the user
    city: Optional[List[str]] = None
    pharmacy: Optional[List[str]] = None
    include_zero: bool = False               # also export lines edited down to 0


@app.post('/api/runs/{rid}/forecast/po/export')
def forecast_po_export(rid: str, body: PoExport):
    """The purchase order for the supplier: the suggested lines with the user's edited quantities."""
    rd = _open_run(rid)
    try:
        df = queries.po_lines(rd, _filters(body.city, body.pharmacy, None, None, None), only_ordered=False)
        target = (rd.meta.get('forecast') or {}).get('target_month', '')
    except KeyError:
        raise HTTPException(404, 'This run has no purchase order (the forecast was not made).')
    finally:
        rd.close()
    edits = {int(k): max(0.0, float(v)) for k, v in body.edits.items() if str(k).isdigit()}
    df['order_qty'] = [edits.get(int(i), q) for i, q in zip(df.line_id, df.suggested_qty)]
    df['edited'] = [int(i) in edits and edits[int(i)] != q for i, q in zip(df.line_id, df.suggested_qty)]
    if not body.include_zero:
        df = df[df.order_qty > 0]
    out = df.rename(columns={'pharmacy': 'Pharmacy', 'item_cd': 'Item Cd', 'item_name': 'Item Name', 'group_name': 'Group',
                             'pack_size': 'Pack size', 'order_qty': 'Order qty', 'rate': 'Rate (Rs/unit, sale rate)',
                             'suggested_qty': 'Suggested qty', 'edited': 'Edited', 'status': 'Status'})
    out['Value (Rs)'] = out['Order qty'] * out['Rate (Rs/unit, sale rate)']
    out = out[['Pharmacy', 'Item Cd', 'Item Name', 'Group', 'Pack size', 'Suggested qty', 'Order qty', 'Edited',
               'Rate (Rs/unit, sale rate)', 'Value (Rs)', 'Status']]
    name = f'Purchase_Order_{target or rid}'
    if body.format == 'csv':
        data = out.to_csv(index=False).encode('utf-8-sig')
        return Response(data, media_type='text/csv', headers={'Content-Disposition': f'attachment; filename="{name}.csv"'})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as xw:
        out.to_excel(xw, sheet_name='Purchase_Order', index=False)
        ws = xw.sheets['Purchase_Order']
        for col, wdt in zip('ABCDEFGHIJK', (34, 12, 16, 16, 9, 11, 10, 8, 12, 12, 28)):
            ws.column_dimensions[col].width = wdt
        ws.freeze_panes = 'A2'
        ws.auto_filter.ref = f'A1:K{len(out) + 1}'
    return Response(buf.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{name}.xlsx"'})


# ------------------------------------------------------------------ frontend (the built React app)
_NOT_BUILT = """<!doctype html><meta charset=utf-8><title>Apex Pharmacy Dashboard</title>
<body style="font-family:system-ui;max-width:560px;margin:80px auto;line-height:1.5">
<h2>The dashboard screens are not built yet</h2>
<p>Run <code>npm install</code> and <code>npm run build</code> in the <code>frontend</code> folder, then reload.
The API is running: <a href="/docs">/docs</a>.</p></body>"""


@app.get('/api/{rest:path}', include_in_schema=False)
def api_not_found(rest: str):
    msg = f'Unknown API endpoint: /api/{rest}.'
    if _code_stamp() > _STARTED_CODE:
        msg += ' The dashboard server is running older code than the files on disk - close it and start Start_Dashboard.bat again.'
    raise HTTPException(404, msg)


@app.get('/{path:path}', include_in_schema=False)
def frontend(path: str):
    """Serve the built app. Any page address (/, /upload, /reports...) returns index.html and
    the app's router shows the right page, so refreshing or bookmarking a page works."""
    index = os.path.join(FRONTEND_DIST, 'index.html')
    if not os.path.isfile(index):
        return HTMLResponse(_NOT_BUILT)
    root = os.path.realpath(FRONTEND_DIST)
    f = os.path.realpath(os.path.join(root, path))
    if path and f.startswith(root + os.sep) and os.path.isfile(f):
        # hashed asset names never change -> cache them; index.html is always re-checked
        headers = {'Cache-Control': 'public, max-age=31536000, immutable'} if '/assets/' in f.replace('\\', '/') else None
        return FileResponse(f, headers=headers)
    return FileResponse(index, headers={'Cache-Control': 'no-cache'})
