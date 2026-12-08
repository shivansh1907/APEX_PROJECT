# 8. Tab: Antibiotics & Generics (Reports 6, 14)

**Purpose:** antibiotic stewardship (how much antibiotic is used, per pharmacy and per inpatient
admission) and generic vs branded use, with the indicative saving from switching to generics.

**Workbook:** `Report_6_14_Antibiotic_GenericBranded_<period>.xlsx`
(sheets `Antibiotic_Summary`, `AB_Data`, `AB_TopItems`, `Generic_Branded_Summary`, `GB_Data`,
`GB_Savings`, `Totals_Data`).

**Code:** `pages/ClinicalPage.tsx` → `/report/clinical` (`queries.report_clinical`),
`/tables/antibiotic_top`, `/tables/generic_savings` → `engine/compute.compute_ab_gb` → tables
`antibiotic_admissions`, `antibiotic_top`, `generic_savings` (+ the `sales` fact table).

**Filters:** months, city, pharmacy, IP/OP. Admission counts cover the whole period; the top-50
antibiotics and the savings list are network-wide.

## 8.1 Antibiotics

**Which items count** (settings.json):
- **Antibiotic**: `Class Name` is on `antibiotic_classes` (e.g. "ANTIBIOTICS", "ANTI BACTERIAL").
- **Other anti-infective**: on `other_antiinfective_classes` (anti-fungal, anti-viral,
  anti-malarial, anti-helminthic).

| Number | Calculation |
|---|---|
| Antibiotic sales / share | antibiotic sale value; ÷ all sale value |
| IP admissions | distinct `Admn#` on inpatient (IP) bills per pharmacy |
| Admissions given an antibiotic | distinct IP admissions with at least one antibiotic line with qty > 0 |
| % admissions with antibiotic | the two above divided |
| Units / value per admission | IP antibiotic qty / value ÷ admissions with an antibiotic |

### Sub-tab: Antibiotic usage
Tiles (antibiotic sales, admissions given an antibiotic, other anti-infectives, number of antibiotic
classes), **anti-infective sales by class** (top 10), and **by pharmacy** (sale value, antibiotic
value and share, admissions, % with antibiotic, antibiotic value per admission).

### Sub-tab: Top antibiotics
The top **50** antibiotic items by sale value, network-wide: class, form, salt, pharmacies, qty,
value. The workbook adds their monthly quantities.

## 8.2 Generic vs branded

Each `Group Name` is mapped in `settings.json → group_category`:
GENERIC DRUGS / GENERIC DISPOSABLES → **Generic**; DRUGS / Ethical Drugs → **Branded**;
OTC PRODUCTS → OTC; others → Other.
**Generic share** = generic **drug** value ÷ (generic drug + branded) value.

### Savings opportunity (`GB_Savings`)
1. Take every **salt + form** pair sold both as branded and as generic drug.
2. Keep pairs where both sold at least a minimum quantity (100 units per 6 months of data, at least
   20).
3. Average rate: branded `RB` = branded value ÷ qty; generic `RG` likewise. Keep pairs where
   branded is dearer.
4. **Rate gap** = 1 − RG / RB. Pairs with a gap above **50%** (`savings_rate_gap_cap`) are shown but
   **not counted**: such a big gap usually means different pack sizes or products, not a true
   substitute.
5. **Saving** = (RB − RG) × branded qty, for counted pairs.

The total is **indicative**: it assumes every branded unit could switch to the generic.

### Sub-tab: Generic vs branded
Tiles (generic share, generic drug sales, branded drug sales, possible saving), **generic share by
pharmacy**, and the **savings table** (salt, form, branded qty and rate, generic qty and rate, rate
gap, counted, saving).

## 8.3 Limits
- Classes and groups come from the HIS item master; mappings live in settings.json.
- No diagnosis data, so appropriateness of antibiotic use cannot be judged, only volume.
