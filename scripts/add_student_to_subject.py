# pylint: disable=anomalous-backslash-in-string
# -*- coding: utf-8 -*-
"""
add_student_to_subject.py -- bulk-add students to a class (شعبة) on the TVTC site.

Browser setup mirrors student_report.py: it drives Google Chrome through a
dedicated automation user-data-dir (Chrome 136+ refuses to automate the default
profile), seeded once from the real profile so the existing TVTC login carries
over.
"""
import os
import time
import subprocess
import shutil
import pandas as pd

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    StaleElementReferenceException,
    InvalidElementStateException,
    ElementNotInteractableException,
    ElementClickInterceptedException,
)

# --- 1. GLOBAL BROWSER SETTINGS (Chrome, same approach as student_report.py) ---
REAL_USER_DATA_DIR = r"C:\Users\ebrah\AppData\Local\Google\Chrome\User Data"
PROFILE_NAME = "Profile 12"
CHROME_BINARY_LOCATION = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
# Dedicated automation profile at the REPO ROOT (parent of scripts/), shared
# with student_report.py and the API.
AUTOMATION_USER_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "chrome_automation_profile",
)
STUDENT_ID_COLUMN_NAME = "هوية الطالب"
# ----------------------------------------------------


def kill_chrome_and_wait(timeout=15):
    """Force-kill every Chrome process and wait until the profile lock is released.

    A leftover Chrome process keeps the user-data-dir locked, which makes Selenium
    fail with 'DevToolsActivePort file doesn't exist'. So we poll until no
    chrome.exe remains (or we hit the timeout) instead of sleeping a fixed time.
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


def ensure_automation_profile():
    """One-time copy of the real Chrome profile into the dedicated automation dir.

    Chrome 136+ blocks automating the default user-data-dir, so we must use our
    own. Seeding it from the real profile carries over the existing login/cookies.
    The large cache folders are skipped to keep the copy fast and avoid locked files.
    """
    dest_profile = os.path.join(AUTOMATION_USER_DATA_DIR, PROFILE_NAME)
    if os.path.exists(dest_profile):
        return  # already seeded (possibly by a previous run of either script)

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


def setup_driver():
    """
    Kill leftover Chrome, ensure the dedicated automation profile exists, and
    return a Selenium Chrome driver -- the same setup student_report.py uses.
    """
    reports_folder = "student_reports"
    if not os.path.exists(reports_folder):
        os.makedirs(reports_folder)
        print(f"Created directory: {reports_folder}")

    kill_chrome_and_wait()
    ensure_automation_profile()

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
    return driver


def _first_visible(driver, xpath, timeout=15, require_enabled=True):
    """Return the first VISIBLE (and, by default, ENABLED) element matching xpath.
    Unlike EC.visibility_of_element_located -- which only checks the FIRST match
    and times out if that one happens to be hidden -- this scans all matches and
    returns the first usable one. Requiring enabled skips disabled/decorative
    inputs that share the search box's component class. Raises TimeoutException
    if none appear.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        for el in driver.find_elements(By.XPATH, xpath):
            try:
                if el.is_displayed() and (not require_enabled or el.is_enabled()):
                    return el
            except StaleElementReferenceException:
                continue
        time.sleep(0.3)
    raise TimeoutException(f"No visible element matched: {xpath}")


def _type_search(driver, el, text):
    """Put `text` into the search input reliably.

    Tries normal Selenium interaction first; if the element rejects it (a
    controlled React input can raise 'invalid element state' on clear/send_keys),
    falls back to setting the value through the native setter and firing
    input/change events so React updates its state and filters the results.
    """
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
    try:
        el.click()
        el.clear()
        el.send_keys(text)
    except (InvalidElementStateException, ElementNotInteractableException):
        pass  # fall through to the JS path below
    if el.get_attribute("value") != text:
        driver.execute_script(
            "const el=arguments[0], v=arguments[1];"
            "const proto=window.HTMLInputElement.prototype;"
            "const setter=Object.getOwnPropertyDescriptor(proto,'value').set;"
            "el.focus();"
            "setter.call(el, v);"
            "el.dispatchEvent(new Event('input',{bubbles:true}));"
            "el.dispatchEvent(new Event('change',{bubbles:true}));",
            el, text,
        )


