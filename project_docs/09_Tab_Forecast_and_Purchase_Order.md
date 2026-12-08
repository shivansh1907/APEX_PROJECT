# 9. Tab: Forecast & Purchase Order (Phase 2)

**Purpose:** forecast next month's demand for every item at every pharmacy, turn it into a suggested
purchase order, move surplus stock between pharmacies **before** buying, and show how accurate past
forecasts were so the numbers earn trust.

**Workbook:** `Report_Forecast_PO_<next month>.xlsx`
(sheets `Summary`, `Forecast`, `PO_Suggested`, `PO_By_Item`, `Transfer_First`, `Accuracy`, `Notes`).

**Code:** `pages/ForecastPage.tsx` → `/report/forecast` (`queries.report_forecast`),
`/forecast/po`, `/forecast/po/export`, `/tables/forecast|po_by_item|transfer_first|forecast_accuracy`
→ `engine/compute.compute_forecast` → `engine/forecast.make_forecast` + `engine/purchase_order.make_po`
→ `engine/excel_forecast.py`, `store.py`.
Research behind it: `pharmacy_reports/research/FORECAST_PLAN.md`.

**Needs:** at least **2 months** of sales in one run (the model needs **6+**; 12+ is best). A run with
one month shows "This run has no forecast". Upload the whole history each month.

**Filters:** city and pharmacy. The forecast uses every month, so month and IP/OP filters don't apply.

## 9.1 Step 1: the monthly panel
From the sales lines (`forecast.build_panel`): for each **item × pharmacy** ("series"), units sold
per month (returns can't make a month negative) and selling days per month. Each series also gets its
item name, group, class, city and median sale rate. On the dummy data that is about 15,400 series ×
12 months.

## 9.2 Step 2: champion / challenger backtest (every run)
The last **3 months** (`backtest_months`) are re-forecast as if they were the future:
to forecast October the model only sees January–September, and so on. No peeking.

Three methods compete:

| Method | How it forecasts |
|---|---|
| **Random forest** | One model for all series, trained on up to 12 months of history |
| **XGBoost + bias correction** | Gradient-boosted trees (Tweedie loss, suited to many zeros), then scaled by actual ÷ forecast over the 2 previous months (clipped 0.7–2.0) |
| **Moving average 3m** | Average of the last 3 months (always tested; also the fallback) |

The machine-learning models learn from features of each series: last 6 months (lags), 3/6/all-month
averages, volatility, max, months with sales, months since last sale, age, selling days, intermittent-
demand estimates (TSB, Croston-SBA, exponential smoothing), the item's demand across all pharmacies,
how many pharmacies sell it, the pharmacy's size, price, group, class, pharmacy and month.
Series that **never sold at that pharmacy** are forecast 0 there (the research showed per-pharmacy
guesses for them only add error).

Each method is combined with each **safety-stock rule**:
- **Same % for all**: stock = forecast × (1 + p)
- **Forecast + z × √forecast**: relatively more buffer for slow items

A **stock simulation** carries stock month to month: each month it orders up to the rule's target
(whole units) and sells up to actual demand. For each combination it finds the smallest buffer that
covers **90%** of demand value (`target_coverage`) and records the **stock held** (in months of
demand).

**The champion** is the combination needing the **least stock** for that coverage (ties: lower
error). On the dummy Jan–Dec data: XGBoost + bias correction with the √ rule.

## 9.3 Step 3: next month's forecast and its range
- The champion is retrained on **all** months and forecasts the next month (XGBoost also gets its
  bias factor).
- **Range (P10 / P50 / P90):** the champion's backtest errors are scaled the way its rule scales them
  (by the forecast, or by √forecast) and grouped by forecast size (< 1, 1–5, 5–20, > 20 units/month).
  The 10th / 50th / 90th percentiles of those errors give each line's low / median / high
  ("conformal intervals"). About 8 in 10 months should land inside P10–P90.
- With fewer than 6 months or without scikit-learn: 3-month moving average, with a normal
  approximation for the range if there is no backtest.

## 9.4 Step 4: purchase order (`purchase_order.make_po`)
For each item × pharmacy with a forecast:

```
horizon (months)  = (lead time 7 days + review period 30 days) ÷ 30.4
demand over horizon = forecast × horizon
safety stock       = k × scale, where k is chosen on the backtest so that the ABC class's
                     service level of demand VALUE would have been served (fill rate):
                     A 98%, B 95%, C 90%; capped at 2 months of forecast
target stock       = demand over horizon + safety stock
need               = target − on hand − on order
transfers in       = surplus from other pharmacies (below)
order              = need − transfers in, rounded UP to pack size, at least the MOQ,
                     capped at 50% of shelf life × forecast (minus stock),
                     0 if the item is marked discontinued
```

- **ABC class** here is within each pharmacy, as in Report 1.
- **Stock on hand:** from `po_inputs/stock_on_hand.csv` if supplied; otherwise only the non-moving
  lists' stock (every other item counts as 0 on hand, so its order is the full target; the page warns
  about this).
