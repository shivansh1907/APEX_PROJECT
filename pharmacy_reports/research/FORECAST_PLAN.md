# Phase 2: demand forecast for purchase orders

Goal: for every item at every pharmacy, forecast next month's demand, and turn it into a
suggested purchase order (and, before buying, a transfer from pharmacies holding surplus).

> **Important:** the numbers below come from the **dummy** Jan–Dec 2026 data in
> `data/runs/r20261207-225650-7230`. The method is what carries over. Re-run the test on
> real history before trusting the winner:
> `python research/forecast_backtest.py data/runs/<run with real 12+ months>`

## 1. The data and how it was split

- 12 months of daily sales, 13 pharmacies, 6,390 items → **15,415 item × pharmacy series**.
- Demand is patchy: only 1,187 series sold in all 12 months; 4,140 sold in just one.
- **Rolling-origin backtest (no peeking at the future):** each method sees only the months before
  the test month, forecasts that month, and is scored against actual sales. ML models are
  re-trained at every step.

  | Train on | Forecast |
  |---|---|
  | Jan–Jun | Jul |
  | Jan–Jul | Aug |
  | … | … |
  | Jan–Nov | Dec |

- Scored with **WAPE** (total absolute error ÷ total actual; lower is better), weighted by value
  (units × sale rate), because purchase money is what matters. Also scored by demand pattern,
  by ABC class, at item level across all pharmacies, and with a purchase-order simulation.

## 2. Every technique considered

| Family | Technique | Tested | Notes |
|---|---|---|---|
| Baselines | Naive (last month), moving average 3m / 6m, mean of all months | ✓ | Any serious method must beat these |
| Baselines | Seasonal naive (same month last year) | ✗ | Needs 2+ years of data |
| Exponential smoothing | Simple exp. smoothing, Holt damped trend, Theta | ✓ | Classic per-series methods |
| Exponential smoothing | Holt-Winters / ETS with seasonality | ✗ | Needs 2+ full years to learn seasonality |
| ARIMA | ARIMA / auto-ARIMA / SARIMA | ✗ | Unstable on 6–11 monthly points per series and slow on 15k series; revisit with 2+ years of weekly data |
| Intermittent demand | Croston, Croston-SBA, TSB, ADIDA | ✓ | Built for items that sell now and then |
| Machine learning (one model for all series) | **XGBoost (Tweedie loss)** | ✓ | Uses lags, rolling means, days sold, network demand, price, group, pharmacy |
| Machine learning | CatBoost (Tweedie), histogram gradient boosting (Poisson), random forest | ✓ | |
| Machine learning | LightGBM | ✗ | Same family as XGBoost (usually similar accuracy, faster); not installed |
| Statistical ML | Poisson regression (linear) | ✓ | |
| Deep learning | DeepAR, N-BEATS, N-HiTS, Temporal Fusion Transformer, LSTM | ✗ | Need much longer history and a GPU to beat boosted trees; consider after 2–3 years of data |
| Other | Prophet | ✗ | Designed for long daily series with strong seasonality; weak on short, patchy series |
| Combination | Ensemble (XGBoost + CatBoost + TSB) | ✓ | |
| Probabilistic | Quantile forecasts (e.g. XGBoost quantile loss, conformal intervals) | planned | Gives safety stock directly; see section 4 |
| Hierarchical | Forecast item × pharmacy, item × city and item network-wide, then reconcile | planned | Makes central POs more accurate |

## 3. Results (value-weighted WAPE, lower = better)

| Rank | Method | All | Sold before | Item, all pharmacies | Class A | Bias |
|---|---|---|---|---|---|---|
| 1 | **XGBoost (Tweedie, global)** | **89.6%** | **82.2%** | **75.0%** | **78.6%** | −26% |
| 2 | Random forest | 98.8% | 92.0% | 81.5% | 88.2% | −8% |
| 3 | Ensemble (XGBoost + CatBoost + TSB) | 99.3% | 94.2% | 84.2% | 93.1% | −17% |
| 4 | CatBoost (Tweedie, global) | 100.6% | 94.0% | 84.9% | 92.5% | −15% |
| 5 | Moving average 3m (best simple method) | 104.5% | 91.7% | 87.2% | 91.4% | −3% |
| … | Theta, SES, Holt, MA 6m, HGB, ADIDA, TSB, naive | 105–114% | | | | |
| last | Croston / SBA, Poisson regression | 145–150% | | | | |

Full table: `research/results/ranking.csv`.

What this says:
- **XGBoost is the best**: about 14% less error than the best simple method (3-month
  moving average), and the gap is largest on A-class items (79% vs 91%).
- **It under-forecasts by about 26%**, so it needs a bias correction or quantile/safety stock
  (section 4). On its own, ranking by accuracy alone would make POs too small.
- **Forecasting at item level across all pharmacies is far more accurate** (75% vs 90%).
  Order centrally at item or city level, then split by pharmacy.
- **Croston-type methods do badly here** even on patchy items. Boosted trees learn the pattern
  better from many series together.
