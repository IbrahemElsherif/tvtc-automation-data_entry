"""Pydantic request/response models (the API's data-validation layer)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .review import Outcome
from .review_job import JobState

OutputFormat = Literal["png", "pdf"]


class ReportRequest(BaseModel):
    """Body of ``POST /reports``."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "student_id": "1000000004",
                "diploma": "911",
                "student_name": "تركي محمد علي عياشي",
                "output_format": "png",
            }
        }
    )

    student_id: str = Field(
        ...,
        description="Student national ID (هوية الطالب); digits only.",
        min_length=10,
        max_length=10,
    )
    diploma: str = Field(
        ...,
        description="Plan number (e.g. '911') or Arabic diploma name (e.g. 'إدارة السلامة').",
        min_length=1,
    )
    student_name: str = Field(
        ...,
        description="Student full name (اسم الطالب); used for the report filename.",
        min_length=1,
        max_length=120,
    )
    output_format: OutputFormat = Field(
        default="png", description="Report format: 'png' (screenshot) or 'pdf'."
    )

    @field_validator("student_id", mode="before")
    @classmethod
    def _coerce_and_check_id(cls, v: object) -> str:
        # Accept ints/floats from JSON (e.g. 1000000004 or 1000000004.0).
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        text = str(v).strip()
        if not text.isdigit():
            raise ValueError("student_id must contain digits only")
        return text

    @field_validator("diploma", "student_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class DiplomaInfo(BaseModel):
    """A supported diploma, as returned by ``GET /diplomas``."""

    plan_number: str = Field(..., description="رقم الخطة")
    name: str = Field(..., description="Arabic program name")
    slug: str = Field(..., description="Latin slug used for the output folder")


class ReportResponse(BaseModel):
    """Result of a successful ``POST /reports``."""

    student_id: str
    student_name: str
    diploma_name: str
    plan_number: str
    status: str | None = Field(
        None, description="Enrolment status read from the record row, if available."
    )
    output_format: OutputFormat
    report_path: str = Field(..., description="Server-side path of the saved report.")
    download_url: str = Field(..., description="GET this to download the report file.")
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HealthResponse(BaseModel):
    """Result of ``GET /health``."""

    status: Literal["ok", "not_authenticated", "browser_down"]
    driver_alive: bool
    authenticated: bool


class ConditionInfo(BaseModel):
    """A review condition, as returned by ``GET /review/conditions``."""

    key: str
    label: str = Field(..., description="Arabic label shown to staff")
    enabled: bool = Field(..., description="False if the condition has no rules yet")


class StudentReviewInfo(BaseModel):
    """Review result for one student."""

    name: str
    student_id: str
    outcome: Outcome
    reasons: list[str]
    status: str | None = Field(None, description="حالة المتدرب on the report page")
    report_url: str | None = Field(None, description="GET this for the saved screenshot.")


class ReviewJobResponse(BaseModel):
    """Progress and results of a review job."""

    id: str
    state: JobState
    diploma_name: str
    plan_number: str
    condition: str
    total: int
    done: int
    error: str | None = Field(None, description="Why the job failed, if it did.")
    results: list[StudentReviewInfo]


class ErrorResponse(BaseModel):
    """Uniform error body."""

    detail: str
    error: str = Field(..., description="Machine-readable error code.")
