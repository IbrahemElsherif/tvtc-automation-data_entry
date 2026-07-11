# pylint: disable=anomalous-backslash-in-string
"""
report_review.py -- extract structured data from TVTC training-record reports
("السجل التدريبي") and check it against review criteria.

The manual review of each report checks, per semester table, which subjects the
student took and whether they passed. This module automates that check.

Two data sources feed the SAME model + criteria:
  * scrape_report_dom(driver) -> reads the live report tab (accurate, no OCR).
      Used by student_report.py right after it saves the screenshot.
  * ocr_report_png(path)      -> reads an existing PNG screenshot via Tesseract.
      Used by review_backlog.py to review already-downloaded reports.

Both produce a StudentReport. evaluate_report() applies the criteria and returns
human-readable flags; write_summary() dumps everything to an Excel workbook
(a 'summary' sheet, one row per student-semester, and a 'details' sheet, one row
per subject).

This module imports pandas/openpyxl (already used by student_report.py) and, for
the DOM path, only selenium's By. OCR dependencies (pytesseract/Pillow) are
imported lazily inside ocr_report_png so the DOM path works without them.
"""
import os
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import pandas as pd


# --------------------------------------------------------------------------- #
# Review criteria (tweak these to change what gets flagged)
# --------------------------------------------------------------------------- #
MIN_SCORE = 60.0           # a subject's الدرجة below this is a fail
MIN_GPA = 2.0              # a semester's المعدل الفصلي below this is flagged
VALID_STATUSES = {"مستمر", "خريج"}   # حالة المتدرب outside this set is flagged
SUBJECT_MATCH_RATIO = 0.80  # fuzzy-match threshold for subject-name comparison
FAIL_LETTERS = {"هـ"}       # الرمز letter grade that means fail (هـ), regardless of score

# Default location of the expected-subjects reference (you maintain this file).
EXPECTED_SUBJECTS_FILE = os.path.join("files", "criteria", "expected_subjects.xlsx")

# Where the merged review workbook is written by default.
DEFAULT_SUMMARY_PATH = os.path.join("student_reports", "review_summary.xlsx")


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #
@dataclass
class Subject:
    """One course row inside a semester table."""
    code: str = ""        # رمز المقرر, e.g. "111 سلام"
    name: str = ""        # اسم المقرر
    hours: float | None = None    # الساعات
    score: float | None = None    # الدرجة
    assessment: str = ""  # التقدير
    letter: str = ""      # الرمز
    weight: float | None = None   # الوزن


@dataclass
class Semester:
    """One semester table (= one 'level') in the report."""
    label: str = ""                       # الفصل / الربع header text
    subjects: list = field(default_factory=list)
    gpa: float | None = None              # المعدل الفصلي
    passed_hours: float | None = None     # الساعات الفصلية المعتمدة المجتازة


@dataclass
class StudentReport:
    """Everything extracted from a single report (one student)."""
    student_id: str = ""
    name: str = ""
    diploma: str = ""      # e.g. "911: إدارة السلامة"
    status: str = ""       # حالة المتدرب
    semesters: list = field(default_factory=list)
    source: str = "dom"    # "dom" or "ocr"
    notes: str = ""        # e.g. low-confidence OCR note


@dataclass
class Flag:
    """A single review finding. semester is 1-based, or None for report-level."""
    semester: int | None
    message: str


# --------------------------------------------------------------------------- #
# Arabic text helpers
# --------------------------------------------------------------------------- #
# Harakat (diacritics), superscript alef, and tatweel -- removed before matching.
_DIACRITICS = re.compile(r"[ؗ-ًؚ-ْٰـ]")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalize_arabic(text: str) -> str:
    """Normalize Arabic for robust comparison: drop diacritics/tatweel, unify
    alef/ya/ta-marbuta forms, collapse whitespace. Used for subject matching."""
    if not text:
        return ""
    text = _DIACRITICS.sub("", str(text))
    text = (
        text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
        .replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    )
    text = re.sub(r"\s+", " ", text).strip()
    return text


def to_float(value) -> float | None:
    """Parse a number out of arbitrary cell text (handles Arabic-Indic digits)."""
    if value is None:
        return None
    s = str(value).translate(_AR_DIGITS).strip()
    match = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(match.group()) if match else None


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


