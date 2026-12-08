APEX HOSPITAL - MONTHLY PHARMACY REPORTS (OFFLINE TOOL)
=======================================================
This tool runs entirely on your own laptop. It never connects to the internet
and never uploads anything. Your data stays in the folders below.

ONE-TIME SETUP (Windows)
1. Install Python 3.10 or newer from python.org (tick "Add Python to PATH").
2. Open this folder, click the address bar, type  cmd  and press Enter.
3. Type:  pip install -r requirements.txt   and press Enter.
   (This is the only step that needs internet, and only to download the
   Python libraries. After that the tool works with the internet switched off.)

WEB DASHBOARD (recommended)
Double-click  Start_Dashboard.bat  (or run: python run_server.py --open). The
dashboard opens at http://127.0.0.1:8000 - served from this computer only.
  Upload & Process  drag in the month's files (or whole folders), check the
                    checklist, press Generate - progress is shown live
  Overview          KPIs, monthly trend, pharmacy and city views, key insights,
                    filters for months, city, pharmacy and IP/OP
  Excel Reports     download the same four workbooks as the offline tool
The API behind it is documented at http://127.0.0.1:8000/docs.
The screens are already built (frontend\dist). Node.js is only needed to change
them: in the frontend folder run  npm install  then  npm run build
(or  npm run dev  for live editing on http://localhost:5173).
Uploads and runs are kept in the  data\  folder (data\uploads, data\runs\<run>\reports
holds the Excel workbooks, data\runs\<run>\tables the dashboard data).

CODE LAYOUT
 engine\          the report logic (config, loaders, prep, compute, excel_reports,
                  store, pipeline). pharmacy_reports.py and the API both use it.
 api\             the web API (FastAPI): uploads, background runs, dashboard queries
 frontend\        the dashboard screens (React + TypeScript + Tailwind CSS + ECharts)
 tests\           compare_workbooks.py (Excel output regression check),
                  e2e_api.py (full upload -> run -> query test against the server)

EASIEST WAY: THE WINDOW (recommended)
Double-click  Start_App.bat . A window opens. Choose: sales folder, GRN file,
this month's non-moving folder, (optional) last month's non-moving folder and
the output folder, then press "Generate Reports". Your choices are remembered
for next month. The window needs Python's built-in tkinter (included with the
normal Windows installer from python.org).
The folder-drop method below still works if you prefer it.

EVERY MONTH (folder-drop method)
1. Put the month's files in the input folder:
     input\                     sales files (one per pharmacy) and the GRN file
     input\non_moving\          this month's non-moving lists (one per pharmacy)
     input\non_moving_previous\ (optional) last month's non-moving lists, so the
                                report can flag items that stayed non-moving
   Sub-folders inside these are fine. Delete last month's files first.
2. Double-click  run_reports.bat
3. Wait. The first run on large files takes a few minutes; later runs are faster.
4. Open the output folder: four Excel workbooks and Data_Check_<period>.txt.

ALWAYS READ Data_Check_<period>.txt FIRST. It tells you which files were
recognised, which months were used, and warns about any pharmacy that has no
sales or any stock point name that is not in pharmacy_master.csv.

WHICH MONTHS ARE USED
All months found in the sales files are used (a month with almost no rows, such
as a few stray bills, is ignored). To force specific months open a command
window in this folder and run, for example:
     python pharmacy_reports.py --months 2026-10
     python pharmacy_reports.py --months 2026-08 2026-09 2026-10

THE WORKBOOKS
 Report_2_3_...   Non-moving stock, inter-unit transfer plan, near-expiry
 Report_1_...     ABC class (by value) and Fast / Medium / Slow / Non-moving
                  (by how often items sell), trends, declining items
 Report_6_14_...  Antibiotic usage, generic vs branded, savings opportunity
 Report_4_5_...   Purchases (GRN) by city, manufacturer, salt-wise sales
 Report_Forecast_PO_<next month>...  (Phase 2) next month's demand forecast per
                  item and pharmacy with a low-high range, the suggested
                  purchase order (pharmacy lines and by item), transfers to make
                  before buying, and forecast accuracy. Needs scikit-learn
                  (and xgboost, optional); with fewer than 6 months of sales a
                  3-month moving average is used.

FORECAST AND PURCHASE ORDER (Phase 2)
 Every run re-tests random forest, XGBoost (bias-corrected) and the 3-month
 moving average on the latest months and uses the one that needs the least
 stock for the target coverage. Method and results: research\FORECAST_PLAN.md.
 Each run keeps its forecast in dataorecasts; the next upload that contains
 that month scores it (Accuracy sheet / tab).
 Settings: "forecast" in settings.json (service level by ABC class, lead time,
 review period, pack size, MOQ, shelf-life cap, safety-stock cap...).
 Optional CSV files in the po_inputs folder make the order more exact (see
 po_inputs\README.txt): stock_on_hand.csv, open_orders.csv, item_terms.csv.
 Without stock_on_hand.csv only the non-moving lists' stock is known, so the
 order for every other item is its full target stock - check before sending.
 In the dashboard (Forecast & Purchase Order tab) order quantities can be
 changed and the order exported to Excel or CSV for the supplier.

FILES YOU MAY EDIT
 settings.json         thresholds (near-expiry days, trend %, transfer cover,
                       Fast / Medium share of selling days...),
                       antibiotic classes, generic/branded group mapping,
                       forecast and purchase-order settings ("forecast")
 po_inputs\*.csv       optional stock on hand, open orders, supplier terms
 pharmacy_master.csv   stock point name -> city and pharmacy name.
                       Add a row if a new pharmacy opens or a name changes.

LIMITS (from what the data contains)
 - Values are at SALE rate. There is no purchase cost, vendor or department in
   the data, so no margin, vendor spend or department view.
 - Stock-on-hand is taken only from the non-moving lists.
 - Drug, salt and manufacturer names are masked codes in the source files.
 - Files must keep the same column layout as the Apr-Sep 2026 exports.

TROUBLESHOOTING
 - "No sales files recognised": a sales file needs a "Bill Dt" column.
 - A workbook shows "FAILED" in the window: send the Data_Check file and the
   message to whoever maintains this tool.
 - The .cache folder stores a fast copy of files already read, matched by file
   contents, so uploading the same file again is quick. It is safe to delete;
   it stays on your laptop. It is only used when settings.json has
   "keep_file_cache": true. With false (the default now) nothing is stored
   there: each file is read once at upload and held in memory until the run ends.
 - "delete_uploads_after_run": true (default) deletes the uploaded copies in
   data/uploads once a run finishes. They are kept if the run fails, so you can
   fix the files and run again.
 - A section says "Could not load this section": the message underneath says
   why. If the dashboard was updated, close its window and start
   Start_Dashboard.bat again (a yellow banner also says when this is needed).
 - Reading large Excel files is much faster with python-calamine installed
   (pip install python-calamine). Without it the tool still works, just slower.
