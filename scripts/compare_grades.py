"""
compare_grades.py -- compare the grades in a "كشف كنترول النتيجة" Excel workbook
against the scores on each student's TVTC training record (السجل التدريبي).

Workbook layout (one worksheet per intake/level, all for the same diploma):

    r1:  نتيجة الاختبار الفصلي دبلوم : إدارة السلامة | الفصل التدريبي ... | المستوى التدريبي : الأول
    r2:  م | اسم المتدرب | رقم الهوية |          المقررات الدراسية  (merged D2:O2)
    r3:                              | مقدمة تطبيقات الحاسب (D3:G3) | مقدمة في السلامة (H3:K3) | ...
    r4:                              | درجة الاختبار | الاعمال الفصلية (E4:F4) | اجمالي الدرجة | ...
    r5:                              |               | مشاركة | أسئلة شفهية |               | ...
    r6:                              |      60       |   20   |     20      |      100      | ...  | ملاحظات | عدد المتغيبين
    r7+: 1 | خالد سعد الحربي | 1000000001 | 0 | 15 | 16 | 31 | ...

Three things drive the parser:

* **Merged cells carry the structure.** A subject name is one merged cell
  spanning its four columns, so the grid is expanded (every cell in a merged
  range takes the anchor's value) before anything is read -- see load_grid().
* **The `المقررات الدراسية` merged range bounds the subjects.** Columns outside
  it (`ملاحظات`, `عدد المتغيبين`) are notes, not subjects.
* **`اجمالي الدرجة` (out of 100) is the comparable number.** The record shows
  one الدرجة per subject; the sheet splits it into درجة الاختبار (60) + مشاركة
  (20) + أسئلة شفهية (20). The components are carried into the details sheet so
  a mismatch can be traced to the part that differs.

Header rows are located positionally (find the ID column, then the first row
holding an 8+ digit ID), so sheets with an extra blank row -- which this
workbook has -- parse identically. Sheets that are not control sheets are
skipped with a warning instead of aborting the run.

Students are merged ACROSS sheets by national ID: a student appearing on three
levels is fetched from TVTC once and compared against all three levels'
subjects together. That matters for the "subject on the record but not in the
file" check, which would otherwise flag every other level's subjects as extra.

Each sheet declares its level (`المستوى التدريبي : الأول`), and the record's
semester tables map to levels in order, so a subject is looked for in every
semester but a hit in the sheet's own level is preferred when several match.

Output workbook (default student_reports/grade_comparison.xlsx):
  * mismatches -- one row per differing / unresolvable subject (the "notes")
  * details    -- one row per subject compared, matches included, for auditing
  * students   -- one row per student: papers, record status and mismatch count

Run from the repo root with the `automation` env:

    python scripts/compare_grades.py "files/grades/<workbook>.xlsx" --diploma 911
    python scripts/compare_grades.py "files/grades/<workbook>.xlsx" --dry-run
"""
import argparse
import os
import re
import sys

import pandas as pd
from openpyxl import load_workbook

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import report_review as rr  # noqa: E402  (needs the sys.path shim above)


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
DEFAULT_OUTPUT = os.path.join("student_reports", "grade_comparison.xlsx")

# Scores closer than this count as equal (guards against 85 vs 85.0 float noise).
SCORE_TOLERANCE = 0.001

# The subject-total column: this is what the record's الدرجة is compared against.
TOTAL_LABEL = "اجمالي الدرجة"

# Sub-header labels inside a subject group -- never a subject name.
_COMPONENT_LABELS = {
    TOTAL_LABEL, "إجمالي الدرجة", "درجة الاختبار", "الاعمال الفصلية",
    "الأعمال الفصلية", "مشاركة", "أسئلة شفهية", "اسئلة شفهية",
}

