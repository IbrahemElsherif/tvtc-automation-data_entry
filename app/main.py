"""FastAPI application: HTTP surface for the TVTC report service.

Endpoints
---------
GET  /health              -> service + auth status
GET  /diplomas            -> supported diplomas
POST /reports             -> generate a report, return metadata + download URL
GET  /reports/download    -> stream a previously generated report file
GET  /review/conditions   -> review conditions, in display order
GET  /review/template     -> Excel template for the student list
POST /review/jobs         -> upload a student list and start a review
GET  /review/jobs/{id}    -> progress and results
POST /review/jobs/{id}/stop    -> stop after the current student
GET  /review/jobs/{id}/export  -> results as an Excel file

Run:  C:/Users/ebrah/anaconda3/envs/automation/python.exe run_api.py
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .config import PROJECT_ROOT, settings
from .diplomas import list_diplomas, resolve_diploma
from .exceptions import (
    BrowserUnavailableError,
    ConditionNotAvailableError,
    DiplomaNotFoundError,
    InvalidRosterError,
    NotAuthenticatedError,
    ReportGenerationError,
    ReportServiceError,
    ReviewJobNotFoundError,
    ReviewJobRunningError,
    RosterTooLargeError,
    StudentRecordNotFoundError,
)
from .report_service import ReportService, media_type_for
from .review import CONDITIONS
from .review_export import build_workbook
from .review_job import ReviewJob, ReviewJobManager
from .roster import parse_roster
from .roster_template import build_template
from .schemas import (
    ConditionInfo,
    DiplomaInfo,
    HealthResponse,
    OutputFormat,
    ReportRequest,
    ReportResponse,
    ReviewJobResponse,
    StudentReviewInfo,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the Selenium session on boot, tear it down on shutdown."""
    service = ReportService(settings)
    # startup() force-closes Chrome and launches the automation profile; run it
    # off the event loop so we don't block startup.
    await run_in_threadpool(service.startup)
    app.state.service = service
    app.state.review_jobs = ReviewJobManager()
    try:
        yield
    finally:
        await run_in_threadpool(
            app.state.review_jobs.shutdown, settings.review_shutdown_timeout
        )
        await run_in_threadpool(service.shutdown)


app = FastAPI(
    title="TVTC Training-Report API",
    version="1.0.0",
    description=(
        "Generate a student's TVTC training-record report by driving the portal "
        "with Selenium. POST an ID + diploma + name and get the report back."
    ),
    lifespan=lifespan,
)

# No CORS middleware on purpose: the API has no login and serves student data, so
# other websites must not be able to read it from a staff member's browser.


def get_service(request: Request) -> ReportService:
    """Dependency: the shared ReportService created in lifespan."""
    return request.app.state.service


def get_review_jobs(request: Request) -> ReviewJobManager:
    """Dependency: the shared ReviewJobManager created in lifespan."""
    return request.app.state.review_jobs


def _download_url(student_id: str, plan: str, output_format: str) -> str:
    query = urlencode(
        {"student_id": student_id, "diploma": plan, "output_format": output_format}
    )
    return f"/reports/download?{query}"


