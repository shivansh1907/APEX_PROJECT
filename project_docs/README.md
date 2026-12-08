# Apex Pharmacy Reports: how the project works

This folder explains the whole project: what it does, how data flows through it, and how every
dashboard tab works, from the screen down to the calculation. It is documentation only. The code
lives in `pharmacy_reports/`.

## What the project is

An **offline** reporting tool for Apex Hospital's 13 pharmacies in 5 cities (Bikaner, Jhunjhunu,
Jaipur - Malviya Nagar, Jaipur - Mansarovar, Sawai Madhopur). Each month someone drops in the HIS
Excel exports (sales, goods received, non-moving stock lists). The tool then:

1. cleans and combines them into one dataset;
2. works out the monthly pharmacy reports (ABC / fast-slow moving, idle stock and transfers,
   purchases and salts, antibiotics and generics);
3. forecasts next month's demand and suggests a purchase order (Phase 2);
4. writes five Excel workbooks and shows the same numbers in a web dashboard on the same laptop.

Nothing leaves the computer: the web server listens on `127.0.0.1` only.

## How to read these documents

| # | Document | Covers |
|---|---|---|
| 1 | [Architecture and data flow](01_Architecture_and_Data_Flow.md) | Folders, the three ways to run it, the pipeline, how the dashboard gets its numbers |
| 2 | [Input files and data cleaning](02_Input_Files_and_Data_Cleaning.md) | Which files are needed, how each is recognised and cleaned, the shared "context" |
| 3 | [Tab: Upload & Process](03_Tab_Upload_and_Process.md) | Dropping files, the checklist, running, live progress |
| 4 | [Tab: Overview](04_Tab_Overview.md) | KPI tiles, charts, key insights, filters |
| 5 | [Tab: ABC & Fast / Slow Moving (Report 1)](05_Tab_ABC_Fast_Slow_Moving.md) | ABC by value, movement by selling days, trends, declining items |
| 6 | [Tab: Idle Stock & Transfers (Reports 2, 3)](06_Tab_Idle_Stock_and_Transfers.md) | Non-moving stock, near-expiry, inter-unit transfer plan |
| 7 | [Tab: Purchases & Salts (Reports 4, 5)](07_Tab_Purchases_and_Salts.md) | GRN analysis, manufacturers, salt-wise sales |
| 8 | [Tab: Antibiotics & Generics (Reports 6, 14)](08_Tab_Antibiotics_and_Generics.md) | Antibiotic stewardship, generic share, substitution savings |
| 9 | [Tab: Forecast & Purchase Order (Phase 2)](09_Tab_Forecast_and_Purchase_Order.md) | Demand forecast, model selection, purchase order, transfers first, accuracy |
| 10 | [Settings, files, API and troubleshooting](10_Settings_Files_API_and_Troubleshooting.md) | Every setting, every output file, every API endpoint, a glossary |

Each tab document follows the same order:
**purpose → data it needs → what is on screen (sub-tab by sub-tab) → how each number is calculated →
filters → matching Excel sheets → where it lives in the code → limits.**

## The tabs at a glance

| Sidebar tab | Excel workbook | One-line purpose |
|---|---|---|
| Upload & Process | (makes all of them) | Add the month's files, check them, run |
| Overview | (none; summary of all) | The month in one page: sales, idle stock, expiry, transfers, antibiotic and generic share |
| ABC & Fast / Slow Moving | `Report_1_ABC_Fast_Slow_Moving_<period>.xlsx` | Which items carry the value (ABC) and how often they sell (Fast / Medium / Slow / Non-moving) |
| Idle Stock & Transfers | `Report_2_3_NonMoving_InterUnit_NearExpiry_<period>.xlsx` | What stock is sitting idle, when it expires, and where it could be sold instead |
| Purchases & Salts | `Report_4_5_Purchase_SaltWise_<period>.xlsx` | What was bought (GRN) and which salts drive sales |
| Antibiotics & Generics | `Report_6_14_Antibiotic_GenericBranded_<period>.xlsx` | Antibiotic use per admission; generic vs branded share and possible saving |
| Forecast & Purchase Order | `Report_Forecast_PO_<next month>.xlsx` | Next month's demand, what to order, what to transfer first, and how accurate past forecasts were |

## Values: one rule to remember

All money values are at **sale rate** (what the pharmacy charges). The exports contain no purchase
cost, vendor or department, so there is no margin, vendor spend or department view anywhere.
Money is shown in Indian style on screen (₹12.3 L = 12.3 lakh, ₹1.45 Cr = 1.45 crore).