# Fail letter grades, pre-normalized (normalize_arabic strips the tatweel in هـ).
_FAIL_LETTERS_NORM = {normalize_arabic(x) for x in FAIL_LETTERS}


def is_fail_letter(letter: str) -> bool:
    """True if the الرمز letter grade means fail (e.g. هـ)."""
    return bool(letter) and normalize_arabic(letter) in _FAIL_LETTERS_NORM


def subject_failed(subject) -> bool:
    """A subject fails if its score is < MIN_SCORE or its letter grade is هـ."""
    if is_fail_letter(subject.letter):
        return True
    return subject.score is not None and subject.score < MIN_SCORE


# --------------------------------------------------------------------------- #
# Expected-subjects reference
# --------------------------------------------------------------------------- #
def load_expected_subjects(path: str = EXPECTED_SUBJECTS_FILE) -> dict:
    """Load the expected-subjects reference into {level:int -> [entry, ...]}.

    Expected columns (Arabic or English header names both accepted):
      level / المستوى, course_code / رمز المقرر, course_name / اسم المقرر,
      min_score / الحد الأدنى (optional per-course pass override).

    Returns {} (and the expected-subjects check is skipped) if the file is absent.
    """
    if not os.path.exists(path):
        return {}

    df = pd.read_excel(path)
    cols = {str(c).strip(): c for c in df.columns}

    def pick(*names):
        for n in names:
            if n in cols:
                return cols[n]
        return None

    c_level = pick("level", "المستوى", "المستوي")
    c_code = pick("course_code", "رمز المقرر", "code")
    c_name = pick("course_name", "اسم المقرر", "name")
    c_min = pick("min_score", "الحد الأدنى", "min")
    if c_level is None or c_name is None:
        raise ValueError(
            f"{path} must have at least 'level' and 'course_name' columns "
            f"(found: {list(df.columns)})"
        )

    expected: dict[int, list] = {}
    for _, row in df.iterrows():
        lvl = to_float(row[c_level])
        if lvl is None:
            continue
        entry = {
            "code": str(row[c_code]).strip() if c_code and pd.notna(row[c_code]) else "",
            "name": str(row[c_name]).strip() if pd.notna(row[c_name]) else "",
            "min_score": to_float(row[c_min]) if c_min and pd.notna(row[c_min]) else None,
        }
        entry["name_norm"] = normalize_arabic(entry["name"])
        expected.setdefault(int(lvl), []).append(entry)
    return expected


# --------------------------------------------------------------------------- #
# Criteria evaluation
# --------------------------------------------------------------------------- #
def _subject_min_score(subject: Subject, expected_entry: dict | None) -> float:
    if expected_entry and expected_entry.get("min_score") is not None:
        return expected_entry["min_score"]
    return MIN_SCORE


def _match_expected(subject: Subject, expected_for_level: list, used: set):
    """Best unused expected entry for this subject (by code, then fuzzy name)."""
    s_code = normalize_arabic(subject.code)
    s_name = normalize_arabic(subject.name)
    s_tokens = set(s_name.split())
    best, best_ratio = None, 0.0
    for i, entry in enumerate(expected_for_level):
        if i in used:
            continue
        if s_code and entry["code"] and normalize_arabic(entry["code"]) == s_code:
            return i, entry
        ratio = _similar(s_name, entry["name_norm"])
        # Token containment: if every content word of the expected name (ignoring
        # parentheticals like "(1)") appears in the found name, treat it as a match.
        # This rescues OCR names that gain a code prefix or drop a "(1)" suffix
        # without loosening the exact matches the DOM path already produces.
        exp_tokens = [t for t in entry["name_norm"].split() if not t.startswith("(")]
        if len(exp_tokens) >= 2 and s_tokens.issuperset(exp_tokens):
            ratio = max(ratio, 0.95)
        if ratio > best_ratio:
            best, best_ratio = i, ratio
    if best is not None and best_ratio >= SUBJECT_MATCH_RATIO:
        return best, expected_for_level[best]
    return None, None