- **27% of test-period value came from item × pharmacy pairs that had never sold before.** No
  method can forecast those per pharmacy (trying made it worse), so cover them through the item's
  network-level forecast and transfers.

### Three more checks

**Best possible score.** A reference forecast that already knows each item's true average demand
over the test months. What it still gets wrong is pure chance, so its error is roughly the floor.

| Method | 1-month error | Share of possible gain | 3-month error | Share of possible gain |
|---|---|---|---|---|
| Best possible (reference) | 84.5% | 100% | 36.6% | 100% |
| XGBoost | 89.6% | 74% | 75.2% | 17% |
| Random forest | 98.8% | 29% | 80.7% | 5% |
| Moving average 3m | 104.5% | 0% | 83.1% | 0% |

"Share of possible gain" = how much of the gap between the 3-month moving average and the best
possible score a method closes.

- One month ahead, XGBoost is close to the floor: most of what's left is chance.
- **Over 3 months, chance mostly cancels out (floor 37%), but every method is still at 75%+.**
  The remaining error is from getting each item's *level* wrong, mostly XGBoost's 26% under-forecast.
  That is where improvement is still possible: bias correction and a model trained directly on
  3-month totals.

**Stock simulation, stock carried over month to month** (item × pharmacy pairs that sold before;
order up to forecast × (1 + extra cover) in whole units at the start of each month):

| Method | Extra cover for 90% of demand covered | Stock held (months of demand) | Ran out | For 95% covered: stock held |
|---|---|---|---|---|
| Best possible (reference) | 55% | 1.9 | 24% | 2.6 |
| **Random forest** | 105% | **4.0** | 16% | **5.6** |
| Hist. gradient boosting | 150% | 4.2 | 13% | 6.7 |
| CatBoost | 170% | 4.2 | 13% | 6.3 |
| XGBoost | 170% | 4.2 | 14% | 6.7 |
| Moving average 3m | 205% | 5.6 | 11% | not reached even at 500% |

Full tables: `research/results/stock_simulation.csv`, `stock_needed.csv`.

- **All the tree models need about 25–30% less stock than the moving average** for the same
  coverage (about 4 months of demand instead of 5.6).
- **Random forest needs the least stock**, even though XGBoost scores best on error. Random
  forest's forecasts are less biased (−8% vs −26%), and stock depends on bias more than on
  month-to-month accuracy.
- Even the best-possible reference needs about 2 months of stock for 90% coverage. Whole-unit
  ordering on very slow items (minimum 1 unit) and monthly randomness make that the floor.
- The simulation assumes orders arrive at once. Real lead times add to the stock needed for every
  method alike.

### Improvements tested

| Improvement | What it does | Result on this data |
|---|---|---|
| **Bias correction** | Before each month, scale the forecast by actual ÷ forecast over the 2 previous months | Bias went from −26% to +5%, but error rose (90% → 103%). Stock for 90% coverage stayed the same (4.2 months): the extra % cover was already making up for the bias |
| **Model trained on 3-month totals** | XGBoost learns the 3-month total directly instead of 3 × next month | Slightly worse (3-month error 76.0% vs 75.2%; 4.5 vs 4.2 months of stock). With only 12 months it has few 3-month windows to learn from; retest with longer history |
| **Square-root safety stock** | target = forecast + z × √forecast (more buffer, relatively, for slow items) | Worse than the same % for all (RF 4.6 vs 4.0 months). Helped only together with bias correction (XGBoost 4.1 vs 4.2) |
| **Separate safety level per ABC class** | The cheapest z for A, B and C that still covers 90% overall | Barely different from one z for all (RF 4.5 vs 4.6 months) |

Stock needed to cover 90% of demand (months of demand held; lower = better):

| Method | Same % for all | Forecast + z√forecast | z by ABC class |
|---|---|---|---|
| **Random forest** | **3.99** | 4.64 | 4.53 |
| Random forest + bias correction | 4.00 | 4.30 | 4.31 |
| XGBoost + bias correction | 4.20 | 4.08 | 4.09 |
| XGBoost | 4.21 | 4.90 | 4.88 |
| XGBoost trained on 3-month totals | 4.46 | 4.92 | 4.87 |
| Moving average 3m | 5.63 | not reached | — |
| Best possible (reference) | 1.89 | 2.01 | 2.01 |

Full tables: `research/results/stock_needed.csv`, run log `research/results/last_run.txt`.

**What this says:** none of the three improvements beat plain random forest with the same extra %
for every item. The top four combinations are within 5% of each other (4.0–4.2 months), which is
inside the noise of dummy data. The dummy data's random swings appear proportional to each item's
size, which suits a flat % buffer. Real pharmacy demand usually swings more like √demand, which is
where the square-root rule and per-class levels normally win. So these results don't carry over by
themselves.

**Decision:** build the forecast with **both random forest and XGBoost (+ bias correction)** and both
safety-stock rules. Every month, re-run this backtest on the latest history and use the combination
that needed the least stock for the target coverage ("champion / challenger"). The moving average
stays as the fallback when there is too little history.

## 4. From forecast to purchase order

For each item, at the level orders are placed (pharmacy, city or central store):

