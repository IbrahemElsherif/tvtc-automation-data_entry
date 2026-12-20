# Requirements — Graduate review page (not on the roadmap yet)

*Branch `feat/graduate-review`. Written 2026-12-20. Constitution:
[mission](../mission.md) · [tech stack](../tech-stack.md) ·
[roadmap](../roadmap.md).*

## Context

Staff need to check a list of students against a requirement without running
scripts. They upload an Excel list, select a diploma, select a review condition,
and see who meets it.

The owner asked for this work before roadmap stages 2 to 4. It does not need TLI
sync or SQLite. It delivers phase 17 (static files) and covers phase 18 for this
page only.

Current state:

- `app/report_service.py` opens one student's record and saves it. It does not
  read the content of the record.
- `scripts/report_review.py` reads the record, but has no graduate check.
- `scripts/reports_by_sheet.py:41` parses student lists, but `_ID_LABELS` does not
  include `هوية الطالب`. The owner's `test.xlsx` uses that header.
- `test.xlsx` reports 1,048,576 rows. `load_grid()` in `compare_grades.py` reads
  every reported row, so it is not suitable for this upload.
- The API has no upload endpoint, no background job and no page.

## The graduate condition (خريج)

A student passes only if **both** checks pass:

1. `حالة المتدرب` is `خريج` in the student's row on the portal page
   `تفاصيل تقرير المتدرب`. Any other value fails, for example `مطوي قيده`.
2. The report contains `اجتاز/ت المتدرب/ة الاختبار الشامل`.

The GPA and the grade that follow in the sentence are **not** part of the condition.
The check does not read them.

**Do not search for `الاختبار الشامل` alone.** The fixed footer of every report
contains it: `المعدل التراكمي يمثل النسبة الموزونة لدرجة الاختبار الشامل ومعدل
المقررات`. That search would pass every student. Match from `اجتاز` to `الشامل`.

In the saved page of a non-graduate (`docs/debug_report.html`), the footer has an
empty `<p data-new-gpa="">`. The sentence probably goes there. The live test must
confirm this.

## Result for each student

| Result | Meaning |
|---|---|
| `مستوفي` | Both checks pass. |
| `متبقي الاختبار الشامل` | Status `خريج`, and the report contains `تبقى للمتدرب الاختبار الشامل`. Added by the owner after the live test. |
| `غير مستوفي` | The report opened, and one or both checks failed. List every failed check. |
| `تعذرت المراجعة` | No record for this diploma, an invalid ID, a portal error, or a report that did not open. This applies to every status, also `مطوي قيده`. Give the reason, and show the status if it was read. |

Never show `تعذرت المراجعة` as `غير مستوفي`. The first means "not checked".

## Decisions (owner, 2026-12-20)

1. **Live review in the background.** The server opens each record on the portal.
   The page shows results one by one, a progress counter and a stop button.
   Rejected: one long request, and OCR of saved images.
2. **Excel download of the results.**
3. **Save a screenshot of each report as evidence**, with a link in the table.
4. **Automated tests plus a live test** are required before merge.
5. **Claude designs the page and the owner reviews it** before it is connected to
   the portal. This replaces "the user supplies the design" in `tech-stack.md` for
   this page only.
6. **No resume after a server restart.** The owner did not select it. A restart
   loses the current job. Saved screenshots stay on disk.
7. **No failed-subject check.** The owner did not select it.
8. **Other devices on the local network can open the page.** Keep `host` as
   `0.0.0.0`. Rejected: access from this machine only.
9. **The GPA and the grade do not matter.** They do not affect the result, and the
   table and the export do not show them.
10. **shadcn/ui look, green theme, light and dark mode.** The styles are ported to
    plain CSS in `web/ui.css`. The React library itself needs a build step, which
    `tech-stack.md` does not allow.
11. **Read the status from the details page, and take the screenshot from inside the
    report.**

Choices made in this spec. The owner can change them:

12. **Always open the live record**, even if a screenshot exists. An old image can
   show an old status. The new screenshot replaces the old one. This differs from
   batch download runs, which skip existing files.
13. **One job at a time.** A second start request gets HTTP 409.
14. **One diploma per upload.** The selected diploma applies to every row. A
    diploma column in the file is ignored.

## In scope

- Page `web/review.html`, Arabic and RTL: Excel upload, diploma list, a button
  named `شرط المراجعة` that opens the condition list, start, stop, progress,
  results table, Excel download.
- Condition list, in this order: `المستوى الأول` to `المستوى الثامن`,
  `تدريب (1)`, `تدريب (2)`, `خريج`. Only `خريج` is enabled. The others are
  disabled and show `قريبًا`.
- `app/`: upload parser, condition registry, graduate check, review job, endpoints.
- Excel input: a name column and an ID column on the first sheet. Accepted headers:
  `اسم الطالب` / `اسم المتدرب` / `الاسم`, and `هوية الطالب` / `رقم الهوية` /
  `الهوية`.
- An Excel template to download from the page. Its second sheet lists the accepted
  headers.
- Repeated IDs are reviewed once. Invalid IDs stay in the results.

## Out of scope

- Rules for levels 1 to 8 and training (1) and (2) — to be defined with the owner.
- Failed-subject checks and resume — decisions 6 and 7.
- TLI sync, SQLite, branch filter — roadmap stages 2 to 4.
- User accounts and login for the page.

## Constraints

- National ID is the key. Never match by name.
- One browser, one report at a time, behind the existing lock.
- Never commit student data. Tests use fake IDs such as `1000000001`.
- Plain HTML, CSS and JavaScript. No build step.
- Tests run without Chrome. Ruff passes on `app/` and `tests/`.
- `app/` does not import from `scripts/`.

## Risks and open points

- **No login on the API.** With decision 8, any device on the network can open the
  page and see student data. Recommended: one shared password for all pages and
  endpoints. The owner has not asked for it, so it is not built.
- **CORS.** `app/main.py` allows every origin, so any website that a staff member
  opens could read the API. The new page does not need CORS. Remove the `*` origin.
  `examples/demo.html` then works only if FastAPI serves it.
- **Windows Firewall.** It can block port 8000 for other devices. The owner must
  allow the port on the private network only.
- **Chrome closes at startup.** `run_api.py` force-closes every Chrome window.
  Staff must open the page after the server starts.
- **New dependency.** FastAPI uploads need `python-multipart`. It is not in
  `requirements.txt` or the `automation` env.
- **Base branch.** This branch starts from `v1.2`, which is 6 commits ahead of
  `origin/v1.2`. Those commits have not run in CI.
