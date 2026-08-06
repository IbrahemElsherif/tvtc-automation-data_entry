# pylint: disable=anomalous-backslash-in-string
"""
This script automates the process of generating student reports by interacting with a web application.
It uses Selenium WebDriver to navigate the web interface, input student data, and capture screenshots or PDFs of reports.
"""

# pylint: disable=import-error
import os
import re
import glob
import json
import time
import argparse
import subprocess
import base64
import shutil
import pandas as pd

import report_review as rr

from webdriver_manager.chrome import ChromeDriverManager
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    ElementClickInterceptedException,
)


# --- Kill all Chrome instances at the start ---
def kill_chrome_and_wait(timeout=15):
    """Force-kill every Chrome process and wait until the profile lock is released.

    A leftover Chrome background process keeps the user-data-dir locked, which makes
    Selenium fail with 'DevToolsActivePort file doesn't exist'. So we don't just sleep
    a fixed time -- we poll until no chrome.exe remains (or we hit the timeout).
    """
    print("Closing all existing Chrome browser processes...")
    deadline = time.time() + timeout
    while time.time() < deadline:
        subprocess.run(
            ["taskkill", "/f", "/im", "chrome.exe", "/t"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        result = subprocess.run(
            ["tasklist", "/fi", "imagename eq chrome.exe"],
            capture_output=True,
            text=True,
            check=False,
        )
        if "chrome.exe" not in result.stdout.lower():
            print("All Chrome processes terminated.")
            time.sleep(1)  # grace period for the OS to release the profile lock
            return
        time.sleep(1)
    print("Warning: some Chrome processes may still be running after timeout.")


kill_chrome_and_wait()

# --- Chrome profile setup ---
# Chrome 136+ refuses to drive automation against the *default* user-data-dir
# (the one your everyday Chrome uses). When you point Selenium at it, Chrome
# silently fails to launch and Selenium reports:
#   "session not created: DevToolsActivePort file doesn't exist".
# The fix is to run against a dedicated user-data-dir in a non-default location.
# To keep the existing login to the TVTC site, we seed that dedicated dir once
# from the real profile (same Windows user, so the encrypted cookies decrypt).
REAL_USER_DATA_DIR = r"C:\Users\ebrah\AppData\Local\Google\Chrome\User Data"
PROFILE_NAME = "Profile 12"
CHROME_BINARY_LOCATION = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe"
)

# Dedicated automation profile at the REPO ROOT (parent of scripts/), outside
# Chrome's default dir — the same folder app/config.py points at, so the CLI
# and the API share one logged-in profile.
AUTOMATION_USER_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "chrome_automation_profile",
)


def ensure_automation_profile():
    """One-time copy of the real Chrome profile into the dedicated automation dir.

    Chrome 136+ blocks automating the default user-data-dir, so we must use our
    own. Seeding it from the real profile carries over the existing login/cookies.
    We skip the large cache folders to keep the copy fast and avoid locked files.
    """
    dest_profile = os.path.join(AUTOMATION_USER_DATA_DIR, PROFILE_NAME)
    if os.path.exists(dest_profile):
        return  # already seeded on a previous run

    print("First run: copying Chrome profile into a dedicated automation dir...")
    os.makedirs(AUTOMATION_USER_DATA_DIR, exist_ok=True)
    ignore = shutil.ignore_patterns(
        "Cache", "Code Cache", "GPUCache", "Service Worker",
        "DawnGraphiteCache", "DawnWebGPUCache", "GraphiteDawnCache",
        "Singleton*",
    )
    shutil.copytree(
        os.path.join(REAL_USER_DATA_DIR, PROFILE_NAME),
        dest_profile,
        ignore=ignore,
        dirs_exist_ok=True,
    )
    # "Local State" maps profile-directory names and holds the cookie-encryption key.
    src_local_state = os.path.join(REAL_USER_DATA_DIR, "Local State")
    if os.path.exists(src_local_state):
        shutil.copy2(
            src_local_state, os.path.join(AUTOMATION_USER_DATA_DIR, "Local State")
        )
    print("Automation profile ready.")


ensure_automation_profile()


