"""Diagnostic: dump the HTML of the matched student row so we can build a correct
selector for the 'three dots' / actions menu.

It reuses student_report.py's Chrome setup (importing it launches Chrome with the
already-seeded automation profile and navigates to the search page). It enters one
known ID, finds the correct row, and writes the row + each cell's HTML to
debug_row.html so we can see the real structure of the actions cell.

Run:  python diag_row.py
"""
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import os
import sys

# This script lives in diagnostics/; put scripts/ on sys.path so
# student_report can be imported.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import student_report as sr  # importing this launches Chrome and opens TARGET_URL

driver = sr.driver

# The student from the failing run: pass the national ID on the command line,
# e.g. `python diagnostics/diag_row.py <national-id>`. Never hardcode a real ID.
if len(sys.argv) < 2:
    sys.exit("usage: python diagnostics/diag_row.py <national-id>")
TEST_ID = sys.argv[1]

target_institute = "معهد السعودي المتخصص العالي للتدريب"
target_program = "إدارة السلامة"
target_type = "دبلوم"

print(f"\nEntering test ID {TEST_ID}...")
id_input_field = WebDriverWait(driver, 15).until(
    EC.presence_of_element_located((By.XPATH, "//input[@name='id_number']"))
)
id_input_field.clear()
id_input_field.send_keys(TEST_ID)

confirm_button = WebDriverWait(driver, 10).until(
    EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'موافق')]"))
)
confirm_button.click()
print("Clicked 'موافق'. Waiting for results...")

correct_row_xpath = (
    f"//tr[.//td[contains(text(), '{target_institute}')] and "
    f".//td[contains(text(), '{target_program}')] and "
    f".//td[contains(text(), '{target_type}')]]"
)
row = WebDriverWait(driver, 15).until(
    EC.visibility_of_element_located((By.XPATH, correct_row_xpath))
)
print("Found the row. Dumping HTML...")

# Scroll the row into view (and try to expose the far end of the table).
driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", row)
time.sleep(0.5)

cells = row.find_elements(By.XPATH, "./td")
with open("debug_row.html", "w", encoding="utf-8") as fh:
    fh.write("<!-- FULL ROW outerHTML -->\n")
    fh.write(row.get_attribute("outerHTML"))
    fh.write("\n\n")
    for i, cell in enumerate(cells):
        fh.write(f"<!-- CELL {i} (td index {i+1}) -->\n")
        fh.write(cell.get_attribute("outerHTML"))
        fh.write("\n\n")

print(f"Wrote debug_row.html ({len(cells)} cells in the row).")

# --- Open the actions menu and capture its items ---
actions_btn = row.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
driver.execute_script(
    "arguments[0].scrollIntoView({block: 'center', inline: 'center'});", actions_btn
)
time.sleep(0.5)
try:
    actions_btn.click()
except Exception as exc:  # pylint: disable=broad-except
    print(f"Normal click failed ({exc}); trying JS click.")
    driver.execute_script("arguments[0].click();", actions_btn)
print("Clicked the actions button. Waiting for the menu...")

menu = WebDriverWait(driver, 10).until(
    EC.visibility_of_element_located((By.XPATH, "//*[@role='menu']"))
)
with open("debug_menu.html", "w", encoding="utf-8") as fh:
    fh.write(menu.get_attribute("outerHTML"))
print("Wrote debug_menu.html")

print("\nMenu items found:")
for item in menu.find_elements(By.XPATH, ".//*[@role='menuitem']"):
    print(f"  <{item.tag_name}> text='{(item.text or '').strip()}'")

# Click the training-record item and see whether it opens a new tab or navigates.
windows_before = len(driver.window_handles)
url_before = driver.current_url
record_item = menu.find_element(
    By.XPATH, ".//*[@role='menuitem'][contains(., 'عرض السجل التدريبي')]"
)
record_item.click()
print("\nClicked 'عرض السجل التدريبي'. Observing for 5s...")
time.sleep(5)
print(f"  windows before: {windows_before}, after: {len(driver.window_handles)}")
print(f"  url before: {url_before}")
print(f"  url after : {driver.current_url}")

print("\nDone. Leaving the browser open for 20s so you can inspect it.")
time.sleep(20)
driver.quit()
