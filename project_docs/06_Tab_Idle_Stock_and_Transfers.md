# 6. Tab: Idle Stock & Transfers (Reports 2, 3)

**Purpose:** value every non-moving batch, show when it expires, and suggest moving it to a pharmacy
that actually sells that item, before it expires.

**Workbook:** `Report_2_3_NonMoving_InterUnit_NearExpiry_<period>.xlsx`
(sheets `Summary`, `NM_Detail`, `Transfer_Plan`, `Near_Expiry`).

**Code:** `pages/IdlePage.tsx` → `/report/idle` (`queries.report_idle`), `/tables/nm_detail`,
`/tables/transfer_plan` → `engine/compute.compute_nm` → tables `nm_detail`, `transfer_plan`.

**Needs:** this month's non-moving lists (and sales). Last month's lists are optional.

**Filters:** city and pharmacy. This is stock on hand today, so month and IP/OP filters do not apply.
In the transfer plan, a pharmacy matches as **sender or receiver**.

## 6.1 How each batch is valued and classified (`compute_nm`)

1. **Rate:** the item's median sale rate across all sales ("Sales (median)"); if it never sold, the
   median GRN sale rate ("GRN (median)"); otherwise "No rate found".
2. **Value** = on-hand qty × rate.
3. **Days to expiry** = expiry date − as-of date; **expiry bucket**: Expired, Within 90 days,
   91–180, 181–365, Over 365, No expiry.
4. **Also on previous list:** Yes if the same pharmacy + barcode was on last month's list.
5. **Demand elsewhere:** for each item, the average monthly net quantity sold at every other pharmacy.
   The best **same-city** pharmacy and the best **other-city** pharmacy are recorded with their
   monthly demand.
6. **Transfer option** (first rule that fits):

| Option | Rule |
|---|---|
| Expired | expiry before the as-of date |
| Already moved in latest month | this pharmacy sold the item in the latest month (it is moving again) |
| Same city | another pharmacy in the same city sells it |
| Other city | only pharmacies in other cities sell it |
| No demand elsewhere | nobody sells it |

## 6.2 The transfer plan algorithm

- **Candidates:** batches with option Same city / Other city, qty > 0, and more than
  **30 days** to expiry (`transfer_min_days_to_expiry`).
- **Receiver need** = ceiling(receiver's monthly demand × **3** months) (`transfer_cover_months`).
- Batches are taken **earliest expiry first** (then highest value). Each batch is given to the
  pharmacy with the highest demand, **preferring the same city**, up to that receiver's remaining
  need; any leftover goes to the next receiver.
- Each move records from, to, type (Same city / Inter-city), item, batch, expiry, qty, receiver's
  monthly demand and value.

## 6.3 Sub-tab: Summary
- **Tiles:** Idle stock (value, batches, items); Expiring within the near-expiry limit (default
  **180 days**, `near_expiry_days`) plus already expired; Suggested transfers (value, moves, same-city
  value); Share wanted elsewhere (idle value another pharmacy sells).
- **Idle value by expiry:** bars per expiry bucket.
- **What can be done:** bars per transfer option.
- **By pharmacy:** batches, idle value, expired, expiring, "wanted elsewhere", with a total row.

## 6.4 Sub-tab: Idle stock & near-expiry
Every idle batch (`nm_detail`), sorted by days left. Chips:
- **Expiry:** "Near expiry" (expired + within the limit, the Excel `Near_Expiry` sheet) or a single
  bucket.
- **Option:** the transfer option.
Columns include batch, expiry, days left, qty, value, option and the best taker pharmacy.

## 6.5 Sub-tab: Transfer plan
Every suggested move (`transfer_plan`), largest value first, with a **Same city / Inter-city** chip.

## 6.6 Limits
- Only stock on the non-moving lists is known. Moving stock is not.
- Demand is the historical monthly average. The Phase 2 tab has a second, **forecast-driven**
  transfer list ("Transfers before buying").
