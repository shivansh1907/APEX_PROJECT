"""Start the dashboard server on this computer only: http://127.0.0.1:8000

    python run_server.py            (add --port 8080 to change the port, --open to open the browser)

The __main__ guard matters on Windows: the server starts worker processes to read Excel
files, and each worker re-imports this file.
"""
import argparse
import threading
import webbrowser


def main():
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8000)
    ap.add_argument('--open', action='store_true', help='open the browser once the server is up')
    a = ap.parse_args()
    url = f'http://127.0.0.1:{a.port}'
    print(f'Apex Pharmacy Dashboard: {url}   (API docs: {url}/docs)   Press Ctrl+C to stop.')
    if a.open:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run('api.main:app', host='127.0.0.1', port=a.port, log_level='info')


if __name__ == '__main__':
    main()
