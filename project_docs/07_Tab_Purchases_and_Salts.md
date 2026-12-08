# 7. Tab: Purchases & Salts (Reports 4, 5)

**Purpose:** what was received from suppliers (GRN) by city, month, group, item and manufacturer, and
which salts (generic names) drive sales.

**Workbook:** `Report_4_5_Purchase_SaltWise_<period>.xlsx`
(sheets `Purchase_Summary`, `PA_CityMonth`, `PA_TopItems`, `PA_Manufacturer`, `Salt_Summary`,
`Salt_Data`, `Salt_Top25_by_Pharmacy`).

**Code:** `pages/PurchasesPage.tsx` → `/report/purchase_salt` (`queries.report_purchase_salt`),
`/tables/grn_top_items`, `/tables/grn_manufacturers`, `/tables/salt_summary` →
`engine/compute.compute_purchase_salt` → tables `grn`, `grn_top_items`, `grn_manufacturers`,
`salt_summary`.

**Filters:** months, city, pharmacy. GRN data is by **city only**, so the pharmacy filter applies to
the salt-wise sales. The top-100 item, top-50 manufacturer and salt tables are network-wide for the
whole period.

## 7.1 Purchases (GRN)

| Number | Calculation |
|---|---|
| Value received | `SUM(Sale Value)` of GRN lines. **Sale rate**: the GRN file has no purchase cost |
| GRNs, lines, items | distinct GRN numbers, lines, distinct items |
| Bonus (free) units | `Qty Bonus × Packing`, summed |
| City | GRN `Location` code mapped to a city (`grn_location_to_city`) |

### Sub-tab: Purchases
Tiles (value received, items received, bonus units, largest city), **value received by month**,
**value by item group**, and a **by city** table (value, GRNs, lines, bonus units, share).

### Sub-tab: Top items & manufacturers
Toggle between:
- **Top 100 items** by value received: value, qty, bonus, months received, lines, and
  **rate change**: the average GRN rate in the later half vs the earlier half (a price-rise check).
- **Top 50 manufacturers**: items, lines, qty, bonus units, **bonus %** (bonus ÷ qty), value, share.

## 7.2 Salt-wise sales

A **salt** is the `Generic Name` (masked codes in the data). Per salt:
items, pharmacies, qty, sale value, discount, IP and OP value, monthly values, the most common class
and form, share and cumulative share of value, and the trend (later half vs earlier half).

### Sub-tab: Salt-wise
- **Tiles:** salts sold, **salts making up 80% of value** (like ABC: the few salts worth
  negotiating on), sale value.
- **Top 15 salts by sale value** for the selected filters.
- **All salts** table (`salt_summary`).
- The workbook adds `Salt_Top25_by_Pharmacy`: the top 25 salts' value in each pharmacy.

## 7.3 Limits
- No vendor, no purchase price: values are at sale rate; manufacturer stands in for supplier.
- PO date is often missing or equal to the GRN date, so supplier lead time is not reported.
- Salt and drug names are masked codes in the source files.
