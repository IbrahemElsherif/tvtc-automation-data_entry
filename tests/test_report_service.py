"""ReportService helpers that do not need a browser."""
from types import SimpleNamespace

import pytest
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)

from app.config import Settings
from app.exceptions import BrowserUnavailableError
from app.report_service import ReportService


def test_new_tab_is_found_when_other_tabs_are_open():
    # Staff can open a tab by hand in the automation window.
    driver = SimpleNamespace(window_handles=["main", "by-hand", "report"])
    assert ReportService._wait_for_new_tab(driver, {"main", "by-hand"}, timeout=1) == "report"


def test_no_new_tab_times_out():
    driver = SimpleNamespace(window_handles=["main", "by-hand"])
    with pytest.raises(TimeoutException):
        ReportService._wait_for_new_tab(driver, {"main", "by-hand"}, timeout=0.1)


class RecordingDriver:
    """Records every use, so a test can prove that the browser was not touched."""

    def __init__(self, search_page=True):
        self.calls = []
        self.search_page = search_page

    @property
    def current_window_handle(self):
        self.calls.append("handle")
        return "main"

    def get(self, url):
        self.calls.append("get")

    def find_element(self, *locator):
        if not self.search_page:
            raise NoSuchElementException()
        return object()


def service_with(driver):
    service = ReportService(Settings(login_check_timeout=0.1))
    service._driver = driver
    return service


@pytest.mark.parametrize("logged_in", [True, False])
def test_health_does_not_touch_the_browser_while_a_report_runs(logged_in):
    driver = RecordingDriver(search_page=logged_in)
    service = service_with(driver)
    assert service.authenticated() is logged_in
    driver.calls.clear()

    with service._lock:  # a report is being captured
        assert service.driver_alive() is True
        assert service.authenticated() is logged_in  # last known state
    assert driver.calls == []

    service.authenticated()
    assert "get" in driver.calls  # checks the portal again when the browser is free


def test_dead_browser_is_found_when_a_report_is_requested():
    class DeadDriver:
        @property
        def current_window_handle(self):
            raise WebDriverException("closed")

    service = service_with(DeadDriver())
    assert service.driver_alive() is False
    assert service.authenticated() is False
    with pytest.raises(BrowserUnavailableError):
        service.generate_report(student_id="1000000001", diploma="911", student_name="x")