# Header cells that bound / label the table rather than name a subject.
SUBJECTS_BAND_LABEL = "المقررات الدراسية"
NOTES_LABEL = "ملاحظات"
ABSENCES_LABEL = "عدد المتغيبين"
LEVEL_LABEL = "المستوى التدريبي"
TERM_LABEL = "الفصل التدريبي"

# "المستوى التدريبي : الأول" -> 1. Keys are normalized (أ/إ/آ folded to ا).
_ARABIC_ORDINALS = {
    "الاول": 1, "الثاني": 2, "الثالث": 3, "الرابع": 4, "الخامس": 5,
    "السادس": 6, "السابع": 7, "الثامن": 8, "التاسع": 9, "العاشر": 10,
}

# A national ID: 8+ digits (Saudi IDs are 10, but stay tolerant).
_ID_RE = re.compile(r"^\d{8,}$")

# Arabic notes written into the output workbook.
NOTE_MATCH = "مطابق"
NOTE_DIFF = "اختلاف في الدرجة"
NOTE_NO_SHEET_SCORE = "لا توجد درجة في الملف"
NOTE_SUBJECT_MISSING = "المقرر غير موجود في السجل التدريبي"
NOTE_EXTRA_SUBJECT = "مقرر في السجل التدريبي غير موجود في الملف"
NOTE_NO_RECORD = "تعذر فتح السجل التدريبي — مراجعة يدوية"
NOTE_REPEATED = "المقرر مسجل في أكثر من فصل"
NOTE_TOTAL_FROM_PARTS = "الإجمالي محسوب من الأجزاء (لا يوجد عمود اجمالي الدرجة)"
NOTE_SHEET_CONFLICT = "الطالب مكرر في نفس الورقة بدرجات مختلفة"


# --------------------------------------------------------------------------- #
# Grid helpers
# --------------------------------------------------------------------------- #
def _text(value) -> str:
    """Cell -> stripped string ('' for None). Collapses inner whitespace, which
    the source sheets use liberally ('لغة انجليزية 1 ', 'التوجيه المهني\t\t')."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _as_id(value) -> str:
    """Cell -> national ID string, or '' if it isn't one.

    IDs arrive from openpyxl as floats (1000000001.0), so the trailing '.0' is
    stripped before matching.
    """
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = _text(value)
    if text.endswith(".0"):
        text = text[:-2]
    return text if _ID_RE.fullmatch(text) else ""


def _as_number(value):
    """Cell -> float, or None. Accepts Arabic-Indic digits via report_review."""
    if isinstance(value, (int, float)):
        return float(value)
    return rr.to_float(_text(value)) if _text(value) else None


def load_grid(ws):
    """Worksheet -> 2D list of values with merged ranges expanded.

    openpyxl stores a merged range's value in its top-left cell only. The
    header of these sheets is built almost entirely from merged cells (the
    subject name spans its four columns), so every cell in a range is filled
    with the anchor's value before parsing.
    """
    grid = [
        [ws.cell(r, c).value for c in range(1, ws.max_column + 1)]
        for r in range(1, ws.max_row + 1)
    ]
    for rng in ws.merged_cells.ranges:
        value = ws.cell(rng.min_row, rng.min_col).value
        for r in range(rng.min_row, min(rng.max_row, ws.max_row) + 1):
            for c in range(rng.min_col, min(rng.max_col, ws.max_column) + 1):
                grid[r - 1][c - 1] = value
    return grid


def _find_cell(grid, *needles, max_row=None):
    """First (row, col) whose text contains any needle, on normalized Arabic."""
    targets = [rr.normalize_arabic(n) for n in needles]
    limit = len(grid) if max_row is None else min(max_row, len(grid))
    for r in range(limit):
        for c in range(len(grid[r])):
            cell = rr.normalize_arabic(_text(grid[r][c]))
            if cell and any(t in cell for t in targets):
                return r, c
    return None, None


def _merged_span(ws, row, col):
    """Column span (min_col, max_col) of the merged range covering a 0-based
    (row, col), or (col, col) if the cell isn't merged."""
    for rng in ws.merged_cells.ranges:
        if rng.min_row - 1 <= row <= rng.max_row - 1 and \
           rng.min_col - 1 <= col <= rng.max_col - 1:
            return rng.min_col - 1, rng.max_col - 1
    return col, col