def evaluate_report(report: StudentReport, level: int | None,
                    expected_by_level: dict | None = None) -> list[Flag]:
    """Apply the review criteria to a report; return a list of Flag findings.

    `level` is the folder/Excel level the student is being processed under
    (used to pick the expected-subjects list). Pass None to skip the
    expected-subjects check entirely.
    """
    flags: list[Flag] = []
    expected_by_level = expected_by_level or {}

    # Report-level: trainee status.
    if report.status and normalize_arabic(report.status) not in {
        normalize_arabic(s) for s in VALID_STATUSES
    }:
        flags.append(Flag(None, f"حالة المتدرب غير معتمدة: {report.status}"))

    # Semesters are matched to levels by order (1st table = level 1, ...).
    if level is not None and report.semesters and len(report.semesters) != level:
        flags.append(Flag(
            None,
            f"عدد الفصول ({len(report.semesters)}) لا يطابق المستوى ({level})",
        ))

    for idx, sem in enumerate(report.semesters, start=1):
        # Per-subject pass check.
        expected_for_level = expected_by_level.get(idx, []) if expected_by_level else []
        used: set = set()
        for subj in sem.subjects:
            exp_i, exp_entry = _match_expected(subj, expected_for_level, used)
            if exp_i is not None:
                used.add(exp_i)
            threshold = _subject_min_score(subj, exp_entry)
            if subj.score is not None and subj.score < threshold:
                flags.append(Flag(
                    idx, f"رسوب: {subj.code} {subj.name} = {subj.score:g} (<{threshold:g})"
                ))
            # Letter grade هـ means fail even if the score column reads otherwise.
            if is_fail_letter(subj.letter):
                flags.append(Flag(
                    idx, f"رسوب (تقدير {subj.letter}): {subj.code} {subj.name}"
                ))

        # Semester GPA check.
        if sem.gpa is not None and sem.gpa < MIN_GPA:
            flags.append(Flag(idx, f"معدل فصلي منخفض: {sem.gpa:g} (<{MIN_GPA:g})"))

        # Expected-subjects coverage (only when we have a reference for this level).
        if expected_for_level:
            missing = [e for i, e in enumerate(expected_for_level) if i not in used]
            for e in missing:
                flags.append(Flag(idx, f"مقرر ناقص: {e['code'] or e['name']}"))
            extra = []
            used2: set = set()
            for subj in sem.subjects:
                ei, _ = _match_expected(subj, expected_for_level, used2)
                if ei is None:
                    extra.append(subj)
                else:
                    used2.add(ei)
            for subj in extra:
                flags.append(Flag(idx, f"مقرر زائد: {subj.code or subj.name}"))

    if report.notes:
        flags.append(Flag(None, report.notes))
    return flags


# --------------------------------------------------------------------------- #
# Summary rows + Excel writer
# --------------------------------------------------------------------------- #
# Flag for a student whose training record could not be opened -- e.g. they are
# not registered in the target diploma, so student_report.py saved an ERROR_
# screenshot of the program-list page instead of a real السجل التدريبي.
NOT_REGISTERED_FLAG = "غير مسجل في السجل التدريبي المطلوب — مراجعة يدوية"


def build_error_row(student_id: str, name: str, level: int | None,
                    source: str = "dom", note: str = NOT_REGISTERED_FLAG):
    """One flagged summary row for a student with no openable training record.

    Returns (summary_rows, detail_rows) with the same column schema as
    build_rows (detail empty) so callers can `.extend()` both lists.
    """
    summary_rows = [{
        "level": level,
        "student_id": student_id,
        "name": name,
        "diploma": "",
        "status": "",
        "source": source,
        "semester_index": 0,
        "semester_label": "",
        "gpa": None,
        "passed_hours": None,
        "n_subjects": 0,
        "n_failed_subjects": 0,
        "passed": False,
        "flags": note,
    }]
    return summary_rows, []


