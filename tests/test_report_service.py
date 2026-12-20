"""ReportService helpers that do not need a browser."""
from types import SimpleNamespace

import pytest
from selenium.common.exceptions import TimeoutException

from app.report_service import ReportService


def test_new_tab_is_found_when_other_tabs_are_open():
    # Staff can open a tab by hand in the automation window.
    driver = SimpleNamespace(window_handles=["main", "by-hand", "report"])
    assert ReportService._wait_for_new_tab(driver, {"main", "by-hand"}, timeout=1) == "report"


def test_no_new_tab_times_out():
    driver = SimpleNamespace(window_handles=["main", "by-hand"])
    with pytest.raises(TimeoutException):
        ReportService._wait_for_new_tab(driver, {"main", "by-hand"}, timeout=0.1)
