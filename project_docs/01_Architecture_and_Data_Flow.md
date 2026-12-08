# 1. Architecture and data flow

## 1.1 Folder layout

```
apex project/
├── pharmacy_reports/            ← the application
│   ├── engine/                  ← all report logic (pure Python + pandas)
│   │   ├── config.py            settings.json + pharmacy_master.csv
│   │   ├── common.py            shared helpers: logging, month labels, "earlier / later half"
│   │   ├── loaders.py           read Excel files (in parallel, cached), recognise file type by columns
│   │   ├── prep.py              clean + combine into one dataset; build the shared context C
│   │   ├── compute.py           the numbers for each report (pandas DataFrames)
│   │   ├── forecast.py          Phase 2: demand forecast per item x pharmacy
│   │   ├── purchase_order.py    Phase 2: suggested purchase order, transfers before buying
│   │   ├── excel_reports.py     write the four monthly workbooks
│   │   ├── excel_forecast.py    write the forecast / purchase-order workbook
│   │   ├── excel_style.py       Excel formatting helpers
│   │   ├── store.py             save cleaned data + report tables as Parquet for the dashboard
│   │   └── pipeline.py          runs everything in order, with progress reporting
│   ├── api/                     ← web server (FastAPI)
│   │   ├── main.py              all HTTP endpoints; also serves the built dashboard
│   │   ├── uploads.py           upload sessions, file cards, the checklist
│   │   ├── jobs.py              background runs, progress, run history
│   │   ├── queries.py           dashboard numbers: SQL (DuckDB) over the Parquet tables
│   │   └── paths.py             where uploads and runs are kept
│   ├── frontend/                ← dashboard screens (React + TypeScript + Tailwind + ECharts)
│   │   ├── src/pages/           one file per sidebar tab
│   │   ├── src/components/      shared building blocks (report shell, tables, charts, filters)
│   │   ├── src/lib/             API client (api.ts), formatting, app state
│   │   └── dist/                the built screens the server serves (no Node.js needed to run)
│   ├── research/                forecast research: backtest script, results, FORECAST_PLAN.md
│   ├── tests/                   workbook regression check, end-to-end API test
│   ├── po_inputs/               optional CSVs for the purchase order
│   ├── data/                    created at run time: uploads/, runs/, forecasts/
│   ├── settings.json            every threshold and mapping you may change
│   ├── pharmacy_master.csv      stock point → city + pharmacy name
│   ├── pharmacy_reports.py      command-line entry point
│   ├── app.py                   simple desktop window (tkinter)
│   └── run_server.py            starts the dashboard server
├── Apex_DUMMY_Jan-Dec_2026/     dummy input data for testing
└── project_docs/                ← these documents
```

## 1.2 Three ways to run it, one engine

All three call the same function, `engine.pipeline.run_pipeline`, so the numbers are identical.

| Way | Start it with | Input | Output |
|---|---|---|---|
| **Web dashboard** (recommended) | `Start_Dashboard.bat` → `run_server.py` → http://127.0.0.1:8000 | Files dragged into the Upload page | Workbooks + Parquet in `data/runs/<run_id>/`, shown in the dashboard |
| **Desktop window** | `Start_App.bat` → `app.py` | Folders picked in the window (remembered in `gui_state.json`) | Workbooks in the chosen output folder |
| **Command line / folder drop** | `run_reports.bat` or `python pharmacy_reports.py [--months ...]` | `input/`, `input/non_moving/`, `input/non_moving_previous/` | Workbooks in `output/` |

## 1.3 The pipeline (what happens when you press Generate)

```mermaid
flowchart TD
    A[Excel exports<br/>sales, GRN, non-moving] --> B[loaders.py<br/>read every sheet, recognise type by columns]
    B --> C[prep.py<br/>clean, map stock points to city/pharmacy,<br/>pick months, build context C]
    C --> D[Data_Check_period.txt]
    C --> E1[compute_nm<br/>Reports 2+3]
    C --> E2[compute_fastslow<br/>Report 1]
    C --> E3[compute_ab_gb<br/>Reports 6+14]
    C --> E4[compute_purchase_salt<br/>Reports 4+5]
    C --> E5[compute_forecast<br/>Phase 2]
    E1 & E2 & E3 & E4 & E5 --> F[Excel writers<br/>in parallel processes]
    E1 & E2 & E3 & E4 & E5 --> G[store.py<br/>Parquet tables + meta.json]
    F --> H[5 workbooks]
    G --> I[Dashboard queries<br/>DuckDB SQL]
```

Step by step (progress % as shown on the Upload page):

