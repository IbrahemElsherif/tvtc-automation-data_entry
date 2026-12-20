"""Review endpoints with a fake report service: upload -> job -> export."""
import os
import threading
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from test_review_job import IDS, FakeService
from test_roster import workbook

from app.config import settings
from app.main import app, get_review_jobs, get_service
from app.review import Outcome
from app.review_export import build_workbook
from app.review_job import ReviewJobManager, StudentReview
from app.roster import ID_HEADERS, NAME_HEADERS, parse_roster

ROSTER = workbook(["اسم الطالب", "هوية الطالب"], ["أول", IDS[0]], ["طالب", IDS[1]], ["ثالث", "12"])


@pytest.fixture
def manager():
    return ReviewJobManager()


@pytest.fixture
def client(manager):
    app.dependency_overrides[get_review_jobs] = lambda: manager
    app.dependency_overrides[get_service] = lambda: FakeService()
    yield TestClient(app)
    app.dependency_overrides.clear()


def start(client, content=ROSTER, **form):
    return client.post(
        "/review/jobs",
        files={"file": ("list.xlsx", content)},
        data={"diploma": "99305", "condition": "graduate", **form},
    )


def test_conditions_endpoint(client):
    payload = client.get("/review/conditions").json()
    assert len(payload) == 11
    assert payload[-1] == {"key": "graduate", "label": "خريج", "enabled": True}


def test_upload_review_and_export(client, manager):
    resp = start(client)
    assert resp.status_code == 202
    job_id = resp.json()["id"]
    manager.get(job_id).join(5)

    body = client.get(f"/review/jobs/{job_id}").json()
    assert body["state"] == "completed"
    assert (body["done"], body["total"]) == (3, 3)
    assert [r["outcome"] for r in body["results"]] == ["مستوفي", "مستوفي", "تعذرت المراجعة"]
    assert f"student_id={IDS[0]}" in body["results"][0]["report_url"]
    assert body["results"][2]["report_url"] is None

    export = client.get(f"/review/jobs/{job_id}/export")
    assert export.status_code == 200
    rows = list(load_workbook(BytesIO(export.content)).active.iter_rows())
    assert len(rows) == 4
    assert rows[1][1].value == IDS[0]           # the ID stays text


def test_export_writes_names_as_text_not_formulas():
    content = build_workbook([StudentReview("=1+1", IDS[0], Outcome.PASSED)])
    row = list(load_workbook(BytesIO(content)).active.iter_rows())[1]
    assert row[0].value == "=1+1"
    assert row[0].data_type != "f"


@pytest.mark.parametrize(
    "form, code",
    [
        ({"condition": "level_1"}, "condition_not_available"),
        ({"condition": "nope"}, "condition_not_available"),
        ({"diploma": "nope"}, "diploma_not_found"),
    ],
)
def test_bad_selection_is_422(client, form, code):
    resp = start(client, **form)
    assert resp.status_code == 422
    assert resp.json()["error"] == code


def test_bad_file_is_422(client):
    resp = start(client, content=b"nope")
    assert resp.status_code == 422
    assert resp.json()["error"] == "invalid_roster"


def test_too_large_file_is_413(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_bytes", 10)
    assert start(client).status_code == 413


def test_second_job_is_409_and_stop_works(client, manager):
    gate = threading.Event()
    app.dependency_overrides[get_service] = lambda: FakeService(gate=gate)
    job_id = start(client).json()["id"]
    assert start(client).status_code == 409
    assert client.post(f"/review/jobs/{job_id}/stop").status_code == 200
    gate.set()
    manager.get(job_id).join(5)
    assert client.get(f"/review/jobs/{job_id}").json()["state"] == "stopped"


@pytest.mark.parametrize(
    "method, path",
    [("get", "/review/jobs/x"), ("post", "/review/jobs/x/stop"), ("get", "/review/jobs/x/export")],
)
def test_unknown_job_is_404(client, method, path):
    assert getattr(client, method)(path).status_code == 404


def test_other_origins_get_no_cors_permission(client):
    resp = client.get("/diplomas", headers={"Origin": "https://example.com"})
    assert "access-control-allow-origin" not in resp.headers


def test_download_returns_the_newest_report(client, monkeypatch, tmp_path):
    # The name in the list can differ between runs, which leaves two files.
    monkeypatch.setattr(settings, "reports_dir", tmp_path)
    folder = tmp_path / "99305_law"
    folder.mkdir()
    for name, age in [("a", 100), ("b", 200)]:
        path = folder / f"{name}_{IDS[0]}_report.png"
        path.write_text(name)
        os.utime(path, (age, age))
    resp = client.get("/reports/download", params={"student_id": IDS[0], "diploma": "99305"})
    assert resp.content == b"b"


@pytest.mark.parametrize("name", ["review.html", "review.css", "review.js", "ui.css", "theme.js"])
def test_page_files_are_served(client, name):
    assert client.get(f"/{name}").status_code == 200


def test_template_can_be_filled_and_uploaded(client):
    resp = client.get("/review/template")
    assert resp.status_code == 200
    # Unfilled, it holds no example row that could be reviewed by mistake.
    assert start(client, content=resp.content).json()["error"] == "invalid_roster"

    wb = load_workbook(BytesIO(resp.content))
    wb.worksheets[0]["A2"] = "طالب"
    wb.worksheets[0]["B2"] = IDS[0]
    filled = BytesIO()
    wb.save(filled)
    assert [r.student_id for r in parse_roster(filled.getvalue())] == [IDS[0]]


def test_template_lists_every_accepted_header(client):
    wb = load_workbook(BytesIO(client.get("/review/template").content))
    text = {c.value for row in wb.worksheets[1].iter_rows() for c in row}
    assert {*NAME_HEADERS, *ID_HEADERS} <= text