# Files/dirs that hold the login session under a profile. We refresh these from
# the real profile on EVERY run so that being logged in with your normal Chrome
# (Profile 12) carries over into the automation profile -- no OTP needed in the
# automation window. This is what fixes "I'm logged in on my Chrome but the
# script still shows the login page": the one-time seed above goes stale the
# moment you log in again, so we re-sync the session each run.
LOGIN_STATE_ITEMS = [
    "Network/Cookies",
    "Network/Cookies-journal",
    "Cookies",          # older Chrome location, if present
    "Cookies-journal",
    "Local Storage",    # JWT / auth tokens often live here (leveldb)
    "Session Storage",
    "IndexedDB",
    "Web Data",
    "Web Data-journal",
    "Preferences",
]


def sync_login_state():
    """Copy the live login/session from the real Chrome profile into the copy.

    Chrome 136+ won't automate the real user-data-dir, so we drive a copy; but a
    copy made once goes stale the instant you log in again in your normal Chrome.
    To keep the automation profile logged in (and skip the OTP), we re-copy just
    the session-bearing files every run. Safe because kill_chrome_and_wait() has
    already closed Chrome, releasing the file locks. 'Local State' (at the
    user-data-dir root) holds the cookie-encryption key, so it must match the
    cookies we copy -- we refresh it too.
    """
    src_profile = os.path.join(REAL_USER_DATA_DIR, PROFILE_NAME)
    dst_profile = os.path.join(AUTOMATION_USER_DATA_DIR, PROFILE_NAME)
    if not os.path.isdir(src_profile):
        print(f"Warning: real Chrome profile not found at {src_profile}; skipping login sync.")
        return

    src_local_state = os.path.join(REAL_USER_DATA_DIR, "Local State")
    if os.path.exists(src_local_state):
        shutil.copy2(src_local_state, os.path.join(AUTOMATION_USER_DATA_DIR, "Local State"))

    for item in LOGIN_STATE_ITEMS:
        src = os.path.join(src_profile, item)
        dst = os.path.join(dst_profile, item)
        if not os.path.exists(src):
            continue
        try:
            if os.path.isdir(src):
                if os.path.exists(dst):
                    shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(src, dst)
            else:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
        except (OSError, shutil.Error) as e:
            print(f"Warning: could not sync '{item}': {e}")
    print("Login/session synced from your real Chrome profile (Profile 12).")


sync_login_state()

options = webdriver.ChromeOptions()
options.binary_location = CHROME_BINARY_LOCATION
options.add_argument(f"--user-data-dir={AUTOMATION_USER_DATA_DIR}")
options.add_argument(f"--profile-directory={PROFILE_NAME}")
# NOTE: Do NOT set --remote-debugging-port=9222 -- on this machine that port is
# permanently held by Lenovo Vantage (msedgewebview2.exe). chromedriver auto-picks
# its own free port, so leave it unset.
options.add_argument("--no-first-run")
options.add_argument("--no-default-browser-check")
options.add_argument("--start-maximized")
options.add_argument("--disable-background-networking")

service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=options)

TARGET_URL = "https://pt-web.tvtc.gov.sa/training/reports/trainee-id-number-filter"

# Which item to pick from the row's actions (three-dots) menu. The menu offers:
#   "عرض السجل التدريبي"  -> training record
#   "عرض الخطة التدريبية" -> training plan
TARGET_REPORT_ITEM = "عرض السجل التدريبي"

# All diplomas live at this one institute; every record row carries its name.
TARGET_INSTITUTE = "معهد السعودي المتخصص العالي للتدريب"

# Download-only mode: capture the report screenshot/PDF and skip the automated
# review (scores/GPA/status). The review code below is kept but gated on this
# flag, so re-enabling it later is a one-line change.
ENABLE_REVIEW = False

