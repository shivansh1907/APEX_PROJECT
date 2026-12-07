# Apex Pharmacy Reports & Dashboard

An offline tool for a 13-pharmacy hospital network (5 cities). It turns the monthly Excel exports
(sales, GRN purchases, non-moving stock) into four decision-ready Excel workbooks and a web dashboard.
Everything runs on the user's own computer; no data leaves it.

## What it does
- **Fast / slow moving** - ABC classification by sale value, trend flags (Rising / Declining / New / Stopped)
- **Non-moving stock** - idle stock valued, an inter-unit **transfer plan** (same city first, earliest expiry first), near-expiry list
- **Purchases & salts** - GRN by city, item and manufacturer; salt-wise sales
- **Antibiotics & generics** - antibiotic use per pharmacy and admission, generic vs branded share, savings opportunity
- **Web dashboard** - drag-and-drop upload with automatic file recognition, live progress, KPIs, charts and filters (month, city, pharmacy, IP/OP), dark mode, works on phone/tablet/desktop

## Run it
```bash
cd pharmacy_reports
pip install -r requirements.txt
python run_server.py --open        # dashboard at http://127.0.0.1:8000 (API docs at /docs)
```
On Windows you can double-click `pharmacy_reports/Start_Dashboard.bat`.
The original command-line tool still works: `python pharmacy_reports.py --help`.

To try it, upload the files in `Apex_DUMMY_Jan-Dec_2026/` on the **Upload & Process** page.

## Project layout
| Path | Contents |
|---|---|
| `pharmacy_reports/engine/` | Report engine: loaders, cleaning, calculations, Excel writers, Parquet store, pipeline |
| `pharmacy_reports/api/` | FastAPI backend: uploads, background runs with live progress (SSE), DuckDB queries |
| `pharmacy_reports/frontend/` | Dashboard: React + TypeScript + Tailwind CSS + ECharts (`dist/` is the built app) |
| `pharmacy_reports/tests/` | Excel regression check and end-to-end API test |
| `pharmacy_reports/settings.json`, `pharmacy_master.csv` | Editable thresholds and pharmacy -> city mapping |
| `Apex_DUMMY_Jan-Dec_2026/`, `files/` | Dummy test data (not real stock) |
| `Apex Hospital Masked Data - For Use - GRN and Sales/` | Masked exports, Apr-Sep (drug, salt and manufacturer names are codes) |

See `pharmacy_reports/README.md` for the full user guide.

## Tech stack
Python (pandas, openpyxl, FastAPI, DuckDB, Parquet) and React (Vite, TypeScript, Tailwind CSS, TanStack Query, Apache ECharts).
