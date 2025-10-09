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

# --- 1. SET YOUR SEARCH CRITERIA HERE ---
PAGE_NUMBER_TO_CLICK = "3" 
COURSE_NAME_TO_FIND = "م1 ش1 إدارة السلامة / مقدمة في السلامة والصحة المهنية " # Don't change
YEAR_TO_FIND = "1446-1447"
SEMESTER_TO_FIND = "الفصل الصيفي"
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
time.sleep(2)

USER_DATA_DIR = r"C:\Users\ebrah\AppData\Local\BraveSoftware\Brave-Browser\User Data"
PROFILE_NAME = "Profile 6"
BRAVE_BINARY_LOCATION = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"

options = webdriver.ChromeOptions()
options.binary_location = BRAVE_BINARY_LOCATION
options.add_argument(f"user-data-dir={USER_DATA_DIR}")
options.add_argument(f"profile-directory={PROFILE_NAME}")

service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=options)

TARGET_URL = "https://pt-web.tvtc.gov.sa/training/training-divisions/541413"
driver.get(TARGET_URL)
print("Title:", driver.title)

try:
    # --- PART 1: Find and Click the Correct Course ---
    print(f"\nNavigating to page {PAGE_NUMBER_TO_CLICK}...")
    page_button_xpath = f"//button[text()='{PAGE_NUMBER_TO_CLICK}']"
    page_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, page_button_xpath))
    )
    page_button.click()
    print(f"Clicked on page {PAGE_NUMBER_TO_CLICK}.")
    
    time.sleep(2)

    # --- NEW SEPARATED LOGIC ---
    print(f"Searching for course card: '{COURSE_NAME_TO_FIND}' for semester '{SEMESTER_TO_FIND}'")
    
    # 1. Find ALL course cards on the page.
    all_cards = WebDriverWait(driver, 10).until(
        EC.presence_of_all_elements_located((By.XPATH, "//div[contains(@class, 'rounded-xl') and .//h2]"))
    )
    print(f"Found {len(all_cards)} course cards on the page.")

    target_card = None
    # 2. Loop through each card to find the correct one.
    for card in all_cards:
        card_text = card.text
        # 3. Check if the card contains all three pieces of information.
        if (COURSE_NAME_TO_FIND in card_text and
            YEAR_TO_FIND in card_text and
            SEMESTER_TO_FIND in card_text):
            print("Found the matching course card.")
            target_card = card
            break # Stop the loop once we find the match
    
    # 4. If we found the card, find the button inside it and click.
    if target_card:
        trainee_button = target_card.find_element(By.XPATH, ".//button[contains(., 'تفاصيل المتدربين')]")
        
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", trainee_button)
        time.sleep(1)
        
        trainee_button.click()
        print(f"Successfully clicked 'تفاصيل المتدربين' for the selected course.")
    else:
        # Raise an error if no matching card was found
        raise Exception("Could not find a card that matches all criteria.")
    # --- END OF NEW LOGIC ---

    # --- PART 2: Process Students on the New Page ---
    print("\nNow on the trainee details page. Loading student data...")
    time.sleep(3) 

    df = pd.read_excel("test_3.xlsx")
    print("Data loaded from Excel sheet.")

    for index, row in df.iterrows():
        student_name = row['اسم الطالب']
        print(f"\n--- Processing student: {student_name} ---")
        
        add_student_button = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'إضافة طالب')]"))
        )
        add_student_button.click()
        print("Clicked 'إضافة طالب' button.")
        
        search_input_xpath = "//div[@label='Search']//input"
        search_input = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.XPATH, search_input_xpath))
        )
        search_input.send_keys(student_name)
        print(f"Typed '{student_name}' into the search box.")
        time.sleep(2) 
        
        student_row_xpath = f"//tr[.//td[contains(text(), '{student_name}')]]"
        student_row = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.XPATH, student_row_xpath))
        )
        print("Found student row.")
        
        checkbox = student_row.find_element(By.XPATH, ".//input[@type='checkbox']")
        checkbox.click()
        print("Checked the student's checkbox.")
        
        final_add_button = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, "//button[text()='إضافة']"))
        )
        final_add_button.click()
        print(f"Clicked final 'إضافة' button to add the student.")
        
        time.sleep(2)

except Exception as e:
    print(f"An error occurred: {e}")
    driver.save_screenshot("main_error.png")

print("\nScript finished.")
time.sleep(5)
driver.quit()