# Supported diplomas, keyed by plan number (رقم الخطة). The record row shows the
# program as "<arabic name> (<plan>)", e.g. "إدارة السلامة (911)", so the plan
# number is a unique, language-proof way to pick the right row. The Latin slug is
# only used to name the output folder under student_reports/.
DIPLOMAS = {
    "911":   {"name": "إدارة السلامة", "slug": "safety"},
    "86209": {"name": "إدارة التمريض", "slug": "nursing"},
    "92198": {"name": "الذكاء الاصطناعي", "slug": "ai"},
    "368":   {"name": "التقنية الإدارية تخصص الإدارة المكتبية", "slug": "office_admin_tech"},
    "942":   {"name": "القانون", "slug": "law"},
    "1081":  {"name": "إدارة المستشفيات والخدمات الصحية", "slug": "hospital_admin"},
    "908":   {"name": "الإدارة المكتبية", "slug": "office_admin"},
    "909":   {"name": "إدارة الأعمال", "slug": "business_admin"},
    "498":   {"name": "التقنية الإدارية تخصص إدارة الموارد البشرية", "slug": "hr_tech"},
    "907":   {"name": "الأمن السيبراني", "slug": "cybersecurity"},
}

# Possible header names for the diploma column in the input Excel.
DIPLOMA_COLUMN_CANDIDATES = ["الدبلوم", "رقم الخطة", "البرنامج", "diploma", "plan", "الدبلوم/رقم الخطة"]

_ALEF_VARIANTS = re.compile(r"[أإآ]")
_WHITESPACE = re.compile(r"\s+")
_DIPLOMA_PREFIX = "دبلوم"


def _normalize_diploma_text(text):
    """Fold Arabic spelling variants: unify hamza alef forms (أ/إ/آ -> ا) and
    drop all whitespace, so e.g. "الادارة المكتبية" matches "الإدارة المكتبية"
    and "و الخدمات" matches "والخدمات". Mirrors app/diplomas.py's _normalize()
    -- ported here rather than imported, since scripts/ and app/ are separate
    surfaces (see CLAUDE.md), but the two DIPLOMAS registries should stay in
    sync if either changes.
    """
    return _WHITESPACE.sub("", _ALEF_VARIANTS.sub("ا", text))


def resolve_diploma(value):
    """Turn a diploma cell value into a (plan_number, info) pair.

    The cell may hold the plan number directly ("911", or "إدارة السلامة (911)")
    or an Arabic name -- tolerating hamza/whitespace spelling variants and a
    "دبلوم" prefix (the TLI branch API's diplomName values, e.g. "دبلوم الادارة
    المكتبية" without a hamza, previously failed to resolve at all).
    Returns (plan_number, {"name","slug"}) or (None, None) if unrecognised.
    """
    text = str(value).strip()
    # 1) A plan number appearing anywhere in the cell wins (unambiguous).
    for num in re.findall(r"\d+", text):
        if num in DIPLOMAS:
            return num, DIPLOMAS[num]
    norm = _normalize_diploma_text(text)
    if not norm:
        return None, None
    # 2) A registry name contained in the input (specific names are listed
    #    first in DIPLOMAS, so e.g. 368's longer name is tried before 908's
    #    shorter one -- though the direction of containment here means the
    #    *shorter* name naturally wins when both would otherwise match).
    for num, info in DIPLOMAS.items():
        if info["name"] and _normalize_diploma_text(info["name"]) in norm:
            return num, info
    # 3) The input contained in exactly one registry name -- accepts
    #    shorthands like "إدارة الموارد البشرية" for plan 498; ambiguous
    #    shorthands (matching more than one registry name) stay unresolved.
    candidate = norm
    if candidate.startswith(_DIPLOMA_PREFIX):
        candidate = candidate[len(_DIPLOMA_PREFIX):]
    if candidate:
        matches = [
            (num, info) for num, info in DIPLOMAS.items()
            if candidate in _normalize_diploma_text(info["name"])
        ]
        if len(matches) == 1:
            return matches[0]
    return None, None


def find_diploma_column(df):
    """Return the name of the diploma column in df, or None if absent."""
    for cand in DIPLOMA_COLUMN_CANDIDATES:
        if cand in df.columns:
            return cand
    return None


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Where process_branch_reports() reads its input from: the branch Excel files
# (and branches.json) produced by the TLI-branch diagnostic scripts.
DATA_ROOT = os.path.join(REPO_ROOT, "data")

