# 4. Tab: Overview

**Purpose:** the month on one page: sales, idle stock, expiry risk, transfer opportunity, antibiotic
and generic share, with plain-language insights.

**Code:** `frontend/src/pages/OverviewPage.tsx` → `GET /api/runs/<run>/overview` → `queries.overview`
→ Parquet tables `sales`, `nm_detail`, `transfer_plan`, `generic_savings`.

**Filters:** months (from–to), city, pharmacy, IP/OP. Sales numbers follow all four. Idle stock,
expiry and transfers are "today", so they follow only city and pharmacy. The generic saving is always
network-wide.

## 4.1 KPI tiles

| Tile | Calculation |
|---|---|
| **Net sales** | `SUM(sale_val)` over the filtered sales lines (returns subtract). Before discount. The small figure compares the last month with the month before (`last_month_change`). |
| **Idle stock** | `SUM(value)` of non-moving batches; value = on-hand qty × median sale rate. Sub-line: number of batches. |
| **Expiring in 90 days** | Idle value with 0–90 days to expiry; plus "already expired" value (days < 0). |
| **Can be transferred** | Value in the suggested transfer plan, and how much of it stays within the same city. |
| **Antibiotic share** | Antibiotic sale value ÷ all sale value. "Antibiotic" = class on `antibiotic_classes` in settings. |
| **Generic share** | Generic **drug** value ÷ (generic drug + branded) value, using `group_category`; with the indicative saving from switching (network-wide). |

## 4.2 Charts and tables

| Card | What it shows | Source |
|---|---|---|
| Monthly sales | Columns per month, stacked IP / OP; subtitle gives the average and the best month | `sales` grouped by month |
| Sales by pharmacy | Horizontal bars, highest first | `sales` grouped by pharmacy |
| Idle stock by pharmacy | Horizontal bars of idle value | `nm_detail` grouped by pharmacy |
| By city | Sales in the period and idle stock today per city | sum of the pharmacy rows |
| **Key insights** | Rule-based sentences (see below) | computed in the page from the numbers above |

### Key insights rules (`OverviewPage.tsx`)
- Which pharmacy holds the most idle stock and its share of the network (warning).
- Idle stock expiring within 90 days, and how much already expired (critical): "Transfer or return
  these first".
- Value that could be transferred, and how much without leaving the city (good).
- Last month vs the month before: info if within ±5%, good if up, warning if down.
- Generic share and the possible saving (info).

Insights are simple rules today; the code notes AI-written insights as a later phase.

## 4.3 Limits
- Sale value, not margin (no purchase cost in the data).
- Idle stock is only what is on the non-moving lists, not all stock.
