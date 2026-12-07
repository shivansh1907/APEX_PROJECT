DUMMY TEST DATA - NOT REAL. For testing the monthly report tool only.

Folders
  SALES        13 pharmacy sales files, Jan-Dec 2026 (same columns/sheet names as the real exports)
  GRN          1 all-units GRN file, Jan-Dec 2026 (5 city sheets)
  NON MOVING   13 non-moving lists as of 31 Dec 2026 (use as the current list)

How it was made
  Apr-Sep: a random 10% sample of your real sales/GRN lines for each month.
  Jan-Mar and Oct-Dec: copies of Apr-Jun / Jul-Sep lines moved 3 months (dates, expiry, admission and GRN numbers adjusted).
  Item sales were raised/lowered/stopped/started over the year so Declining, Rising, Stopped and New flags appear.
  Volumes are about 10% of real, so values are much lower than real. Months differ randomly by about +/-8%.
  Non-moving lists use real item/batch details not sold at that pharmacy in December, with random stock quantities.

Use
  Put all three folders in the tool's input folder (or select them in the UI). Leave Months blank to use all 12 months.
  Tool tested on this set: 12 months, 384,961 sales rows, 11,760 GRN rows, 0 formula errors.
  Sawai Madhopur OPD stock point is named "SWM PHARMACY" (taken from the file's stp column).