# Where process_branch_reports() writes to: students_reports/<branch>/<diploma>/
# <level>/ -- deliberately separate from both DATA_ROOT (input) and the flat
# student_reports/ used by process_student_reports(), so the two flows never
# collide on the same folder.
OUTPUT_ROOT = os.path.join(REPO_ROOT, "students_reports")

_ILLEGAL_FOLDER_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_folder_name(name):
    """Strip characters Windows won't allow in a folder/file name."""
    return _ILLEGAL_FOLDER_CHARS.sub("_", str(name)).strip()


def load_branches():
    """Load data/branches.json (list of branch dicts: code/name/guid/...).

    Returns [] if the file doesn't exist yet (run the TLI-branch diagnostic
    scripts first to produce it).
    """
    path = os.path.join(DATA_ROOT, "branches.json")
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve_branch_name(value):
    """Turn a --branch CLI value (a GUID or an exact branch name) into the
    branch's name, which is what the *_students.xlsx filenames are keyed on.
    Returns None if it matches neither a known GUID nor a known name.
    """
    for branch in load_branches():
        if branch.get("guid") == value or branch.get("name") == value:
            return branch["name"]
    return None


driver.get(TARGET_URL)
print("Title:", driver.title)


def ensure_logged_in():
    """Pause for a manual login if the site bounced us to the login page.

    The automation profile persists cookies, so normally you stay logged in
    across runs. But if the profile was never logged in (or the session has
    expired), opening TARGET_URL redirects to a login screen and the search
    input never appears. Instead of racing ahead and failing on every student,
    we detect that the search field is missing, ask you to log in *in the Chrome
    window this script opened*, and wait for you to press ENTER before
    continuing. Because it's a persistent profile, that login sticks for future
    runs -- you only have to do it once.
    """
    while True:
        try:
            WebDriverWait(driver, 12).until(
                EC.presence_of_element_located((By.XPATH, "//input[@name='id_number']"))
            )
            print("Login confirmed: search page is ready.")
            return
        except TimeoutException:
            pass

        print("\n" + "=" * 60)
        print("NOT LOGGED IN -- the site redirected to a login page.")
        print(f"Current URL: {driver.current_url}")
        print("Please log in to the TVTC site IN THE CHROME WINDOW THIS SCRIPT OPENED.")
        print("(Log in there, not in your everyday Chrome -- this is a separate profile.)")
        input("When you can see the reports search page, press ENTER here to continue...")
        driver.get(TARGET_URL)


# Make sure we're authenticated before doing any work.
ensure_logged_in()


