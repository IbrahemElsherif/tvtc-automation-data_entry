# Tech Stack

## Runtime

- **Python 3** in the `automation` conda env
  (`C:/Users/ebrah/anaconda3/envs/automation/python.exe`). The base Python313
  does not have the dependencies.
- **Windows** on one local machine. Paths assume the repo root is the working
  directory.

## Browser automation

- **Selenium 4** + **webdriver-manager** drive Chrome.
- **Chrome** uses a dedicated profile at `./chrome_automation_profile`. The
  script seeds it once from the real profile, so the TVTC login carries over.
- One driver, behind one lock. All portal access goes through it.

## Data input and output

- **pandas** + **openpyxl** read and write Excel. openpyxl reads merged cells
  in control workbooks.
- **TLI API** (`api1.sstli.com`) supplies branches and students as JSON. No
  auth.
- **pytesseract** + **Pillow** OCR old PNG reports (backlog review only).

## Backend

- **FastAPI** + **Uvicorn** serve the HTTP API (`app/`, `run_api.py`).
- **Pydantic v2** + **pydantic-settings** define schemas and config (env prefix
  `TVTC_`).
- **python-multipart** reads uploaded files.

## Record store

- **SQLite** (Python `sqlite3`, one file under `data/`). The file is gitignored.
- One row per student per diploma, keyed by `nationalId`. Columns hold TLI
  metadata (name, branch, diploma, level, batch) and the path to the current
  report file.
- Report images and PDFs stay on disk under `students_reports/`.

## Frontend

- **Plain HTML, CSS and JavaScript.** No framework and no build step.
- The user supplies or approves the design. Code follows that design.
- The look follows shadcn/ui, written as plain CSS in `web/ui.css`.
- FastAPI serves the static files and the JSON API from the same process.
- The frontend calls the API with `fetch()`.

## Quality

- **pytest** for tests. Tests run without Chrome (fake `ReportService`,
  fixture workbooks).
- **ruff** for lint on `app/`, `tests/` and `run_api.py`.
- **GitHub Actions** CI runs ruff + pytest. There is no CD. To deploy, run
  `git pull` and restart `run_api.py` on the local machine.
