# CLAUDE.md

Guidance for working in this repo. It automates tasks on the TVTC training portal
(`pt-web.tvtc.gov.sa`) with Selenium + Chrome.

## What the scripts do

Batch CLIs live in `scripts/`; run them **from the repo root** (they resolve
`files/`, `student_reports/` etc. from the working directory).

- **`scripts/student_report.py`** — the main script. Reads an Excel of students (columns:
  a diploma column — `الدبلوم`/`رقم الخطة`/`البرنامج` — plus `اسم الطالب` and
  `هوية الطالب`), opens each student's training record ("السجل التدريبي") on the
  portal, and saves a screenshot (or PDF) under `student_reports/<plan>_<slug>/`
  (e.g. `student_reports/911_safety/`). Different diplomas can be mixed in one
  file. An inline automated review exists but is gated behind `ENABLE_REVIEW`
  (default `False` → download-only).

  Diplomas are defined once, in `app/diplomas.py` (`DIPLOMAS`, keyed by plan
  number / رقم الخطة). `student_report.py` imports that registry and exposes it
  in its older `(plan, info)` shape (`info` = `name`, `slug`, `plans`) — do not
  add a second copy. The record row shows the program as `<name> (<plan>)`, e.g.
  `إدارة السلامة (911)`, so the row is matched by institute + plan number — unique
  and language-proof. A diploma can carry plan **aliases**: law is `99305` but
  our institute's rows show `942`, so the row matches either. `resolve_diploma()`
  accepts a plan number (or alias) or the Arabic name. Supported: 911 safety,
  86209 nursing, 92198 AI, 368 office-admin-tech, 99305 law (alias 942),
  1081 hospital-admin, 908 office-admin, 909 business-admin, 498 HR-tech,
  907 cybersecurity.

  `capture_report()` holds the shared "drive one student's report page and save
  it" logic, used by both entry points below (extracted so branch-sourced
  reports don't duplicate the Selenium-driving code):
  - `process_student_reports(excel_files, output_format)` — the original flow
    described above; input columns are the Arabic `اسم الطالب`/`هوية الطالب` +
    a diploma column; output is the flat `student_reports/<plan>_<slug>/` layout.
    Not run by default anymore — pass `--legacy` on the CLI (see below).
  - `process_branch_reports(excel_files=None, output_format=..., branch=None,
    student_id=None)` — the **default** flow. Sources students from the TLI
    branch Excel files under `data/` (columns `studentName`, `nationalId`,
    `diplomName`, `levelName`, `branch` — see "Planned: TLI middleware
    integration" below for where these come from), and saves each report under
    `students_reports/<branch>/<diploma>/<level>/` (nested; a separate tree
    from both `data/` and the flat `student_reports/`). The diploma folder
    name still requires `resolve_diploma()` to succeed, since the TVTC record
    row is matched on plan number regardless of the output layout — students
    whose `diplomName` doesn't match anything in `DIPLOMAS` are skipped with a
    console warning (watch for Arabic hamza spelling mismatches, e.g.
    `الادارة` vs `الإدارة`). **Skips any student whose report file already
    exists** under `students_reports/` before doing any Selenium work — safe to
    re-run repeatedly to pick up where a bulk collection run left off.

  CLI (`python scripts/student_report.py [...]`, from the repo root, `automation`
  env):
  - `--branch <guid-or-name>` — restrict to one branch (resolved against
    `data/branches.json`; accepts either the branch's `guid` or its exact `name`).
  - `--student <national-id>` — restrict to one student, searched for within
    whichever branch file(s) apply.
  - `--format screenshot|pdf` — output format (default `screenshot`).
  - `--legacy` — run `process_student_reports()` against `LEGACY_EXCEL_FILES`
    instead of the branch-based default.
- **`scripts/compare_grades.py`** — compares a "كشف كنترول النتيجة" Excel
  workbook against the scores on each student's live training record, and
  writes the differences to `student_reports/grade_comparison.xlsx` (sheets:
  `mismatches` = the notes, `details` = every subject compared, `students` =
  per-student status + note count; rows carry `الورقة` and `المستوى` naming
  their source).

  **Workbook shape** (see `files/grades/` for a real one): one worksheet per
  intake, all for the same diploma, each declaring its own level via
  `المستوى التدريبي : الأول`. Per sheet: `م | اسم المتدرب | رقم الهوية`, then a
  merged `المقررات الدراسية` band in which **each subject spans four columns** —
  `درجة الاختبار` (60) | `مشاركة` (20) | `أسئلة شفهية` (20) | `اجمالي الدرجة`
  (100) — with the subject name itself a merged cell over those four.
  `ملاحظات` and `عدد المتغيبين` sit **outside** the band.

  Three things the parser depends on, all learned from the real file:
  - **Merged cells carry the structure**, so `load_grid()` expands every merged
    range (filling each cell with the anchor's value) before reading anything.
    Reading via plain `pd.read_excel` loses the subject names entirely.
  - **The `المقررات الدراسية` merged span bounds the subjects**, which is what
    keeps `ملاحظات` / `عدد المتغيبين` from being mistaken for subjects.
  - **`اجمالي الدرجة` is the only number compared** against the record's
    `الدرجة`; the 60/20/20 components are not checked. If a sheet somehow lacks
    a total column the parts are summed and the row is noted.

  Header rows are found positionally (locate the ID column, then the first row
  holding an 8+ digit ID), so sheets with an extra blank row parse identically.
  IDs arrive from openpyxl as floats (`1000000001.0`) and are normalised.
  Non-control sheets are skipped with a warning instead of aborting.

  `collect_students()` **merges students across sheets by national ID**: someone
  on three levels is fetched from TVTC once and compared against all three
  levels' subjects together. Required for correctness, not just speed — the
  "مقرر في السجل غير موجود في الملف" check needs the student's full subject set,
  or each sheet would flag the other sheets' subjects as extra. It also
  collapses rows that repeat a student on the **same** sheet: identical repeats
  are dropped, repeats that disagree on a score are kept and flagged with
  `NOTE_SHEET_CONFLICT` (the real workbook has one).

  Subjects are matched by fuzzy Arabic name across **all** semester tables, with
  a hit in the sheet's own level preferred when several match; a repeated course
  passes if any attempt matches. `--dry-run` parses the workbook and prints what
  it found without opening Chrome (the `import student_report` is deliberately
  deferred into `run()` for this reason — importing it launches Selenium).

  Usage: `python scripts/compare_grades.py <workbook.xlsx> --diploma 911
  [--sheet NAME]... [--out PATH] [--format screenshot|pdf] [--limit N]
  [--dry-run]`. Tests: `tests/test_compare_grades.py` (no Chrome needed; the
  fixtures reproduce the real merged-cell layout).
- **`scripts/reports_by_sheet.py`** — download-only companion to
  `compare_grades.py`. Parses a multi-sheet grades workbook with
  `compare_grades`' parser and saves every student's report under
  `files/<sheet name>/<studentName>_<nationalId>_report.png`. Students are
  **not** merged across sheets: the folder per sheet is the deliverable, so a
  student on two sheets gets two copies. Sheets that are plain rosters (a name
  column + an ID column, or no header at all) parse too. Existing reports are
  skipped unless `--refresh`.

  Usage: `python scripts/reports_by_sheet.py <workbook.xlsx> --diploma 911
  [--sheet NAME]... [--fold SRC=DST]... [--format screenshot|pdf] [--limit N]
  [--refresh] [--dry-run]`. `--fold` merges sheet SRC's students into sheet DST
  and drops SRC.
- **`scripts/report_review.py`** — the review engine (data model + criteria + Excel
  writer). Two data sources feed the same model:
  - `scrape_report_dom(driver)` — reads the live report tab (accurate, no OCR).
    Called by `student_report.py` after each screenshot.
  - `ocr_report_png(path)` — OCRs an existing PNG via Tesseract. Used by
    `review_backlog.py`.
  Output workbook: `student_reports/review_summary.xlsx` (`summary` sheet = one
  row per student-semester; `details` sheet = one row per subject).
- **`scripts/review_backlog.py`** — re-reviews already-downloaded PNG screenshots
  via OCR → `review_summary_ocr.xlsx`. Needs Tesseract with the Arabic (`ara`) pack.
- **`scripts/seed_expected_subjects.py`** — regenerates
  `files/criteria/expected_subjects.xlsx` (the expected curriculum per level) from
  `report.pdf`. Run when the curriculum changes.
- **`scripts/add_student_to_subject.py`** / `scripts/add_subject.py` — bulk-add
  students to a class (شعبة). Same Chrome/profile setup as `student_report.py`.
- **`diagnostics/diag_*.py`** — throwaway diagnostic scripts for individual page
  steps. They import the batch scripts via a `sys.path` shim pointing at
  `scripts/`, so run them from the project root (e.g. `python diagnostics/diag_row.py`).

`scripts/student_report.py` and `scripts/add_student_to_subject.py` locate
`chrome_automation_profile/` at the **repo root** (parent of `scripts/`) via
`__file__`, matching `app/config.py` — keep all three pointing at the same
folder or the shared login breaks.

## Chrome profile setup (important)

Chrome 136+ refuses to automate the **default** user-data-dir, so every script
drives a **dedicated** profile at `./chrome_automation_profile`, seeded **once**
from the real profile (`C:\Users\ebrah\AppData\Local\Google\Chrome\User Data`,
`Profile 12`) so the TVTC login carries over.

Key consequence: the automation profile is a **one-time copy**. Logging into the
site in your *everyday* Chrome does **not** update it. Authentication is handled
two ways in `student_report.py`:

- `ensure_automation_profile()` — copies the real profile the first time only.
- `ensure_logged_in()` — if the site redirects to a login page (search input
  missing), it pauses and asks you to log in **in the Chrome window the script
  opened**, then press ENTER. Because the profile persists, that login sticks for
  future runs.

If login is badly stuck, delete `chrome_automation_profile/` (close all Chrome
first so cookie files aren't locked) to force a fresh re-seed.

## Running

Run with the `automation` conda env (it has selenium/webdriver-manager/pandas;
the base Python313 does **not**):

```
C:/Users/ebrah/anaconda3/envs/automation/python.exe scripts/student_report.py
python scripts/review_backlog.py [levelN]   # OCR-review existing screenshots
python scripts/seed_expected_subjects.py    # rebuild the expected-subjects reference
```

Edit `excel_files_list` / `output_format` in `scripts/student_report.py`'s `__main__`.
Dependencies: `pip install -r requirements.txt` (selenium, webdriver-manager,
pandas, openpyxl; pytesseract + Pillow only for the OCR backlog path).

## Review criteria (top of `report_review.py`) — only when `ENABLE_REVIEW=True`

The review is off by default (download-only). When enabled, it flags a report if
any subject score < 60, semester GPA < `MIN_GPA`, status not in {مستمر، خريج}, or
subjects missing/extra vs the expected-subjects reference. Semesters map to levels
by table order (table 1 → level 1, …). Note the review's level/subject logic was
built around the safety diploma; it needs per-diploma expected subjects to
validate other diplomas.

**Known gap:** `files/criteria/expected_subjects.xlsx` was seeded for level 1
only — the subject-validation check is a no-op for levels lacking rows until they
are filled (columns: level, course_code, course_name, min_score).

## Backend API (`app/`)

A FastAPI service wraps the same Selenium flow so reports can be requested over
HTTP instead of via the batch CLI. It reuses the **same** `chrome_automation_profile`
(so the login carries over) and holds **one** Selenium driver, serialised behind a
lock (Selenium isn't concurrent — one report at a time).

Structure:
- `app/config.py` — Pydantic-Settings config (env prefix `TVTC_`).
- `app/diplomas.py` — the single `DIPLOMAS` registry + `resolve_diploma()` (plan number, alias or name). `scripts/student_report.py` imports it.
- `app/browser.py` — Chrome/profile/login-sync (hardened copy of student_report.py's setup).
- `app/report_service.py` — `ReportService`: driver lifecycle + `generate_report()`.
- `app/schemas.py` — Pydantic v2 request/response models.
- `app/exceptions.py` — domain errors mapped to HTTP codes in `app/main.py`.
- `app/main.py` — FastAPI app + lifespan (starts/stops the driver). Mounts `web/`
  at `/` **last**, so API routes always win.
- `app/review.py`, `app/review_job.py`, `app/review_export.py`, `app/roster.py`,
  `app/roster_template.py` — the review page's backend (see "Review page" below).

Endpoints:
- `POST /reports` — body `{student_id, diploma, student_name, output_format}` →
  generates the report, returns metadata + `download_url` (diploma may be a plan
  number like `911` or the Arabic name like `إدارة السلامة`).
- `GET /reports/download?student_id=&diploma=&output_format=` — streams the file.
- `GET /diplomas` — list supported diplomas. `GET /health` — auth/driver status.

- `/review/*` — conditions, template, and review jobs (see "Review page" below).

There is no CORS policy, so pages must come from this server.
`examples/demo.html` does not work when opened as a local file.

Run (opens Chrome, force-closes existing windows on startup):
```
C:/Users/ebrah/anaconda3/envs/automation/python.exe run_api.py
# docs: http://127.0.0.1:8000/docs
```
Error codes: 422 unrecognised diploma / invalid input, 404 no matching record,
503 not authenticated or browser down, 502 capture failed, 409 a review is
already running, 413 upload too large.

## Review page (`web/review.html`)

Staff upload an Excel list, select one diploma and a condition («شرط المراجعة»),
and get a result with a reason per student. Spec and decisions:
`specs/2026-12-20-graduate-review/`. This is separate from `report_review.py`.

- **Flow:** `parse_roster()` → `ReviewJobManager.start()` → one background thread
  calls `ReportService.generate_report()` per student → the page polls
  `GET /review/jobs/{id}` every 2 s. One job at a time; the last 10 stay in
  memory only. Every review opens the live record and saves a new PNG under
  `student_reports/<plan>_<slug>/`.
- **Sources:** the status comes from the `حالة المتدرب` column of the student's
  search row. The exam sentence comes from the report page text. GPA and grade
  are ignored by decision.
- **`خريج` results:** `مستوفي`, `متبقي الاختبار الشامل` (graduate, report says
  `تبقى للمتدرب الاختبار الشامل`), `غير مستوفي`, `تعذرت المراجعة`. A report
  that does not open is always `تعذرت المراجعة`, whatever the status.
- **The footer of every report contains `الاختبار الشامل`**, so a pattern must
  match the full sentence, not only those words.
- **Failures:** the portal sometimes fails to open a report. `ReportService`
  opens the actions menu again if a click is ignored, and the job tries the
  student once more. Find the report tab by comparing handles, never by counting
  tabs: staff can open a tab by hand. A lost login or a dead browser ends the job.

To add a condition:
1. Write a check in `app/review.py`: `(status, text) -> CheckResult`.
2. Pass the check to the matching `Condition` in `CONDITIONS`. This enables the
   option on the page.
3. Add tests to `tests/test_review.py`, with fake data only.
4. For a new `Outcome`, also add it to the outcome map in `web/review.js`, an
   `i-<class>` icon in `web/review.html`, and a `--tone` rule in `web/review.css`.

The page is plain HTML/CSS/JS. `web/ui.css` holds the shadcn/ui look as plain CSS
(green theme, light and dark); `web/review.css` holds the page layout.

`diagnostics/preview_review.py` serves the page with **fake** results on port
8001, for design work. Never upload a real list to it.

## Tests & CI

- `tests/` — pytest suite that runs **without Chrome**: `tests/test_diplomas.py`
  (registry/resolver), `test_review*.py` / `test_roster.py` /
  `test_report_service.py` (review page) and `tests/test_api.py` (FastAPI surface with a faked
  `ReportService`; the TestClient deliberately skips the lifespan so Selenium
  never starts). Run: `python -m pytest` from the `automation` env.
- `.github/workflows/ci.yml` — ruff lint + pytest on pushes to `main`/`v*` and
  PRs to `main`. Ruff only lints the maintained surface (`app/`, `tests/`,
  `run_api.py` — see `pyproject.toml`); root Selenium scripts and `legacy/` are
  not gated.
- There is deliberately no CD: the app needs the logged-in local Chrome profile,
  so "deploy" = `git pull` + restart `run_api.py` on this machine.
- `legacy/` holds retired one-off scripts (tahseel, compare_reports, …) — don't
  extend them.
- **Never commit student data**: `files/`, `student_reports/`, `students_reports/`,
  `data/`, `*.xlsx`, `*.png`, `*.pdf`, `docs/` debug dumps, and
  `chrome_automation_profile/` are gitignored.

## TLI middleware integration (in progress)

Target architecture is three layers:

1. **TLI server (external)** — `GET api1.sstli.com/api/branches/all` returns every
   branch (`code`, `name`, `guid`, `diplomas: [...]`, ...); saved locally as
   `data/branches.json`. `GET .../api/StudentStudyInfo/by-branch/<branch-guid>`
   returns that branch's students (`studentName`, `studentTel`, `nationalId`,
   `diplomName`, `levelName`, `batchName`, `code`); saved per branch as
   `data/<branch-name>_students.xlsx` (built by throwaway scripts under
   `diagnostics/`, not yet a permanent script). No auth required on either
   endpoint.
2. **`scripts/student_report.py`'s `process_branch_reports()` (built)** — reads
   `data/*_students.xlsx`, drives TVTC via Selenium, and saves each report under
   `students_reports/<branch>/<diploma>/<level>/`. Supports `--branch` and
   `--student` to scope a run, and skips students whose report already exists.
   See the "What the scripts do" section above for full CLI details.
3. **Middleware / GUI (not yet built)** — a GUI would submit `{id, branch,
   diploma}`, and something would locate the matching file under
   `students_reports/` (or trigger `process_branch_reports(branch=..., student_id=...)`
   / the FastAPI `POST /reports` if it's missing) and return it. Not started.

Design decisions made so far:

- **Match students to report files by `nationalId` only**, not by name — names
  round-trip correctly from TLI's JSON into the saved filenames (verified by
  spot-check), but the ID is the more robust key. Filenames follow the pattern
  `<studentName>_<nationalId>_report.<ext>`.
- **Report images stay as plain files on disk** (under `students_reports/`)
  rather than being embedded as binary blobs in a database — reports get
  regenerated/updated over time, so a database would either go stale or need
  constant re-writes of large binary fields. A future document store should
  hold only metadata + a reference (file path) to the on-disk image.
- **`data/`, `students_reports/`, and `student_reports/` are all gitignored** —
  `data/` holds raw TLI JSON/Excel exports (real names + national IDs), so it
  needs the same protection as the existing student-data folders.
- **Per-student record store**: leaning toward a document store (e.g. MongoDB)
  keyed by `nationalId` (+ diploma/branch), one document per student, holding
  the TLI metadata fields plus a computed/looked-up path to its current report
  file. Not yet implemented — still deciding on retrieval performance needs.

## Conventions

- Windows paths; scripts assume the working directory is the repo root.
- Arabic UI text is matched by XPath `contains(text(), '...')`; keep the Arabic
  literals intact when editing selectors.
- The portal opens the report in a **new tab** — code switches window handles,
  captures, closes the tab, and returns to the search page per student.