def capture_report(student_name, student_id, plan, info, reports_folder, output_format, main_tab):
    """Drive one student's report page to completion and save it into reports_folder.

    Shared by process_student_reports() (flat student_reports/<plan>_<slug>/ layout)
    and process_branch_reports() (nested data/<branch>/<diploma>/<level>/ layout) --
    the two differ only in how reports_folder is computed and where students come
    from, not in how the report itself is captured. Raises NoSuchElementException /
    TimeoutException on failure; the caller is responsible for catching those and
    doing its own error-screenshot handling.
    """
    id_input_field = WebDriverWait(driver, 15).until(
        EC.presence_of_element_located((By.XPATH, "//input[@name='id_number']"))
    )
    id_input_field.clear()
    id_input_field.send_keys(student_id)

    confirm_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable(
            (By.XPATH, "//button[contains(text(), 'موافق')]")
        )
    )
    confirm_button.click()
    print(f"Entered ID and clicked 'موافق' for {student_name}.")

    # Match the record row by institute + plan number. The program
    # cell reads "<name> (<plan>)", e.g. "إدارة السلامة (911)", so the
    # plan number in parentheses uniquely identifies the diploma row.
    correct_row_xpath = (
        f"//tr[.//td[contains(text(), '{TARGET_INSTITUTE}')] and "
        f".//td[contains(text(), '({plan})')]]"
    )
    correct_row_element = WebDriverWait(driver, 15).until(
        EC.visibility_of_element_located((By.XPATH, correct_row_xpath))
    )
    print(f"Found the record row for diploma {plan}.")

    # --- Open the row's actions menu and pick the report ---
    # The actions trigger is a Radix dropdown button (the three dots)
    # in the last cell: <button aria-haspopup="menu" aria-label="الإجراءات">.
    # The table scrolls horizontally, so scroll the button into view
    # (inline: 'center') before clicking. The menu items are
    # <div role="menuitem">, rendered in a portal at the end of <body>.
    actions_btn = correct_row_element.find_element(
        By.XPATH, ".//button[@aria-haspopup='menu']"
    )
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
        actions_btn,
    )
    try:
        actions_btn.click()
    except ElementClickInterceptedException:
        driver.execute_script("arguments[0].click();", actions_btn)
    print("Opened the actions menu.")

    report_item_xpath = (
        f"//*[@role='menuitem'][contains(., '{TARGET_REPORT_ITEM}')]"
    )
    report_item = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, report_item_xpath))
    )
    report_item.click()
    print(f"Clicked '{TARGET_REPORT_ITEM}'.")

    # --- HANDLE THE NEW TAB ---
    WebDriverWait(driver, 5).until(EC.number_of_windows_to_be(2))

    for handle in driver.window_handles:
        if handle != main_tab:
            report_tab = handle
            break
    driver.switch_to.window(report_tab)
    print("Switched to the new report tab.")

    time.sleep(3)
    print("Report page content is loaded.")

    print("Scrolling down the report page...")
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
    time.sleep(1)

    # --- SAVE REPORT (Screenshot or PDF) ---
    if output_format == "pdf":
        # Prepare for PDF generation
        try:
            driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"media": "print"})
            print("Emulating print media type (Print CSS applied).")
        except Exception as e:
            print(f"Warning: Could not set emulation media: {e}")

        # Generate PDF
        print("Generating PDF...")
        report_name = os.path.join(
            reports_folder, f"{student_name}_{student_id}_report.pdf"
        )

        # PDF Print Options
        print_options = {
            "landscape": False,
            "displayHeaderFooter": False,
            "printBackground": True,
            "preferCSSPageSize": True,
            "paperWidth": 8.27,  # A4 width in inches
            "paperHeight": 11.69,  # A4 height in inches
        }

        # Execute the Chrome DevTools command to generate PDF
        result = driver.execute_cdp_cmd("Page.printToPDF", print_options)

        # Write the result to a file
        with open(report_name, "wb") as file:
            file.write(base64.b64decode(result["data"]))

        print(f"Saved report PDF as {report_name}")
    else:
        # Default: Save as screenshot
        report_name = os.path.join(
            reports_folder, f"{student_name}_{student_id}_report.png"
        )
        driver.save_screenshot(report_name)
        print(f"Saved report screenshot as {report_name}")

    # NOTE: the caller is responsible for closing the report tab, switching back
    # to main_tab, and navigating back to TARGET_URL -- deliberately left out of
    # this helper so ENABLE_REVIEW's DOM scrape (which needs the report tab still
    # open) can run in between, if the caller wants it.
    return report_name


