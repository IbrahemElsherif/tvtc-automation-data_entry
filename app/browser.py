"""Chrome / Selenium plumbing for the report service.

Adapted from student_report.py. Chrome 136+ refuses to automate the *default*
user-data-dir, so we drive a dedicated copy (``chrome_automation_profile``) and
refresh its login/session from the real profile on startup. See student_report.py
for the full rationale; this module is the API's copy of that logic, with type
hints and driven by app.config.settings.
"""
from __future__ import annotations

import shutil
import subprocess
import time

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from .config import Settings

# Session-bearing files copied from the real profile so the TVTC login carries
# over without an OTP (see sync_login_state).
LOGIN_STATE_ITEMS: tuple[str, ...] = (
    "Network/Cookies",
    "Network/Cookies-journal",
    "Cookies",
    "Cookies-journal",
    "Local Storage",
    "Session Storage",
    "IndexedDB",
    "Web Data",
    "Web Data-journal",
    "Preferences",
)

# Copying the whole profile once would carry these huge/locked dirs; skip them.
_IGNORE_ON_SEED = shutil.ignore_patterns(
    "Cache", "Code Cache", "GPUCache", "Service Worker",
    "DawnGraphiteCache", "DawnWebGPUCache", "GraphiteDawnCache", "Singleton*",
)


def kill_chrome_and_wait(timeout: float = 15.0) -> None:
    """Force-kill every Chrome process and wait for the profile lock to release.

    A leftover Chrome keeps the user-data-dir locked, which makes Selenium fail
    with 'DevToolsActivePort file doesn't exist'. We poll until no chrome.exe
    remains (or we hit the timeout).
    """
    print("Closing all existing Chrome browser processes...")
    deadline = time.time() + timeout
    while time.time() < deadline:
        subprocess.run(
            ["taskkill", "/f", "/im", "chrome.exe", "/t"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        result = subprocess.run(
            ["tasklist", "/fi", "imagename eq chrome.exe"],
            capture_output=True, text=True, check=False,
        )
        if "chrome.exe" not in result.stdout.lower():
            time.sleep(1)  # grace period for the OS to release the lock
            return
        time.sleep(1)
    print("Warning: some Chrome processes may still be running after timeout.")


def ensure_automation_profile(settings: Settings) -> None:
    """One-time copy of the real Chrome profile into the dedicated automation dir."""
    dest_profile = settings.automation_user_data_dir / settings.profile_name
    if dest_profile.exists():
        return  # already seeded on a previous run

    print("First run: copying Chrome profile into a dedicated automation dir...")
    settings.automation_user_data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        settings.real_user_data_dir / settings.profile_name,
        dest_profile,
        ignore=_IGNORE_ON_SEED,
        dirs_exist_ok=True,
    )
    src_local_state = settings.real_user_data_dir / "Local State"
    if src_local_state.exists():
        shutil.copy2(src_local_state, settings.automation_user_data_dir / "Local State")
    print("Automation profile ready.")


def sync_login_state(settings: Settings) -> None:
    """Refresh the automation profile's login/session from the real profile.

    Must be called only after kill_chrome_and_wait(), so the source files are
    unlocked. This is what lets the API stay logged in without an OTP.
    """
    src_profile = settings.real_user_data_dir / settings.profile_name
    dst_profile = settings.automation_user_data_dir / settings.profile_name
    if not src_profile.is_dir():
        print(f"Warning: real profile not found at {src_profile}; skipping login sync.")
        return

    src_local_state = settings.real_user_data_dir / "Local State"
    if src_local_state.exists():
        shutil.copy2(src_local_state, settings.automation_user_data_dir / "Local State")

    for item in LOGIN_STATE_ITEMS:
        src = src_profile / item
        dst = dst_profile / item
        if not src.exists():
            continue
        try:
            if src.is_dir():
                if dst.exists():
                    shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(src, dst)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        except (OSError, shutil.Error) as exc:
            print(f"Warning: could not sync '{item}': {exc}")
    print("Login/session synced from your real Chrome profile.")


def build_driver(settings: Settings) -> webdriver.Chrome:
    """Create a Chrome WebDriver bound to the automation profile."""
    options = webdriver.ChromeOptions()
    options.binary_location = str(settings.chrome_binary)
    options.add_argument(f"--user-data-dir={settings.automation_user_data_dir}")
    options.add_argument(f"--profile-directory={settings.profile_name}")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--start-maximized")
    options.add_argument("--disable-background-networking")

    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=options)


def is_logged_in(driver: webdriver.Chrome, timeout: float = 8.0) -> bool:
    """Return True if the search page (the ID input) is present, i.e. authenticated."""
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH, "//input[@name='id_number']"))
        )
        return True
    except (TimeoutException, WebDriverException):
        return False
