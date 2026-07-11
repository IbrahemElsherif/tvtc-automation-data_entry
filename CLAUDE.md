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

  Diplomas are defined in the `DIPLOMAS` registry, keyed by plan number (رقم
  الخطة). The record row shows the program as `<name> (<plan>)`, e.g.
  `إدارة السلامة (911)`, so the row is matched by institute + plan number — unique
  and language-proof. `resolve_diploma()` accepts either a plan number or the
  Arabic name in the diploma column. Supported: 911 safety, 86209 nursing,
  92198 AI, 368 office-admin-tech, 942 law, 1081 hospital-admin, 908 office-admin,
  909 business-admin, 498 HR-tech, 907 cybersecurity.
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
- `app/diplomas.py` — `DIPLOMAS` registry + `resolve_diploma()` (plan number or name).
- `app/browser.py` — Chrome/profile/login-sync (hardened copy of student_report.py's setup).
- `app/report_service.py` — `ReportService`: driver lifecycle + `generate_report()`.
- `app/schemas.py` — Pydantic v2 request/response models.
- `app/exceptions.py` — domain errors mapped to HTTP codes in `app/main.py`.
- `app/main.py` — FastAPI app + lifespan (starts/stops the driver).

Endpoints:
- `POST /reports` — body `{student_id, diploma, student_name, output_format}` →
  generates the report, returns metadata + `download_url` (diploma may be a plan
  number like `911` or the Arabic name like `إدارة السلامة`).
- `GET /reports/download?student_id=&diploma=&output_format=` — streams the file.
- `GET /diplomas` — list supported diplomas. `GET /health` — auth/driver status.

Run (opens Chrome, force-closes existing windows on startup):
```
C:/Users/ebrah/anaconda3/envs/automation/python.exe run_api.py
# docs: http://127.0.0.1:8000/docs
```
Error codes: 422 unrecognised diploma / invalid input, 404 no matching record,
503 not authenticated or browser down, 502 capture failed.

## Tests & CI

- `tests/` — pytest suite that runs **without Chrome**: `tests/test_diplomas.py`
  (registry/resolver) and `tests/test_api.py` (FastAPI surface with a faked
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
- **Never commit student data**: `files/`, `student_reports/`, `*.xlsx`, `*.png`,
  `*.pdf`, `docs/` debug dumps, and `chrome_automation_profile/` are gitignored.

## Conventions

- Windows paths; scripts assume the working directory is the repo root.
- Arabic UI text is matched by XPath `contains(text(), '...')`; keep the Arabic
  literals intact when editing selectors.
- The portal opens the report in a **new tab** — code switches window handles,
  captures, closes the tab, and returns to the search page per student.