def process_student_reports(excel_files, output_format="screenshot"):
    """
    Process student reports from multiple Excel files.

    Args:
        excel_files (list): List of Excel file paths to process
        output_format (str): Either "screenshot" or "pdf"
    """
    # Review rows are only collected when ENABLE_REVIEW is on (download-only skips it).
    review_summary_rows, review_detail_rows = [], []
    expected_subjects = rr.load_expected_subjects() if ENABLE_REVIEW else None
    os.makedirs("student_reports", exist_ok=True)

    for excel_file in excel_files:
        level = None  # per-row level isn't tracked in download mode

        print(f"\n{'='*60}")
        print(f"Processing Excel file: {excel_file}")
        print(f"Output format: {output_format}")
        print(f"{'='*60}\n")

        try:
            df = pd.read_excel(excel_file)
            print("Data loaded from Excel sheet.")

            # The diploma column tells us which record row to open per student.
            diploma_col = find_diploma_column(df)
            if diploma_col:
                print(f"Using diploma column: '{diploma_col}'")
            else:
                print("WARNING: no diploma column found "
                      f"(looked for {DIPLOMA_COLUMN_CANDIDATES}); rows will be skipped.")

            for _, row in df.iterrows():
                student_name = student_id = None
                reports_folder = "student_reports"
                try:
                    main_tab = driver.current_window_handle

                    student_name = row["اسم الطالب"]
                    student_id = str(int(row["هوية الطالب"]))

                    # --- Which diploma does this student belong to? ---
                    diploma_value = row[diploma_col] if diploma_col else None
                    plan, info = resolve_diploma(diploma_value)
                    if not plan:
                        print(f"\nSkipping {student_name} ({student_id}): "
                              f"unrecognised diploma '{diploma_value}'.")
                        continue

                    reports_folder = os.path.join("student_reports", f"{plan}_{info['slug']}")
                    os.makedirs(reports_folder, exist_ok=True)

                    print(f"\nProcessing student: {student_name} | ID: {student_id} "
                          f"| Diploma: {info['name']} ({plan})")

                    capture_report(
                        student_name, student_id, plan, info,
                        reports_folder, output_format, main_tab,
                    )

                    # --- Optional automated review (skipped in download-only mode) ---
                    if ENABLE_REVIEW:
                        try:
                            report_data = rr.scrape_report_dom(
                                driver, student_id=student_id, name=student_name
                            )
                            flags = rr.evaluate_report(report_data, level, expected_subjects)
                            s_rows, d_rows = rr.build_rows(report_data, level, flags)
                            review_summary_rows.extend(s_rows)
                            review_detail_rows.extend(d_rows)
                            if flags:
                                print("  Review flags: " + " | ".join(f.message for f in flags))
                            else:
                                print("  Review: OK (no flags).")
                        except Exception as review_err:  # pylint: disable=broad-except
                            print(f"  Warning: review extraction failed: {review_err}")

                    driver.close()

                    driver.switch_to.window(main_tab)
                    print("Closed report tab and switched back to the main page.")

                    print("Returning to search page for the next student...")
                    driver.get(TARGET_URL)

                except (NoSuchElementException, TimeoutException) as e:
                    label = f"{student_name}_{student_id}" if student_id else "unknown"
                    print(f"Could not process report for {student_name}. Error: {e}")
                    # If we got stuck on the report tab, return to the search tab.
                    try:
                        if driver.current_window_handle != main_tab:
                            driver.close()
                            driver.switch_to.window(main_tab)
                    except Exception:  # pylint: disable=broad-except
                        pass
                    driver.save_screenshot(
                        os.path.join(reports_folder, f"ERROR_{label}.png")
                    )
                    # Record the "not registered / no matching diploma" case if reviewing.
                    if ENABLE_REVIEW:
                        s_rows, d_rows = rr.build_error_row(
                            student_id, student_name, level, source="dom"
                        )
                        review_summary_rows.extend(s_rows)
                        review_detail_rows.extend(d_rows)
                    print("  Flagged: not registered / no matching diploma record.")
                    print("Refreshing page to continue with the next student...")
                    driver.get(TARGET_URL)

        except (NoSuchElementException, TimeoutException) as e:
            print(f"A critical error occurred while processing {excel_file}: {e}")
            driver.save_screenshot(os.path.join("student_reports", "main_error.png"))

    # --- Write the review workbook (only when the review actually ran) ---
    if ENABLE_REVIEW and (review_summary_rows or review_detail_rows):
        rr.write_summary(review_summary_rows, review_detail_rows)


# Columns expected in the branch Excel files (produced by the TLI-branch
# diagnostic scripts under diagnostics/), matching the TLI API's own JSON keys.
BRANCH_EXCEL_COLUMNS = {
    "name": "studentName",
    "id": "nationalId",
    "diploma": "diplomName",
    "level": "levelName",
    "branch": "branch",
}


