# 2. Input files and data cleaning

## 2.1 The files

| File | One per | Recognised by (column) | Needed for | If missing |
|---|---|---|---|---|
| **Sales** export | pharmacy | `Bill Dt` | Everything | The run stops: "No sales files recognised" |
| **GRN** (goods received) | network (one sheet per city) | `Grn Dt` | Purchases report; shelf life in the purchase order | Purchase analysis skipped |
| **Non-moving list** (this month) | pharmacy | `Ageing` and `OnHand Qty` | Idle stock, near-expiry, transfer plan; stock on hand in the PO | Reports 2+3 skipped |
| **Non-moving list** (last month) | pharmacy | same, added as "last month" | Flags stock idle for two months running | Column shows "n/a" |
| `pharmacy_master.csv` | (config) | — | Maps each stock point name to city + pharmacy | Unknown stock points shown as "Unmapped" |

Files are recognised **by their columns, not their names**, so a single drop can mix all types and
folders. `.xlsx`, `.xls` and `.xlsb` are read; every sheet in a file is read and stacked.
(`engine/loaders.py`)

Reading speed: the fast `python-calamine` reader is used when installed (8–12× faster). With
`keep_file_cache: true`, each file's parsed data is stored in `.cache/` keyed by a hash of its
contents, so the same file uploaded again is instant. With `false`, the web app reads each file once
at upload and keeps it in memory until the run ends.

## 2.2 Cleaning sales (`prep.prep_sales`)

1. Number columns (`Qty`, `Sale Rate`, `Sale Val`, `Discount`…) are converted to numbers.
2. `Bill Dt` is turned into a date; it may be an Excel date serial or text.
3. Rows without a date or stock point are dropped.
4. **Months used**: every month that has at least `min_month_share_of_largest` (5%) as many rows as
   the busiest month. This drops a few stray bills from a neighbouring month. You can force months on
   the Upload page or with `--months`.
5. `Cat` = **IP** if `Bill Type` starts with "IP", else **OP**.
6. Stock point → `City` and pharmacy name via `pharmacy_master.csv`; `Pharmacy` = `"City | Name"`.
7. `Net` = `Sale Val` − `Discount`.

Returns (negative quantities) are kept: they reduce net quantity and value.

## 2.3 Cleaning GRN (`prep.prep_grn`)

- `Grn Dt` → date, `Month`; only GRN lines inside the chosen months are kept (the rest are counted
  in the Data Check).
- `Location` codes (BKN, JJN, MLN, MNS, SWM) → city via `settings.json → grn_location_to_city`.
- `BonusUnits` = `Qty Bonus` × `Packing` (free units from suppliers).

## 2.4 Cleaning non-moving lists (`prep.prep_nm`)

- `OnHand Qty`, `Barcode` → numbers; `Expiry DT`, `Last GRN Date` → dates.
- `StockPoint Name` → city + pharmacy, as for sales.

## 2.5 The Data Check file

`Data_Check_<period>.txt` is written for every run (and shown on the Upload page after a run). It
lists: files found by type, months used, rows used and dropped, the as-of date, GRN rows outside the
months, **pharmacies with no sales**, **stock points missing from `pharmacy_master.csv`**, and any
file that could not be read. Read it first each month.

## 2.6 Common definitions used by several reports

| Term | Definition | Where |
|---|---|---|
| Earlier / later half | The months split in two halves (middle month dropped if odd). Trends compare the later half with the earlier half. | `common.halves` |
| Median sale rate | For valuing stock: the median `Sale Rate` of the item across all sales; if never sold, the median GRN sale rate | `compute_nm`, `forecast.build_panel` |
| ABC class | Items sorted by sale value: **A** = first 80% of value, **B** = next 15%, **C** = the rest (and any item with no net value) | `compute_fastslow`, `store.abc_class` |
| As-of date | Last sales date, unless set on the Upload page. Used for "days to expiry". | `prep.build_context` |
