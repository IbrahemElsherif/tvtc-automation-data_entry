# TVTC Training-Report Automation

Automates the [TVTC training portal](https://pt-web.tvtc.gov.sa) with Selenium to
pull students' training-record reports ("السجل التدريبي"). It ships two ways to
use it:

- **Backend API** (`app/`) — POST a student ID + diploma + name, get the report back.
- **Batch CLI** (`student_report.py`) — bulk-download reports for a list of students in Excel.

Both share the same Chrome automation profile, so you log in once.

---

## Project structure

```
selenium/
├── app/                      # FastAPI backend
│   ├── main.py               #   routes + app lifespan (starts/stops the browser)
│   ├── config.py             #   settings (Pydantic-Settings, env prefix TVTC_)
│   ├── schemas.py            #   Pydantic request/response models
│   ├── diplomas.py           #   diploma registry + resolver (plan number or name)
│   ├── browser.py            #   Chrome / profile / login-sync
│   ├── report_service.py     #   owns the Selenium driver, captures one report
│   └── exceptions.py         #   domain errors -> HTTP codes
├── run_api.py                # start the API server
│
├── scripts/                  # batch CLIs (run from the repo root)
│   ├── student_report.py     #   download reports (TLI branch files, or an Excel list)
│   ├── compare_grades.py     #   compare a grades workbook against live records
│   ├── reports_by_sheet.py   #   download reports, one folder per workbook sheet
│   ├── report_review.py      #   optional automated review engine (scores/GPA/status)
│   ├── review_backlog.py     #   OCR-review already-downloaded screenshots
│   ├── seed_expected_subjects.py  # build the expected-subjects reference sheet
│   ├── add_student_to_subject.py  # other portal automations (bulk-add to a class)
│   └── add_subject.py        #   "
│
├── specs/                    # mission, tech stack, roadmap
├── tests/                    # unit/API tests (no browser needed) — run in CI
├── diagnostics/              # throwaway dev/debug scripts (diag_*.py)
├── legacy/                   # retired one-off scripts, kept for reference
├── files/                    # input Excel files (gitignored — student data)
├── student_reports/          # output reports (created at runtime, gitignored)
│
├── .github/workflows/ci.yml  # CI: ruff lint + pytest on every push/PR
├── requirements.txt          # runtime dependencies
├── requirements-dev.txt      # dev/CI tools (pytest, httpx, ruff)
├── pyproject.toml            # ruff + pytest configuration
├── README.md
└── CLAUDE.md                 # notes for AI assistants working in this repo
```

---

## Setup

Use the `automation` conda env (it has Selenium; the base Python does not):

```bash
C:/Users/ebrah/anaconda3/envs/automation/python.exe -m pip install -r requirements.txt
```

**Login:** on first run the tool copies your everyday Chrome profile into a
dedicated `chrome_automation_profile/` and syncs its session, so your existing
TVTC login carries over — no OTP. If it ever lands on the login page, just log in
once in the Chrome window it opens.

> ⚠️ On startup the tool **force-closes all Chrome windows** (needed to unlock the
> profile). Save your work first.

---

## Backend API

Start the server:

```bash
C:/Users/ebrah/anaconda3/envs/automation/python.exe run_api.py
# interactive docs: http://127.0.0.1:8000/docs
```

### Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/reports` | Generate a report; returns metadata + a download URL |
| `GET`  | `/reports/download` | Download a generated report file |
| `GET`  | `/diplomas` | List supported diplomas |
| `GET`  | `/health` | Service + authentication status |

### Example

```bash
curl -X POST http://127.0.0.1:8000/reports \
  -H "Content-Type: application/json" \
  -d '{"student_id":"1000000004","diploma":"911","student_name":"تركي محمد علي عياشي","output_format":"png"}'
```

`diploma` accepts a **plan number** (`911`) or the **Arabic name** (`إدارة السلامة`).
`output_format` is `png` (default) or `pdf`. Response:

```json
{
  "student_id": "1000000004",
  "student_name": "تركي محمد علي عياشي",
  "diploma_name": "إدارة السلامة",
  "plan_number": "911",
  "status": "مستمر",
  "output_format": "png",
  "report_path": "student_reports/911_safety/....png",
  "download_url": "/reports/download?student_id=1000000004&diploma=911&output_format=png"
}
```

Then `GET` the `download_url` to fetch the file. Error codes: `422` unrecognised
diploma / invalid input, `404` no matching record, `503` not authenticated /
browser down, `502` capture failed.

---

## Batch CLI

Run every script **from the repo root**. The scripts resolve input and output
folders from the working directory.

### Branch reports (default)

```bash
C:/Users/ebrah/anaconda3/envs/automation/python.exe scripts/student_report.py [--branch <guid-or-name>] [--student <national-id>] [--format screenshot|pdf]
```

The script reads the TLI branch files `data/*_students.xlsx` and saves each
report under `students_reports/<branch>/<diploma>/<level>/`. It skips reports
that already exist.

### Legacy Excel list

Add `--legacy` to read `LEGACY_EXCEL_FILES` instead. Each input Excel needs
these columns (diplomas may be mixed in one file):

| Column | Meaning |
|--------|---------|
| `الدبلوم` (or `رقم الخطة` / `البرنامج`) | plan number or diploma name |
| `اسم الطالب` | student name |
| `هوية الطالب` | student national ID |

Reports are saved under `student_reports/<plan>_<slug>/` (e.g. `911_safety/`).

### Grades workbooks ("كشف كنترول النتيجة")

```bash
# compare workbook grades against the live records -> student_reports/grade_comparison.xlsx
python scripts/compare_grades.py "files/grades/<workbook>.xlsx" --diploma 911 [--dry-run]

# download every student's report, one folder per sheet -> files/<sheet>/
python scripts/reports_by_sheet.py "files/grades/<workbook>.xlsx" --diploma 911 [--dry-run]
```

`--dry-run` parses the workbook and prints what it found. It does not open Chrome.

---

## Supported diplomas

| Plan | Diploma |
|------|---------|
| 911 | إدارة السلامة |
| 86209 | إدارة التمريض |
| 92198 | الذكاء الاصطناعي |
| 368 | التقنية الإدارية — الإدارة المكتبية |
| 99305 (alias 942) | القانون |
| 1081 | إدارة المستشفيات والخدمات الصحية |
| 908 | الإدارة المكتبية |
| 909 | إدارة الأعمال |
| 498 | التقنية الإدارية — إدارة الموارد البشرية |
| 907 | الأمن السيبراني |

Add more in `app/diplomas.py` (`DIPLOMAS`).

---

## Development, tests & CI

```bash
# install dev tools
C:/Users/ebrah/anaconda3/envs/automation/python.exe -m pip install -r requirements-dev.txt

# run the test suite (no Chrome needed — the Selenium layer is faked)
C:/Users/ebrah/anaconda3/envs/automation/python.exe -m pytest

# lint
C:/Users/ebrah/anaconda3/envs/automation/python.exe -m ruff check .
```

GitHub Actions (`.github/workflows/ci.yml`) runs the same lint + tests on every
push to `main`/`v*` and on every PR to `main`.

**Why there is no "CD":** the app must run on a machine that has a logged-in
TVTC Chrome profile (a government session that cannot and should not live in
the cloud). Deployment = `git pull` on that machine and restarting `run_api.py`.
Keep the API on the LAN only — never expose it to the public internet.

**Never commit student data.** `files/`, `student_reports/`, `*.xlsx`, `*.png`,
`*.pdf` and the Chrome profile are all gitignored; keep it that way.

---

## Notes

- **One report at a time:** the API holds a single browser session behind a lock
  (Selenium isn't concurrent). Requests queue rather than run in parallel.
- **Windows-only paths** are assumed (Chrome profile locations). Override via
  `TVTC_*` environment variables or a `.env` file — see `app/config.py`.
