"""Diagnostic: capture the search-results PAGINATION controls.

Some students have the إدارة السلامة diploma row on page 2+ of the results table
(e.g. ID 1121932493). The main script only looks at page 1, so it wrongly saves
an ERROR_ screenshot and flags them "not registered". To paginate reliably we
need the real markup of the next-page button and the page-size dropdown.

Importing student_report launches Chrome with the seeded automation profile and
opens the search page (same pattern as diag_row.py). This enters the example ID,
waits for the table, dumps the footer/pagination region to debug_pager.html, and
prints every candidate button + the page-size control.

Run:  python diag_pager.py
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

# Student whose إدارة السلامة diploma is on a later results page.
TEST_ID = "1121932493"

print(f"\nEntering test ID {TEST_ID}...")
field = WebDriverWait(driver, 15).until(
    EC.presence_of_element_located((By.XPATH, "//input[@name='id_number']"))
)
field.clear()
field.send_keys(TEST_ID)
WebDriverWait(driver, 10).until(
    EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'موافق')]"))
).click()
print("Submitted ID; waiting for the results table...")

WebDriverWait(driver, 15).until(
    EC.presence_of_element_located((By.XPATH, "//table//tbody//tr"))
)
time.sleep(1.5)

# --- 1) Dump the footer/pagination region (ancestors of the 'مدخلات' label) ---
chunks = []
try:
    entries_el = driver.find_element(By.XPATH, "//*[contains(text(), 'مدخلات')]")
    anc = entries_el
    for _ in range(5):  # climb a few levels to capture the whole pager row
        anc = anc.find_element(By.XPATH, "./..")
    chunks.append("<!-- ancestor(5) of 'مدخلات' -->\n" + anc.get_attribute("outerHTML"))
except Exception as exc:  # pylint: disable=broad-except
    chunks.append(f"<!-- could not locate 'مدخلات' text: {exc} -->")

with open("debug_pager.html", "w", encoding="utf-8") as fh:
    fh.write("\n\n".join(chunks))
print("Wrote debug_pager.html")

# --- 2) List every button with identifying attributes ---
print("\n--- buttons ---")
for b in driver.find_elements(By.XPATH, "//button"):
    txt = (b.text or "").strip()
    al = b.get_attribute("aria-label")
    ti = b.get_attribute("title")
    dis = b.get_attribute("disabled") or b.get_attribute("aria-disabled")
    cls = (b.get_attribute("class") or "")[:60]
    # Skip totally anonymous buttons to keep the list readable.
    if txt or al or ti:
        print(f"  text={txt!r} aria-label={al!r} title={ti!r} disabled={dis!r} class={cls!r}")

# --- 3) role=button / anchor candidates (pagination is sometimes <a>/<div>) ---
print("\n--- role=button / <a> ---")
for b in driver.find_elements(By.XPATH, "//*[@role='button'] | //a"):
    txt = (b.text or "").strip()
    al = b.get_attribute("aria-label")
    if txt or al:
        print(f"  <{b.tag_name}> text={txt!r} aria-label={al!r} class={(b.get_attribute('class') or '')[:60]!r}")

# --- 4) Page-size dropdown (the 'أظهر 15 مدخلات' control) ---
print("\n--- <select> elements (page size?) ---")
for s in driver.find_elements(By.XPATH, "//select"):
    opts = [o.text.strip() for o in s.find_elements(By.XPATH, ".//option")]
    print(f"  name={s.get_attribute('name')!r} class={(s.get_attribute('class') or '')[:50]!r} options={opts}")

print("\nLeaving the browser open for 25s so you can inspect it.")
time.sleep(25)
driver.quit()
