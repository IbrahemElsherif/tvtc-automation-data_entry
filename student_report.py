# pylint: disable=anomalous-backslash-in-string
"""
This script automates the process of generating student reports by interacting with a web application.
It uses Selenium WebDriver to navigate the web interface, input student data, and capture screenshots or PDFs of reports.
"""

# pylint: disable=import-error
import os
import re
import time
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

# Dedicated automation profile (lives next to this script, outside Chrome's default dir).
AUTOMATION_USER_DATA_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "chrome_automation_profile"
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


def process_student_reports(excel_files, output_format="screenshot"):
    """
    Process student reports from multiple Excel files.

    Args:
        excel_files (list): List of Excel file paths to process
        output_format (str): Either "screenshot" or "pdf"
    """
    # Accumulate the automated-review rows across all Excel files, then write one
    # workbook at the end (see report_review.write_summary).
    review_summary_rows, review_detail_rows = [], []
    expected_subjects = rr.load_expected_subjects()

    for excel_file in excel_files:
        # Extract folder name from the Excel file name
        # e.g., "files\safety_diploma\level5.xlsx" -> "level5"
        folder_name = os.path.splitext(os.path.basename(excel_file))[0]
        # The level number drives the expected-subjects check (e.g. "level1" -> 1).
        level_match = re.search(r"(\d+)", folder_name)
        level = int(level_match.group(1)) if level_match else None

        # Create a directory for reports if it doesn't exist
        REPORTS_FOLDER = f"student_reports\\{folder_name}"
        if not os.path.exists(REPORTS_FOLDER):
            os.makedirs(REPORTS_FOLDER)
            print(f"\nCreated directory: {REPORTS_FOLDER}")

        print(f"\n{'='*60}")
        print(f"Processing Excel file: {excel_file}")
        print(f"Output format: {output_format}")
        print(f"Reports will be saved to: {REPORTS_FOLDER}")
        print(f"{'='*60}\n")

        try:
            df = pd.read_excel(excel_file)
            print("Data loaded from Excel sheet.")

            for _, row in df.iterrows():
                try:
                    main_tab = driver.current_window_handle

                    student_name = row["اسم الطالب"]
                    student_id = str(int(row["هوية الطالب"]))

                    print(f"\nProcessing student: {student_name} with ID: {student_id}")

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

                    target_institute = "معهد السعودي المتخصص العالي للتدريب"
                    target_program = "إدارة السلامة"
                    target_type = "دبلوم"

                    print(
                        f"Searching for row with Institute: '{target_institute}' AND Program: '{target_program}'..."
                    )

                    correct_row_xpath = (
                        f"//tr[.//td[contains(text(), '{target_institute}')] and "
                        f".//td[contains(text(), '{target_program}')] and "
                        f".//td[contains(text(), '{target_type}')]]"
                    )
                    correct_row_element = WebDriverWait(driver, 15).until(
                        EC.visibility_of_element_located((By.XPATH, correct_row_xpath))
                    )
                    print(f"Found the correct row for {student_name}.")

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
                            REPORTS_FOLDER, f"{student_name}_{student_id}_report.pdf"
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
                            REPORTS_FOLDER, f"{student_name}_{student_id}_report.png"
                        )
                        driver.save_screenshot(report_name)
                        print(f"Saved report screenshot as {report_name}")

                    # --- Automated review: extract the report data from the live
                    # page (accurate, no OCR) and check it against the criteria. ---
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
                    print(f"Could not process report for {student_name}. Error: {e}")
                    driver.save_screenshot(
                        os.path.join(REPORTS_FOLDER, f"ERROR_{student_name}_{student_id}.png")
                    )
                    # Flag the student in the review summary so a "not registered"
                    # case (no إدارة السلامة record) is visible, not silently skipped.
                    s_rows, d_rows = rr.build_error_row(
                        student_id, student_name, level, source="dom"
                    )
                    review_summary_rows.extend(s_rows)
                    review_detail_rows.extend(d_rows)
                    print("  Review: flagged as not registered / no training record.")
                    print("Refreshing page to continue with the next student...")
                    driver.get(TARGET_URL)

        except (NoSuchElementException, TimeoutException) as e:
            print(f"A critical error occurred while processing {excel_file}: {e}")
            driver.save_screenshot(os.path.join(REPORTS_FOLDER, "main_error.png"))

    # --- Write the combined automated-review workbook for this run ---
    if review_summary_rows or review_detail_rows:
        rr.write_summary(review_summary_rows, review_detail_rows)
    else:
        print("\nNo review rows collected (nothing to summarise).")


# --- Main Execution ---
if __name__ == "__main__":
    # List of Excel files to process
    excel_files_list = [
        # r"test.xlsx",
        r"files\safety_diploma\level1.xlsx",
        r"files\safety_diploma\level2.xlsx",
        r"files\safety_diploma\level3.xlsx",
        r"files\safety_diploma\level4.xlsx",
        r"files\safety_diploma\level5.xlsx",
        r"files\safety_diploma\level6.xlsx",
        r"files\safety_diploma\level7.xlsx",
        r"files\safety_diploma\level8.xlsx",
    ]

    # Choose output format: "screenshot" or "pdf"
    output_format_choice = "screenshot"  # Change to "pdf" to generate PDFs instead

    process_student_reports(excel_files_list, output_format=output_format_choice)

    print("\nScript finished.")
    time.sleep(5)
    driver.quit()
