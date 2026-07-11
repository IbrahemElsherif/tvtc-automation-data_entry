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
COURSE_NAME_TO_FIND = "م1 ش1 إدارة السلامة  / لغة إنجليزية (1) " 
# "م1 ش1 إدارة السلامة  / مقدمة تطبيقات الحاسب "
YEAR_TO_FIND = "1446-1447"
SEMESTER_TO_FIND = "الترم الصيفي"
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

# TARGET_URL = "https://pt-web.tvtc.gov.sa/training/training-divisions/trainees/view/diploma/541413/class/490786"
# TARGET_URL = "https://pt-web.tvtc.gov.sa/training/training-divisions/trainees/view/diploma/541413/class/490792"
TARGET_URL = "https://pt-web.tvtc.gov.sa/training/training-divisions/trainees/view/diploma/541413/class/490798"
driver.get(TARGET_URL)
print("Title:", driver.title)

try:
    # # --- PART 1: Find and Click the Correct Course (unchanged) ---
    # print(f"\nNavigating to page {PAGE_NUMBER_TO_CLICK}...")
    # page_button_xpath = f"//button[text()='{PAGE_NUMBER_TO_CLICK}']"
    # page_button = WebDriverWait(driver, 10).until(
    #     EC.element_to_be_clickable((By.XPATH, page_button_xpath))
    # )
    # page_button.click()
    # print(f"Clicked on page {PAGE_NUMBER_TO_CLICK}.")
    
    # time.sleep(2)

    # print(f"Searching for course card: '{COURSE_NAME_TO_FIND}' for semester '{SEMESTER_TO_FIND}'")
    # card_xpath = f"//div[contains(@class, 'rounded-xl') and .//h2[contains(., '{COURSE_NAME_TO_FIND}')]]"
    # target_card = WebDriverWait(driver, 10).until(
    #     EC.visibility_of_element_located((By.XPATH, card_xpath))
    # )
    # print("Found the correct course card.")
    
    # trainee_button = target_card.find_element(By.XPATH, ".//button[contains(., 'تفاصيل المتدربين')]")
    
    # driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", trainee_button)
    # time.sleep(1)
    
    # trainee_button.click()
    # print(f"Successfully clicked 'تفاصيل المتدربين' for the selected course.")

    # # --- PART 2: Process Students on the New Page ---
    # print("\nNow on the trainee details page. Loading student data...")
    # time.sleep(3) 

    df = pd.read_excel("شعبة 1.xlsx")
    print("Data loaded from Excel sheet.")

    for index, row in df.iterrows():
        student_name = row['اسم الطالب']
        student_id = str(int(row['هوية الطالب']))
        
        print(f"\n--- Processing student: {student_name} (ID: {student_id}) ---")
        
        # Using your specified XPath for the "Add Trainee" button
        add_student_button = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, "/html/body/div/div[1]/main/div/div[2]/div[2]/div[1]/div[2]/button"))
        )
        add_student_button.click()
        print("Clicked 'إضافة متدرب' button.")
        
        # Using your specified XPath for the search input
        search_input_xpath = "/html/body/div[3]/form/div[4]/div[1]/div[1]/div[1]/input"
        search_input = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located((By.XPATH, search_input_xpath))
        )
        # Sending the student ID to the search box
        search_input.send_keys(student_id)
        print(f"Typed student ID '{student_id}' into the search box.")
        time.sleep(2) 
        
        # Using your specified XPath for the checkbox/button
        checkbox = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, "/html/body/div[3]/form/div[4]/div[2]/div/table/tbody/tr/td[3]/div/button"))
        )
        checkbox.click()
        print("Clicked the student's checkbox/button.")
        
        # Using your specified XPath for the final 'Add' button
        final_add_button = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, "/html/body/div[3]/form/div[5]/button[1]"))
        )
        final_add_button.click()
        print(f"Clicked final 'إضافة' button to add the student.")
        
        time.sleep(2)

except Exception as e:
    print(f"An error occurred: {e}")
    driver.save_screenshot("main_error.png")

print("\nScript finished.")
time.sleep(5)
# driver.quit()