| % | Stage | What happens | Code |
|---|---|---|---|
| 2–40 | Reading | Every Excel file is read (several at once). Each file is recognised by its columns. A content-hash cache (`.cache/`) makes re-reading the same file instant when `keep_file_cache` is on. | `loaders.scan_inputs` |
| 42 | Preparing | Sales, GRN and non-moving data are cleaned and combined; months chosen; the Data Check text is written. | `prep.build_context` |
| 45–57 | Reports | Each report's numbers are worked out in order. Forecast takes about a minute. A failure in one report does not stop the others. | `compute.compute_*` |
| 58–93 | Writing | The five workbooks are written **at the same time in separate processes** (writing .xlsx is slow). Meanwhile the main process saves the dashboard data. | `pipeline._write_one`, `store.save_run_tables` |
| 100 | Done | Run summary saved to `run.json`. Uploaded copies are deleted if `delete_uploads_after_run` is on. | `api/jobs.py` |

## 1.4 The shared context `C`

`prep.build_context` returns one dictionary that every report reads:

| Key | What it holds |
|---|---|
| `s` | Cleaned sales lines (one row per bill line) with `Month`, `City`, `Pharmacy` (`"City | Name"`), `Cat` (IP/OP), `Net` |
| `g` | Cleaned GRN lines with `City`, `Month`, `BonusUnits` (or `None` if no GRN file) |
| `nm`, `nm_prev` | This month's and last month's non-moving lists (or `None`) |
| `months`, `ML` | Months used (`2026-01`…) and their labels (`Jan-26`…) |
| `order`, `cities` | Pharmacies and cities in `pharmacy_master.csv` order |
| `asof` | As-of date (last sales date unless set): used for days-to-expiry |
| `cfg` | `settings.json` |
| `label`, `tag` | Text for titles and file names (e.g. `Jan-26 to Dec-26`, `2026-01_to_2026-12`) |

## 1.5 How the dashboard gets its numbers

```
Browser (React page)  →  /api/runs/<run>/report/<key>?city=…&pharmacy=…   (api/main.py)
                       →  queries.REPORTS[key](RunData, Filters)          (api/queries.py)
                       →  DuckDB SQL over data/runs/<run>/tables/*.parquet
                       →  JSON back to the page → tiles, charts, tables
```

- **Parquet tables** are written once per run by `engine/store.py`. Excel uses some live formulas
  (trend flags, ABC class, days to expiry); `store.py` applies the same rules in Python so the
  dashboard and the workbook agree.
- **DuckDB** runs SQL directly on the Parquet files, with no database server. Each open run keeps a
  connection (up to 4 runs) so clicks are fast.
- **Filters** (city, pharmacy, IP/OP, month range) are turned into one SQL `WHERE` clause and only
  applied to tables that have that column (`queries.Filters.where`). Each page shows only the
  filters that make sense for it (e.g. idle stock is "today", so month filters are hidden).
- **Big tables** (every item, every batch) use one generic paged endpoint,
  `/api/runs/<run>/tables/<name>`, with sort, search and exact-match chips (`eq=abc_class:A`).
- **Downloads**: `/api/runs/<run>/reports/<file>` serves the workbooks of that run.

## 1.6 The dashboard shell (shared by every tab)

| Piece | File | What it does |
|---|---|---|
| Sidebar + header | `components/Layout.tsx` | Navigation, **Data** picker (which run to show), dark/light switch, and a warning banner if the server is running older code than the files on disk |
| Report shell | `components/report.tsx` → `ReportShell` | The header card (what the workbook is, **Download Excel**), the sheet sub-tabs (kept in the URL as `?tab=`), and the filter bar |
| Filter bar | `components/FilterBar.tsx` | City, pharmacy, months, IP/OP; folds behind a button on phones. Filters are shared across pages but each page only sends the ones it shows |
| Tables | `report.tsx` → `DataTable`, `SimpleTable` | Server-side paged / sorted / searched tables; small static tables with totals |
| Charts | `components/Chart.tsx`, `BarList` | ECharts wrapper; follows the light/dark theme |
| App state | `lib/state.tsx` | Chosen run, filters, theme (kept in the browser) |
| API client | `lib/api.ts` | Typed calls to every endpoint |

## 1.7 Run history

Each run lives in `data/runs/<run_id>/`:

```
run.json        status, options, progress log, result summary
reports/        the workbooks + Data_Check_<period>.txt
tables/         Parquet tables + meta.json (months, pharmacies, settings used, forecast info)
```

The **Data** picker in the header lists finished runs, newest first. Every tab shows the run chosen
there. A run is never changed after it finishes; to change anything, run again.
