"""Domain exceptions, mapped to HTTP responses in app.main."""
from __future__ import annotations


class ReportServiceError(Exception):
    """Base class for report-service failures."""


class BrowserUnavailableError(ReportServiceError):
    """The Selenium driver isn't started or its session has died."""


class NotAuthenticatedError(ReportServiceError):
    """The portal redirected to the login page; an operator must log in."""


class DiplomaNotFoundError(ReportServiceError):
    """The requested diploma is not in the registry."""

    def __init__(self, value: object) -> None:
        self.value = value
        super().__init__(f"Unrecognised diploma: {value!r}")


class StudentRecordNotFoundError(ReportServiceError):
    """No record row matched the student ID + diploma on the portal."""

    def __init__(self, student_id: str, diploma_name: str, plan: str) -> None:
        self.student_id = student_id
        self.diploma_name = diploma_name
        self.plan = plan
        super().__init__(
            f"No '{diploma_name}' ({plan}) record found for ID {student_id}"
        )


class ReportGenerationError(ReportServiceError):
    """The record row was found but the report could not be captured.

    ``status`` is حالة المتدرب from that row, if it was read before the failure.
    """

    def __init__(self, message: str, status: str | None = None) -> None:
        self.status = status
        super().__init__(message)


class InvalidRosterError(ReportServiceError):
    """The uploaded file is not a usable student list."""


class RosterTooLargeError(ReportServiceError):
    """The uploaded file is over the size limit."""


class ConditionNotAvailableError(ReportServiceError):
    """The review condition is unknown or has no rules yet."""


class ReviewJobNotFoundError(ReportServiceError):
    """No review job has this ID."""


class ReviewJobRunningError(ReportServiceError):
    """Another review job is still running."""
