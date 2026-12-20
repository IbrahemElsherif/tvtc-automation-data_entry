# Plan — Graduate review page

*Scope and decisions: [requirements.md](requirements.md). Merge criteria:
[validation.md](validation.md).*

## 1. Prerequisites

1. Push the 6 unpushed `v1.2` commits and confirm that CI passes. Confirm with the
   owner first.
2. The shared password is not built. Add it only if the owner asks for it (see Risks
   in requirements.md).
3. Remove the `*` CORS origin in `app/main.py`.
4. Add `python-multipart` to `requirements.txt`. Install it in the `automation` env.

## 2. Graduate check (no browser)

1. Write failing tests in `tests/test_review.py`:
   - status `خريج` + sentence → pass, with any GPA and grade, or with none
   - status `مستمر` + sentence → fail, one reason
   - status `خريج` without the sentence → fail, one reason
   - neither → fail, two reasons
   - only the fixed footer text → the sentence is **not** found
   - spelling and spacing variants of the sentence → found
   - empty status → `تعذرت المراجعة`, not `غير مستوفي`
2. Create `app/review.py` with the condition registry (key, label, enabled, check
   function) and the graduate check. The check takes plain text, not a driver.
3. Run the tests. Confirm they pass.

## 3. Excel upload parser

1. Write failing tests with workbooks built in the test: each accepted header,
   float IDs (`1000000001.0`), blank rows, repeated IDs, invalid IDs, missing
   columns, a file that is not Excel.
2. Create `app/roster.py`. Use openpyxl `read_only` mode, and stop after a long run
   of blank rows. Do not use `load_grid()`.
3. Return a clear Arabic error if a column is missing. Name the accepted headers.

## 4. Read the report content

1. Read `حالة المتدرب` from the search row, by its column header.
2. Read the body text from the report tab before the file is saved. Add it as an
   optional field on `ReportResult`.
3. If the report does not open, keep the status on the error.

## 5. Review job and endpoints

1. Write failing tests with a fake service: progress, stop, one student fails and
   the job continues, login lost, second job gets 409, disabled condition gets 422.
2. Create `app/review_job.py`: one background thread and results in memory. Call
   `generate_report()` once per student, so the lock is free between students.
3. If the login is lost or the browser closes, stop the job and show the reason.
   Keep the finished results.
4. Add the endpoints:
   - `GET /review/conditions`
   - `GET /review/template`
   - `POST /review/jobs` (file, diploma, condition)
   - `GET /review/jobs/{id}`
   - `POST /review/jobs/{id}/stop`
   - `GET /review/jobs/{id}/export`
5. The export has the columns: name, ID, result, reasons, status. Write IDs as text.

## 6. Page

1. Mount `web/` in FastAPI. Build `web/review.html` with its CSS and JS files.
2. Run it with fake results. Show it to the owner. **Wait for approval.**
3. Connect it to the endpoints. Poll for progress every 2 seconds.
4. Insert names with `textContent`, not `innerHTML`.
5. Add a filter for each result type, and a screenshot link in each row.

## 7. Docs

1. `CLAUDE.md` and `README.md`: the page, the endpoints and how to add a condition.
2. `specs/roadmap.md`: add this feature. Add a later phase for the level and
   training conditions.

## 8. Validate and merge

1. Run every check in [validation.md](validation.md), including the live test.
2. Open the PR and wait for CI. Merge after the owner approves.
3. Tick the feature in the roadmap after validation passes.