def add_students_to_class(driver, file_name, diploma_id, class_id):
    """
    Loops through an Excel file and adds students to a specific class page.
    - Loads the page ONCE.
    - On success: Clicks "Add", waits for success, PAUSES, clicks "Add Another",
      waits for search bar, then types the next ID.
    - On failure: Reloads the page to reset.
    """

    target_url = f"https://pt-web.tvtc.gov.sa/training/training-divisions/trainees/view/diploma/{diploma_id}/class/{class_id}/add-trainees"

    # --- Define XPaths here for easy reuse ---
    # The search box has a stable id (confirmed via diag_add.py):
    #   <input id="search" placeholder="بحث" type="text">
    # (The earlier utility-class selector was wrong -- it also matched the hidden
    # id="classId" field, which isn't interactable -> "invalid element state".)
    search_input_xpath = "//input[@id='search']"
    # The results table's last column is a select checkbox (a role="checkbox"
    # button, aria-label="Select row"); ticking it enables the single Add button.
    #
    # NOTE: the exact-text match //button[normalize-space(.)='إضافة'] did NOT match
    # at runtime (the label is wrapped in nested markup / has stray chars), so we
    # locate the Add button structurally -- the confirmed path is
    # .../section/form/div[3]/button[1] -- with a looser contains() text fallback.
    # _first_visible() returns the first displayed match.
    final_add_button_xpath = (
        "//section/form/div[3]/button[1]"
        " | //form//button[contains(normalize-space(.), 'إضافة')]"
    )

    # ----------------------------------------

    try:
        df = pd.read_excel(file_name)
        print(f"Data loaded from {file_name}.")

        student_id = "UNKNOWN"  # Initialize student_id here

        # --- 1. Navigate ONCE before the loop ---
        print(f"\nNavigating to 'Add Trainee' page for class {class_id}...")
        driver.get(target_url)
        try:
            # Wait for the search input to be ready before starting
            _first_visible(driver, search_input_xpath, 15)
            print("Page loaded. Starting student processing...")
        except TimeoutException:
            print("Page did not load correctly. Aborting task for this class.")
            # Save a screenshot so we can see WHY the search box wasn't found
            # (e.g. the absolute search_input_xpath no longer matches the page).
            driver.save_screenshot(
                f"student_reports/error_noload_class_{class_id}.png"
            )
            print(f"Saved screenshot to student_reports/error_noload_class_{class_id}.png")
            return  # Exit the function for this task
        # ----------------------------------------

        for index, row in df.iterrows():
            try:
                student_id = str(row[STUDENT_ID_COLUMN_NAME])
                print(f"--- Processing student ID: {student_id} ---")

                # 2. Type Student ID into search
                search_input = _first_visible(driver, search_input_xpath, 10)
                _type_search(driver, search_input, student_id)
                print(f"Typed '{student_id}' into the search box.")
                time.sleep(4)

                # 3. Find THIS student's result row (matched by its ID cell) and
                #    the select checkbox in its last column (a role="checkbox" button).
                row_checkbox_xpath = (
                    f"//tr[.//td[normalize-space(.)='{student_id}']]"
                    "//button[@role='checkbox' and @aria-label='Select row']"
                )
                row_checkbox = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, row_checkbox_xpath))
                )

                # 4. Select the student by clicking the row checkbox. A REAL mouse
                #    click via ActionChains fires the Radix handler that updates the
                #    table's row-selection state (which enables the Add button); a
                #    JS .click() can flip the visual state WITHOUT enabling Add.
                driver.execute_script(
                    "arguments[0].scrollIntoView({block:'center'});", row_checkbox
                )
                try:
                    ActionChains(driver).move_to_element(row_checkbox).click().perform()
                except (ElementClickInterceptedException, ElementNotInteractableException):
                    row_checkbox.click()
                # Confirm the selection registered (aria-checked flips to "true");
                # re-find each poll so a React re-render can't make it stale.
                try:
                    WebDriverWait(driver, 5).until(
                        lambda d: d.find_element(
                            By.XPATH, row_checkbox_xpath
                        ).get_attribute("aria-checked") == "true"
                    )
                    print(f"Ticked the checkbox for {student_id} (aria-checked=true).")
                except TimeoutException:
                    print(f"WARNING: checkbox did NOT register as checked for {student_id}.")
                time.sleep(0.5)

                # 5. Click the 'إضافة' (Add) button to add the selected student.
                #    Find it even if disabled so we can report WHY instead of just
                #    timing out: a disabled button means the selection didn't take.
                final_add_button = _first_visible(
                    driver, final_add_button_xpath, 10, require_enabled=False
                )
                if not final_add_button.is_enabled():
                    print("  'إضافة' is DISABLED after selecting -> row selection "
                          "didn't register in the form. Skipping this student.")
                    raise TimeoutException("Add button disabled after selecting the row")
                driver.execute_script(
                    "arguments[0].scrollIntoView({block:'center'});", final_add_button
                )
                try:
                    final_add_button.click()
                except (ElementClickInterceptedException, ElementNotInteractableException):
                    driver.execute_script("arguments[0].click();", final_add_button)
                print("Clicked 'إضافة' to add the student.")

                # 6. Wait for confirmation (page changes)
                print("Waiting for add confirmation...")
                WebDriverWait(driver, 10).until(EC.staleness_of(final_add_button))
                print(f"Successfully added student ID: {student_id}.")

                # --- *** NEW FIX HERE *** ---
                # Add a pause to let the "Success" page/pop-up
                # fully load and fade before we look for the next button.
                print("Pausing 2 seconds for success page animations...")
                time.sleep(2)
                # --- *** END OF FIX *** ---

                # 7. Click the 'Add' button AGAIN (it's now 'Add Another Student')
                try:
                    print("Waiting for 'Add Another Student' button...")
                    # We re-find the button (it's a new element, but same XPath)
                    add_another_button = WebDriverWait(driver, 10).until(
                        EC.element_to_be_clickable(
                            (
                                By.XPATH,
                                '//*[@id="root"]/div[1]/main/div/div[2]/div[2]/div[1]/div[2]/button',
                            )
                        )
                    )
                    add_another_button.click()
                    print("Clicked 'Add Another Student' button.")

                    # 8. Wait for the search bar to be visible again
                    print("Waiting for search page to load...")
                    _first_visible(driver, search_input_xpath, 15)
                    print("Search page loaded. Ready for next student.")
                    time.sleep(1)  # Small pause for UI to settle

                except Exception as e:
                    # This is a fallback in case the "Add Another" button fails
                    print(
                        f"Error after adding {student_id}: Could not find 'Add Another' button."
                    )
                    print(f"Reloading page to recover... (Error: {e})")
                    driver.get(target_url)
                    _first_visible(driver, search_input_xpath, 15)

            except (TimeoutException, NoSuchElementException,
                    InvalidElementStateException, ElementNotInteractableException) as e:
                # This 'except' block catches search/interaction failures (step 2-4)
                print(f"\n--- SKIPPING ID {student_id} ---")
                print(
                    f"Could not process student. They may be already added or not found."
                )
                print(f"(Error: {type(e).__name__})")
                driver.save_screenshot(f"student_reports/error_skip_{student_id}.png")

                # --- RELOAD THE PAGE on error to reset ---
                print("Reloading page to recover from error...")
                driver.get(target_url)
                try:
                    # Wait for the page to be ready again
                    _first_visible(driver, search_input_xpath, 15)
                    print("Page reloaded. Continuing to next student.")
                except TimeoutException:
                    print("Page failed to reload. Aborting task for this class.")
                    return  # Exit the function, something is wrong

                continue  # This moves to the next student in the 'for' loop

    except Exception as e:
        print(f"\n--- A CRITICAL ERROR OCCURRED ---")
        print(f"Error details: {e}")
        student_id_to_print = student_id if "student_id" in locals() else "UNKNOWN"
        print(f"An error occurred while processing student ID: {student_id_to_print}")
        driver.save_screenshot("student_reports/main_error.png")
        print("Saved screenshot to 'student_reports/main_error.png'")


