"""Preview the review page with FAKE results: no Chrome and no portal.

The results say nothing about real students. Use fake lists only.

    python diagnostics/preview_review.py   ->  http://127.0.0.1:8001/review.html

Upload any list. The fake result depends on the position in the list. An ID that
ends in 99 simulates a lost portal login.
"""
import itertools
import os
import sys
import tempfile
import time
from pathlib import Path

import uvicorn
from fastapi.responses import HTMLResponse
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import PROJECT_ROOT, settings  # noqa: E402
from app.diplomas import resolve_diploma  # noqa: E402
from app.exceptions import NotAuthenticatedError, StudentRecordNotFoundError  # noqa: E402
from app.main import app  # noqa: E402
from app.report_service import ReportResult  # noqa: E402
from app.review_job import ReviewJobManager  # noqa: E402

SENTENCE = "اجتاز/ت المتدرب/ة الاختبار الشامل"
# (status, text) per student, repeated. None = no record on the portal.
RECORDS = [("خريج", SENTENCE), ("خريج", SENTENCE), ("مستمر", ""), ("خريج", "تبقى للمتدرب الاختبار الشامل"), ("خريج", ""), None, ("خريج", SENTENCE)]


class FakeService:
    def __init__(self):
        self._records = itertools.cycle(RECORDS)

    def generate_report(self, *, student_id, diploma, student_name, output_format="png"):
        time.sleep(0.7)
        resolved = resolve_diploma(diploma)
        if student_id.endswith("99"):
            raise NotAuthenticatedError("preview")
        record = next(self._records)
        if record is None:
            raise StudentRecordNotFoundError(student_id, resolved.name, resolved.plan)
        folder = settings.reports_dir / f"{resolved.plan}_{resolved.slug}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"preview_{student_id}_report.png"
        image = Image.new("RGB", (800, 400), "#fde68a")
        ImageDraw.Draw(image).text((90, 160), "FAKE PREVIEW IMAGE", fill="#7c2d12", font_size=56)
        image.save(path)
        return ReportResult(
            student_id=student_id, student_name=student_name, diploma=resolved, status=record[0],
            output_format=output_format, file_path=path,
            record_text=record[1],
        )


BANNER = (
    '<p role="alert" style="margin:0;padding:12px 16px;background:#b45309;color:#fff;'
    'text-align:center;font-weight:700;position:sticky;top:0;z-index:99">'
    "معاينة تجريبية: النتائج والصور وهمية، ولا يوجد اتصال بالبوابة. لا ترفع بيانات طلاب حقيقيين.</p>"
)


async def review_page():
    html = (PROJECT_ROOT / "web" / "review.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("<body>", f"<body>{BANNER}", 1))


if __name__ == "__main__":
    # Before the static files, so this server always shows that the data is fake.
    app.add_api_route("/review.html", review_page, include_in_schema=False)
    app.router.routes.insert(0, app.router.routes.pop())
    with tempfile.TemporaryDirectory() as reports:
        settings.reports_dir = Path(reports)  # never touch the real reports
        app.state.service = FakeService()
        app.state.review_jobs = ReviewJobManager()
        # lifespan="off" skips the startup step that closes and opens Chrome.
        port = int(os.environ.get("PORT", 8001))
        uvicorn.run(app, host="127.0.0.1", port=port, lifespan="off")
