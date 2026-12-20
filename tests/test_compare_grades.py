"""Tests for scripts/compare_grades.py -- control-sheet parsing and comparison.

The fixtures reproduce the real "كشف كنترول النتيجة" layout: merged title/level
banners, a merged `المقررات الدراسية` band, each subject's name merged across
its four columns (درجة الاختبار 60 | مشاركة 20 | أسئلة شفهية 20 | اجمالي الدرجة
100), and `ملاحظات` / `عدد المتغيبين` columns sitting outside the band.

These run without Chrome: compare_grades defers its `import student_report`
(which launches Selenium) into run(), so the module itself is importable here.
"""
import os
import sys

import pytest
from openpyxl import Workbook

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))

import compare_grades as cg  # noqa: E402, I001
import report_review as rr  # noqa: E402, I001


L1 = ["مقدمة تطبيقات الحاسب", "مقدمة في السلامة والصحة المهنية", "لغة انجليزية 1"]
L2 = ["التوجيه المهني والتميز", "الرياضيات"]

ORDINALS = {1: "الأول", 2: "الثاني", 3: "الثالث", 4: "الرابع"}


def make_control_sheet(ws, subjects, rows, *, level=1, term="6-1-1448 هـ",
                       blank_row=False, notes_col=True):
    """Write one worksheet in the real كشف كنترول shape.

    rows: [(name, national_id, [(exam, share, oral, total), ...], note), ...]
    """
    band_start = 4                       # column D
    width = 4 * len(subjects)
    band_end = band_start + width - 1

    # r1: the three banners.
    ws.cell(1, 1, "نتيجة الاختبار الفصلي  دبلوم : إدارة السلامة")
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=3)
    ws.cell(1, 4, f"الفصل التدريبي {term}")
    ws.merge_cells(start_row=1, start_column=4, end_row=1, end_column=6)
    ws.cell(1, 7, f"المستوى التدريبي :  {ORDINALS[level]}")
    ws.merge_cells(start_row=1, start_column=7, end_row=1, end_column=9)

    head = 3 if blank_row else 2         # some sheets carry a blank row 2

    # Header column labels, merged down to the max-marks row.
    for col, label in ((1, "م"), (2, "اسم المتدرب"), (3, "رقم الهوية")):
        ws.cell(head, col, label)
        ws.merge_cells(start_row=head, start_column=col,
                       end_row=head + 4, end_column=col)

    ws.cell(head, band_start, "المقررات الدراسية")
    ws.merge_cells(start_row=head, start_column=band_start,
                   end_row=head, end_column=band_end)

    for i, subject in enumerate(subjects):
        first = band_start + 4 * i
        ws.cell(head + 1, first, subject)
        ws.merge_cells(start_row=head + 1, start_column=first,
                       end_row=head + 1, end_column=first + 3)

        ws.cell(head + 2, first, "درجة الاختبار")
        ws.merge_cells(start_row=head + 2, start_column=first,
                       end_row=head + 3, end_column=first)
        ws.cell(head + 2, first + 1, "الاعمال الفصلية")
        ws.merge_cells(start_row=head + 2, start_column=first + 1,
                       end_row=head + 2, end_column=first + 2)
        ws.cell(head + 3, first + 1, "مشاركة")
        ws.cell(head + 3, first + 2, "أسئلة شفهية")
        ws.cell(head + 2, first + 3, "اجمالي الدرجة")
        ws.merge_cells(start_row=head + 2, start_column=first + 3,
                       end_row=head + 3, end_column=first + 3)

        for offset, mark in enumerate((60, 20, 20, 100)):
            ws.cell(head + 4, first + offset, mark)

    if notes_col:
        ws.cell(head + 4, band_end + 1, "ملاحظات")
        ws.cell(head + 4, band_end + 2, "عدد المتغيبين")

    for n, (name, sid, scores, note) in enumerate(rows, start=1):
        r = head + 4 + n
        ws.cell(r, 1, n)
        ws.cell(r, 2, name)
        ws.cell(r, 3, float(sid))        # IDs really do arrive as floats
        for i, quad in enumerate(scores):
            for offset, value in enumerate(quad):
                if value is not None:
                    ws.cell(r, band_start + 4 * i + offset, value)
        if note and notes_col:
            ws.cell(r, band_end + 1, note)
    return ws