def _parse_level(text, allow_digits=True):
    """'المستوى التدريبي : الأول' -> 1. Returns None if not recognised.

    `allow_digits` is off when reading a sheet *name*: a tab called "Sheet1"
    would otherwise be read as level 1.
    """
    norm = rr.normalize_arabic(text)
    for word, number in _ARABIC_ORDINALS.items():
        if word in norm:
            return number
    if not allow_digits:
        return None
    digits = re.findall(r"\d+", norm)
    return int(digits[0]) if digits else None


# --------------------------------------------------------------------------- #
# Sheet parsing
# --------------------------------------------------------------------------- #
def parse_sheet(ws):
    """Parse one control sheet into a "paper" dict.

    Returns {"sheet", "level", "term", "subjects", "students"} where
      subjects -- [{"name", "total_col", "components": {label: col}, "max"}]
      students -- [{"student_id", "name", "row", "scores", "components",
                    "sheet_note"}]

    Raises ValueError if the sheet is not a control sheet -- the caller treats
    that as "skip with a warning".
    """
    grid = load_grid(ws)
    if not grid:
        raise ValueError("sheet is empty")

    id_row, id_col = _find_cell(grid, "رقم الهوية", "هوية الطالب")
    if id_col is None:
        raise ValueError("no 'رقم الهوية' column")

    # First data row = first row whose ID cell actually holds an ID. Everything
    # above is header, however many rows that turns out to be (these sheets
    # vary: some start at row 7, others at row 8).
    data_start = next(
        (r for r in range(id_row, len(grid)) if _as_id(grid[r][id_col])),
        None,
    )
    if data_start is None:
        raise ValueError("no student rows (no 8+ digit IDs)")

    _, name_col = _find_cell(grid, "اسم المتدرب", "اسم الطالب", max_row=data_start)
    if name_col is None:
        raise ValueError("no 'اسم المتدرب' column")

    # The subjects live inside the merged "المقررات الدراسية" banner. Columns
    # outside it (ملاحظات, عدد المتغيبين) are notes, not subjects.
    band_row, band_col = _find_cell(grid, SUBJECTS_BAND_LABEL, max_row=data_start)
    if band_row is None:
        raise ValueError(f"no '{SUBJECTS_BAND_LABEL}' banner")
    band_start, band_end = _merged_span(ws, band_row, band_col)

    # The subject-name row: the first row below the banner carrying names that
    # are not sub-header labels (درجة الاختبار / مشاركة / اجمالي الدرجة / ...).
    components = {rr.normalize_arabic(x) for x in _COMPONENT_LABELS}
    name_row = None
    for r in range(band_row + 1, data_start):
        values = [_text(grid[r][c]) for c in range(band_start, band_end + 1)]
        named = [v for v in values
                 if v and rr.normalize_arabic(v) not in components
                 and _as_number(v) is None]
        if named:
            name_row = r
            break
    if name_row is None:
        raise ValueError("no subject-name row under the banner")

    # Group the band's columns into subjects by runs of the same merged name.
    subjects, current, start = [], None, None

    def close_group(end_col):
        if current is None:
            return
        cols = list(range(start, end_col + 1))
        total_col, parts = None, {}
        for c in cols:
            label = ""
            for r in range(name_row + 1, data_start):
                cell = _text(grid[r][c])
                if cell and _as_number(cell) is None:
                    label = cell if not label else f"{label} {cell}"
            if rr.normalize_arabic(label).startswith(rr.normalize_arabic(TOTAL_LABEL)):
                total_col = c
            elif label:
                parts[label] = c
        # The max mark sits in the last numeric header row of the group.
        maximum = None
        for r in range(name_row + 1, data_start):
            value = _as_number(grid[r][total_col if total_col is not None else cols[0]])
            if value is not None:
                maximum = value
        subjects.append({
            "name": current,
            "total_col": total_col,
            "components": parts,
            "max": maximum,
        })

    for c in range(band_start, band_end + 1):
        value = _text(grid[name_row][c])
        if value != current:
            close_group(c - 1)
            current, start = (value or None), c
            if not value:
                current = None
    close_group(band_end)
    subjects = [s for s in subjects if s["name"]]
    if not subjects:
        raise ValueError("no subject columns found in the banner range")

    # Free-text columns outside the band.
    _, notes_col = _find_cell(grid, NOTES_LABEL, max_row=data_start)
    if notes_col is not None and band_start <= notes_col <= band_end:
        notes_col = None  # a subject sub-header, not the notes column

    # The level comes from the "المستوى التدريبي : الأول" banner when present;
    # some workbooks omit it and name the worksheet "المستوى الأول" instead.
    level_row, level_col = _find_cell(grid, LEVEL_LABEL, max_row=data_start)
    level = (_parse_level(_text(grid[level_row][level_col]))
             if level_row is not None else None)
    if level is None:
        level = _parse_level(ws.title, allow_digits=False)
    term_row, term_col = _find_cell(grid, TERM_LABEL, max_row=data_start)
    term = _text(grid[term_row][term_col]) if term_row is not None else ""

    students = []
    for r in range(data_start, len(grid)):
        student_id = _as_id(grid[r][id_col])
        if not student_id:
            continue  # blank spacer or footer row
        scores, parts = {}, {}
        for subject in subjects:
            name = subject["name"]
            if subject["total_col"] is not None:
                scores[name] = _as_number(grid[r][subject["total_col"]])
            else:
                # No اجمالي الدرجة column: fall back to the sum of the parts.
                values = [_as_number(grid[r][c]) for c in subject["components"].values()]
                present = [v for v in values if v is not None]
                scores[name] = sum(present) if present else None
            parts[name] = {
                label: _as_number(grid[r][c])
                for label, c in subject["components"].items()
            }
        students.append({
            "student_id": student_id,
            "name": _text(grid[r][name_col]),
            "row": r + 1,  # 1-based, matches what Excel shows
            "scores": scores,
            "components": parts,
            "sheet_note": _text(grid[r][notes_col]) if notes_col is not None else "",
        })

    return {
        "sheet": ws.title,
        "level": level,
        "term": term,
        "subjects": subjects,
        "students": students,
    }


