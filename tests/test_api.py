"""API tests with a faked ReportService — no Chrome, no portal.

The TestClient is used WITHOUT a context manager on purpose: that skips the
lifespan (which would launch Selenium). The service dependency is overridden
with a fake instead.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.diplomas import DIPLOMAS
from app.exceptions import (
    NotAuthenticatedError,
    StudentRecordNotFoundError,
)
from app.main import app, get_service
from app.report_service import ReportResult

VALID_BODY = {
    "student_id": "1000000004",
    "diploma": "911",
    "student_name": "طالب تجريبي",
    "output_format": "png",
}


class FakeService:
    """Stands in for ReportService; behaviour set per test."""

    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error

    def driver_alive(self):
        return True

    def authenticated(self):
        return True

    def generate_report(self, **kwargs):
        if self._error is not None:
            raise self._error
        return self._result


@pytest.fixture
def client():
    # Always install a fake so no route ever touches app.state.service
    # (the real one only exists when the lifespan launched Selenium).
    use_service(FakeService())
    yield TestClient(app)
    app.dependency_overrides.clear()


def use_service(service):
    app.dependency_overrides[get_service] = lambda: service


def test_diplomas_endpoint_lists_registry(client):
    resp = client.get("/diplomas")
    assert resp.status_code == 200
    payload = resp.json()
    assert len(payload) == len(DIPLOMAS)
    assert {"plan_number": "911", "name": "إدارة السلامة", "slug": "safety"} in payload


def test_health_ok_with_fake_service(client):
    use_service(FakeService())
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "driver_alive": True,
        "authenticated": True,
    }


def test_create_report_success(client):
    result = ReportResult(
        student_id="1000000004",
        student_name="طالب تجريبي",
        diploma=DIPLOMAS["911"],
        status="مستمر",
        output_format="png",
        file_path=Path("student_reports/911_safety/x_1000000004_report.png"),
    )
    use_service(FakeService(result=result))
    resp = client.post("/reports", json=VALID_BODY)
    assert resp.status_code == 200
    body = resp.json()
    assert body["plan_number"] == "911"
    assert body["diploma_name"] == "إدارة السلامة"
    assert body["status"] == "مستمر"
    assert "student_id=1000000004" in body["download_url"]


def test_create_report_record_not_found_is_404(client):
    use_service(
        FakeService(error=StudentRecordNotFoundError("1000000004", "إدارة السلامة", "911"))
    )
    resp = client.post("/reports", json=VALID_BODY)
    assert resp.status_code == 404
    assert resp.json()["error"] == "student_record_not_found"


def test_create_report_not_authenticated_is_503(client):
    use_service(FakeService(error=NotAuthenticatedError("login required")))
    resp = client.post("/reports", json=VALID_BODY)
    assert resp.status_code == 503
    assert resp.json()["error"] == "not_authenticated"


@pytest.mark.parametrize(
    "override",
    [
        {"student_id": "12345"},          # too short
        {"student_id": "abc1234567"},     # non-digits
        {"student_name": ""},             # empty name
        {"output_format": "docx"},        # unsupported format
    ],
)
def test_invalid_request_body_is_422(client, override):
    resp = client.post("/reports", json={**VALID_BODY, **override})
    assert resp.status_code == 422


def test_download_unknown_diploma_is_422(client):
    resp = client.get(
        "/reports/download",
        params={"student_id": "1000000004", "diploma": "nope"},
    )
    assert resp.status_code == 422
    assert resp.json()["error"] == "diploma_not_found"


def test_download_missing_file_is_404(client):
    resp = client.get(
        "/reports/download",
        params={"student_id": "0000000000", "diploma": "911"},
    )
    assert resp.status_code == 404
    assert resp.json()["error"] == "report_not_found"