# --- 2. DEFINE ALL YOUR TASKS HERE ---
# Add as many dictionaries to this list as you need.
diploma_nursing = "556471"
diploma_law = "541408"
diploma_hr = "460814"
diploma_safety = "541413"
# diploma_nursing = ""
TASKS_TO_RUN = [
    # ---------------------------------------------------------
    # Level 1 (المستوي الأ,ل)
    # ---------------------------------------------------------
    {
        "file": "files\safety_diploma\level1.xlsx",
        "diploma": diploma_safety,
        "class": "688869",  #  مقدمة في السلامة والصحة المهنية 
    },
    {
        "file": "files\safety_diploma\level1.xlsx",
        "diploma": diploma_safety,
        "class": "688956", #مقدمة تطبيقات الحاسب 
    },
    {
        "file": "files\safety_diploma\level1.xlsx",
        "diploma": diploma_safety,
        "class": "688989",  # لغة إنجليزية (1) 
    },
    # ---------------------------------------------------------
    # Level 2 (المستوي الثاني)
    # ---------------------------------------------------------
    {
        "file": "files\safety_diploma\level2-s1.xlsx",
        "diploma": diploma_safety,
        "class": "689262",  #   تشريعات السلامة والصحة المهنية 
    },
    {
        "file": "files\safety_diploma\level2-s1.xlsx",
        "diploma": diploma_safety,
        "class": "689277", #مقدمة في أنظمة و لوائح السلامة 
    },
    {
        "file": "files\safety_diploma\level2-s1.xlsx",
        "diploma": diploma_safety,
        "class": "689289",  # التوجيه المهني والتميز 
    },
    {
        "file": "files\safety_diploma\level2-s1.xlsx",
        "diploma": diploma_safety,
        "class": "689307",  # الرياضيات 
    },
    {
        "file": "files\safety_diploma\level2-s2.xlsx",
        "diploma": diploma_safety,
        "class": "689268",  #   تشريعات السلامة والصحة المهنية 
    },
    {
        "file": "files\safety_diploma\level2-s2.xlsx",
        "diploma": diploma_safety,
        "class": "689286", #مقدمة في أنظمة و لوائح السلامة 
    },
    {
        "file": "files\safety_diploma\level2-s2.xlsx",
        "diploma": diploma_safety,
        "class": "689301",  # التوجيه المهني والتميز 
    },
    {
        "file": "files\safety_diploma\level2-s2.xlsx",
        "diploma": diploma_safety,
        "class": "689337",  # الرياضيات 
    },
    # ---------------------------------------------------------
    # Level 3 (المستوي الثالث)
    # ---------------------------------------------------------
    {
        "file": "files\safety_diploma\level3.xlsx",
        "diploma": diploma_safety,
        "class": "689367",  # تطبيقات الحاسب المتقدمة 
    },
    {
        "file": "files\safety_diploma\level3.xlsx",
        "diploma": diploma_safety,
        "class": "689337",  # متطلبات السلامة في المنشآت 
    },
    {
        "file": "files\safety_diploma\level3.xlsx",
        "diploma": diploma_safety,
        "class": "689388",  # نظام إدارة السلامة والصحة المهنية 
    },
    # ,
    # {
    #     "file": "files\safety_diploma\level5.xlsx",
    #     "diploma": diploma_safety,
    #     "class": "648625",  # الدراسات الإسلامية

    # }
]
# -------------------------------------------------

# --- *** MAIN SCRIPT EXECUTION *** ---
if __name__ == "__main__":
    driver = None
    try:
        # Step 1: Set up the browser ONCE
        driver = setup_driver()

        # Step 2: Loop through all tasks and call the function
        print(f"Found {len(TASKS_TO_RUN)} tasks to run.")
        for i, task in enumerate(TASKS_TO_RUN):
            print(f"\n--- STARTING TASK {i + 1} OF {len(TASKS_TO_RUN)} ---")
            print(f"  File: {task['file']}")
            print(f"  Diploma: {task['diploma']}")
            print(f"  Class: {task['class']}")
            print("-----------------------------")

            add_students_to_class(
                driver=driver,
                file_name=task["file"],
                diploma_id=task["diploma"],
                class_id=task["class"],
            )

            print(f"--- FINISHED TASK {i + 1} ---")

    except Exception as e:
        print(f"A critical error occurred in the main script: {e}")

    finally:
        # Step 3: Ensure the browser closes ONCE at the very end
        if driver:
            print("\nAll tasks finished. Closing browser in 5 seconds...")
            time.sleep(5)
            driver.quit()
        else:
            print("\nScript finished (Driver was not initialized).")