def quads(totals, exam=60, share=20, oral=20):
    """Per-subject (exam, share, oral, total) tuples for the given totals."""
    return [(exam, share, oral, t) for t in totals]


def make_workbook(path, papers, **kwargs):
    """papers: [(sheet_name, subjects, rows, level), ...]"""
    wb = Workbook()
    wb.remove(wb.active)
    for name, subjects, rows, level in papers:
        make_control_sheet(wb.create_sheet(title=name), subjects, rows,
                           level=level, **kwargs)
    wb.save(path)


def one_paper(path, subjects=None, rows=None, level=1, **kwargs):
    subjects = subjects or L1
    rows = rows or [("خالد سعد الحربي", 1000000001, quads([90] * len(subjects)), "")]
    make_workbook(path, [("6-1-1448", subjects, rows, level)], **kwargs)


def make_report(*semesters, status="مستمر"):
    """Build a StudentReport from [(subject_name, score), ...] per semester."""
    return rr.StudentReport(
        student_id="1000000001",
        name="خالد سعد الحربي",
        status=status,
        semesters=[
            rr.Semester(
                label=f"الفصل {i}",
                subjects=[rr.Subject(name=n, score=s) for n, s in sem],
            )
            for i, sem in enumerate(semesters, start=1)
        ],
    )


# --------------------------------------------------------------------------- #
# Sheet parsing
# --------------------------------------------------------------------------- #
def test_parses_subjects_level_and_term(tmp_path):
    path = tmp_path / "control.xlsx"
    one_paper(path, level=2, subjects=L2,
              rows=[("خالد سعد الحربي", 1000000001, quads([85, 92]), "")])
    papers, skipped = cg.read_grade_workbook(path)

    assert skipped == []
    paper = papers[0]
    assert [s["name"] for s in paper["subjects"]] == L2
    assert paper["level"] == 2
    assert "6-1-1448" in paper["term"]
    assert all(s["max"] == 100.0 for s in paper["subjects"])


def test_total_column_is_the_compared_score(tmp_path):
    """اجمالي الدرجة is read -- not درجة الاختبار, not the sum of the parts."""
    path = tmp_path / "control.xlsx"
    one_paper(path, subjects=["مقدمة تطبيقات الحاسب"],
              rows=[("خالد", 1000000001, [(0, 15, 16, 31)], "")])
    papers, _ = cg.read_grade_workbook(path)
    student = papers[0]["students"][0]

    assert student["scores"]["مقدمة تطبيقات الحاسب"] == 31.0
    assert student["student_id"] == "1000000001"   # float 1000000001.0 -> str


def test_notes_column_is_not_a_subject(tmp_path):
    path = tmp_path / "control.xlsx"
    one_paper(path, rows=[("خالد", 1000000001, quads([90, 90, 90]), "بكره")])
    papers, _ = cg.read_grade_workbook(path)

    assert [s["name"] for s in papers[0]["subjects"]] == L1
    assert papers[0]["students"][0]["sheet_note"] == "بكره"


def test_extra_blank_header_row_is_tolerated(tmp_path):
    """Some sheets in the real workbook carry a blank row 2; the header band is
    located positionally, so both shapes parse the same."""
    path = tmp_path / "control.xlsx"
    one_paper(path, blank_row=True)
    papers, _ = cg.read_grade_workbook(path)

    assert [s["name"] for s in papers[0]["subjects"]] == L1
    assert len(papers[0]["students"]) == 1


def test_non_control_sheets_are_skipped_not_fatal(tmp_path):
    path = tmp_path / "control.xlsx"
    wb = Workbook()
    wb.remove(wb.active)
    make_control_sheet(wb.create_sheet(title="6-1-1448"), L1,
                       [("خالد", 1000000001, quads([90] * 3), "")])
    wb.create_sheet(title="تعليمات")["A1"] = "يرجى عدم تعديل رؤوس الأعمدة"
    wb.save(path)

    papers, skipped = cg.read_grade_workbook(path)
    assert [p["sheet"] for p in papers] == ["6-1-1448"]
    assert [name for name, _ in skipped] == ["تعليمات"]


