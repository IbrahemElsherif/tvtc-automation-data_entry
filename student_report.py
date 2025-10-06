# -*- coding: utf-8 -*-
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
import time
import subprocess
import pandas as pd
import os

# Create a directory for reports if it doesn't exist
reports_folder = "student_reports"
if not os.path.exists(reports_folder):
    os.makedirs(reports_folder)
    print(f"Created directory: {reports_folder}")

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
BRAVE_BINARY_LOCATION = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"

options = webdriver.ChromeOptions()
options.binary_location = BRAVE_BINARY_LOCATION
options.add_argument(f"user-data-dir={USER_DATA_DIR}")
options.add_argument(f"profile-directory={PROFILE_NAME}")

service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=options)

TARGET_URL = "https://pt-web.tvtc.gov.sa/training/reports/trainee-id-number-filter"
driver.get(TARGET_URL)
print("Title:", driver.title)

try:
    df = pd.read_excel("test_2.xlsx")
    print("Data loaded from Excel sheet.")
    
    for index, row in df.iterrows():
        try:
            # --- THIS IS THE FIX ---
            # Get the main tab's handle at the START of each loop iteration.
            # This ensures we always have the correct handle before a new tab opens.
            main_tab = driver.current_window_handle
            
            student_name = row['اسم الطالب']
            student_id = str(row['هوية الطالب'])
            
            print(f"\nProcessing student: {student_name} with ID: {student_id}")
            
            id_input_field = WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.XPATH, "//input[@name='id_number']"))
            )
            id_input_field.clear()
            id_input_field.send_keys(student_id)
            
            confirm_button = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'موافق')]"))
            )
            confirm_button.click()
            print(f"Entered ID and clicked 'موافق' for {student_name}.")
            
            institute_row_xpath = f"//td[contains(text(), 'معهد السعودي المتخصص العالي للتدريب')]/ancestor::tr"
            institute_row_element = WebDriverWait(driver, 15).until(
                EC.visibility_of_element_located((By.XPATH, institute_row_xpath))
            )
            print(f"Found the correct institute for {student_name}.")
            
            three_dots_locator = (By.XPATH, '//*[@id="root"]/div[1]/main/div/div[2]/div[3]/div/table/tbody/tr/td[10]/span')
            three_dots_button = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located(three_dots_locator)
            )
            actions = ActionChains(driver)
            actions.move_to_element(three_dots_button).click().perform()
            print("Clicked the three dots button.")
            
            report_link_xpath = "//button[contains(text(), 'عرض السجل التدريبي')]"
            report_link = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, report_link_xpath))
            )
            report_link.click()
            print("Clicked 'عرض السجل التدريبي'.")

            # --- HANDLE THE NEW TAB ---
            WebDriverWait(driver, 10).until(EC.number_of_windows_to_be(2))
            
            for handle in driver.window_handles:
                if handle != main_tab:
                    report_tab = handle
                    break
            driver.switch_to.window(report_tab)
            print("Switched to the new report tab.")
            
            # report_title_xpath = "//td[contains(text(), 'السجل التدريبي')]"
            # WebDriverWait(driver, 20).until(
            #     EC.visibility_of_element_located((By.XPATH, report_title_xpath))
            # )
            time.sleep(5)
            print("Report page content is loaded.")
            # --- NEW SCROLLING CODE ---
            print("Scrolling down the report page...")
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1) # Wait a moment for the page to settle after scrolling
            # --- END OF NEW CODE ---
            screenshot_name = os.path.join(reports_folder, f"{student_name}_{student_id}_report.png")
            driver.save_screenshot(screenshot_name)
            print(f"Saved report screenshot as {screenshot_name}")
            
            driver.close()
            
            driver.switch_to.window(main_tab)
            print("Closed report tab and switched back to the main page.")
            
            print("Returning to search page for the next student...")
            driver.get(TARGET_URL)
            
        except Exception as e:
            print(f"Could not process report for {student_name}. Error: {e}")
            driver.save_screenshot(os.path.join(reports_folder, f"ERROR_{student_name}_{student_id}.png"))
            print("Refreshing page to continue with the next student...")
            driver.get(TARGET_URL) 

except Exception as e:
    print(f"A critical error occurred: {e}")
    driver.save_screenshot("main_error.png")

print("\nScript finished.")
time.sleep(5)
driver.quit()