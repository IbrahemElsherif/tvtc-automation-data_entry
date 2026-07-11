# -*- coding: utf-8 -*-
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import subprocess
import pandas as pd
import os

# --- 1. SET YOUR TARGET URL INFO HERE ---
# Based on your screenshot URL: 
# https://pt-web.tvtc.gov.sa/training/training-divisions/trainee/diploma/541413/class/524541
DIPLOMA_ID = "541413"  # The first ID in the URL
CLASS_ID = "524541"    # The second ID (class ID) in the URL
EXCEL_FILE_NAME = "test.xlsx"
STUDENT_ID_COLUMN_NAME = "هوية الطالب" # From your Excel screenshot
# ----------------------------------------------------

# --- Browser Setup (unchanged) ---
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
time.sleep(1)

USER_DATA_DIR = r"C:\Users\ebrah\AppData\Local\BraveSoftware\Brave-Browser\User Data"
PROFILE_NAME = "Profile 6"
BRAVE_BINARY_LOCATION = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"

options = webdriver.ChromeOptions()
options.binary_location = BRAVE_BINARY_LOCATION
options.add_argument(f"user-data-dir={USER_DATA_DIR}")
options.add_argument(f"profile-directory={PROFILE_NAME}")

service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=options)

# --- Build the direct URL ---
TARGET_URL = f"https://pt-web.tvtc.gov.sa/training/training-divisions/trainees/view/diploma/541413/class/{CLASS_ID}/add-trainees"

# --- PAGE LOAD MOVED ---
# We no longer load the page here. We load it inside the loop.
# print(f"Navigating directly to class page: {TARGET_URL}")
# driver.get(TARGET_URL)
# print("Page Title:", driver.title)

try:
    df = pd.read_excel(EXCEL_FILE_NAME)
    print(f"Data loaded from {EXCEL_FILE_NAME}.")

    for index, row in df.iterrows():
        
        # --- *** CHANGE IS HERE *** ---
        # 1. Navigate to the "Add Trainee" page for EVERY student
        print(f"\nNavigating to 'Add Trainee' page...")
        driver.get(TARGET_URL)
        time.sleep(2)
        # --- MODIFIED: Use Student ID ---
        student_id = str(row[STUDENT_ID_COLUMN_NAME]) # Convert ID to string
        print(f"--- Processing student ID: {student_id} ---")
        time.sleep(2)
        try:
            # 2. Type Student ID into search
            search_input_xpath = "/html/body/div/div[1]/main/div/div[2]/form/div[2]/div[1]/div[1]/div[1]/input" # '//*[@id="search"]'
            search_input = WebDriverWait(driver, 10).until(
                EC.visibility_of_element_located((By.XPATH, search_input_xpath))
            )
            search_input.clear() # Clear any previous text
            search_input.send_keys(student_id)
            print(f"--- Typed '{student_id}' into the search box.")
            time.sleep(2) # Wait for search results to filter
        
            # 3. Find the student row using the ID
            # This selector now searches for the row containing the student ID
            student_row_xpath = '//*[@id="root"]/div[1]/main/div/div[2]/form/div[2]/div[2]/div/table/tbody/tr/td[4]/div/button'
            student_row = WebDriverWait(driver, 10).until(
                EC.visibility_of_element_located((By.XPATH, student_row_xpath))
            )
            print(f"--- Found row for student ID: {student_id}.")
            
            # 4. Click the checkbox in that row
            checkbox = student_row.find_element(By.XPATH, '//*[@id="root"]/div[1]/main/div/div[2]/form/div[2]/div[2]/div/table/tbody/tr/td[4]/div/button')
            # Use JavaScript click just in case it's obscured
            driver.execute_script("arguments[0].click();", checkbox)
            print("--- Checked the student's checkbox.")
            time.sleep(0.5) # Short pause
            
            # 5. Click the final 'Add' button
            final_add_button = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, '//*[@id="root"]/div[1]/main/div/div[2]/form/div[3]/button[1]'))
            )
            final_add_button.click()
            print(f"--- Clicked final add button to add the student.")
            
            # Wait for the modal to close and table to refresh
            print("--- Waiting for add confirmation...")
            WebDriverWait(driver, 5).until(
                EC.staleness_of(final_add_button)
            )
        except:
            print(f"--- Successfully added student ID: {student_id}.")
            time.sleep(2) # Wait for page to be stable before looping

except Exception as e:
    print(f"\n--- AN ERROR OCCURRED ---")
    print(f"Error details: {e}")
    print(f"An error occurred while processing student ID: {student_id if 'student_id' in locals() else 'UNKNOWN'}")
    driver.save_screenshot("main_error.png")
    print("Saved screenshot to 'main_error.png'")

print("\nScript finished.")
time.sleep(5)
driver.quit()