# -*- coding: utf-8 -*-
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import subprocess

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
# --- End of process-killing section ---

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

TARGET_URL = "https://pt-web.tvtc.gov.sa"
driver.get(TARGET_URL)
print("Title:", driver.title)



# Function to handle date selection
def select_date_of_birth(driver, dob_day, dob_month, dob_year):
    print(f"Attempting to select DOB: {dob_day}-{dob_month}-{dob_year}")

    # 1. Click the calendar button to open the widget
    calendar_button_xpath = "//button[@aria-haspopup='dialog']"
    calendar_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, calendar_button_xpath))
    )
    calendar_button.click()
    print("Calendar widget opened.")

    # 2. Navigate to the target year
    current_year_xpath = "//button[.//span[contains(text(), '2025')]]"
    current_year_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, current_year_xpath))
    )
    # The xpath to the year buttons seems to be based on the year value.
    current_year_button.click()

    # Now select the year from the list
    target_year_xpath = f"//button[contains(text(), '{dob_year}')]"
    target_year_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, target_year_xpath))
    )
    target_year_button.click()
    
    # 3. Select the target month
    target_month_xpath = f"//button[.//span[contains(text(), 'سبتمبر')]], '{dob_month}')]"
    target_month_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, target_month_xpath))
    )
    target_month_button.click()

    # 4. Select the target day
    target_day_xpath = f"//div[contains(@class, 'react-datepicker__week')]//div[text()='{dob_day}']"
    target_day_element = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, target_day_xpath))
    )
    target_day_element.click()
    print("Date selected successfully.")


# Use a single try-except block for clarity
try:
    # Wait for the "Next" button to be clickable and click it
    next_button_xpath = "//button[contains(text(), 'التالي')]"
    next_button = WebDriverWait(driver, 15).until(
        EC.element_to_be_clickable((By.XPATH, next_button_xpath))
    )
    next_button.click()
    print("Successfully clicked the 'التالي' button.")

    # You can now add code here to interact with elements on the next page
    # Step: Click the "بدء الخدمة" button after the page loads
    print("Waiting for the next page to load...")
    time.sleep(5)  # Add a specific wait for the new page to render

    print("Attempting to click the 'بدء الخدمة' button...")
    
    # Using the CSS Selector from a previous conversation, it's very reliable.
    path_1= '//*[@id="root"]/div[1]/main/div/div/div[2]/div[1]/div[5]/div[2]/div[2]/a'
    start_service_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.XPATH, path_1))
    )

    start_service_button.click()
    print("'بدء الخدمة' button clicked successfully.")

    diplome_path= '//*[@id="root"]/div[1]/main/div/div[2]/div[3]/div[2]/a[2]'
    diplome_button = WebDriverWait(driver, 5).until(
        EC.element_to_be_clickable((By.XPATH, diplome_path))
    )

    diplome_button.click()
    print("diplome button clicked successfully.")

    regiester_student_path= '//*[@id="root"]/div[1]/main/div/div[2]/div[7]/div[1]/a'
    regiester_student_button = WebDriverWait(driver, 5).until(
        EC.element_to_be_clickable((By.XPATH, regiester_student_path))
    )

    regiester_student_button.click()
    print("regiester student button clicked successfully.")

    add_student_path= '//*[@id="new"]/div/div[1]/div[2]/button[1]'
    add_student_button = WebDriverWait(driver, 5).until(
        EC.element_to_be_clickable((By.XPATH, add_student_path))
    )

    add_student_button.click()
    print("add student button clicked successfully.")


    id_number_path = "//input[@name='id_number']"
    id_number_filed = WebDriverWait(driver, 5).until(
        EC.presence_of_element_located((By.XPATH, id_number_path))
    )
    
    id_number_filed.send_keys("123456789")
    print("Successfully filled the 'رقم الهوية' field.")


    select_date_of_birth(driver, dob_day="17", dob_month="مايو", dob_year="1996")
except Exception as e:
    print(f"An error occurred: {e}")
    driver.save_screenshot("error.png")

time.sleep(10)
driver.quit()