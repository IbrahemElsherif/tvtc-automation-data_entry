# -*- coding: utf-8 -*-
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import time
import subprocess
import pandas as pd
import os

# --- 1. GLOBAL BROWSER SETTINGS ---
USER_DATA_DIR = r"C:\Users\ebrah\AppData\Local\BraveSoftware\Brave-Browser\User Data"
PROFILE_NAME = "Profile 6"
BRAVE_BINARY_LOCATION = (
    r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
)
STUDENT_ID_COLUMN_NAME = "هوية الطالب"
# ----------------------------------------------------


def setup_driver():
    """
    Kills old processes, sets up the Brave browser profile,
    and returns the Selenium driver object.
    (This function is unchanged)
    """
    reports_folder = "student_reports"
    if not os.path.exists(reports_folder):
        os.makedirs(reports_folder)
        print(f"Created directory: {reports_folder}")

    print("Closing all existing Brave browser processes...")
    try:
        subprocess.run(["taskkill", "/f", "/im", "brave.exe"], check=True)
        print("Brave browser processes terminated successfully.")
    except subprocess.CalledProcessError as e:
        print(f"No Brave processes were found or an error occurred: {e}")
    except FileNotFoundError:
        print("taskkill command not found. This script may only work on Windows.")
    time.sleep(2)

    options = webdriver.ChromeOptions()
    options.binary_location = BRAVE_BINARY_LOCATION
    options.add_argument(f"user-data-dir={USER_DATA_DIR}")
    options.add_argument(f"profile-directory={PROFILE_NAME}")

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    return driver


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
    search_input_xpath = (
        "/html/body/div/div[1]/main/div/div[2]/form/div[2]/div[1]/div[1]/div[1]/input"
    )
    student_row_button_xpath = '//*[@id="root"]/div[1]/main/div/div[2]/form/div[2]/div[2]/div/table/tbody/tr/td[4]/div/button'
    final_add_button_xpath = (
        '//*[@id="root"]/div[1]/main/div/div[2]/form/div[3]/button[1]'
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
            WebDriverWait(driver, 15).until(
                EC.visibility_of_element_located((By.XPATH, search_input_xpath))
            )
            print("Page loaded. Starting student processing...")
        except TimeoutException:
            print("Page did not load correctly. Aborting task for this class.")
            return  # Exit the function for this task
        # ----------------------------------------

        for index, row in df.iterrows():
            try:
                student_id = str(row[STUDENT_ID_COLUMN_NAME])
                print(f"--- Processing student ID: {student_id} ---")

                # 2. Type Student ID into search
                search_input = WebDriverWait(driver, 10).until(
                    EC.visibility_of_element_located((By.XPATH, search_input_xpath))
                )
                search_input.clear()
                search_input.send_keys(student_id)
                print(f"Typed '{student_id}' into the search box.")
                time.sleep(4)

                # 3. Find the student row
                student_row = WebDriverWait(driver, 10).until(
                    EC.visibility_of_element_located(
                        (By.XPATH, student_row_button_xpath)
                    )
                )

                # 4. Click the add button in that row
                checkbox = student_row.find_element(By.XPATH, student_row_button_xpath)
                driver.execute_script("arguments[0].click();", checkbox)
                print("Clicked the 'Add' button in the row.")
                time.sleep(0.5)

                # 5. Click the final 'Add' button
                final_add_button = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, final_add_button_xpath))
                )
                final_add_button.click()
                print(f"Clicked final 'إضافة' button to add the student.")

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
                    WebDriverWait(driver, 15).until(
                        EC.visibility_of_element_located((By.XPATH, search_input_xpath))
                    )
                    print("Search page loaded. Ready for next student.")
                    time.sleep(1)  # Small pause for UI to settle

                except Exception as e:
                    # This is a fallback in case the "Add Another" button fails
                    print(
                        f"Error after adding {student_id}: Could not find 'Add Another' button."
                    )
                    print(f"Reloading page to recover... (Error: {e})")
                    driver.get(target_url)
                    WebDriverWait(driver, 15).until(
                        EC.visibility_of_element_located((By.XPATH, search_input_xpath))
                    )

            except (TimeoutException, NoSuchElementException) as e:
                # This 'except' block catches search failures (step 2-4)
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
                    WebDriverWait(driver, 15).until(
                        EC.visibility_of_element_located((By.XPATH, search_input_xpath))
                    )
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


# --- *** MAIN SCRIPT EXECUTION (This section is modified) *** ---
if __name__ == "__main__":
    # --- 2. DEFINE ALL YOUR TASKS HERE ---
    # Add as many dictionaries to this list as you need.
    diploma_nursing = "556471"
    diploma_law = "541408"
    diploma_hr = "460814"
    diploma_safety = "541413"
    # diploma_nursing = ""
TASKS_TO_RUN = [
    # ---------------------------------------------------------
    # Level 5 (المستوي الخامس)
    # ---------------------------------------------------------
    # {
    #     "file": "files\safety_diploma\level5.xlsx",
    #     "diploma": diploma_safety,
    #     "class": "648591",  # لغة إنجليزية (3) 
    # },
    # {
    #     "file": "files\safety_diploma\level5.xlsx",
    #     "diploma": diploma_safety,
    #     "class": "648606", #تحليل المخاطرة
    # },
    {
        "file": "files\safety_diploma\level5.xlsx",
        "diploma": diploma_safety,
        "class": "648616",  # سلامة بيئة العمل 
    }
    # ,
    # {
    #     "file": "files\safety_diploma\level5.xlsx",
    #     "diploma": diploma_safety,
    #     "class": "648625",  # الدراسات الإسلامية

    # }
]
# -------------------------------------------------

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