def read_grade_workbook(path, sheets=None):
    """Parse every worksheet in the workbook.

    Args:
        sheets: optional list of sheet names to restrict to.

    Returns (papers, skipped):
      papers  -- parse_sheet() dicts, in workbook order
      skipped -- [(sheet_name, reason)] for sheets that are not control sheets
    """
    wb = load_workbook(path, data_only=True, read_only=False)
    if sheets:
        missing = [s for s in sheets if s not in wb.sheetnames]
        if missing:
            raise ValueError(
                f"Sheet(s) not in {path}: {', '.join(missing)}. "
                f"Available: {', '.join(wb.sheetnames)}"
            )
    papers, skipped = [], []
    for name in wb.sheetnames:
        if sheets and name not in sheets:
            continue
        try:
            papers.append(parse_sheet(wb[name]))
        except ValueError as exc:
            skipped.append((name, str(exc)))
    return papers, skipped


def collect_students(papers):
    """Merge the papers into one entry per student, keyed by national ID.

    A student on several papers (levels) is returned once, carrying every
    (paper, subject, score) triple. Fetching their record once and comparing
    against all their subjects at once is both faster and more correct: the
    "extra subject on the record" check needs the student's FULL subject set,
    or each paper would flag the other papers' subjects as extra.

    Returns [{"student_id", "name", "papers", "entries"}] in first-seen order,
    where each entry is {"sheet", "level", "row", "subject", "score",
    "components", "sheet_note"}.
    """
    merged = {}
    for paper in papers:
        for student in paper["students"]:
            sid = student["student_id"]
            record = merged.setdefault(sid, {
                "student_id": sid,
                "name": student["name"],
                "papers": [],
                "entries": [],
            })
            if not record["name"]:  # keep the first non-empty name for this ID
                record["name"] = student["name"]
            record["papers"].append(paper["sheet"])
            for subject in paper["subjects"]:
                name = subject["name"]
                record["entries"].append({
                    "sheet": paper["sheet"],
                    "level": paper["level"],
                    "row": student["row"],
                    "subject": name,
                    "score": student["scores"].get(name),
                    "components": student["components"].get(name, {}),
                    "sheet_note": student["sheet_note"],
                    "from_parts": subject["total_col"] is None,
                })
    return [_dedupe_entries(r) for r in merged.values()]