# --------------------------------------------------------------------------- #
# Exception handlers: domain errors -> HTTP responses
# --------------------------------------------------------------------------- #
def _error(status_code: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": code, "detail": detail})


@app.exception_handler(DiplomaNotFoundError)
async def _h_diploma(_: Request, exc: DiplomaNotFoundError) -> JSONResponse:
    return _error(422, "diploma_not_found", str(exc))


@app.exception_handler(StudentRecordNotFoundError)
async def _h_record(_: Request, exc: StudentRecordNotFoundError) -> JSONResponse:
    return _error(404, "student_record_not_found", str(exc))


@app.exception_handler(NotAuthenticatedError)
async def _h_auth(_: Request, exc: NotAuthenticatedError) -> JSONResponse:
    return _error(503, "not_authenticated", str(exc))


@app.exception_handler(BrowserUnavailableError)
async def _h_browser(_: Request, exc: BrowserUnavailableError) -> JSONResponse:
    return _error(503, "browser_unavailable", str(exc))


@app.exception_handler(ReportGenerationError)
async def _h_gen(_: Request, exc: ReportGenerationError) -> JSONResponse:
    return _error(502, "report_generation_failed", str(exc))


@app.exception_handler(InvalidRosterError)
async def _h_roster(_: Request, exc: InvalidRosterError) -> JSONResponse:
    return _error(422, "invalid_roster", str(exc))


@app.exception_handler(RosterTooLargeError)
async def _h_roster_size(_: Request, exc: RosterTooLargeError) -> JSONResponse:
    return _error(413, "roster_too_large", str(exc))


@app.exception_handler(ConditionNotAvailableError)
async def _h_condition(_: Request, exc: ConditionNotAvailableError) -> JSONResponse:
    return _error(422, "condition_not_available", str(exc))


@app.exception_handler(ReviewJobNotFoundError)
async def _h_job(_: Request, exc: ReviewJobNotFoundError) -> JSONResponse:
    return _error(404, "review_job_not_found", str(exc))


@app.exception_handler(ReviewJobRunningError)
async def _h_job_running(_: Request, exc: ReviewJobRunningError) -> JSONResponse:
    return _error(409, "review_job_running", str(exc))


@app.exception_handler(ReportServiceError)
async def _h_generic(_: Request, exc: ReportServiceError) -> JSONResponse:
    return _error(500, "report_service_error", str(exc))


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.get("/health", response_model=HealthResponse, tags=["meta"])
async def health(service: ReportService = Depends(get_service)) -> HealthResponse:
    alive = await run_in_threadpool(service.driver_alive)
    authed = await run_in_threadpool(service.authenticated) if alive else False
    status = "ok" if authed else ("not_authenticated" if alive else "browser_down")
    return HealthResponse(status=status, driver_alive=alive, authenticated=authed)


@app.get("/diplomas", response_model=list[DiplomaInfo], tags=["meta"])
async def diplomas() -> list[DiplomaInfo]:
    return [
        DiplomaInfo(plan_number=d.plan, name=d.name, slug=d.slug)
        for d in list_diplomas()
    ]


@app.post(
    "/reports",
    response_model=ReportResponse,
    tags=["reports"],
    responses={
        404: {"description": "No matching record for the student + diploma"},
        422: {"description": "Unrecognised diploma / invalid input"},
        503: {"description": "Not authenticated or browser unavailable"},
    },
)
async def create_report(
    payload: ReportRequest,
    service: ReportService = Depends(get_service),
) -> ReportResponse:
    """Generate a training-record report and return its metadata + download URL."""
    result = await run_in_threadpool(
        service.generate_report,
        student_id=payload.student_id,
        diploma=payload.diploma,
        student_name=payload.student_name,
        output_format=payload.output_format,
    )
    return ReportResponse(
        student_id=result.student_id,
        student_name=result.student_name,
        diploma_name=result.diploma.name,
        plan_number=result.diploma.plan,
        status=result.status,
        output_format=result.output_format,  # type: ignore[arg-type]
        report_path=str(result.file_path),
        download_url=_download_url(
            result.student_id, result.diploma.plan, result.output_format
        ),
    )


@app.get("/reports/download", tags=["reports"])
async def download_report(
    student_id: str,
    diploma: str,
    output_format: OutputFormat = "png",
) -> Response:
    """Stream a previously generated report file for a student + diploma."""
    resolved = resolve_diploma(diploma)
    if resolved is None:
        return _error(422, "diploma_not_found", f"Unrecognised diploma: {diploma!r}")

    folder: Path = settings.reports_dir / f"{resolved.plan}_{resolved.slug}"
    matches = list(folder.glob(f"*_{student_id}_report.{output_format}"))
    if not matches:
        return _error(
            404,
            "report_not_found",
            "No report on disk for this student/diploma; POST /reports first.",
        )
    # A different name spelling leaves a second file, so serve the newest one.
    path = max(matches, key=lambda p: p.stat().st_mtime)
    return FileResponse(
        path, media_type=media_type_for(output_format), filename=path.name
    )


# --------------------------------------------------------------------------- #
# Student-list review
# --------------------------------------------------------------------------- #
def _excel_response(content: bytes, filename: str) -> Response:
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _job_response(job: ReviewJob) -> ReviewJobResponse:
    snap = job.snapshot()
    return ReviewJobResponse(
        id=job.id,
        state=snap.state,
        diploma_name=job.diploma.name,
        plan_number=job.diploma.plan,
        condition=job.condition.label,
        total=snap.total,
        done=snap.done,
        error=snap.error,
        results=[
            StudentReviewInfo(
                name=r.name,
                student_id=r.student_id,
                outcome=r.outcome,
                reasons=list(r.reasons),
                status=r.status,
                report_url=(
                    _download_url(r.student_id, job.diploma.plan, "png")
                    if r.has_report
                    else None
                ),
            )
            for r in snap.results
        ],
    )


@app.get("/review/conditions", response_model=list[ConditionInfo], tags=["review"])
async def review_conditions() -> list[ConditionInfo]:
    return [
        ConditionInfo(key=c.key, label=c.label, enabled=c.enabled)
        for c in CONDITIONS.values()
    ]


@app.get("/review/template", tags=["review"])
async def review_template() -> Response:
    """Download an empty student list with the accepted column names."""
    return _excel_response(await run_in_threadpool(build_template), "students_template.xlsx")


@app.post(
    "/review/jobs", response_model=ReviewJobResponse, status_code=202, tags=["review"]
)
async def start_review(
    file: UploadFile = File(..., description="Excel list: a name and an ID column"),
    diploma: str = Form(..., description="Plan number or Arabic name, for every row"),
    condition: str = Form(..., description="Key from GET /review/conditions"),
    service: ReportService = Depends(get_service),
    jobs: ReviewJobManager = Depends(get_review_jobs),
) -> ReviewJobResponse:
    """Start reviewing an uploaded list; poll ``GET /review/jobs/{id}`` for results."""
    resolved = resolve_diploma(diploma)
    if resolved is None:
        raise DiplomaNotFoundError(diploma)
    selected = CONDITIONS.get(condition)
    if selected is None or not selected.enabled:
        raise ConditionNotAvailableError("شرط المراجعة غير متاح حاليًا")

    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise RosterTooLargeError("حجم الملف أكبر من المسموح")
    roster = await run_in_threadpool(parse_roster, content)
    return _job_response(jobs.start(service, roster, resolved, selected))


@app.get("/review/jobs/{job_id}", response_model=ReviewJobResponse, tags=["review"])
async def review_job(
    job_id: str, jobs: ReviewJobManager = Depends(get_review_jobs)
) -> ReviewJobResponse:
    return _job_response(jobs.get(job_id))


@app.post("/review/jobs/{job_id}/stop", response_model=ReviewJobResponse, tags=["review"])
async def stop_review(
    job_id: str, jobs: ReviewJobManager = Depends(get_review_jobs)
) -> ReviewJobResponse:
    """Stop after the current student. Finished results stay available."""
    job = jobs.get(job_id)
    job.stop()
    return _job_response(job)


@app.get("/review/jobs/{job_id}/export", tags=["review"])
async def export_review(
    job_id: str, jobs: ReviewJobManager = Depends(get_review_jobs)
) -> Response:
    """Download the results so far as an Excel file."""
    job = jobs.get(job_id)
    content = await run_in_threadpool(build_workbook, job.snapshot().results)
    return _excel_response(content, f"review_{job.diploma.plan}.xlsx")


# Staff pages (web/review.html). Mounted last, so API routes always win.
app.mount("/", StaticFiles(directory=PROJECT_ROOT / "web"), name="web")
