"""End-to-end test of the dashboard API against a running server (python run_server.py).

    python tests/e2e_api.py <data_folder> [--prev <previous_nm_folder>] [--url http://127.0.0.1:8000] [--compare <expected_reports_folder>]

Uploads every Excel file in <data_folder> the way the browser does, checks the checklist,
starts a run, follows the live progress stream, then calls the dashboard endpoints.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import httpx


def excel_files(folder):
    for root, _, names in os.walk(folder):
        for n in sorted(names):
            if n.lower().endswith(('.xlsx', '.xls', '.xlsb')) and not n.startswith('~$'):
                yield os.path.join(root, n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('data')
    ap.add_argument('--prev')
    ap.add_argument('--url', default='http://127.0.0.1:8000')
    ap.add_argument('--compare')
    a = ap.parse_args()
    c = httpx.Client(base_url=a.url, timeout=600)
    ok = lambda r: (r.raise_for_status(), r.json())[1]

    print('health:', ok(c.get('/api/health')))
    up = ok(c.post('/api/uploads'))
    uid = up['id']
    print('upload session:', uid, '| ready before files:', up['summary']['ready'])

    # upload in batches of 5, like a browser sending several requests
    files = list(excel_files(a.data))
    t0 = time.time()
    for i in range(0, len(files), 5):
        batch = files[i:i + 5]
        r = ok(c.post(f'/api/uploads/{uid}/files', data={'role': 'main'},
                      files=[('files', (os.path.relpath(p, a.data), open(p, 'rb'))) for p in batch]))
        for card in r['added']:
            print(f"  {card['status']:7s} {card['kind'] or '-':8s} {card['rows']:>7,} rows  {card['name'][:60]}  {'; '.join(card['issues'])}")
    if a.prev:
        for p in excel_files(a.prev):
            r = ok(c.post(f'/api/uploads/{uid}/files', data={'role': 'nm_prev'}, files=[('files', (os.path.basename(p), open(p, 'rb')))]))
    print(f'uploaded {len(files)} files in {time.time()-t0:.1f}s')

    st = ok(c.get(f'/api/uploads/{uid}'))
    s = st['summary']
    print('checklist:', json.dumps(s['counts']), '| months:', s['months'][0], '..', s['months'][-1], '| ready:', s['ready'])
    for m in s['messages']:
        print('  ', m['level'], m['text'])

    # junk file is rejected
    bad = ok(c.post(f'/api/uploads/{uid}/files', files=[('files', ('notes.txt', b'hello'))]))
    assert bad['skipped'] and not bad['added'], bad

    rid = ok(c.post(f'/api/uploads/{uid}/process', json={}))['run_id']
    print('run:', rid)
    last_pct = -1
    with c.stream('GET', f'/api/runs/{rid}/events') as r:
        for line in r.iter_lines():
            if not line.startswith('data: '):
                continue
            ev = json.loads(line[6:])
            if ev['pct'] != last_pct:
                print(f"  [{ev['pct']:3d}%] {ev['stage']:9s} {ev['message']}")
                last_pct = ev['pct']
            if ev['status'] not in ('queued', 'running'):
                break
    run = ok(c.get(f'/api/runs/{rid}'))
    print('status:', run['status'], '| failed parts:', run['result'] and run['result']['failed'], '| secs:', run['result'] and run['result']['seconds'])
    assert run['status'] == 'done', run.get('error')

    f = ok(c.get(f'/api/runs/{rid}/filters'))
    print('filters:', len(f['months']), 'months,', len(f['cities']), 'cities,', len(f['pharmacies']), 'pharmacies, tables:', len(f['tables']))
    ov = ok(c.get(f'/api/runs/{rid}/overview'))
    print('overview KPIs:', json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in ov['kpis'].items()}))
    print('  monthly points:', len(ov['monthly']), '| pharmacies:', len(ov['by_pharmacy']), '| cities:', len(ov['by_city']))
    city = f['cities'][0]
    ov2 = ok(c.get(f'/api/runs/{rid}/overview', params={'city': city, 'ip_op': 'IP', 'month_from': f['months'][-3]}))
    print(f'  filtered ({city}, IP, last 3 months): sales {ov2["kpis"]["sales_value"]:,.0f} vs all {ov["kpis"]["sales_value"]:,.0f}; months={len(ov2["monthly"])}')
    assert ov2['kpis']['sales_value'] < ov['kpis']['sales_value'] and len(ov2['monthly']) == 3
    t = ok(c.get(f'/api/runs/{rid}/tables/transfer_plan', params={'limit': 3, 'sort': 'value', 'city': city}))
    print(f'  transfer_plan for {city}: {t["total"]} rows; top value {t["rows"][0]["value"]:,.0f}' if t['rows'] else '  no transfers')
    t = ok(c.get(f'/api/runs/{rid}/tables/item_overall', params={'limit': 2, 'search': t['rows'][0]['item_cd'] if t['rows'] else 'ITEM'}))
    print('  item search:', t['total'], 'match(es)')
    assert c.get(f'/api/runs/{rid}/tables/nope').status_code == 404
    assert c.get(f'/api/runs/{rid}/reports/..%2F..%2Frun.json').status_code == 404
    assert c.get('/api/runs/..%2Fuploads/overview').status_code == 404
    reps = ok(c.get(f'/api/runs/{rid}/reports'))
    print('reports:', [r_['name'] for r_ in reps])
    dl = c.get(f"/api/runs/{rid}/reports/{reps[-1]['name']}")
    assert dl.status_code == 200 and dl.content[:2] == b'PK'
    print('download OK:', len(dl.content), 'bytes')

    if a.compare:
        here = os.path.dirname(os.path.abspath(__file__))
        rep_dir = os.path.join(os.path.dirname(here), 'data', 'runs', rid, 'reports')
        print('comparing Excel output with', a.compare)
        rc = subprocess.call([sys.executable, os.path.join(here, 'compare_workbooks.py'), a.compare, rep_dir])
        assert rc == 0
    print('E2E PASSED')


if __name__ == '__main__':
    main()