def _dedupe_entries(record):
    """Collapse rows that repeat a student on the same sheet.

    Some sheets list a student twice. Identical repeats are noise and are
    dropped; repeats that disagree on a score are a real defect in the source
    file, so both are kept and flagged with NOTE_SHEET_CONFLICT.
    """
    by_key = {}
    for entry in record["entries"]:
        by_key.setdefault((entry["sheet"], entry["subject"]), []).append(entry)

    kept = []
    for entries in by_key.values():
        scores = {e["score"] for e in entries}
        if len(scores) == 1:
            kept.append(entries[0])          # identical repeat -> keep one
        else:
            for entry in entries:            # genuine conflict -> keep all
                entry["conflict"] = True
                kept.append(entry)
    # Preserve the original sheet/subject order.
    order = {id(e): i for i, e in enumerate(record["entries"])}
    record["entries"] = sorted(kept, key=lambda e: order[id(e)])
    record["papers"] = list(dict.fromkeys(record["papers"]))
    return record


# --------------------------------------------------------------------------- #
# Subject matching + comparison
# --------------------------------------------------------------------------- #
def flatten_site_subjects(report):
    """[(semester_index, Subject), ...] across every semester table."""
    return [
        (idx, subj)
        for idx, sem in enumerate(report.semesters, start=1)
        for subj in sem.subjects
    ]


def find_site_matches(sheet_subject, site_subjects, prefer_semester=None):
    """Every site subject whose name matches `sheet_subject`.

    Returns [(semester_index, Subject, ratio), ...]. Matching mirrors
    report_review._match_expected: fuzzy ratio plus a token-containment rescue
    for names that gain a code prefix or drop a "(1)" suffix. Results in
    `prefer_semester` (the sheet's own level) sort first, so a subject taught
    at several levels reports the expected one.
    """
    target = rr.normalize_arabic(sheet_subject)
    target_tokens = [t for t in target.split() if not t.startswith("(")]
    matches = []
    for sem_idx, subj in site_subjects:
        name = rr.normalize_arabic(subj.name)
        ratio = rr._similar(target, name)
        if len(target_tokens) >= 2 and set(name.split()).issuperset(target_tokens):
            ratio = max(ratio, 0.95)
        if ratio >= rr.SUBJECT_MATCH_RATIO:
            matches.append((sem_idx, subj, ratio))
    matches.sort(key=lambda m: (m[0] != prefer_semester, -m[2]))
    return matches


