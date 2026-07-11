"""FastAPI application: HTTP surface for the TVTC report service.

Endpoints
---------
GET  /health              -> service + auth status
GET  /diplomas            -> supported diplomas
POST /reports             -> generate a report, return metadata + download URL
GET  /reports/download    -> stream a previously generated report file

Run:  C:/Users/ebrah/anaconda3/envs/automation/python.exe run_api.py
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from starlette.concurrency import run_in_threadpool

from .config import settings
from .diplomas import list_diplomas, resolve_diploma
from .exceptions import (
    BrowserUnavailableError,
    DiplomaNotFoundError,
    NotAuthenticatedError,
    ReportGenerationError,
    ReportServiceError,
    StudentRecordNotFoundError,
)
from .report_service import ReportService, media_type_for
from .schemas import (
    DiplomaInfo,
    HealthResponse,
    OutputFormat,
    ReportRequest,
    ReportResponse,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the Selenium session on boot, tear it down on shutdown."""
    service = ReportService(settings)
    # startup() force-closes Chrome and launches the automation profile; run it
    # off the event loop so we don't block startup.
    await run_in_threadpool(service.startup)
    app.state.service = service
    try:
        yield
    finally:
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_service(request: Request) -> ReportService:
    """Dependency: the shared ReportService created in lifespan."""
    return request.app.state.service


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
    matches = sorted(folder.glob(f"*_{student_id}_report.{output_format}"))
    if not matches:
        return _error(
            404,
            "report_not_found",
            "No report on disk for this student/diploma; POST /reports first.",
        )
    path = matches[0]
    return FileResponse(
        path, media_type=media_type_for(output_format), filename=path.name
    )