```
forecast demand over (lead time + review period)      from the XGBoost model, bias-corrected
+ safety stock                                         = upper quantile − median forecast
                                                         service level by ABC: A 98%, B 95%, C 90%
− stock on hand − stock already on order
− surplus available by transfer from other pharmacies  (current transfer plan, with forecast demand)
= suggested order quantity
  → rounded up to pack size / minimum order quantity
  → capped so the stock can be sold before expiry (shelf life left vs forecast rate)
  → skipped for non-moving items, flagged for items marked discontinued
```

## 5. Data still needed

| Data | Why | Today |
|---|---|---|
| **Stock on hand for all items** (not just non-moving) | Order quantity = need − on hand | Only the non-moving lists |
| **Open purchase orders** | Don't order twice | Not available |
| **Supplier lead time, pack size, MOQ** (per item or supplier) | Order timing and rounding | Not available; add to settings or a CSV |
| **2+ years of sales history** | Seasonality (monsoon, winter, flu season) and better models | 12 months (dummy) |
| Purchase cost (GRN has sale rate only) | PO value in rupees | Not available |
| Stock-out days (optional) | Zero sales during a stock-out isn't zero demand | Not available |

## 6. Implementation steps

1. **Re-run this backtest on real history** to confirm the winner and tune the model
   (learning rate, depth, Tweedie power, feature set), still with the rolling-origin split.
   Bias correction, a 3-month model and per-ABC safety stock were tested (section 3); retest them
   on real data, since dummy data favours the simplest rule.
2. **Add `engine/forecast.py`**: monthly panel → features → random forest and XGBoost trained on all history →
   next-month forecast plus 10th/50th/90th-percentile range; 3-month moving average as a fallback
   if the model can't be trained (too little history).
3. **Add `engine/purchase_order.py`**: the section 4 rules; transfers first, then purchases.
4. **Outputs:**
   - a new workbook `Report_Forecast_PO_<month>.xlsx` (Forecast, PO_Suggested, Transfer_First,
     Accuracy sheets);
   - Parquet tables for the dashboard.
5. **Forecasting tab** (replaces the Phase 2 placeholder), with sub-tabs:
   - Demand forecast: per item / pharmacy, with a range;
   - Purchase order: editable quantities, export to Excel/CSV for the supplier;
   - Transfers before buying;
   - Accuracy: last month's forecast vs actual, so trust is earned.
6. **Monthly loop:** each upload scores last month's forecast against actual sales, and the model
   retrains on the new month.

## 7. Re-running the test

```
python research/forecast_backtest.py data/runs/<run_id>
```

It takes about 4 minutes (random forest is most of it). Results are written to `research/results/`:
`ranking.csv` (errors, including the 3-month and best-possible columns), `stock_simulation.csv`,
`stock_needed.csv` and `demand_patterns.csv`.

## 8. Implementation status (steps 2–6 built)

| Step | Where | Notes |
|---|---|---|
| 2. Forecast | `engine/forecast.py` | Each run: champion / challenger backtest on the last 3 months (random forest, XGBoost + bias correction, 3-month moving average × both safety-stock rules); the combination needing the least stock for 90% coverage forecasts next month. P10 / P50 / P90 from the champion's backtest errors (conformal), grouped by forecast size. Moving average below 6 months of history or without scikit-learn. About 1 minute on 15k series. |
| 3. Purchase order | `engine/purchase_order.py` | Section 4 rules, transfers first. Optional `po_inputs/` CSVs: `stock_on_hand.csv`, `open_orders.csv`, `item_terms.csv`. Shelf life from GRN expiry dates. |
| 4. Outputs | `engine/excel_forecast.py`, `engine/store.py` | `Report_Forecast_PO_<month>.xlsx` (Summary, Forecast, PO_Suggested, PO_By_Item, Transfer_First, Accuracy, Notes); Parquet `forecast`, `forecast_by_item`, `po_suggested`, `po_by_item`, `transfer_first`, `forecast_backtest`, `forecast_accuracy`. |
| 5. Dashboard | `frontend/src/pages/ForecastPage.tsx`, `api/queries.py`, `api/main.py` | Summary, Demand forecast, Purchase order (editable, kept per run in the browser, export to Excel / CSV), Transfers before buying, Accuracy. |
| 6. Monthly loop | `data/forecasts/forecast_<month>.parquet` | Every run keeps its forecast; a later run containing that month scores it (WAPE, bias, share inside the range). Models retrain every run. |

Choices made while building (all in `settings.json` → `forecast`):
- **Safety stock is sized by fill rate, not by "never run out".** A 98% service level for A items means
  98% of their demand *value* would have been served in the backtest. Sizing it as 98% of item-months
  never running out cost about 6 months of stock on the dummy data.
- **Safety stock is capped at 2 months of forecast demand** (`max_safety_stock_months`). Lumpy items
  otherwise get many months of cover from a few spikes. Revisit on real data.
- Until full stock on hand is supplied, only the non-moving lists' stock is netted off: the PO is the
  full target stock for every other item, and the page says so.
- Step 1 (re-run the research backtest on real history and tune) is still to do.
