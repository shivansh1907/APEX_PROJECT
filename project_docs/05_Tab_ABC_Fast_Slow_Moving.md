# 5. Tab: ABC & Fast / Slow Moving (Report 1)

**Purpose:** show which items carry the sale value (**ABC class**) and how often each item actually
sells (**movement class**), per pharmacy and network-wide, plus which items are rising, declining or
have stopped.

**Workbook:** `Report_1_ABC_Fast_Slow_Moving_<period>.xlsx`
(sheets `Summary`, `Item_by_Pharmacy`, `Item_Overall`, `Declining_Items`, `Sales_PharmacyMonth`).

**Code:** `pages/MovingPage.tsx` → `GET /api/runs/<run>/report/moving` (`queries.report_moving`) and
`/tables/item_pharmacy`, `/tables/item_overall`, `/tables/declining` → `engine/compute.compute_fastslow`
→ `store.py` (tables `item_pharmacy`, `item_overall`, `declining`).

**Filters:** city and pharmacy only. Classes are worked out over the whole period, so month and IP/OP
filters do not apply.

## 5.1 The two classifications

### ABC class: by value
1. Items are sorted by net sale value, highest first (within each pharmacy for the pharmacy view;
   across the network for the overall view).
2. Cumulative share of value is worked out.
3. **A** = items making up the first **80%** of value, **B** = the next **15%** (to 95%), **C** = the
   rest. Any item with zero or negative net value is **C**.

Typically a small number of A items carry most of the money, so they deserve the most attention.

### Movement class: by how often it sells
- **Selling days** = distinct calendar dates with at least one sale line (qty > 0). Returns never add
  a day.
- **Share of days** = selling days ÷ days in the period (e.g. 365 for Jan–Dec).
- Classes (`compute.movement_class`):

| Class | Rule (defaults from settings.json) |
|---|---|
| **Fast** | sold on ≥ **50%** of days (`movement_fast_min_day_share`) |
| **Medium** | sold on ≥ **10%** of days (`movement_medium_min_day_share`) |
| **Slow** | sold on fewer than 10% of days |
| **Non-moving** | net quantity ≤ 0, or no selling day |

Frequency, not value: a costly item sold 3 times a year is **A** but **Slow**. Check those for
over-stocking.

### Trend flag
Total quantity in the **later half** of the months vs the **earlier half** (`store.trend_flag`):

| Flag | Rule |
|---|---|
| New | nothing earlier, something later |
| Stopped | something earlier, nothing later |
| Declining | change ≤ −30% (`trend_threshold`) |
| Rising | change ≥ +30% |
| Stable | in between |
| – | nothing in either half |

Needs at least 2 months.

## 5.2 Sub-tab: Summary
- **Tiles:** A items (top 80% of value), Fast movers, Slow movers, Declining items. Each has an ⓘ tip.
- **ABC × movement matrix:** a grid of A/B/C against Fast/Medium/Slow/Non-moving, switchable between
  **item count** and **value** ("Measure"). Network-wide classes by default; with a city/pharmacy
  filter it uses within-pharmacy classes.
- **Trend:** items and value per trend flag.
- **By pharmacy:** per pharmacy, items sold, net sale value, count of A/B/C, Fast/Medium/Slow/
  Non-moving, Declining/Rising/Stopped.

## 5.3 Sub-tab: Items
A paged, sortable, searchable table, switchable between **per pharmacy** (`item_pharmacy`) and
**overall** (`item_overall`) rows, with **ABC** and **Movement** chips. Columns: pharmacy (or number
of pharmacies), item, name, net qty, sale value, ABC, days sold, share of days, average daily units,
movement, trend.

## 5.4 Sub-tab: Declining items
Network-wide items whose later-half quantity fell by at least **30%** (`declining_min_drop`) **and**
whose sale value is at least **₹50,000** (`declining_min_value`). Columns: earlier qty, later qty,
change, sale value. These are candidates to reorder less or check for a substitute.

## 5.5 Limits
- Runs made before the "v4" update stored value-based Fast/Medium/Slow; the page asks you to
  process the files again.
- One month of data gives no trend (needs an earlier and a later half).
