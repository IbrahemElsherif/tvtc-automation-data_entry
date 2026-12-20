"""Read an uploaded student list (Excel) into roster entries."""
from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .exceptions import InvalidRosterError

NAME_HEADERS = ("اسم الطالب", "اسم المتدرب", "الاسم")
ID_HEADERS = ("هوية الطالب", "رقم الهوية", "رقم الهويه", "الهوية")

HEADER_SEARCH_ROWS = 20
# Some lists report 1,048,576 rows because of cell formatting. Stop after a long
# blank run instead of reading them all.
MAX_BLANK_ROWS = 200

_NATIONAL_ID = re.compile(r"[0-9]{10}")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


@dataclass(frozen=True)
class RosterEntry:
    name: str
    student_id: str
    valid: bool  # False if student_id is not a 10-digit national ID


def _text(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def _id_text(value: object) -> str:
    """Excel often stores IDs as numbers, so 1000000001.0 is a normal input."""
    return _text(value).translate(_ARABIC_DIGITS).removesuffix(".0")


def _find_columns(cells: list[str]) -> tuple[int, int] | None:
    name_col = next((i for i, c in enumerate(cells) if c in NAME_HEADERS), None)
    id_col = next((i for i, c in enumerate(cells) if c in ID_HEADERS), None)
    return None if name_col is None or id_col is None else (name_col, id_col)


def parse_roster(content: bytes) -> list[RosterEntry]:
    """Return the students on the first sheet, in file order.

    Repeated IDs are kept once. Rows with an invalid ID are kept and marked, so
    they show up in the results instead of disappearing.

    Raises InvalidRosterError if the file is not a usable list.
    """
    try:
        wb = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, OSError, ValueError) as exc:
        raise InvalidRosterError("الملف ليس ملف Excel صالحًا بصيغة xlsx") from exc

    try:
        if not wb.worksheets:
            raise InvalidRosterError("الملف لا يحتوي على ورقة بيانات")
        entries = _read_rows(wb.worksheets[0].iter_rows(values_only=True))
    finally:
        wb.close()

    if not entries:
        raise InvalidRosterError("لا يوجد طلاب في الورقة الأولى من الملف")
    return entries


def _read_rows(rows) -> list[RosterEntry]:
    columns: tuple[int, int] | None = None
    entries: list[RosterEntry] = []
    seen: set[str] = set()
    blank_run = 0

    for number, row in enumerate(rows, start=1):
        if columns is None:
            columns = _find_columns([_text(c) for c in row])
            if columns is None and number >= HEADER_SEARCH_ROWS:
                break
            continue

        name, student_id = (
            _text(row[columns[0]]) if columns[0] < len(row) else "",
            _id_text(row[columns[1]]) if columns[1] < len(row) else "",
        )
        if not name and not student_id:
            blank_run += 1
            if blank_run >= MAX_BLANK_ROWS:
                break
            continue
        blank_run = 0

        valid = _NATIONAL_ID.fullmatch(student_id) is not None
        if valid and student_id in seen:
            continue
        seen.add(student_id)
        entries.append(RosterEntry(name=name, student_id=student_id, valid=valid))

    if columns is None:
        raise InvalidRosterError(
            "لم يتم العثور على عمودي الاسم والهوية. "
            f"أسماء عمود الاسم المقبولة: {'، '.join(NAME_HEADERS)}. "
            f"أسماء عمود الهوية المقبولة: {'، '.join(ID_HEADERS)}."
        )
    return entries