def build_rows(report: StudentReport, level: int | None, flags: list[Flag]):
    """Return (summary_rows, detail_rows) for one report."""
    summary_rows, detail_rows = [], []
    report_level_flags = [f.message for f in flags if f.semester is None]

    for idx, sem in enumerate(report.semesters, start=1):
        sem_flag_msgs = [f.message for f in flags if f.semester == idx]
        all_msgs = sem_flag_msgs + report_level_flags
        failed_subjects = sum(1 for s in sem.subjects if subject_failed(s))
        summary_rows.append({
            "level": level,
            "student_id": report.student_id,
            "name": report.name,
            "diploma": report.diploma,
            "status": report.status,
            "source": report.source,
            "semester_index": idx,
            "semester_label": sem.label,
            "gpa": sem.gpa,
            "passed_hours": sem.passed_hours,
            "n_subjects": len(sem.subjects),
            "n_failed_subjects": failed_subjects,
            "passed": not all_msgs,
            "flags": " | ".join(all_msgs),
        })
        for subj in sem.subjects:
            detail_rows.append({
                "level": level,
                "student_id": report.student_id,
                "name": report.name,
                "semester_index": idx,
                "code": subj.code,
                "subject": subj.name,
                "hours": subj.hours,
                "score": subj.score,
                "assessment": subj.assessment,
                "letter": subj.letter,
                "weight": subj.weight,
                "passed": not subject_failed(subj),
            })

    # Report with no parsed semesters still gets a summary row (so it's visible).
    if not report.semesters:
        summary_rows.append({
            "level": level,
            "student_id": report.student_id,
            "name": report.name,
            "diploma": report.diploma,
            "status": report.status,
            "source": report.source,
            "semester_index": 0,
            "semester_label": "",
            "gpa": None,
            "passed_hours": None,
            "n_subjects": 0,
            "n_failed_subjects": 0,
            "passed": not report_level_flags,
            "flags": " | ".join(report_level_flags + ["لم يتم استخراج أي جدول"]),
        })
    return summary_rows, detail_rows


