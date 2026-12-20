# Roadmap

Each phase is a small unit of work. Finish and commit one phase before you
start the next. Each phase ends with passing tests (`python -m pytest`).

## Stage 1 — Stabilize

1. **Normalize line endings.** Add `.gitattributes` and renormalize, so diffs
   show only real changes.
2. **Commit current work.** Commit `compare_grades.py`, `reports_by_sheet.py`,
   their tests and the law-plan change.
3. **Fix the law plan in `app/`.** Add the optional `plans` list to
   `app/diplomas.py`, so the API matches rows with `99305` or `942`. Add a test.
4. **Share one diploma registry.** Make `scripts/student_report.py` import
   `DIPLOMAS` from `app/diplomas.py` instead of keeping its own copy.
5. **Document `reports_by_sheet.py`** in `CLAUDE.md` and `README.md`.

## Stage 2 — TLI sync

6. **Fetch branches.** Make a permanent script that saves
   `GET /api/branches/all` to `data/branches.json`.
7. **Fetch students per branch.** Extend the script to save each branch's
   students to `data/<branch>_students.xlsx`.
8. **Add a sync CLI flag** to fetch one branch or all branches.

## Stage 3 — Record store (SQLite)

9. **Create the schema.** One `students` table keyed by `nationalId` +
   diploma. Add a module that opens the database and creates the table.
10. **Import TLI data.** Load the branch Excel files into the table. Re-runs
    update rows, not duplicate them.
11. **Index existing reports.** Scan `students_reports/` and write each file
    path into the matching row.
12. **Update on capture.** After `process_branch_reports()` saves a report,
    write its path and timestamp to the row.

## Stage 4 — Middleware API

13. **Lookup endpoint.** `GET /students/{national_id}` returns the row and its
    report path.
14. **Fetch-if-missing.** If the report file is missing, generate it through
    `ReportService`, then return it.
15. **Branch listing.** `GET /branches` and `GET /branches/{id}/students` read
    from SQLite.
16. **Grade check endpoint.** Upload a control workbook and return the
    `compare_grades` result as JSON or as the Excel file.

## Stage 5 — Frontend (plain HTML/CSS/JS)

17. **Serve static files.** Mount a `web/` folder in FastAPI. Add a blank page.
18. **Apply the design.** Build the page layout from the design that the user
    supplies.
19. **Search page.** Search by national ID. Show the student and a link to the
    report.
20. **Branch page.** List the students in a branch and show which reports are
    missing.
21. **Generate button.** Request a missing report and show progress and errors.
22. **Grade check page.** Upload a workbook and show the mismatches.

## Stage 6 — Operations

23. **Health view.** Show the TVTC login state and the driver state in the UI.
24. **Batch queue.** Queue bulk report runs and show their progress, one
    report at a time.
25. **Logs.** Write one log line per report attempt, with the result.

## Stage 7 — Review page

The owner asked for this stage before stages 2 to 6. It also adds the `web/`
mount from phase 17.

26. **Graduate review.** Upload an Excel list, select a diploma and the condition
    `خريج`, and get a result with a reason per student. Built, live validation in
    progress. Spec: `specs/2026-12-20-graduate-review/`.
27. **Level conditions.** Define and add `المستوى الأول` to `المستوى الثامن`. The
    owner must supply the rule for each level.
28. **Training conditions.** Define and add `تدريب (1)` and `تدريب (2)`. The owner
    must supply the rules.
