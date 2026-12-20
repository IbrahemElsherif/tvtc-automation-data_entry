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
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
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
    ReportServiceError,
    StudentRecordNotFoundError,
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
    # Visible text of the report page; None if the page could not be read.
    record_text: str | None = None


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
        self._logged_in = False  # result of the last login check

    # ---- lifecycle -------------------------------------------------------
    def startup(self) -> None:
        """Launch Chrome on the automation profile and confirm the login."""
        s = self._settings
        kill_chrome_and_wait()
        ensure_automation_profile(s)
        sync_login_state(s)
        self._driver = build_driver(s)
        if self._open_search_page():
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
    # A report owns the browser while it holds the lock. These checks do not touch
    # the browser then: navigating away would break that student's report.
    def driver_alive(self) -> bool:
        if not self._lock.acquire(blocking=False):
            return True  # a report is using the browser
        try:
            return self._driver_responds()
        finally:
            self._lock.release()

    def authenticated(self) -> bool:
        """Check the portal login. Returns the last known state during a report."""
        if not self._lock.acquire(blocking=False):
            return self._logged_in
        try:
            return self._driver_responds() and self._open_search_page()
        except WebDriverException:
            return False
        finally:
            self._lock.release()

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
            except ReportServiceError:
                self._return_to_main(driver, main_tab)
                raise
            except WebDriverException as exc:
                self._return_to_main(driver, main_tab)
                raise ReportGenerationError(str(exc)) from exc

    # ---- internals -------------------------------------------------------
    # The caller must hold the lock for every method below.
    def _driver_responds(self) -> bool:
        if self._driver is None:
            return False
        try:
            _ = self._driver.current_window_handle
            return True
        except WebDriverException:
            return False

    def _open_search_page(self) -> bool:
        """Open the search page. Return False if the portal asks for a login."""
        assert self._driver is not None
        self._driver.get(self._settings.target_url)
        self._logged_in = is_logged_in(
            self._driver, timeout=self._settings.login_check_timeout
        )
        return self._logged_in

    def _require_ready_driver(self) -> webdriver.Chrome:
        if not self._driver_responds():
            raise BrowserUnavailableError("Browser session is not available.")
        if not self._open_search_page():
            raise NotAuthenticatedError(
                "Not logged in to the TVTC portal. Log in via the Chrome window."
            )
        assert self._driver is not None
        return self._driver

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

        # The status comes from this row, not from the report page.
        status = self._read_status(row)
        try:
            file_path, record_text = self._open_and_save(
                driver, main_tab, row, student_id, student_name, diploma, output_format
            )
        except WebDriverException as exc:
            raise ReportGenerationError(str(exc), status=status) from exc

        return ReportResult(
            student_id=student_id,
            student_name=student_name,
            diploma=diploma,
            status=status,
            output_format=output_format,
            file_path=file_path,
            record_text=record_text,
        )

    def _open_and_save(
        self,
        driver: webdriver.Chrome,
        main_tab: str,
        row: WebElement,
        student_id: str,
        student_name: str,
        diploma: Diploma,
        output_format: str,
    ) -> tuple[Path, str | None]:
        """Open the report of a record row, save it, and return (path, page text)."""
        s = self._settings

        # 3) Open the actions menu and click "عرض السجل التدريبي".
        actions_btn = row.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
            actions_btn,
        )
        tabs_before = set(driver.window_handles)
        self._open_menu_item(driver, actions_btn, s.target_report_item, s.element_timeout)

        # 4) Switch to the report tab.
        report_tab = self._wait_for_new_tab(driver, tabs_before, s.element_timeout)
        driver.switch_to.window(report_tab)
        time.sleep(s.report_render_wait)
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(1)

        # 5) Read the page, then capture and save.
        record_text = self._read_text(driver)
        file_path = self._save(driver, student_id, student_name, diploma, output_format)

        # 6) Close the report tab and return to the search tab.
        driver.close()
        driver.switch_to.window(main_tab)

        return file_path, record_text

    @staticmethod
    def _open_menu_item(
        driver: webdriver.Chrome, button: WebElement, label: str, timeout: float
    ) -> None:
        """Open a row's actions menu and click an item.

        The portal sometimes ignores the first click, so the menu is opened again
        if the item does not appear.
        """
        item = (By.XPATH, f"//*[@role='menuitem'][contains(., '{label}')]")
        attempts = 3
        for attempt in range(1, attempts + 1):
            if button.get_attribute("aria-expanded") != "true":
                try:
                    button.click()
                except ElementClickInterceptedException:
                    driver.execute_script("arguments[0].click();", button)
            try:
                WebDriverWait(driver, timeout / attempts).until(
                    EC.element_to_be_clickable(item)
                ).click()
                return
            except TimeoutException as exc:
                if attempt == attempts:
                    raise TimeoutException(f"Menu item did not appear: {label}") from exc

    @staticmethod
    def _wait_for_new_tab(
        driver: webdriver.Chrome, before: set[str], timeout: float
    ) -> str:
        """Return the tab that is not in ``before``.

        Do not count tabs: staff can open one by hand in the automation window, and
        taking the wrong tab would save another page as this student's report.
        """
        return WebDriverWait(driver, timeout).until(
            lambda d: next((h for h in d.window_handles if h not in before), False),
            "The report tab did not open",
        )

    @staticmethod
    def _read_text(driver: webdriver.Chrome) -> str | None:
        """Visible text of the open page, or None.

        Best-effort: an unreadable page must not stop the report from being saved.
        """
        try:
            return driver.find_element(By.TAG_NAME, "body").text
        except WebDriverException:
            return None

    @staticmethod
    def _read_status(row: WebElement) -> str | None:
        """The row's cell under the "حالة المتدرب" header, e.g. خريج or مطوي قيده."""
        try:
            header = row.find_element(
                By.XPATH,
                "./ancestor::table[1]//th[contains(normalize-space(.), 'حالة المتدرب')]",
            )
            column = len(header.find_elements(By.XPATH, "./preceding-sibling::*"))
            # textContent, because the column can be scrolled out of view.
            text = row.find_elements(By.XPATH, "./td")[column].get_attribute("textContent")
        except (WebDriverException, IndexError):
            return None
        return " ".join((text or "").split()) or None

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
