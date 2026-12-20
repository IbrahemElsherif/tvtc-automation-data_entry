"""Student-list upload parsing. Workbooks are built here, with fake IDs."""
from io import BytesIO

import pytest
from openpyxl import Workbook

from app import roster
from app.exceptions import InvalidRosterError
from app.roster import parse_roster


def workbook(*rows) -> bytes:
    wb = Workbook()
    for row in rows:
        wb.active.append(row)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("name_header", ["اسم الطالب", "اسم المتدرب", "الاسم"])
@pytest.mark.parametrize("id_header", ["هوية الطالب", "رقم الهوية", "الهوية", "رقم الهويه"])
def test_accepted_headers(name_header, id_header):
    rows = parse_roster(workbook([name_header, id_header], ["طالب", "1000000001"]))
    assert [(r.name, r.student_id, r.valid) for r in rows] == [("طالب", "1000000001", True)]


def test_header_below_a_title_row_and_extra_columns():
    rows = parse_roster(workbook(
        ["قائمة الخريجين"], [], ["م", "رقم الهوية", "اسم المتدرب", "الدبلوم"],
        [1, 1000000001, "طالب", "القانون"],
    ))
    assert [(r.name, r.student_id) for r in rows] == [("طالب", "1000000001")]


@pytest.mark.parametrize("value", [1000000001, 1000000001.0, "1000000001.0", " 1000000001 ", "١٠٠٠٠٠٠٠٠١"])
def test_id_formats_are_normalised(value):
    assert parse_roster(workbook(["الاسم", "الهوية"], ["طالب", value]))[0].student_id == "1000000001"


def test_blank_rows_are_dropped_and_repeated_ids_kept_once():
    rows = parse_roster(workbook(
        ["الاسم", "الهوية"], ["أ", 1000000001], [None, None], ["ب", 1000000002], ["أ", 1000000001],
    ))
    assert [r.student_id for r in rows] == ["1000000001", "1000000002"]


@pytest.mark.parametrize("bad", ["12345", "abc", None, 10000000011])
def test_invalid_id_stays_in_the_list(bad):
    rows = parse_roster(workbook(["الاسم", "الهوية"], ["طالب", bad]))
    assert len(rows) == 1
    assert not rows[0].valid


def test_row_with_id_and_no_name_is_kept():
    rows = parse_roster(workbook(["الاسم", "الهوية"], [None, 1000000001]))
    assert rows[0].valid


def test_reading_stops_after_a_long_blank_run(monkeypatch):
    # Real lists can report 1,048,576 rows; the parser must not walk them all.
    monkeypatch.setattr(roster, "MAX_BLANK_ROWS", 3)
    blanks = [[None, None]] * 4
    rows = parse_roster(workbook(
        ["الاسم", "الهوية"], ["أ", 1000000001], *blanks, ["ب", 1000000002]
    ))
    assert [r.student_id for r in rows] == ["1000000001"]


@pytest.mark.parametrize(
    "content",
    [
        b"not an excel file",
        b"",
        workbook(["الاسم", "الدبلوم"], ["طالب", "911"]),   # no ID column
        workbook(["الاسم", "الهوية"]),                      # no students
    ],
)
def test_unusable_file_is_rejected(content):
    with pytest.raises(InvalidRosterError):
        parse_roster(content)