def process_branch_reports(excel_files=None, output_format="screenshot",
                            branch=None, student_id=None):
    """
    Like process_student_reports(), but sourced from the branch Excel files
    under DATA_ROOT (data/) -- studentName/nationalId/diplomName/levelName/
    branch columns -- and saved into a nested OUTPUT_ROOT/<branch>/<diploma>/
    <level>/ layout (students_reports/, not the flat student_reports/<plan>_
    <slug>/ used by process_student_reports()).

    Skips any student whose report file already exists on disk -- collecting a
    report is slow (drives the real site per student), so re-runs only need to
    pick up where a previous run left off, using DATA_ROOT (source) and
    OUTPUT_ROOT (already-collected reports) to figure out what's left to do.

    Args:
        excel_files (list[str] | None): Branch Excel files to process. Defaults
            to every "*_students.xlsx" file found directly under DATA_ROOT,
            or just one file if `branch` is given.
        output_format (str): Either "screenshot" or "pdf".
        branch (str | None): A branch GUID or exact branch name (see
            data/branches.json) to restrict processing to that one branch.
        student_id (str | None): A national ID to restrict processing to that
            one student (searched for within whichever branch file(s) apply).
    """
    if excel_files is None:
        if branch:
            branch_name = resolve_branch_name(branch)
            if not branch_name:
                print(f"Could not resolve branch '{branch}' to a known GUID or name "
                      f"in data/branches.json.")
                return
            excel_files = [os.path.join(DATA_ROOT, f"{branch_name}_students.xlsx")]
            if not os.path.exists(excel_files[0]):
                print(f"No students Excel found for branch '{branch_name}' "
                      f"at {excel_files[0]}.")
                return
        else:
            excel_files = sorted(glob.glob(os.path.join(DATA_ROOT, "*_students.xlsx")))
        if not excel_files:
            print(f"No '*_students.xlsx' files found under {DATA_ROOT}.")
            return

    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    report_ext = "pdf" if output_format == "pdf" else "png"

    for excel_file in excel_files:
        print(f"\n{'='*60}")
        print(f"Processing branch Excel file: {excel_file}")
        print(f"Output format: {output_format}")
        print(f"{'='*60}\n")

        try:
            df = pd.read_excel(excel_file)
            print("Data loaded from Excel sheet.")

            missing = [c for c in BRANCH_EXCEL_COLUMNS.values() if c not in df.columns]
            if missing:
                print(f"WARNING: {excel_file} is missing columns {missing}; skipping file.")
                continue

            if student_id:
                id_col = BRANCH_EXCEL_COLUMNS["id"]
                df = df[df[id_col].astype(str).str.strip() == str(student_id).strip()]
                if df.empty:
                    print(f"  (student {student_id} not found in this file, skipping)")
                    continue

            for _, row in df.iterrows():
                student_name = student_id_val = None
                reports_folder = OUTPUT_ROOT
                try:
                    main_tab = driver.current_window_handle

                    student_name = row[BRANCH_EXCEL_COLUMNS["name"]]
                    student_id_val = str(row[BRANCH_EXCEL_COLUMNS["id"]]).strip()
                    branch_value = row[BRANCH_EXCEL_COLUMNS["branch"]]
                    level_value = row[BRANCH_EXCEL_COLUMNS["level"]]
                    diploma_value = row[BRANCH_EXCEL_COLUMNS["diploma"]]

                    # --- Which diploma does this student belong to? ---
                    # Still need to resolve to a plan number (رقم الخطة) -- the
                    # actual TVTC record row is matched on that, same as
                    # process_student_reports() -- the branch/diploma/level
                    # folder naming below is separate from this lookup.
                    plan, info = resolve_diploma(diploma_value)
                    if not plan:
                        print(f"\nSkipping {student_name} ({student_id_val}): "
                              f"unrecognised diploma '{diploma_value}'.")
                        continue

                    reports_folder = os.path.join(
                        OUTPUT_ROOT,
                        sanitize_folder_name(branch_value),
                        sanitize_folder_name(info["name"]),
                        sanitize_folder_name(level_value),
                    )

                    # --- Skip if this report was already collected on a previous run ---
                    expected_path = os.path.join(
                        reports_folder,
                        f"{student_name}_{student_id_val}_report.{report_ext}",
                    )
                    if os.path.exists(expected_path):
                        print(f"Already collected: {student_name} ({student_id_val}) "
                              f"-> {expected_path}; skipping.")
                        continue

                    os.makedirs(reports_folder, exist_ok=True)

                    print(f"\nProcessing student: {student_name} | ID: {student_id_val} "
                          f"| Branch: {branch_value} | Diploma: {info['name']} ({plan}) "
                          f"| Level: {level_value}")

                    capture_report(
                        student_name, student_id_val, plan, info,
                        reports_folder, output_format, main_tab,
                    )

                    driver.close()
                    driver.switch_to.window(main_tab)
                    print("Closed report tab and switched back to the main page.")

                    print("Returning to search page for the next student...")
                    driver.get(TARGET_URL)

                except (NoSuchElementException, TimeoutException) as e:
                    label = f"{student_name}_{student_id_val}" if student_id_val else "unknown"
                    print(f"Could not process report for {student_name}. Error: {e}")
                    try:
                        if driver.current_window_handle != main_tab:
                            driver.close()
                            driver.switch_to.window(main_tab)
                    except Exception:  # pylint: disable=broad-except
                        pass
                    driver.save_screenshot(
                        os.path.join(reports_folder, f"ERROR_{label}.png")
                    )
                    print("  Flagged: not registered / no matching diploma record.")
                    print("Refreshing page to continue with the next student...")
                    driver.get(TARGET_URL)

        except (NoSuchElementException, TimeoutException) as e:
            print(f"A critical error occurred while processing {excel_file}: {e}")
            driver.save_screenshot(os.path.join(OUTPUT_ROOT, "main_error.png"))


