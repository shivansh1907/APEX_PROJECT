# 10. Settings, files, API and troubleshooting

## 10.1 `settings.json` (every setting)

| Setting | Default | Used by | Meaning |
|---|---|---|---|
| `keep_file_cache` | true | loaders | Keep a parsed copy of each file in `.cache/` (by content hash) |
| `delete_uploads_after_run` | true | api/jobs | Delete uploaded copies after a successful run |
| `near_expiry_days` | 180 | Reports 2+3 | "Near expiry" limit |
| `trend_threshold` | 0.30 | Reports 1, 2+3 | ±30% = Rising / Declining |
| `movement_fast_min_day_share` | 0.50 | Report 1 | Fast = sold on ≥ 50% of days |
| `movement_medium_min_day_share` | 0.10 | Report 1 | Medium = sold on ≥ 10% of days |
| `transfer_cover_months` | 3 | Reports 2+3 | A receiver gets up to 3 months of its demand |
| `transfer_min_days_to_expiry` | 30 | Reports 2+3, PO | Don't move batches expiring sooner |
| `savings_rate_gap_cap` | 0.50 | Report 14 | Generic pairs with a bigger rate gap are not counted |
| `declining_min_value` | 50000 | Report 1 | Declining list: minimum sale value (₹) |
| `declining_min_drop` | 0.30 | Report 1 | Declining list: minimum fall |
| `min_month_share_of_largest` | 0.05 | prep | Ignore months with < 5% of the busiest month's rows |
| `grn_location_to_city` | BKN→Bikaner… | prep | GRN location code → city |
| `antibiotic_classes` | list | Report 6, Overview | Classes counted as antibiotics |
| `other_antiinfective_classes` | list | Report 6 | Anti-fungal, anti-viral… |
| `group_category` | map | Report 14, Overview | Group name → Generic / Branded / OTC / Other |
| `forecast` | block | Phase 2 | See [document 9, section 9.7](09_Tab_Forecast_and_Purchase_Order.md#97-settings-settingsjson--forecast) |

Changes apply to the **next run**. Each run stores the settings it used in `tables/meta.json`.

## 10.2 `pharmacy_master.csv`
Columns `StockPoint, City, Pharmacy`. The stock point name exactly as in the exports, mapped to a city
and a short pharmacy name. Its row order is the pharmacy order used in every report. Add a row when a
pharmacy opens or a name changes; unknown names show as "Unmapped".

## 10.3 Optional purchase-order inputs (`po_inputs/`)
`stock_on_hand.csv`, `open_orders.csv`, `item_terms.csv`. Format and examples in
`pharmacy_reports/po_inputs/README.txt`. Pharmacies are named as `pharmacy` ("City | Name") or
`stock_point`.

## 10.4 Output files

| File | Contents |
|---|---|
| `Data_Check_<period>.txt` | What was read and used; warnings |
| `Report_1_ABC_Fast_Slow_Moving_<period>.xlsx` | Report 1 |
| `Report_2_3_NonMoving_InterUnit_NearExpiry_<period>.xlsx` | Reports 2+3 (needs non-moving lists) |
| `Report_4_5_Purchase_SaltWise_<period>.xlsx` | Reports 4+5 |
| `Report_6_14_Antibiotic_GenericBranded_<period>.xlsx` | Reports 6+14 |
| `Report_Forecast_PO_<next month>.xlsx` | Phase 2 (needs 2+ months) |
| `data/runs/<run>/tables/*.parquet` | Dashboard tables (below) |
| `data/forecasts/forecast_<month>.parquet` | Kept forecasts, scored by later runs |

In the workbooks, **blue text = an input you may change**; some columns are live formulas (days to
expiry, value, order value) so edits flow through.

### Dashboard tables (Parquet, one set per run)
`sales`, `grn` (one row per line) · `nm_detail`, `transfer_plan` · `item_pharmacy`, `item_overall`,
`declining` · `antibiotic_admissions`, `antibiotic_top`, `generic_savings` · `grn_top_items`,
`grn_manufacturers`, `salt_summary` · `forecast`, `forecast_by_item`, `po_suggested`, `po_by_item`,
`transfer_first`, `forecast_backtest`, `forecast_accuracy` · plus `meta.json`.

## 10.5 API endpoints (`api/main.py`; interactive docs at `/docs`)

| Method + path | Used by | Returns |
|---|---|---|
| `GET /api/health` | header banner | ok + whether the code on disk changed since start |
| `GET /api/settings` | — | settings.json and the pharmacy master |
| `POST /api/uploads` | Upload | new upload session |
| `POST /api/uploads/{id}/files` | Upload | add files (role `main` or `nm_prev`) → cards |
| `GET /api/uploads/{id}` · `DELETE …/files/{fid}` | Upload | cards + checklist · remove a file |
| `POST /api/uploads/{id}/process` | Upload | start a run → `run_id` |
| `GET /api/runs` · `GET /api/runs/{rid}` | Data picker | run list · one run |
| `GET /api/runs/{rid}/events` | Upload | live progress (SSE) |
| `GET /api/runs/{rid}/data-check` | Upload | Data Check lines and warnings |
| `GET /api/runs/{rid}/reports` · `…/reports/{file}` | Download buttons | workbook list · download |
| `GET /api/runs/{rid}/filters` | Filter bar | months, cities, pharmacies |
| `GET /api/runs/{rid}/overview` | Overview | KPIs and charts |
| `GET /api/runs/{rid}/report/{key}` | report tabs | `moving`, `idle`, `purchase_salt`, `clinical`, `forecast` |
| `GET /api/runs/{rid}/tables/{name}` | all tables | paged, sorted, searched rows (`limit`, `offset`, `sort`, `desc`, `search`, `eq=col:value`) |
| `GET /api/runs/{rid}/forecast/po` | Purchase order | all order lines (to edit) |
| `POST /api/runs/{rid}/forecast/po/export` | Purchase order | the order with your edits as .xlsx / .csv |

All accept the filters `city`, `pharmacy`, `ip_op`, `month_from`, `month_to` where they apply.

## 10.6 Command line

```
python pharmacy_reports.py                                   # input/ → output/
python pharmacy_reports.py --months 2026-10                  # force months
python pharmacy_reports.py --sales <dir> --grn <dir> --nm <dir> --nm-prev <dir> --output <dir>
python pharmacy_reports.py --asof 2026-12-31 --store <dir>   # also save dashboard Parquet
python run_server.py --port 8000 --open                      # dashboard
python research/forecast_backtest.py data/runs/<run_id>      # full forecast research backtest (~4 min)
python tests/e2e_api.py <data folder>                        # end-to-end API test (server running)
python tests/compare_workbooks.py <expected> <actual>        # workbook regression check (cell by cell)
```

Rebuilding the screens (only when changing them): in `frontend/` run `npm install`, then
`npm run build` (or `npm run dev` for live editing on http://localhost:5173).

## 10.7 Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Yellow banner "app was updated but the server is still running the old version" | Close the dashboard window and start `Start_Dashboard.bat` again |
| "No sales files recognised" | A sales file needs a `Bill Dt` column |
| A tab says "Workbook not made in this run" / "no forecast" | That input was missing (non-moving lists, GRN) or the run had 1 month (forecast). Upload again with it |
| "Could not load this section" | The message underneath says why; often the server needs a restart |
| Pharmacy shown as "Unmapped" | Add its stock point to `pharmacy_master.csv` |
| A workbook shows FAILED | Send the Data Check file and the log message to the maintainer |
| Slow reading | `pip install python-calamine`; keep `keep_file_cache: true` |
| Purchase order looks very large | Without `stock_on_hand.csv` only non-moving stock is netted off; add it |

## 10.8 Glossary

| Term | Meaning |
|---|---|
| IP / OP | Inpatient / outpatient bill (`Bill Type` starts with "IP") |
| GRN | Goods Received Note: a delivery from a supplier |
| Stock point | The HIS name of a pharmacy's store |
| Salt | Generic name of the active ingredient (masked code in the data) |
| ABC | Value classes: A = top 80% of value, B = next 15%, C = rest |
| Selling days | Calendar days with at least one sale of the item |
| Non-moving | Not sold (net qty ≤ 0) in the period; or on the HIS non-moving list |
| Near expiry | Expiring within `near_expiry_days` of the as-of date |
| WAPE | Weighted absolute percentage error: Σ\|error\| ÷ Σ actual |
| Bias | Σ(forecast − actual) ÷ Σ actual |
| P10 / P90 | 10th / 90th percentile: low and high end of the forecast range |
| Fill rate / service level | Share of demand (value) served from stock |
| Lead time / review period | Days from order to delivery / days between orders |
| MOQ | Minimum order quantity |
| Champion / challenger | Each month's best method (champion) vs the alternatives tested against it |
| Backtest | Re-forecasting past months using only the months before them, to measure accuracy |
