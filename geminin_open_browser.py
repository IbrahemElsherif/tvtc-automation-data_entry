# -*- coding: utf-8 -*-
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time

# 1. First, find your Brave user data directory.
# This path is different depending on your operating system.
# Windows: C:\\Users\\<YourUsername>\\AppData\\Local\\BraveSoftware\\Brave-Browser\\User Data
# macOS: /Users/<YourUsername>/Library/Application Support/BraveSoftware/Brave-Browser/
# Linux: /home/<YourUsername>/.config/BraveSoftware/Brave-Browser/

# Replace this with your actual user data directory path
USER_DATA_DIR = r"C:\Users\ebrah\AppData\Local\BraveSoftware\Brave-Browser\User Data"

# 2. You need to identify which profile within that directory you want to use.
# It's usually 'Default' or 'Profile 1', 'Profile 2', etc.
# Go to brave://version to find the "Profile Path"
# The part after "User Data" is your profile directory name.

# Replace this with your actual profile name
PROFILE_NAME = "Profile 6"

TARGET_URL = "https://pt-web.tvtc.gov.sa/"

# 3. Set up Chrome options to use the Brave browser executable.
# Selenium's Chrome driver can control Brave because Brave is based on Chromium.
options = webdriver.ChromeOptions()
# Add the path to the Brave browser executable
options.binary_location = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe" 
options.add_argument(f"user-data-dir={USER_DATA_DIR}")
options.add_argument(f"profile-directory={PROFILE_NAME}")

# 4. Initialize the WebDriver.
# Use the ChromeDriverManager to handle the driver automatically.
service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=options)

# 5. Open the target URL.
driver.get(TARGET_URL)
time.sleep(20)  # Add a short delay to let the page load
print("Title:", driver.title)

# You can now add your automation code here, like finding and clicking elements.

# 6. Close the browser.
driver.quit()