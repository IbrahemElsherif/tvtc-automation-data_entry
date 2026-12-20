"""Background review of a student list, one student at a time.

Jobs live in memory only: a server restart loses them (the saved report files
stay on disk). ReportService already serialises portal access; the job calls it
once per student, so other requests can run between students.
"""
from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass
from typing import Literal

from .diplomas import Diploma
from .exceptions import (
    BrowserUnavailableError,
    NotAuthenticatedError,
    ReportGenerationError,
    ReviewJobNotFoundError,
    ReviewJobRunningError,
    StudentRecordNotFoundError,
)
from .report_service import ReportResult, ReportService
from .review import Condition, Outcome
from .roster import RosterEntry

logger = logging.getLogger(__name__)

JobState = Literal["running", "completed", "stopped", "failed"]

# Finished jobs to keep, so staff can still export after someone starts another.
MAX_JOBS_KEPT = 10


@dataclass(frozen=True)
class StudentReview:
    name: str
    student_id: str
    outcome: Outcome
    reasons: tuple[str, ...] = ()
    status: str | None = None
    has_report: bool = False


@dataclass(frozen=True)
class JobSnapshot:
    """A consistent copy of a job's progress."""

    state: JobState
    total: int
    results: tuple[StudentReview, ...]
    error: str | None

    @property
    def done(self) -> int:
        return len(self.results)


class ReviewJob:
    """One running or finished review."""

    def __init__(
        self,
        service: ReportService,
        roster: list[RosterEntry],
        diploma: Diploma,
        condition: Condition,
    ) -> None:
        if condition.check is None:
            raise ValueError(f"Condition {condition.key!r} has no check")
        self.id = uuid.uuid4().hex
        self.diploma = diploma
        self.condition = condition
        self._check = condition.check
        self._service = service
        self._roster = roster
        self._results: list[StudentReview] = []
        self._state: JobState = "running"
        self._error: str | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="review-job", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """Ask the job to end after the current student."""
        self._stop.set()

    def join(self, timeout: float | None = None) -> None:
        self._thread.join(timeout)

    def snapshot(self) -> JobSnapshot:
        with self._lock:
            return JobSnapshot(
                self._state, len(self._roster), tuple(self._results), self._error
            )

    def _finish(self, state: JobState, error: str | None = None) -> None:
        with self._lock:
            self._state, self._error = state, error

    def _run(self) -> None:
        for entry in self._roster:
            if self._stop.is_set():
                return self._finish("stopped")
            try:
                result = self._review(entry)
            except NotAuthenticatedError:
                return self._finish(
                    "failed", "انتهت جلسة البوابة. سجّل الدخول من نافذة Chrome ثم أعد المراجعة."
                )
            except BrowserUnavailableError:
                return self._finish("failed", "المتصفح مغلق. أعد تشغيل الخدمة ثم أعد المراجعة.")
            with self._lock:
                self._results.append(result)
        self._finish("completed")

    def _generate(self, entry: RosterEntry) -> ReportResult:
        """Generate the report, and try once more if the page failed to open."""

        def generate() -> ReportResult:
            return self._service.generate_report(
                student_id=entry.student_id,
                diploma=self.diploma.plan,
                student_name=entry.name,
                output_format="png",
            )

        try:
            return generate()
        except ReportGenerationError:
            return generate()

    def _review(self, entry: RosterEntry) -> StudentReview:
        def not_checked(reason: str, status: str | None = None) -> StudentReview:
            return StudentReview(
                entry.name, entry.student_id, Outcome.NOT_CHECKED, (reason,), status=status
            )

        if not entry.valid:
            return not_checked("رقم الهوية غير صالح: يجب أن يكون 10 أرقام")
        try:
            report = self._generate(entry)
            check = self._check(report.status, report.record_text)
        except (NotAuthenticatedError, BrowserUnavailableError):
            raise  # affects every student, so _run ends the job
        except StudentRecordNotFoundError:
            return not_checked("لم يظهر سجل لهذا الدبلوم في البوابة")
        except ReportGenerationError as exc:
            # First line only: it names the failed step, without student data.
            logger.warning("Report did not open: %s", str(exc).strip().split("\n")[0])
            return not_checked("تعذر فتح التقرير من البوابة", status=exc.status)
        except Exception as exc:  # noqa: BLE001 - one student must not end the job
            # Type only: the message can hold student data.
            logger.warning("Review failed for one student: %s", type(exc).__name__)
            return not_checked("تعذر فتح التقرير من البوابة")
        return StudentReview(
            entry.name, entry.student_id, check.outcome, check.reasons,
            status=report.status, has_report=True,
        )


class ReviewJobManager:
    """Starts jobs, one at a time, and keeps the most recent ones."""

    def __init__(self) -> None:
        self._jobs: dict[str, ReviewJob] = {}
        self._lock = threading.Lock()

    def start(
        self,
        service: ReportService,
        roster: list[RosterEntry],
        diploma: Diploma,
        condition: Condition,
    ) -> ReviewJob:
        with self._lock:
            if any(j.snapshot().state == "running" for j in self._jobs.values()):
                raise ReviewJobRunningError("توجد مراجعة قيد التشغيل. انتظر حتى تنتهي أو أوقفها.")
            job = ReviewJob(service, roster, diploma, condition)
            self._jobs[job.id] = job
            while len(self._jobs) > MAX_JOBS_KEPT:
                del self._jobs[next(iter(self._jobs))]
            job.start()
            return job

    def get(self, job_id: str) -> ReviewJob:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise ReviewJobNotFoundError("المراجعة غير موجودة. قد تكون الخدمة أُعيد تشغيلها.")
        return job

    def shutdown(self, timeout: float) -> None:
        """Stop every job and wait, so the browser is not closed mid-student."""
        with self._lock:
            jobs = list(self._jobs.values())
        for job in jobs:
            job.stop()
        for job in jobs:
            job.join(timeout)