def compare_student(student, report):
    """Compare one student's sheet entries against their scraped record.

    `student` comes from collect_students(), so its entries may span several
    papers/levels. Returns (detail_rows, mismatch_rows): every entry produces a
    detail row; only problems produce a mismatch row.
    """
    details, mismatches = [], []
    site_subjects = flatten_site_subjects(report)
    matched_site = set()  # id() of Subjects claimed by some sheet column

    def make_row(entry, subject, sheet_score, site_score, semester, note):
        diff = (
            round(sheet_score - site_score, 3)
            if sheet_score is not None and site_score is not None else None
        )
        return {
            "الورقة": entry["sheet"] if entry else "",
            "المستوى": entry.get("level") if entry else None,
            "رقم الهوية": student["student_id"],
            "اسم المتدرب": student["name"] or report.name,
            "المقرر": subject,
            "اجمالي الدرجة (الملف)": sheet_score,
            "الدرجة (الموقع)": site_score,
            "الفرق": diff,
            "الفصل": semester,
            "ملاحظة الكشف": entry.get("sheet_note", "") if entry else "",
            "ملاحظة": note,
        }

    for entry in student["entries"]:
        subject, sheet_score = entry["subject"], entry["score"]
        matches = find_site_matches(subject, site_subjects,
                                    prefer_semester=entry.get("level"))
        extra_notes = [NOTE_TOTAL_FROM_PARTS] if entry.get("from_parts") else []
        if entry.get("conflict"):
            extra_notes.append(NOTE_SHEET_CONFLICT)

        if not matches:
            found = make_row(entry, subject, sheet_score, None, None,
                             " | ".join([NOTE_SUBJECT_MISSING, *extra_notes]))
            details.append(found)
            mismatches.append(found)
            continue

        for _, subj, _ in matches:
            matched_site.add(id(subj))

        # A repeated course appears in several semesters; the sheet holds one
        # number, so the student is correct if ANY attempt matches it.
        equal = [
            (sem_idx, subj) for sem_idx, subj, _ in matches
            if sheet_score is not None and subj.score is not None
            and abs(subj.score - sheet_score) <= SCORE_TOLERANCE
        ]
        if len(matches) > 1:
            extra_notes.append(NOTE_REPEATED)

        if sheet_score is None:
            sem_idx, subj, _ = matches[0]
            found = make_row(entry, subject, None, subj.score, sem_idx,
                             " | ".join([NOTE_NO_SHEET_SCORE, *extra_notes]))
            details.append(found)
            mismatches.append(found)
        elif equal:
            sem_idx, subj = equal[0]
            found = make_row(entry, subject, sheet_score, subj.score,
                             sem_idx, " | ".join([NOTE_MATCH, *extra_notes]))
            details.append(found)
            if entry.get("conflict"):
                mismatches.append(found)  # still needs a human to resolve
        else:
            # No attempt matches -- report every attempt so the note is complete.
            for sem_idx, subj, _ in matches:
                found = make_row(entry, subject, sheet_score, subj.score, sem_idx,
                                 " | ".join([NOTE_DIFF, *extra_notes]))
                details.append(found)
                mismatches.append(found)

    # Subjects on the record that no paper claimed. Checked against the
    # student's entries from ALL papers, not one paper at a time.
    papers_label = " / ".join(dict.fromkeys(student["papers"]))
    for sem_idx, subj in site_subjects:
        if id(subj) not in matched_site:
            found = make_row(None, subj.name or subj.code, None, subj.score,
                             sem_idx, NOTE_EXTRA_SUBJECT)
            found["الورقة"] = papers_label
            details.append(found)
            mismatches.append(found)

    return details, mismatches


def error_rows(student, note=NOTE_NO_RECORD):
    """One mismatch row for a student whose record could not be read."""
    entry = {
        "الورقة": " / ".join(dict.fromkeys(student["papers"])),
        "المستوى": None,
        "رقم الهوية": student["student_id"],
        "اسم المتدرب": student["name"],
        "المقرر": "",
        "اجمالي الدرجة (الملف)": None,
        "الدرجة (الموقع)": None,
        "الفرق": None,
        "الفصل": None,
        "ملاحظة الكشف": "",
        "ملاحظة": note,
    }
    return [entry], [entry]


