# Validation — Graduate review page

*Done when: staff can upload an Excel list, select a diploma and the condition
`خريج`, and get a correct result with a reason for every student, without running a
script.*

## Automated checks

1. `python -m pytest` passes in the `automation` env. Baseline on 2026-12-20:
   60 passed, 10 skipped.
2. `python -m ruff check` passes.
3. The test for the fixed footer text passes. It proves that a non-graduate does
   not pass because of `الاختبار الشامل` in the footer.
4. CI on the PR is green.

## Page review

1. The owner approves the page design before it is connected to the portal.
2. The `شرط المراجعة` button opens 11 options. Only `خريج` can be selected.
3. The start button stays disabled until a file, a diploma and a condition are set.

## Live test (before merge)

The owner supplies a list of 5 to 10 students with known results, and logs in to the
portal. Keep the list out of git.

1. **Graduate.** A student with both conditions → `مستوفي`. The GPA and
   the grade do not affect the result.
2. **Not a graduate.** A student with status `مستمر` → `غير مستوفي`, with both
   reasons.
3. **Status only**, if a real case exists. Status `خريج` without the sentence →
   `غير مستوفي`, with one reason.
4. **No record.** An ID with no record in the diploma → `تعذرت المراجعة`. The job
   continues.
5. **Progress.** Results appear one by one and the counter increases.
6. **Stop.** The job stops after the current student. Finished results stay.
7. **Export.** The Excel file has the same rows as the table, and IDs are complete.
8. **Evidence.** Each reviewed student has a screenshot that opens from the table.
   The screenshot shows the sentence for a graduate.
9. **Network.** Another device on the same network opens the page at
   `http://<machine-ip>:8000/review.html`, uploads a list and gets results.

## Merge criteria

- Every automated check and page check passes.
- Every live result matches the result that the owner expects. One wrong
  `مستوفي` blocks the merge.
- `git status` shows no student file.

## If a check fails

- A graduate gets `غير مستوفي` → save the report page HTML as `docs/debug_graduate.html`
  (gitignored). Compare its sentence with the pattern. Add a test with fake data,
  then fix the pattern.
- The screenshot cuts off the sentence → capture the full page, or save a PDF.
- The job stops on a login error → log in in the Chrome window and start again.
- A problem after merge → revert the merge commit and restart `run_api.py`. There is
  no database to restore.
