# 3. Tab: Upload & Process

**Purpose:** add the month's files, see at once whether anything is missing, then run every report
and the forecast in the background with live progress.

**Code:** `frontend/src/pages/UploadPage.tsx`, `components/Dropzone.tsx`, `components/RunProgress.tsx`
→ `api/main.py` (upload + run endpoints) → `api/uploads.py`, `api/jobs.py` → `engine/pipeline.py`.

## 3.1 What is on screen

### Step 1 – "Add this month's files"
- One large drop zone for **sales files, the GRN file and this month's non-moving lists together**.
  Whole folders can be dropped. Names and folders don't matter: each file is recognised by its
  columns.
- A second, optional drop zone for **last month's non-moving lists** ("Used to flag stock that has
  stayed idle for two months").
- Each file gets a **card** grouped under its type (Sales, GRN, Non-moving this month, Non-moving last
  month, Not recognised). A card shows rows, months found, pharmacies / stock points, and any issue:
  - "Stock point not in pharmacy_master.csv: …"
  - "No usable rows found"
  - "Added as a previous non-moving list, but this is a sales file. It will be used as that type."
  - a read error
  A card can be removed with its × button.

### The checklist (right-hand side)
Built by `uploads.summary` every time files change:

| Line | Good when |
|---|---|
| Sales files | At least one (required). |
| GRN file | Present (warning if not: purchase analysis skipped). |
| Non-moving lists | Present (warning if not: idle stock, transfers, near-expiry skipped). |
| Last month's lists | Optional. |
| Months found | Lists the month range in the sales files. |
| Coverage | Warns which pharmacies from `pharmacy_master.csv` have no sales file / no non-moving list yet. |
| Unmapped | Warns about stock points not in `pharmacy_master.csv`. |

The run button is only enabled when there is at least one sales file (`ready`).

### Step 2 – "Choose what to report"
- **Months:** every month found is ticked. Untick months to leave them out (e.g. a partial month).
  For the forecast, keep the whole history ticked: it needs at least 2 months, ideally 6–12+.
- **As-of date:** blank = last sales date. Used for days to expiry.
- **Generate reports & dashboard** starts the run.

### While running
The progress panel follows the server's live event stream (`/api/runs/<id>/events`, Server-Sent
Events): stage, percentage, message ("Read 7 of 27: …", "Excel workbooks: 3 of 5 written") and the
log. You can leave the page; the run continues on the server. When it finishes, the new run is
selected in the **Data** picker and the Data Check is shown.

## 3.2 How it works behind the screen

```
POST /api/uploads                      → new upload session  (data/uploads/<id>/state.json)
POST /api/uploads/<id>/files  (role)   → files saved; each inspected in a separate process
                                          (inspect_file: type, rows, months, stock points)
GET  /api/uploads/<id>                 → cards + checklist
POST /api/uploads/<id>/process         → jobs.submit(...) → run_id
GET  /api/runs/<run_id>/events         → live progress (SSE)
```

- **One run at a time** (`JobManager` uses a single background worker, because a run already uses
  several processes to read files and write workbooks).
- If the file cache is off, the data read at upload is **kept in memory** and handed to the run, so
  files are not read twice.
- After a successful run, uploaded copies are deleted (`delete_uploads_after_run: true`). After a
  failed run they are kept so you can fix and re-run.
- If the server stops mid-run, the run shows as **interrupted**; run it again.

## 3.3 Limits
- Files must keep the column layout of the HIS exports (Apr–Sep 2026 format).
- A month with very few rows is dropped automatically unless you force it.
