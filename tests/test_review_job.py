"""Background review job, driven by a fake report service."""
import threading
from pathlib import Path

import pytest

from app.diplomas import DIPLOMAS
from app.exceptions import (
    BrowserUnavailableError,
    NotAuthenticatedError,
    ReportGenerationError,
    ReviewJobRunningError,
    StudentRecordNotFoundError,
)
from app.report_service import ReportResult
from app.review import CONDITIONS, Outcome
from app.review_job import ReviewJobManager
from app.roster import RosterEntry

LAW = DIPLOMAS["99305"]
GRADUATE = CONDITIONS["graduate"]
SENTENCE = "اجتاز/ت المتدرب/ة الاختبار الشامل"
IDS = ["1000000001", "1000000002", "1000000003"]


class FakeService:
    """Returns a graduate record, or raises the error set for that ID."""

    def __init__(self, errors=None, gate=None):
        self.errors = errors or {}
        self.gate = gate
        self.entered = threading.Event()
        self.calls = []

    def generate_report(self, *, student_id, diploma, student_name, output_format="png"):
        self.calls.append(student_id)
        self.entered.set()
        if self.gate is not None:
            assert self.gate.wait(5)
        if student_id in self.errors:
            raise self.errors[student_id]
        return ReportResult(
            student_id=student_id, student_name=student_name, diploma=LAW, status="خريج",
            output_format=output_format, file_path=Path("x.png"),
            record_text=SENTENCE,
        )


def entries(ids=IDS):
    return [RosterEntry(name=f"طالب {i}", student_id=i, valid=True) for i in ids]


def run(service, roster=None):
    manager = ReviewJobManager()
    job = manager.start(service, roster or entries(), LAW, GRADUATE)
    job.join(5)
    return job.snapshot()


def test_reviews_every_student_in_order():
    service = FakeService()
    snap = run(service)
    assert snap.state == "completed"
    assert (snap.done, snap.total) == (3, 3)
    assert [r.student_id for r in snap.results] == IDS
    assert all(r.outcome is Outcome.PASSED and r.has_report for r in snap.results)


@pytest.mark.parametrize(
    "error",
    [
        StudentRecordNotFoundError(IDS[1], LAW.name, LAW.plan),
        ReportGenerationError("boom"),
        RuntimeError("unexpected"),
    ],
)
def test_one_failed_student_does_not_stop_the_job(error):
    snap = run(FakeService(errors={IDS[1]: error}))
    assert snap.state == "completed"
    assert [r.outcome for r in snap.results] == [
        Outcome.PASSED, Outcome.NOT_CHECKED, Outcome.PASSED,
    ]
    assert snap.results[1].reasons
    assert not snap.results[1].has_report


def test_unopened_report_is_not_checked_whatever_the_status():
    errors = {
        IDS[0]: ReportGenerationError("no report", status="مطوي قيده"),
        IDS[1]: ReportGenerationError("no report", status="خريج"),
    }
    snap = run(FakeService(errors=errors))
    assert [r.outcome for r in snap.results] == [
        Outcome.NOT_CHECKED, Outcome.NOT_CHECKED, Outcome.PASSED,
    ]
    assert [r.status for r in snap.results] == ["مطوي قيده", "خريج", "خريج"]
    assert not snap.results[0].has_report


def test_a_passing_failure_is_tried_again():
    class FailsOnce(FakeService):
        def generate_report(self, **kwargs):
            if not self.calls:
                self.calls.append("failed")
                raise ReportGenerationError("slow page", status="خريج")
            return super().generate_report(**kwargs)

    service = FailsOnce()
    snap = run(service, entries(IDS[:1]))
    assert service.calls == ["failed", IDS[0]]
    assert snap.results[0].outcome is Outcome.PASSED


def test_invalid_id_is_reported_without_opening_the_portal():
    service = FakeService()
    snap = run(service, [RosterEntry(name="طالب", student_id="123", valid=False)])
    assert service.calls == []
    assert snap.results[0].outcome is Outcome.NOT_CHECKED


@pytest.mark.parametrize("error", [NotAuthenticatedError("login"), BrowserUnavailableError("gone")])
def test_lost_session_fails_the_job_and_keeps_results(error):
    service = FakeService(errors={IDS[1]: error})
    snap = run(service)
    assert snap.state == "failed"
    assert snap.error
    assert [r.student_id for r in snap.results] == IDS[:1]
    assert service.calls == IDS[:2]


def test_stop_finishes_the_current_student_only():
    gate = threading.Event()
    service = FakeService(gate=gate)
    manager = ReviewJobManager()
    job = manager.start(service, entries(), LAW, GRADUATE)
    assert service.entered.wait(5)
    job.stop()
    assert job.snapshot().state == "running"
    gate.set()
    job.join(5)
    snap = job.snapshot()
    assert snap.state == "stopped"
    assert [r.student_id for r in snap.results] == IDS[:1]


def test_second_job_is_refused_until_the_first_ends():
    gate = threading.Event()
    service = FakeService(gate=gate)
    manager = ReviewJobManager()
    first = manager.start(service, entries(), LAW, GRADUATE)
    with pytest.raises(ReviewJobRunningError):
        manager.start(service, entries(), LAW, GRADUATE)
    gate.set()
    first.join(5)
    second = manager.start(service, entries(), LAW, GRADUATE)
    second.join(5)
    assert manager.get(first.id) is first
    assert manager.get(second.id) is second


def test_shutdown_stops_a_running_job():
    gate = threading.Event()
    service = FakeService(gate=gate)
    manager = ReviewJobManager()
    job = manager.start(service, entries(), LAW, GRADUATE)
    assert service.entered.wait(5)
    threading.Timer(0.05, gate.set).start()
    manager.shutdown(timeout=5)
    assert job.snapshot().state == "stopped"
