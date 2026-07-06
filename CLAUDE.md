# CLAUDE.md

Guidance for working in this repo. It automates tasks on the TVTC training portal
(`pt-web.tvtc.gov.sa`) with Selenium + Chrome.

## What the scripts do

- **`student_report.py`** — the main script. Reads student lists from
  `files/safety_diploma/level*.xlsx`, opens each student's training record
  ("السجل التدريبي") on the portal, saves a screenshot (or PDF) under
  `student_reports/<level>/`, and runs an inline automated review of each report.
- **`report_review.py`** — the review engine (data model + criteria + Excel
  writer). Two data sources feed the same model:
  - `scrape_report_dom(driver)` — reads the live report tab (accurate, no OCR).
    Called by `student_report.py` after each screenshot.
  - `ocr_report_png(path)` — OCRs an existing PNG via Tesseract. Used by
    `review_backlog.py`.
  Output workbook: `student_reports/review_summary.xlsx` (`summary` sheet = one
  row per student-semester; `details` sheet = one row per subject).
- **`review_backlog.py`** — re-reviews already-downloaded PNG screenshots via OCR
  → `review_summary_ocr.xlsx`. Needs Tesseract with the Arabic (`ara`) pack.
- **`seed_expected_subjects.py`** — regenerates
  `files/criteria/expected_subjects.xlsx` (the expected curriculum per level) from
  `report.pdf`. Run when the curriculum changes.
- **`add_student_to_subject.py`** / `add_subject.py` — bulk-add students to a
  class (شعبة). Same Chrome/profile setup as `student_report.py`.
- **`diag_*.py`** — throwaway diagnostic scripts for individual page steps.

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

```
python student_report.py     # download + review reports (edit excel_files_list / output_format in __main__)
python review_backlog.py [levelN]   # OCR-review existing screenshots
python seed_expected_subjects.py    # rebuild the expected-subjects reference
```

Dependencies: `pip install -r requirements.txt` (selenium, webdriver-manager,
pandas, openpyxl; pytesseract + Pillow only for the OCR backlog path).

## Review criteria (top of `report_review.py`, user-confirmed)

Flag a report if any subject score < 60, semester GPA < `MIN_GPA`, status not in
{مستمر، خريج}, or subjects missing/extra vs the expected-subjects reference.
Semesters map to levels by table order (table 1 → level 1, …).

**Known gap:** `files/criteria/expected_subjects.xlsx` was seeded for level 1
only — the subject-validation check is a no-op for levels lacking rows until they
are filled (columns: level, course_code, course_name, min_score).

## Conventions

- Windows paths; scripts assume the working directory is the repo root.
- Arabic UI text is matched by XPath `contains(text(), '...')`; keep the Arabic
  literals intact when editing selectors.
- The portal opens the report in a **new tab** — code switches window handles,
  captures, closes the tab, and returns to the search page per student.
