"""LIVE end-to-end test: one real report per diploma against the TVTC portal.

Reads the test students from ``docs/data.md`` (kept OUT of git — real names and
national IDs). Expected row format, one student per line, whitespace/tab
separated:

    <student name>   <10-digit national ID>   <diploma name or plan number>

Skipped entirely unless ``TVTC_LIVE=1`` is set, so plain ``pytest`` and CI never
touch the portal.

WARNING: the first test launches Chrome via ``ReportService.startup()``, which
FORCE-CLOSES every open Chrome window (needed to unlock the automation
profile). Save your browser work before running.

Run (from the ``automation`` env, repo root):

    # Git Bash
    TVTC_LIVE=1 python -m pytest tests/test_live_diplomas.py -v

    # PowerShell
    $env:TVTC_LIVE = "1"; python -m pytest tests/test_live_diplomas.py -v
"""
import os
import re
from pathlib import Path
from typing import NamedTuple

import pytest

from app.diplomas import DIPLOMAS, resolve_diploma

pytestmark = pytest.mark.skipif(
    os.environ.get("TVTC_LIVE") != "1",
    reason="live portal test (launches Chrome, force-closes open windows); set TVTC_LIVE=1",
)

DATA_FILE = Path(__file__).resolve().parent.parent / "docs" / "data.md"
# <anything> <10 digits> <anything>: tolerant of tabs, double spaces, trailing space
ROW = re.compile(r"^(?P<name>.+?)\s+(?P<sid>\d{10})\s+(?P<diploma>\S.*?)\s*$")


class Case(NamedTuple):
    student_name: str
    student_id: str
    diploma_text: str  # passed raw to exercise diploma-name resolution too


def load_cases() -> list[Case]:
    if not DATA_FILE.exists():
        return []
    cases = []
    for line in DATA_FILE.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line.strip())
        if m:
            cases.append(Case(m["name"].strip(), m["sid"], m["diploma"].strip()))
    return cases


CASES = load_cases()


def case_id(case: Case) -> str:
    d = resolve_diploma(case.diploma_text)
    return f"{d.plan}_{d.slug}" if d else f"unresolved_{case.student_id}"


@pytest.fixture(scope="module")
def service():
    """One Chrome session for the whole module (startup kills open Chrome)."""
    from app.config import settings
    from app.report_service import ReportService

    svc = ReportService(settings)
    svc.startup()
    yield svc
    svc.shutdown()


def test_data_file_has_cases():
    assert DATA_FILE.exists(), f"missing {DATA_FILE}"
    assert CASES, "docs/data.md contains no parsable student rows"


def test_all_rows_resolve_to_a_diploma():
    unresolved = [c.diploma_text for c in CASES if resolve_diploma(c.diploma_text) is None]
    assert not unresolved, f"diploma text not recognised by resolve_diploma(): {unresolved}"


def test_every_diploma_has_a_test_student():
    """Informational: skip-lists diplomas that have no student in data.md."""
    covered = {d.plan for d in (resolve_diploma(c.diploma_text) for c in CASES) if d}
    missing = [f"{plan} ({DIPLOMAS[plan].slug})" for plan in DIPLOMAS if plan not in covered]
    if missing:
        pytest.skip("no test student for: " + ", ".join(missing))


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_generate_report_for_diploma(service, case):
    resolved = resolve_diploma(case.diploma_text)
    assert resolved is not None, f"unresolvable diploma text: {case.diploma_text!r}"

    result = service.generate_report(
        student_id=case.student_id,
        diploma=case.diploma_text,
        student_name=case.student_name,
        output_format="png",
    )

    assert result.diploma.plan == resolved.plan
    assert result.file_path.exists(), f"report file not written: {result.file_path}"
    # a real screenshot is far bigger than 1 KB; guards against blank captures
    assert result.file_path.stat().st_size > 1024
    assert f"{resolved.plan}_{resolved.slug}" in str(result.file_path)
