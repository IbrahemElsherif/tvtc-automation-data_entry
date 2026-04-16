# pylint: disable=anomalous-backslash-in-string
"""
This script automates the process of generating student reports by interacting with a web application.
It uses Selenium WebDriver to navigate the web interface, input student data, and capture screenshots of reports.
"""

# pylint: disable=import-error
import os
import time
import subprocess
import pandas as pd

from webdriver_manager.chrome import ChromeDriverManager
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import (
    NoSuchElementException,
)


# --- Kill all Brave instances at the start ---
print("Closing all existing Brave browser processes...")
try:
    subprocess.run(["taskkill", "/f", "/im", "brave.exe"], check=True)
    print("Brave browser processes terminated successfully.")
except subprocess.CalledProcessError as e:
    print(f"No Brave processes were found or an error occurred: {e}")
except FileNotFoundError:
    print("taskkill command not found. This script may only work on Windows.")
time.sleep(2)

# Brave profile setup
USER_DATA_DIR = r"C:\Users\ebrah\AppData\Local\BraveSoftware\Brave-Browser\User Data"
PROFILE_NAME = "Profile 6"
BRAVE_BINARY_LOCATION = (
    r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
)

options = webdriver.ChromeOptions()
options.binary_location = BRAVE_BINARY_LOCATION
options.add_argument(f"user-data-dir={USER_DATA_DIR}")
options.add_argument(f"profile-directory={PROFILE_NAME}")

service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=options)

TARGET_URL = "https://pt-web.tvtc.gov.sa/training/reports/trainee-id-number-filter"
driver.get(TARGET_URL)
print("Title:", driver.title)

# Create a directory for reports if it doesn't exist
REPORTS_FOLDER = "student_reports\level5"
if not os.path.exists(REPORTS_FOLDER):
    os.makedirs(REPORTS_FOLDER)
    print(f"Created directory: {REPORTS_FOLDER}")

try:
    df = pd.read_excel("files\safety_diploma\level5.xlsx")
    print("Data loaded from Excel sheet.")

    for index, row in df.iterrows():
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

            # --- START OF THE FIX ---
            # We will try to find the "three dots" SPAN first.
            # If that fails, we will find the "View Plan" BUTTON.
            try:
                # ATTEMPT 1: Look for the 'three dots' <span> in the last cell
                print("Attempting to find 'three dots' menu (span)...")
                # Based on the HTML, the button is a span in the last cell
                three_dots_span = correct_row_element.find_element(
                    By.XPATH, ".//td[last()]//span"
                )

                actions = ActionChains(driver)
                actions.move_to_element(three_dots_span).click().perform()
                print("Clicked the three dots span.")

                # Click the 'View Training Record' link from the pop-up
                report_link_xpath = "//button[contains(text(), 'عرض السجل التدريبي')]"
                report_link = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, report_link_xpath))
                )
                report_link.click()
                print("Clicked 'عرض السجل التدريبي'.")

            except NoSuchElementException:
                # ATTEMPT 2: If 'three dots' <span> not found, look for the 'View Plan' <button>
                print(
                    "'Three dots' span not found. Looking for 'View Training Plan' button..."
                )
                plan_button = correct_row_element.find_element(
                    By.XPATH, ".//button[contains(., 'عرض الخطة التدريبية')]"
                )
                plan_button.click()
                print("Clicked 'عرض الخطة التدريبية' button.")
            # --- END OF THE FIX ---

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

            screenshot_name = os.path.join(
                REPORTS_FOLDER, f"{student_name}_{student_id}_report.png"
            )
            driver.save_screenshot(screenshot_name)
            print(f"Saved report screenshot as {screenshot_name}")

            driver.close()

            driver.switch_to.window(main_tab)
            print("Closed report tab and switched back to the main page.")

            print("Returning to search page for the next student...")
            driver.get(TARGET_URL)

        except (NoSuchElementException, TimeoutError) as e:
            print(f"Could not process report for {student_name}. Error: {e}")
            driver.save_screenshot(
                os.path.join(REPORTS_FOLDER, f"ERROR_{student_name}_{student_id}.png")
            )
            print("Refreshing page to continue with the next student...")
            driver.get(TARGET_URL)

except (NoSuchElementException, TimeoutError) as e:
    print(f"A critical error occurred: {e}")
    driver.save_screenshot("main_error.png")

print("\nScript finished.")
time.sleep(5)
driver.quit()
