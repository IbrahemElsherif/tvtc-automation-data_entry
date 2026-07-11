"""Diagnostic: open ONE student's training-record report and dump its HTML so we
can lock down the exact selectors used by report_review.scrape_report_dom.

It reuses student_report.py's Chrome setup (importing it launches Chrome with the
already-seeded automation profile and navigates to the search page). It enters one
known ID, opens 'عرض السجل التدريبي', switches to the report tab, and writes:
  * debug_report.html  -- the report tab's full <body> outerHTML
  * debug_report.txt   -- the rendered body text + a per-<table> breakdown

Run:  python diag_report.py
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

# The level-1 student whose report we already inspected (ابراهيم ... المحمود).
TEST_ID = "1096525975"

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

main_tab = driver.current_window_handle

correct_row_xpath = (
    f"//tr[.//td[contains(text(), '{target_institute}')] and "
    f".//td[contains(text(), '{target_program}')] and "
    f".//td[contains(text(), '{target_type}')]]"
)
row = WebDriverWait(driver, 15).until(
    EC.visibility_of_element_located((By.XPATH, correct_row_xpath))
)
print("Found the row. Opening the actions menu...")

actions_btn = row.find_element(By.XPATH, ".//button[@aria-haspopup='menu']")
driver.execute_script(
    "arguments[0].scrollIntoView({block: 'center', inline: 'center'});", actions_btn
)
time.sleep(0.5)
try:
    actions_btn.click()
except Exception:  # pylint: disable=broad-except
    driver.execute_script("arguments[0].click();", actions_btn)

report_item = WebDriverWait(driver, 10).until(
    EC.element_to_be_clickable(
        (By.XPATH, "//*[@role='menuitem'][contains(., 'عرض السجل التدريبي')]")
    )
)
report_item.click()
print("Clicked 'عرض السجل التدريبي'. Waiting for the report tab...")

WebDriverWait(driver, 10).until(EC.number_of_windows_to_be(2))
report_tab = [h for h in driver.window_handles if h != main_tab][0]
driver.switch_to.window(report_tab)
time.sleep(3)
print("Switched to the report tab. Dumping HTML...")

body = driver.find_element(By.TAG_NAME, "body")
with open("debug_report.html", "w", encoding="utf-8") as fh:
    fh.write(body.get_attribute("outerHTML"))
print("Wrote debug_report.html")

tables = driver.find_elements(By.TAG_NAME, "table")
with open("debug_report.txt", "w", encoding="utf-8") as fh:
    fh.write("===== BODY TEXT =====\n")
    fh.write(body.text)
    fh.write(f"\n\n===== {len(tables)} TABLE(S) =====\n")
    for i, t in enumerate(tables):
        fh.write(f"\n--- TABLE {i} ---\n")
        rows = t.find_elements(By.XPATH, ".//tr")
        fh.write(f"rows: {len(rows)}\n")
        for r in rows:
            cells = r.find_elements(By.XPATH, "./th | ./td")
            fh.write(" | ".join((c.text or "").strip() for c in cells) + "\n")
print(f"Wrote debug_report.txt ({len(tables)} tables)")

print("\nDone. Leaving the browser open for 15s so you can inspect it.")
time.sleep(15)
driver.quit()
