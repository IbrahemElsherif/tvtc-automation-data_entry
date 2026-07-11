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

# --- 1. SET YOUR PAGE NUMBER AND COURSE NAME HERE ---
PAGE_NUMBER_TO_CLICK = "3" 
COURSE_NAME_TO_FIND = "(الترم الصيفي) م1 ش1 إدارة السلامة  / مقدمة في السلامة والصحة المهنية"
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
    
    time.sleep(2) # Wait for cards on the new page to load

    # --- NEW TWO-STEP LOGIC ---
    # 1. First, find the entire "card" that contains your course name.
    print(f"Searching for course card: {COURSE_NAME_TO_FIND}")
    card_xpath = f"//div[contains(@class, 'rounded-xl') and .//h2[contains(., '{COURSE_NAME_TO_FIND}')]]"
    course_card = WebDriverWait(driver, 10).until(
        EC.visibility_of_element_located((By.XPATH, card_xpath))
    )
    print("Found the correct course card.")
    
    # 2. Now, find the button ONLY within that specific card.
    # The '.' at the start of the XPath is important; it means "search within this element".
    trainee_button = course_card.find_element(By.XPATH, ".//button[contains(., 'تفاصيل المتدربين')]")
    # --- END OF NEW LOGIC ---
    
    # Scroll the button into view and click it
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", trainee_button)
    time.sleep(1)
    
    trainee_button.click()
    print(f"Successfully clicked 'تفاصيل المتدربين' for '{COURSE_NAME_TO_FIND}'.")

    # --- PART 2: Process Students on the New Page ---
    print("\nNow on the trainee details page. Loading student data...")
    time.sleep(3) # Wait for the student list page to load

    df = pd.read_excel("test_3.xlsx")
    print("Data loaded from Excel sheet.")

    for index, row in df.iterrows():
        student_name = row['اسم الطالب']
        print(f"Processing student: {student_name}")
        # TODO: Add your logic here to find and process each student
        time.sleep(1)

except Exception as e:
    print(f"An error occurred: {e}")
    driver.save_screenshot("main_error.png")

print("\nScript finished.")
time.sleep(5)
driver.quit()