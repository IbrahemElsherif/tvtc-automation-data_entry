"""Application configuration.

Settings are plain defaults that can be overridden with environment variables
(prefix ``TVTC_``) or a ``.env`` file, e.g. ``TVTC_PROFILE_NAME="Profile 1"``.

The automation profile and reports directory deliberately default to the SAME
locations student_report.py uses (the project root), so the API reuses the
already-seeded, already-logged-in Chrome profile instead of creating a new one.
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root = the folder that contains this ``app`` package.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration for the report service and the web app."""

    model_config = SettingsConfigDict(
        env_prefix="TVTC_", env_file=".env", extra="ignore"
    )

    # --- Chrome / profile (must match student_report.py to reuse the login) ---
    real_user_data_dir: Path = Path(
        r"C:\Users\ebrah\AppData\Local\Google\Chrome\User Data"
    )
    profile_name: str = "Profile 12"
    chrome_binary: Path = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    automation_user_data_dir: Path = PROJECT_ROOT / "chrome_automation_profile"

    # --- Where captured reports are written ---
    reports_dir: Path = PROJECT_ROOT / "student_reports"

    # --- TVTC portal ---
    target_url: str = (
        "https://pt-web.tvtc.gov.sa/training/reports/trainee-id-number-filter"
    )
    # Every diploma is offered by this one institute; each record row carries it.
    target_institute: str = "معهد السعودي المتخصص العالي للتدريب"
    # The actions-menu item that opens the training record ("السجل التدريبي").
    target_report_item: str = "عرض السجل التدريبي"

    # --- Timeouts (seconds) ---
    element_timeout: float = 15.0        # waiting for a page element
    login_check_timeout: float = 10.0    # waiting for the search field on load
    report_render_wait: float = 3.0      # let the report tab paint before capture

    # --- Student-list review ---
    max_upload_bytes: int = 5 * 1024 * 1024
    review_shutdown_timeout: float = 60.0  # let the current student finish

    # --- HTTP server ---
    host: str = "0.0.0.0"
    port: int = 8000


settings = Settings()
