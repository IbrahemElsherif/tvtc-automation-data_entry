"""Write review results to an Excel workbook."""
from __future__ import annotations

from collections.abc import Iterable
from io import BytesIO

from openpyxl import Workbook

from .review_job import StudentReview

HEADERS = ("اسم الطالب", "رقم الهوية", "النتيجة", "الأسباب", "حالة المتدرب")


def build_workbook(results: Iterable[StudentReview]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "نتيجة المراجعة"
    ws.sheet_view.rightToLeft = True
    ws.freeze_panes = "A2"
    for column, width in zip("ABCDE", (36, 16, 18, 60, 16), strict=True):
        ws.column_dimensions[column].width = width

    ws.append(HEADERS)
    for number, r in enumerate(results, start=2):
        values = (r.name, r.student_id, r.outcome.value, "، ".join(r.reasons), r.status)
        for column, value in enumerate(values, start=1):
            if not value:
                continue
            cell = ws.cell(number, column, value)
            # Names come from an uploaded file: "=..." must stay text, not run.
            cell.data_type = "s"

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