# --------------------------------------------------------------------------- #
# Excel output
# --------------------------------------------------------------------------- #
def write_comparison(mismatch_rows, detail_rows, student_rows, path=DEFAULT_OUTPUT):
    """Write the three-sheet comparison workbook."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        pd.DataFrame(mismatch_rows).to_excel(xl, sheet_name="mismatches", index=False)
        pd.DataFrame(detail_rows).to_excel(xl, sheet_name="details", index=False)
        pd.DataFrame(student_rows).to_excel(xl, sheet_name="students", index=False)
    print(f"\nComparison written to {path} "
          f"({len(mismatch_rows)} notes, {len(detail_rows)} compared subjects, "
          f"{len(student_rows)} students).")


# --------------------------------------------------------------------------- #
# Main flow
# --------------------------------------------------------------------------- #
def run(excel_path, diploma_value, output_path=DEFAULT_OUTPUT,
        output_format="screenshot", limit=None, sheets=None):
    """Parse the workbook, drive TVTC for each student, and write the results."""
    # Imported here, not at module scope: importing student_report launches
    # Chrome and blocks on login, which --dry-run must not do.
    import student_report as sr

    papers, skipped = read_grade_workbook(excel_path, sheets=sheets)
    if not papers:
        raise SystemExit(f"No control sheets found in {excel_path}.")
    students = collect_students(papers)

    plan, info = sr.resolve_diploma(diploma_value)
    if not plan:
        raise SystemExit(f"Unrecognised diploma '{diploma_value}'. "
                         f"Known plans: {', '.join(sr.DIPLOMAS)}")

    print(f"Workbook: {excel_path}")
    print(f"Papers: {len(papers)} | Unique students: {len(students)}")
    for paper in papers:
        print(f"  - {paper['sheet']}: level {paper['level']}, "
              f"{len(paper['students'])} students, {len(paper['subjects'])} subjects")
    for name, reason in skipped:
        print(f"  ! skipped sheet '{name}': {reason}")
    print(f"Diploma: {info['name']} ({plan})\n")

    reports_folder = os.path.join("student_reports", f"{plan}_{info['slug']}")
    os.makedirs(reports_folder, exist_ok=True)

    mismatch_rows, detail_rows, student_rows = [], [], []

    for i, student in enumerate(students, start=1):
        if limit and i > limit:
            print(f"\nStopping after {limit} students (--limit).")
            break

        name, sid = student["name"], student["student_id"]
        papers_label = " / ".join(dict.fromkeys(student["papers"]))
        print(f"\n[{i}/{len(students)}] {name} | {sid} | {papers_label}")
        main_tab = sr.driver.current_window_handle
        status, note = "", ""

        try:
            sr.capture_report(name, sid, plan, info, reports_folder,
                              output_format, main_tab)
            report = rr.scrape_report_dom(sr.driver, student_id=sid, name=name)
            d_rows, m_rows = compare_student(student, report)
            status = report.status
            note = f"{len(m_rows)} ملاحظة" if m_rows else NOTE_MATCH
            print(f"  -> {len(m_rows)} note(s) across {len(d_rows)} subject(s).")
        except Exception as exc:  # noqa: BLE001 -- one bad student must not stop the run
            print(f"  !! Failed: {type(exc).__name__}: {exc}")
            d_rows, m_rows = error_rows(student)
            note = NOTE_NO_RECORD
            try:
                sr.driver.save_screenshot(
                    os.path.join(reports_folder, f"ERROR_{name}_{sid}.png")
                )
            except Exception:  # noqa: BLE001 -- screenshot is best-effort
                pass

        detail_rows.extend(d_rows)
        mismatch_rows.extend(m_rows)
        student_rows.append({
            "رقم الهوية": sid,
            "اسم المتدرب": name,
            "الأوراق": papers_label,
            "حالة المتدرب": status,
            "عدد المقررات": len(d_rows),
            "عدد الملاحظات": len(m_rows),
            "ملاحظة": note,
        })

        # Back to the search page for the next student (capture_report leaves
        # the report tab open so the DOM scrape above can read it).
        try:
            if sr.driver.current_window_handle != main_tab:
                sr.driver.close()
            sr.driver.switch_to.window(main_tab)
            sr.driver.get(sr.TARGET_URL)
        except Exception as exc:  # noqa: BLE001
            print(f"  !! Could not return to the search page: {exc}")

    write_comparison(mismatch_rows, detail_rows, student_rows, output_path)


def dry_run(excel_path, sheets=None):
    """Parse the workbook and print what was found -- no Chrome, no network."""
    papers, skipped = read_grade_workbook(excel_path, sheets=sheets)
    students = collect_students(papers)

    print(f"Workbook: {excel_path}")
    print(f"Papers parsed: {len(papers)} | Unique students: {len(students)}\n")

    for paper in papers:
        print(f"[{paper['sheet']}] level {paper['level']} | {paper['term']} | "
              f"{len(paper['students'])} students")
        for subject in paper["subjects"]:
            source = TOTAL_LABEL if subject["total_col"] is not None else "SUM(parts)"
            print(f"    - {subject['name']}  (max {subject['max']}, from {source})")
        for student in paper["students"][:2]:
            scores = ", ".join(
                f"{s['name']}={student['scores'][s['name']]}" for s in paper["subjects"]
            )
            note = f"  [{student['sheet_note']}]" if student["sheet_note"] else ""
            print(f"    row {student['row']}: {student['name']} | "
                  f"{student['student_id']} | {scores}{note}")
        if len(paper["students"]) > 2:
            print(f"    ... and {len(paper['students']) - 2} more")
        print()

    for name, reason in skipped:
        print(f"! skipped sheet '{name}': {reason}")

    repeated = [s for s in students if len(s["papers"]) > 1]
    if repeated:
        print(f"\n{len(repeated)} student(s) appear on more than one paper "
              "(fetched once, compared against all their subjects). First 5:")
        for student in repeated[:5]:
            print(f"  {student['name']} | {student['student_id']} | "
                  f"{' / '.join(student['papers'])}")

    blank = [
        s for s in students
        if all(e["score"] in (None, 0) for e in s["entries"])
    ]
    if blank:
        print(f"\nNOTE: {len(blank)} student(s) have no non-zero score anywhere "
              f"(first: {blank[0]['name']} | {blank[0]['student_id']}).")

    nameless = [s for s in students if not s["name"]]
    if nameless:
        print(f"\nWARNING: {len(nameless)} student(s) have no name "
              f"(first: {nameless[0]['student_id']}).")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Compare grades in a كشف كنترول workbook against each "
                    "student's TVTC training record, and write the differences."
    )
    parser.add_argument("excel", help="Path to the grades workbook.")
    parser.add_argument(
        "--diploma", default=None,
        help="Plan number or Arabic name of the diploma (e.g. 911 or إدارة السلامة). "
             "Required unless --dry-run.",
    )
    parser.add_argument(
        "--sheet", action="append", dest="sheets", default=None,
        help="Only process this worksheet (repeatable). Default: every sheet.",
    )
    parser.add_argument(
        "--out", default=DEFAULT_OUTPUT,
        help=f"Output workbook path (default: {DEFAULT_OUTPUT}).",
    )
    parser.add_argument(
        "--format", choices=["screenshot", "pdf"], default="screenshot",
        help="Also save each record in this format (default: screenshot).",
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Only process the first N students (useful for a trial run).",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Parse the workbook and print what was found, without opening Chrome.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.dry_run:
        dry_run(args.excel, sheets=args.sheets)
    else:
        if not args.diploma:
            raise SystemExit("--diploma is required (e.g. --diploma 911).")
        run(args.excel, args.diploma, output_path=args.out,
            output_format=args.format, limit=args.limit, sheets=args.sheets)
