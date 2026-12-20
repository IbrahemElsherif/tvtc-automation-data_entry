"""Build the Excel template that staff fill in and upload.

The headers come from app.roster, so the template always matches the parser.
"""
from __future__ import annotations

from io import BytesIO
from itertools import zip_longest

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .roster import ID_HEADERS, NAME_HEADERS

_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="2B46C8")

_NOTES = (
    "اكتب الطلاب في الورقة الأولى، كل طالب في صف.",
    "رقم الهوية 10 أرقام.",
    "كل ملف لدبلوم واحد. اختر الدبلوم من الصفحة.",
    "يمكنك استخدام ملفك الخاص إذا كان فيه أحد أسماء الأعمدة التالية:",
)


def _style_header(cells) -> None:
    for cell in cells:
        cell.font, cell.fill = _HEADER_FONT, _HEADER_FILL
        cell.alignment = Alignment(horizontal="center")


def build_template() -> bytes:
    wb = Workbook()

    # The parser reads the first sheet only. No example row: it would be reviewed.
    students = wb.active
    students.title = "الطلاب"
    students.append([NAME_HEADERS[0], ID_HEADERS[0]])
    _style_header(students[1])
    students.freeze_panes = "A2"
    students.column_dimensions["A"].width = 40
    students.column_dimensions["B"].width = 20
    students.column_dimensions["B"].number_format = "@"  # keep IDs as text

    notes = wb.create_sheet("تعليمات")
    for note in _NOTES:
        notes.append([note])
    notes.append([])
    notes.append(["أسماء عمود الاسم المقبولة", "أسماء عمود الهوية المقبولة"])
    _style_header(notes[notes.max_row])
    for pair in zip_longest(NAME_HEADERS, ID_HEADERS):
        notes.append(pair)
    notes.column_dimensions["A"].width = 60
    notes.column_dimensions["B"].width = 30

    for ws in wb.worksheets:
        ws.sheet_view.rightToLeft = True

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
