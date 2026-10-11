"""ReportService: owns one Selenium driver and generates one report at a time.

Selenium drivers are single-threaded and not safe to share across concurrent
requests, so every capture is serialised behind a lock. FastAPI runs the (sync,
blocking) calls in a threadpool; the lock guarantees only one browser interaction
happens at once. For higher throughput you would run a pool of driver processes;
that is out of scope here (one portal session is the natural bottleneck anyway).
"""
from __future__ import annotations

import base64
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .browser import (
    build_driver,
    ensure_automation_profile,
    is_logged_in,
    kill_chrome_and_wait,
    sync_login_state,
)
from .config import Settings
from .config import settings as default_settings
from .diplomas import Diploma, resolve_diploma
from .exceptions import (
    BrowserUnavailableError,
    DiplomaNotFoundError,
    NotAuthenticatedError,
    ReportGenerationError,
    StudentRecordNotFoundError,
)

# Enrolment-status values that may appear in the record row (best-effort).
KNOWN_STATUSES: frozenset[str] = frozenset(
    {"مستمر", "خريج", "منقطع", "مطوي", "متعثر", "معتذر", "مفصول", "منسحب", "خامل"}
)

_MEDIA_TYPES: dict[str, str] = {"png": "image/png", "pdf": "application/pdf"}


@dataclass(frozen=True)
class ReportResult:
    """Outcome of a successful report capture."""

    student_id: str
    student_name: str
    diploma: Diploma
    status: str | None
    output_format: str
    file_path: Path


def _safe_filename_part(text: str) -> str:
    """Strip characters that are illegal in Windows filenames."""
    for ch in '<>:"/\\|?*':
        text = text.replace(ch, " ")
    return " ".join(text.split()).strip() or "unknown"


