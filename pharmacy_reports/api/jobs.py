"""Background report runs with live progress.

One run at a time (a run already uses several processes to read files). Each run lives in
  data/runs/<run_id>/run.json     status, options, summary
  data/runs/<run_id>/reports/     the four Excel workbooks + Data_Check
  data/runs/<run_id>/tables/      Parquet tables + meta.json for the dashboard
"""
import json
import os
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from engine import run_pipeline, EngineError
from engine.config import load_settings
from . import uploads
from .paths import RUNS_DIR, run_dir

MAX_LOG = 400


class JobManager:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='report-run')
        self.live = {}  # run_id -> state dict, for runs started since the server came up
        self.lock = threading.Lock()

    # ---------------------------------------------------------- state
    def _path(self, rid):
        return os.path.join(run_dir(rid), 'run.json')

    def _persist(self, st):
        p = self._path(st['id'])
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({k: v for k, v in st.items() if k != 'log'} | {'log': st['log'][-MAX_LOG:]}, f, indent=1, default=str)
        os.replace(tmp, p)

    def _update(self, rid, **kw):
        with self.lock:
            st = self.live[rid]
            st.update(kw)
            st['version'] += 1

    def _log(self, rid, line):
        with self.lock:
            st = self.live[rid]
            st['log'].extend(str(line).split('\n'))
            if len(st['log']) > MAX_LOG * 2:
                st['log'] = st['log'][-MAX_LOG:]
                st['log_offset'] += MAX_LOG
            st['version'] += 1

    def get(self, rid):
        with self.lock:
            if rid in self.live:
                return json.loads(json.dumps(self.live[rid], default=str))
        p = self._path(rid)
        if not os.path.exists(p):
            return None
        with open(p, encoding='utf-8') as f:
            st = json.load(f)
        if st.get('status') in ('queued', 'running'):  # server stopped while it was running
            st['status'] = 'interrupted'
            st['message'] = 'The server stopped before this run finished. Run it again.'
        return st

    def list(self):
        out = []
        for rid in sorted(os.listdir(RUNS_DIR), reverse=True):
            st = self.get(rid) if os.path.exists(self._path(rid)) else None
            if st:
                st.pop('log', None)
                out.append(st)
        return out

    # ---------------------------------------------------------- run
    def submit(self, upload_id, sources, months=None, asof=None, label=None, preloaded=None):
        rid = datetime.now().strftime('r%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:4]
        os.makedirs(os.path.join(run_dir(rid), 'reports'))
        st = dict(id=rid, upload_id=upload_id, created=datetime.now().isoformat(timespec='seconds'),
                  options=dict(months=months, asof=asof, label=label), status='queued', stage='queued', pct=0,
                  message='Waiting to start', log=[], log_offset=0, version=0, result=None, error=None, finished=None)
        with self.lock:
            self.live[rid] = st
        self._persist(st)
        self.pool.submit(self._run, rid, sources, months, asof, label, preloaded)
        return rid

    def _run(self, rid, sources, months, asof, label, preloaded=None):
        d = run_dir(rid)
        self._update(rid, status='running', stage='starting', pct=1, message='Starting')
        self._persist(self.live[rid])
        try:
            res = run_pipeline(sources, os.path.join(d, 'reports'), months=months or None, asof=asof or None,
                               label=label or None, store_dir=os.path.join(d, 'tables'),
                               progress=lambda stage, pct, msg: self._update(rid, stage=stage, pct=pct, message=msg),
                               on_log=lambda line: self._log(rid, line), preloaded=preloaded)
            status = 'done' if not res['failed'] else 'done_with_problems'
            self._update(rid, status=status, stage='done', pct=100, result=res,
                         message='Finished' if status == 'done' else 'Finished, but some parts failed: ' + ', '.join(res['failed']))
        except EngineError as e:
            self._update(rid, status='failed', stage='failed', error=str(e), message=str(e))
        except Exception as e:  # unexpected: keep the traceback in the log
            self._log(rid, traceback.format_exc())
            self._update(rid, status='failed', stage='failed', error=repr(e), message='Unexpected error - see the log')
        finally:
            self._clean_up_upload(rid)
            self._update(rid, finished=datetime.now().isoformat(timespec='seconds'))
            self._persist(self.live[rid])

    def _clean_up_upload(self, rid):
        """After a run: free the files held in memory, and with "delete_uploads_after_run" delete the
        uploaded copies. Kept when the run failed (so it can be fixed and run again) or when another
        run of the same upload is still waiting."""
        st = self.live[rid]
        uid = st.get('upload_id')
        if not uid:
            return
        with self.lock:
            others = any(o is not st and o.get('upload_id') == uid and o['status'] in ('queued', 'running')
                         for o in self.live.values())
        if others:
            return
        uploads.forget(uid)
        try:
            delete = load_settings().get('delete_uploads_after_run', False)
        except Exception:
            delete = False
        if delete and st['status'] in ('done', 'done_with_problems'):
            uploads.delete_upload(uid)
            self._log(rid, 'Uploaded files deleted (settings: delete_uploads_after_run).')
            self._update(rid, upload_deleted=True)


jobs = JobManager()