# List of Excel files for the legacy flat-file flow (process_student_reports()).
# Each file must have columns:
#   الدبلوم (or رقم الخطة / البرنامج) -> diploma: plan number or name (see DIPLOMAS)
#   اسم الطالب                        -> student name
#   هوية الطالب                       -> student national ID
# Different diplomas may be mixed in the same file; reports are saved under
# student_reports/<plan>_<slug>/ (e.g. student_reports/911_safety/).
# Not used by default anymore -- pass --legacy to run this flow instead of the
# branch-based one below.
LEGACY_EXCEL_FILES = [
    r"E:\ML\code\projects\selenium\files\safety_diploma\level1.xlsx",
    r"E:\ML\code\projects\selenium\files\safety_diploma\level2.xlsx",
    r"E:\ML\code\projects\selenium\files\safety_diploma\level3.xlsx",
    r"E:\ML\code\projects\selenium\files\safety_diploma\level4.xlsx",
    r"E:\ML\code\projects\selenium\files\safety_diploma\level5.xlsx",
    r"E:\ML\code\projects\selenium\files\safety_diploma\level6.xlsx",
    r"E:\ML\code\projects\selenium\files\safety_diploma\level7.xlsx",
    r"E:\ML\code\projects\selenium\files\safety_diploma\level8.xlsx",
]


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate TVTC training-record reports from the data/*_students.xlsx "
                     "branch files, saving into students_reports/<branch>/<diploma>/<level>/."
    )
    parser.add_argument(
        "--branch", default=None,
        help="Restrict to one branch: its GUID or exact name from data/branches.json "
             "(e.g. --branch 5407eb67-52a7-4ede-bd68-77e5fab52ed3).",
    )
    parser.add_argument(
        "--student", default=None,
        help="Restrict to one student's report by national ID (nationalId).",
    )
    parser.add_argument(
        "--format", choices=["screenshot", "pdf"], default="screenshot",
        help="Output format (default: screenshot).",
    )
    parser.add_argument(
        "--legacy", action="store_true",
        help="Run the old flat-file flow (LEGACY_EXCEL_FILES -> student_reports/<plan>_<slug>/) "
             "instead of the branch-based one.",
    )
    return parser.parse_args()


# --- Main Execution ---
if __name__ == "__main__":
    args = parse_args()

    if args.legacy:
        process_student_reports(LEGACY_EXCEL_FILES, output_format=args.format)
    else:
        process_branch_reports(
            output_format=args.format, branch=args.branch, student_id=args.student,
        )

    print("\nScript finished.")
    time.sleep(5)
    driver.quit()