class ReportService:
    """Thread-safe wrapper around a single Chrome/Selenium session."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or default_settings
        self._driver: webdriver.Chrome | None = None
        self._lock = threading.Lock()

    # ---- lifecycle -------------------------------------------------------
    def startup(self) -> None:
        """Launch Chrome on the automation profile and confirm the login."""
        s = self._settings
        kill_chrome_and_wait()
        ensure_automation_profile(s)
        sync_login_state(s)
        self._driver = build_driver(s)
        self._driver.get(s.target_url)
        if is_logged_in(self._driver, timeout=s.login_check_timeout):
            print("ReportService ready: authenticated.")
        else:
            print(
                "ReportService started but NOT authenticated. Log in once in the "
                "Chrome window that opened; requests will 503 until you do."
            )

    def shutdown(self) -> None:
        """Quit the driver."""
        if self._driver is not None:
            try:
                self._driver.quit()
            except WebDriverException:
                pass
            self._driver = None

    # ---- health ----------------------------------------------------------
    def driver_alive(self) -> bool:
        if self._driver is None:
            return False
        try:
            _ = self._driver.current_window_handle
            return True
        except WebDriverException:
            return False

    def authenticated(self) -> bool:
        if not self.driver_alive():
            return False
        assert self._driver is not None
        try:
            self._driver.get(self._settings.target_url)
        except WebDriverException:
            return False
        return is_logged_in(self._driver, timeout=self._settings.login_check_timeout)

    # ---- main operation --------------------------------------------------
    def generate_report(
        self,
        *,
        student_id: str,
        diploma: str,
        student_name: str,
        output_format: str = "png",
    ) -> ReportResult:
        """Capture one student's training-record report.

        Raises DiplomaNotFoundError / StudentRecordNotFoundError /
        NotAuthenticatedError / BrowserUnavailableError / ReportGenerationError.
        """
        resolved = resolve_diploma(diploma)
        if resolved is None:
            raise DiplomaNotFoundError(diploma)
        if output_format not in _MEDIA_TYPES:
            raise ReportGenerationError(f"Unsupported output_format: {output_format!r}")

        with self._lock:
            driver = self._require_ready_driver()
            main_tab = driver.current_window_handle
            try:
                return self._capture(
                    driver, main_tab, student_id, student_name, resolved, output_format
                )
            except (NotAuthenticatedError, StudentRecordNotFoundError, DiplomaNotFoundError):
                self._return_to_main(driver, main_tab)
                raise
            except WebDriverException as exc:
                self._return_to_main(driver, main_tab)
                raise ReportGenerationError(str(exc)) from exc

    # ---- internals -------------------------------------------------------
    def _require_ready_driver(self) -> webdriver.Chrome:
        if not self.driver_alive():
            raise BrowserUnavailableError("Browser session is not available.")
        assert self._driver is not None
        driver = self._driver
        driver.get(self._settings.target_url)
        if not is_logged_in(driver, timeout=self._settings.login_check_timeout):
            raise NotAuthenticatedError(
                "Not logged in to the TVTC portal. Log in via the Chrome window."
            )
        return driver

    def _capture(
        self,
        driver: webdriver.Chrome,
        main_tab: str,
        student_id: str,
        student_name: str,
        diploma: Diploma,
        output_format: str,
    ) -> ReportResult:
        s = self._settings

        # 1) Enter the ID and submit.
        id_input = WebDriverWait(driver, s.element_timeout).until(
            EC.presence_of_element_located((By.XPATH, "//input[@name='id_number']"))
        )
        id_input.clear()
        id_input.send_keys(student_id)
        WebDriverWait(driver, s.element_timeout).until(
            EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'موافق')]"))
        ).click()

        # 2) Find the record row by institute + plan number (unique). A
        #    diploma can show under more than one plan number, so match any.
        plan_clause = " or ".join(
            f"contains(text(), '({plan})')" for plan in diploma.plans
        )
        row_xpath = (
            f"//tr[.//td[contains(text(), '{s.target_institute}')] and "
            f".//td[{plan_clause}]]"
        )
        try:
            row = WebDriverWait(driver, s.element_timeout).until(
                EC.visibility_of_element_located((By.XPATH, row_xpath))
            )
        except TimeoutException as exc:
            raise StudentRecordNotFoundError(
                student_id, diploma.name, diploma.plan
            ) from exc

        # Best-effort: read the enrolment status from the row's cells.
        status = self._extract_status(row)

        # 3) Open the actions menu and click "عرض السجل التدريبي".
        actions_btn = row.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
            actions_btn,
        )
        try:
            actions_btn.click()
        except ElementClickInterceptedException:
            driver.execute_script("arguments[0].click();", actions_btn)

        item_xpath = f"//*[@role='menuitem'][contains(., '{s.target_report_item}')]"
        WebDriverWait(driver, s.element_timeout).until(
            EC.element_to_be_clickable((By.XPATH, item_xpath))
        ).click()

        # 4) Switch to the report tab.
        WebDriverWait(driver, s.element_timeout).until(EC.number_of_windows_to_be(2))
        report_tab = next(h for h in driver.window_handles if h != main_tab)
        driver.switch_to.window(report_tab)
        time.sleep(s.report_render_wait)
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1)

        # 5) Capture and save.
        file_path = self._save(driver, student_id, student_name, diploma, output_format)

        # 6) Close the report tab and return to the search tab.
        driver.close()
        driver.switch_to.window(main_tab)

        return ReportResult(
            student_id=student_id,
            student_name=student_name,
            diploma=diploma,
            status=status,
            output_format=output_format,
            file_path=file_path,
        )

    @staticmethod
    def _extract_status(row) -> str | None:
        try:
            cells = [c.text.strip() for c in row.find_elements(By.XPATH, "./td")]
        except (WebDriverException, NoSuchElementException):
            return None
        return next((c for c in cells if c in KNOWN_STATUSES), None)

    def _save(
        self,
        driver: webdriver.Chrome,
        student_id: str,
        student_name: str,
        diploma: Diploma,
        output_format: str,
    ) -> Path:
        folder = self._settings.reports_dir / f"{diploma.plan}_{diploma.slug}"
        folder.mkdir(parents=True, exist_ok=True)
        name = _safe_filename_part(str(student_name))
        file_path = folder / f"{name}_{student_id}_report.{output_format}"

        if output_format == "pdf":
            try:
                driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": "print"})
            except WebDriverException:
                pass
            result = driver.execute_cdp_cmd(
                "Page.printToPDF",
                {
                    "landscape": False,
                    "displayHeaderFooter": False,
                    "printBackground": True,
                    "preferCSSPageSize": True,
                    "paperWidth": 8.27,
                    "paperHeight": 11.69,
                },
            )
            file_path.write_bytes(base64.b64decode(result["data"]))
        else:
            driver.save_screenshot(str(file_path))
        return file_path

    @staticmethod
    def _return_to_main(driver: webdriver.Chrome, main_tab: str) -> None:
        """Close any extra tabs and switch back to the search tab."""
        try:
            for handle in list(driver.window_handles):
                if handle != main_tab:
                    driver.switch_to.window(handle)
                    driver.close()
            driver.switch_to.window(main_tab)
        except WebDriverException:
            pass


def media_type_for(output_format: str) -> str:
    """Return the HTTP media type for a report format."""
    return _MEDIA_TYPES.get(output_format, "application/octet-stream")