def write_summary(summary_rows: list, detail_rows: list,
                  path: str = DEFAULT_SUMMARY_PATH) -> None:
    """Write the two-sheet review workbook (summary + details)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        pd.DataFrame(summary_rows).to_excel(xl, sheet_name="summary", index=False)
        pd.DataFrame(detail_rows).to_excel(xl, sheet_name="details", index=False)
    print(f"Review summary written to {path} "
          f"({len(summary_rows)} summary rows, {len(detail_rows)} detail rows).")


def review_reports(reports_with_levels: list, output_path: str = DEFAULT_SUMMARY_PATH,
                   expected_path: str = EXPECTED_SUBJECTS_FILE) -> None:
    """Evaluate many (StudentReport, level) pairs and write one workbook.

    Used by both review_backlog.py and (optionally) student_report.py.
    """
    expected = load_expected_subjects(expected_path)
    all_summary, all_detail = [], []
    for report, level in reports_with_levels:
        flags = evaluate_report(report, level, expected)
        s_rows, d_rows = build_rows(report, level, flags)
        all_summary.extend(s_rows)
        all_detail.extend(d_rows)
    write_summary(all_summary, all_detail, output_path)


# --------------------------------------------------------------------------- #
# Source A: live DOM scraping (Selenium)
# --------------------------------------------------------------------------- #
# Header labels of the semester (course) table, used to find it and map columns.
_SEM_HEADERS = {
    "code": "رمز المقرر",
    "name": "اسم المقرر",
    "hours": "الساعات",
    "score": "الدرجة",
    "assessment": "التقدير",
    "letter": "الرمز",
    "weight": "الوزن",
}


def _value_after_label(driver, label: str) -> str:
    """Return the summary-table value sitting next to a given label cell.

    The summary block is a table of label/value pairs; the value is the cell
    immediately after the label cell (falling back to the one before it).
    """
    from selenium.webdriver.common.by import By  # local import: keep module light
    from selenium.common.exceptions import NoSuchElementException

    try:
        label_cell = driver.find_element(
            By.XPATH,
            f"(//td[contains(normalize-space(.), '{label}')]"
            f" | //th[contains(normalize-space(.), '{label}')])[1]",
        )
    except NoSuchElementException:
        return ""
    try:
        row = label_cell.find_element(By.XPATH, "./ancestor::tr[1]")
    except NoSuchElementException:
        return ""
    cells = row.find_elements(By.XPATH, "./td | ./th")
    texts = [(c.text or "").strip() for c in cells]
    for i, txt in enumerate(texts):
        if label in txt:
            if i + 1 < len(texts) and texts[i + 1]:
                return texts[i + 1]
            if i - 1 >= 0 and texts[i - 1]:
                return texts[i - 1]
    return ""


def _parse_semester_table(table) -> list:
    """Parse one course table element into a list[Subject] by header position."""
    from selenium.webdriver.common.by import By

    rows = table.find_elements(By.XPATH, ".//tr")
    if not rows:
        return []
    header_cells = rows[0].find_elements(By.XPATH, "./th | ./td")
    header_norm = [normalize_arabic((c.text or "")) for c in header_cells]

    def col(key: str):
        target = normalize_arabic(_SEM_HEADERS[key])
        for i, htext in enumerate(header_norm):
            if target and (target in htext or htext in target):
                return i
        return None

    idx = {k: col(k) for k in _SEM_HEADERS}
    subjects = []
    for r in rows[1:]:
        cells = r.find_elements(By.XPATH, "./td")
        texts = [(c.text or "").strip() for c in cells]
        # Skip footer/summary rows that don't fill the course columns.
        if idx["name"] is None or idx["name"] >= len(texts) or not texts[idx["name"]]:
            continue

        def cell(key):
            i = idx[key]
            return texts[i] if i is not None and i < len(texts) else ""

        subjects.append(Subject(
            code=cell("code"),
            name=cell("name"),
            hours=to_float(cell("hours")),
            score=to_float(cell("score")),
            assessment=cell("assessment"),
            letter=cell("letter"),
            weight=to_float(cell("weight")),
        ))
    return subjects


def scrape_report_dom(driver, student_id: str = "", name: str = "") -> StudentReport:
    """Extract a StudentReport from the currently-open report tab.

    Pass the student_id/name already known from the Excel/loop; the report's own
    summary block is used only to fill blanks and to read status + diploma.

    NOTE: selectors here are validated against debug_report.html (run
    diag_report.py once). The table parsing keys off the Arabic column headers,
    so it is robust to column ordering, but verify the GPA/label extraction.
    """
    from selenium.webdriver.common.by import By

    report = StudentReport(student_id=student_id, name=name, source="dom")
    report.status = _value_after_label(driver, "حالة المتدرب")
    report.diploma = _value_after_label(driver, "الدبلوم")
    if not report.name:
        report.name = _value_after_label(driver, "اسم المتدرب")
    if not report.student_id:
        report.student_id = _value_after_label(driver, "رقم الهوية")

    body_text = driver.find_element(By.TAG_NAME, "body").text

    # GPA, passed-hours and semester labels appear once per semester, in order.
    # Parse line-by-line on normalized text so spelling variants (ة/ه, ى/ي) match
    # -- e.g. the page renders "المجتازه" where the heading uses "المجتازة".
    gpa_key = normalize_arabic("المعدل الفصلي")
    passed_key = normalize_arabic("الساعات الفصلية المعتمدة المجتازة")
    fasl_key, rubaa_key = normalize_arabic("الفصل"), normalize_arabic("الربع")
    gpas, passed, labels = [], [], []
    for line in body_text.splitlines():
        norm = normalize_arabic(line)
        if norm.startswith(gpa_key):
            gpas.append(to_float(line))
        elif passed_key in norm:
            nums = re.findall(r"\d+(?:\.\d+)?", line)
            passed.append(to_float(nums[-1]) if nums else None)
        elif fasl_key in norm and rubaa_key in norm:
            labels.append(line.split(":", 1)[1].strip() if ":" in line else line.strip())

    # Course tables: the ones whose text carries the course-table headers.
    semester_tables = [
        t for t in driver.find_elements(By.TAG_NAME, "table")
        if _SEM_HEADERS["code"] in t.text and _SEM_HEADERS["name"] in t.text
    ]
    for i, table in enumerate(semester_tables):
        report.semesters.append(Semester(
            label=labels[i].strip() if i < len(labels) else "",
            subjects=_parse_semester_table(table),
            gpa=gpas[i] if i < len(gpas) else None,
            passed_hours=passed[i] if i < len(passed) else None,
        ))
    return report


# --------------------------------------------------------------------------- #
# Source B: OCR over PNG screenshots -- see ocr_report_png below.
# (Implemented in the next step / review_backlog.py.)
# --------------------------------------------------------------------------- #
