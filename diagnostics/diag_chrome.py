"""Diagnostic: launch Chrome via Selenium with a FRESH temp profile.

If this works, the problem is specifically the live Profile 12 (lock / singleton).
If this also fails, the problem is environmental (chromedriver/chrome/sandbox/AV).
"""
import tempfile
import time

from webdriver_manager.chrome import ChromeDriverManager
from selenium import webdriver
from selenium.webdriver.chrome.service import Service

CHROME_BINARY_LOCATION = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

tmp_profile = tempfile.mkdtemp(prefix="seltest_")
print(f"Using throwaway user-data-dir: {tmp_profile}")

options = webdriver.ChromeOptions()
options.binary_location = CHROME_BINARY_LOCATION
options.add_argument(f"--user-data-dir={tmp_profile}")
options.add_argument("--no-first-run")
options.add_argument("--no-default-browser-check")

service = Service(ChromeDriverManager().install(), log_output="chromedriver.log")

try:
    driver = webdriver.Chrome(service=service, options=options)
    print("SUCCESS: Chrome launched. Title:", driver.title)
    driver.get("https://example.com")
    print("Loaded page title:", driver.title)
    time.sleep(2)
    driver.quit()
    print("DONE - fresh profile works fine.")
except Exception as e:  # pylint: disable=broad-except
    print("FAILED even with a fresh profile.")
    print(type(e).__name__, str(e)[:300])