def test_sheet_filter_and_unknown_sheet(tmp_path):
    path = tmp_path / "control.xlsx"
    make_workbook(path, [
        ("6-1-1448", L1, [("خالد", 1000000001, quads([90] * 3), "")], 1),
        ("24-10-1447", L2, [("سعود", 1000000002, quads([80, 70]), "")], 2),
    ])
    papers, _ = cg.read_grade_workbook(path, sheets=["24-10-1447"])
    assert [p["sheet"] for p in papers] == ["24-10-1447"]

    with pytest.raises(ValueError, match="not in"):
        cg.read_grade_workbook(path, sheets=["لا توجد"])


# --------------------------------------------------------------------------- #
# Merging students across sheets, and duplicate rows
# --------------------------------------------------------------------------- #
def test_student_on_two_levels_is_merged(tmp_path):
    path = tmp_path / "control.xlsx"
    make_workbook(path, [
        ("6-1-1448", L1, [("خالد", 1000000001, quads([90] * 3), "")], 1),
        ("24-10-1447", L2, [("خالد", 1000000001, quads([80, 70]), "")], 2),
    ])
    students = cg.collect_students(cg.read_grade_workbook(path)[0])

    assert len(students) == 1
    merged = students[0]
    assert merged["papers"] == ["6-1-1448", "24-10-1447"]
    assert [e["subject"] for e in merged["entries"]] == L1 + L2
    assert {e["level"] for e in merged["entries"]} == {1, 2}


def test_identical_duplicate_row_is_collapsed(tmp_path):
    """The real workbook lists some students twice with the same scores."""
    path = tmp_path / "control.xlsx"
    one_paper(path, rows=[
        ("خالد", 1000000001, quads([90, 90, 90]), ""),
        ("خالد", 1000000001, quads([90, 90, 90]), ""),
    ])
    students = cg.collect_students(cg.read_grade_workbook(path)[0])

    assert len(students) == 1
    assert len(students[0]["entries"]) == len(L1)   # not doubled
    assert students[0]["papers"] == ["6-1-1448"]


def test_conflicting_duplicate_rows_are_kept_and_flagged():
    """A student listed twice with DIFFERENT scores is a defect in the source
    file, so both rows survive and every entry is flagged."""
    merged = {
        "student_id": "1000000003",
        "name": "تركي حسين مجرشي",
        "papers": ["4-5-1447"],
        "entries": [
            {"sheet": "4-5-1447", "level": 4, "row": 38,
             "subject": "لغة انجليزية2", "score": 95.0, "sheet_note": ""},
            {"sheet": "4-5-1447", "level": 4, "row": 40,
             "subject": "لغة انجليزية2", "score": 100.0, "sheet_note": ""},
        ],
    }
    cg._dedupe_entries(merged)
    assert len(merged["entries"]) == 2
    assert all(e["conflict"] for e in merged["entries"])

    report = make_report([("لغة انجليزية2", 95.0)])
    _, mismatches = cg.compare_student(merged, report)
    # The 95 row matches the site but still needs a human; the 100 row differs.
    assert len(mismatches) == 2
    assert all(cg.NOTE_SHEET_CONFLICT in m["ملاحظة"] for m in mismatches)


# --------------------------------------------------------------------------- #
# Comparison
# --------------------------------------------------------------------------- #
def student(scores, subjects=None, sheet="6-1-1448", level=1):
    """One student's merged record, as collect_students() would build it."""
    subjects = subjects or L1
    return {
        "student_id": "1000000001",
        "name": "خالد سعد الحربي",
        "papers": [sheet],
        "entries": [
            {"sheet": sheet, "level": level, "row": 7, "subject": subj,
             "score": score, "sheet_note": ""}
            for subj, score in zip(subjects, scores, strict=True)
        ],
    }


def notes(mismatches):
    return {(m["المقرر"], m["ملاحظة"]) for m in mismatches}


def test_identical_scores_produce_no_notes():
    report = make_report([(s, 90) for s in L1])
    details, mismatches = cg.compare_student(student([90] * 3), report)

    assert mismatches == []
    assert len(details) == 3
    assert all(d["ملاحظة"] == cg.NOTE_MATCH for d in details)


def test_differing_score_is_flagged_with_the_difference():
    report = make_report([(s, 90) for s in L1])
    _, mismatches = cg.compare_student(student([90, 75, 90]), report)

    assert len(mismatches) == 1
    flagged = mismatches[0]
    assert flagged["المقرر"] == "مقدمة في السلامة والصحة المهنية"
    assert flagged["اجمالي الدرجة (الملف)"] == 75
    assert flagged["الدرجة (الموقع)"] == 90
    assert flagged["الفرق"] == -15
    assert flagged["ملاحظة"] == cg.NOTE_DIFF
    assert flagged["الورقة"] == "6-1-1448"
    assert flagged["المستوى"] == 1