- **On order:** `po_inputs/open_orders.csv` (otherwise 0).
- **Lead time, pack, MOQ, shelf life, discontinued:** `po_inputs/item_terms.csv` per item, otherwise
  the settings defaults. Shelf life defaults to the item's median months from GRN date to expiry,
  else 18 months.
- **Status** of each line: Order · Order (capped by shelf life) · Not ordered: sells too slowly for
  shelf life · Covered by transfer · Enough stock · Discontinued - check.

### Transfers before buying
- A pharmacy's **surplus** = its usable stock (not expired, > 30 days to expiry) beyond its **own**
  target stock. It keeps its latest-expiring batches and offers the earliest-expiring ones.
- Surplus goes to pharmacies with a **need** for that item: **same city first**, largest need first,
  earliest expiry first. Those units come off the receiver's order.
- This differs from the Idle-stock transfer plan: it uses the **forecast** need, not the historical
  average, and only moves what the order would otherwise buy.

## 9.5 Step 5: the monthly loop and accuracy
- Every run saves its forecast to `data/forecasts/forecast_<month>.parquet`.
- When a later run contains that month's sales, the saved forecast is scored line by line: forecast
  vs actual, error, inside the P10–P90 range or not. This feeds the **Accuracy** tab.
- Each run retrains on the latest months, so the model and the champion can change month to month.

**Error measures:**
- **WAPE** = Σ|forecast − actual| ÷ Σ actual, weighted by value. Lower is better. At item × pharmacy
  level on patchy demand, 80–100% is normal; much of it is chance that no method can predict (the
  research found a floor of about 85% for one month).
- **Bias** = Σ(forecast − actual) ÷ Σ actual. + means too high.
- **Inside range** = share of lines whose actual fell within P10–P90 (aim ~80%).

## 9.6 What is on screen

### Sub-tab: Summary
- A yellow **"Check before using the purchase order"** box lists missing inputs (stock on hand,
  open orders) and data warnings (e.g. a partial last month).
- **Tiles:** Forecast demand for next month (vs last 3 months, with a range); Suggested purchase order
  (value, lines, items, days of stock); Transfers before buying; Last forecast's error (or the model
  used, if there is nothing to score yet).
- **Monthly demand and next month's forecast:** the history line (units × median rate, so it compares
  with the forecast) with the forecast point and its range bar. The total range combines each line's
  spread as if lines vary independently.
- **Forecast by group**, **By pharmacy** (3-month average, forecast, change, order value, lines),
  and **How the forecast is made**.

### Sub-tab: Demand forecast
Every item × pharmacy line: ABC, 3-month average, last month, forecast, range, change, value. ABC
chips, sort, search.

### Sub-tab: Purchase order
- **All** view: every order line with an **editable order quantity**. Edited quantities turn blue, are
  saved in the browser for that run, and the tiles show the order value with your changes. **Undo
  changes** clears them.
- **Excel for supplier** / **CSV** buttons call `POST /forecast/po/export` with your edits and the
  current city/pharmacy filter. The file lists pharmacy, item, pack, suggested qty, your qty, an
  "Edited" flag, rate, value and status.
- **By item (central buying)** view: all pharmacies summed per item, because forecasting at item level
  is more accurate. Order centrally, then split by pharmacy.

### Sub-tab: Transfers before buying
Every suggested move: from, to, type, item, batch, expiry, qty, receiver's forecast, value.

### Sub-tab: Accuracy
- When an earlier forecast covers a month in this data: error, bias, share inside range, forecast vs
  actual; a by-pharmacy table; and **Largest misses** by value.
- Always: the **champion / challenger backtest** table: each method × rule with error, bias, A-item
  error, stock needed for the coverage goal, run-outs, and which one is **used**.

## 9.7 Settings (`settings.json → "forecast"`)

| Setting | Default | Meaning |
|---|---|---|
| `enabled` | true | Switch the forecast off |
| `min_months_for_model` | 6 | Fewer months → moving average |
| `backtest_months` | 3 | Months re-forecast each run |
| `target_coverage` | 0.90 | Coverage used to pick the champion |
| `models` | RF, XGBoost | Challengers (moving average always included) |
| `service_level` | A 0.98, B 0.95, C 0.90 | Share of demand value to serve, per ABC class |
| `lead_time_days`, `review_period_days` | 7, 30 | Days of stock each order covers |
| `pack_size`, `moq` | 1, 0 | Defaults when `item_terms.csv` doesn't say |
| `default_shelf_life_months` | 18 | When GRN has no expiry for the item |
| `max_share_of_shelf_life` | 0.5 | Order at most this share of shelf life's sales |
| `max_safety_stock_months` | 2 | Cap on safety stock |
| `inputs_folder`, `archive_folder` | po_inputs, data/forecasts | Where CSVs are read / forecasts kept |

## 9.8 Limits
- Real stock on hand and open orders are needed for a PO you can send as-is.
- Values at sale rate (no purchase cost).
- 12 months of history can't learn seasonality (monsoon, winter); 2+ years can.
- The method was chosen on **dummy** data. Re-run `python research/forecast_backtest.py
  data/runs/<run>` on real history to confirm it (plan step 1).