def test_subject_missing_from_the_record_is_flagged():
    report = make_report([(s, 90) for s in L1[:2]])
    _, mismatches = cg.compare_student(student([90] * 3), report)

    assert notes(mismatches) == {("لغة انجليزية 1", cg.NOTE_SUBJECT_MISSING)}


def test_extra_subject_on_the_record_is_flagged():
    report = make_report([(s, 90) for s in L1] + [("الرياضيات", 88)])
    _, mismatches = cg.compare_student(student([90] * 3), report)

    assert notes(mismatches) == {("الرياضيات", cg.NOTE_EXTRA_SUBJECT)}


def test_other_levels_subjects_are_not_reported_as_extra():
    """Comparing paper-by-paper would flag level 2's subjects as 'extra' while
    processing level 1. Merging the student's papers first prevents that."""
    merged = {
        "student_id": "1000000001",
        "name": "خالد",
        "papers": ["6-1-1448", "24-10-1447"],
        "entries": (
            [{"sheet": "6-1-1448", "level": 1, "row": 7, "subject": s,
              "score": 90, "sheet_note": ""} for s in L1]
            + [{"sheet": "24-10-1447", "level": 2, "row": 8, "subject": s,
                "score": 90, "sheet_note": ""} for s in L2]
        ),
    }
    report = make_report([(s, 90) for s in L1], [(s, 90) for s in L2])
    details, mismatches = cg.compare_student(merged, report)

    assert mismatches == []
    assert len(details) == len(L1) + len(L2)
    assert {d["الورقة"] for d in details} == {"6-1-1448", "24-10-1447"}


def test_blank_sheet_cell_reports_the_site_score():
    report = make_report([(s, 90) for s in L1])
    _, mismatches = cg.compare_student(student([90, None, 90]), report)

    assert len(mismatches) == 1
    assert mismatches[0]["الدرجة (الموقع)"] == 90
    assert cg.NOTE_NO_SHEET_SCORE in mismatches[0]["ملاحظة"]


def test_subject_matched_across_any_semester():
    """The sheet is one level; the record splits subjects over semesters."""
    report = make_report([(L1[0], 90)], [(L1[1], 90)], [(L1[2], 90)])
    details, mismatches = cg.compare_student(student([90] * 3), report)

    assert mismatches == []
    assert {d["الفصل"] for d in details} == {1, 2, 3}


def test_sheet_level_is_preferred_when_several_semesters_match():
    """A course taught at two levels reports the sheet's own level first."""
    report = make_report([("كتابة فنية", 70)], [("كتابة فنية", 90)])
    details, _ = cg.compare_student(
        student([90], subjects=["كتابة فنية"], level=2), report
    )
    assert details[0]["الفصل"] == 2


def test_repeated_course_passes_when_any_attempt_matches():
    report = make_report([(s, 90) for s in L1], [(L1[2], 55)])
    details, mismatches = cg.compare_student(student([90] * 3), report)

    assert mismatches == []
    repeated = next(d for d in details if d["المقرر"] == L1[2])
    assert cg.NOTE_REPEATED in repeated["ملاحظة"]


def test_repeated_course_flags_every_attempt_when_none_match():
    report = make_report([("كتابة فنية", 55)], [("كتابة فنية", 65)])
    _, mismatches = cg.compare_student(
        student([90], subjects=["كتابة فنية"]), report
    )

    assert len(mismatches) == 2
    assert {m["الدرجة (الموقع)"] for m in mismatches} == {55, 65}


def test_arabic_spelling_variants_still_match():
    """The record writes الإحصاء with a hamza; the sheet writes الاحصاء."""
    report = make_report([("مقدمة في الإحصاء", 90)])
    _, mismatches = cg.compare_student(
        student([90], subjects=["مقدمة في الاحصاء"]), report
    )

    assert mismatches == []


def test_unreadable_record_yields_one_note():
    details, mismatches = cg.error_rows(student([90] * 3))
    assert len(mismatches) == 1
    assert mismatches[0]["ملاحظة"] == cg.NOTE_NO_RECORD
    assert details == mismatches
