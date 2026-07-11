"""Diagnostic: capture the 'add trainee to class' page so we can fix the brittle
absolute XPaths in add_student_to_subject.py (the search input + the per-row Add
button + the final Add button).

READ-ONLY: it types one known ID to load the results table and dumps the markup,
but it NEVER clicks an Add button, so no student is actually enrolled.

It uses add_student_to_subject.py's own setup_driver() (the same Chrome setup the
real script uses), so what we capture here matches exactly what that script sees.

Run:  python diag_add.py
"""
import time

from selenium.webdriver.common.by import By

import os
import sys

# This script lives in diagnostics/; put scripts/ on sys.path so the
# root-level scripts below can be imported.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import add_student_to_subject as ass  # importing is now side-effect-free

driver = ass.setup_driver()  # same Chrome setup the real script uses

DIPLOMA_ID = ass.diploma_safety  # "541413"
CLASS_ID = "689262"     # تشريعات السلامة والصحة المهنية (first task)
TEST_ID = "1096525975"  # a student from level2-s1.xlsx (just to load results)

url = (
    "https://pt-web.tvtc.gov.sa/training/training-divisions/trainees/view/"
    f"diploma/{DIPLOMA_ID}/class/{CLASS_ID}/add-trainees"
)
print("Navigating to:", url)
driver.get(url)
time.sleep(4)
print("Current URL after load:", driver.current_url)

# --- 1) Every input on the page (find the real search box) ---
print("\n--- inputs ---")
for inp in driver.find_elements(By.XPATH, "//input"):
    print(
        f"  type={inp.get_attribute('type')!r} name={inp.get_attribute('name')!r} "
        f"placeholder={inp.get_attribute('placeholder')!r} id={inp.get_attribute('id')!r} "
        f"displayed={inp.is_displayed()} class={(inp.get_attribute('class') or '')[:50]!r}"
    )

# --- 2) Pick the most likely search box, type the ID, dump the results table ---
search = None
for xp in [
    "//input[@id='search']",
    "//input[contains(@placeholder,'بحث')]",
    "//input[contains(@placeholder,'هوية')]",
    "//input[@type='search']",
    "//input[@type='text']",
    "//input",
]:
    candidates = [e for e in driver.find_elements(By.XPATH, xp) if e.is_displayed()]
    if candidates:
        search = candidates[0]
        print(f"\nUsing search candidate xpath: {xp}")
        break

with open("debug_add.html", "w", encoding="utf-8") as fh:
    if search is not None:
        ass._type_search(driver, search, TEST_ID)  # robust typing (handles React input)
        print(f"Typed {TEST_ID}; waiting 5s for results...")
        time.sleep(5)
        fh.write("<!-- ===== INPUTS ===== -->\n")
        for inp in driver.find_elements(By.XPATH, "//input"):
            fh.write(inp.get_attribute("outerHTML") + "\n")
        tables = driver.find_elements(By.XPATH, "//table")
        fh.write(f"\n<!-- ===== {len(tables)} TABLE(S) ===== -->\n")
        for i, t in enumerate(tables):
            fh.write(f"\n<!-- TABLE {i} -->\n" + t.get_attribute("outerHTML") + "\n")
    else:
        print("No visible input found; dumping <body>.")
        fh.write("<!-- no search input found -->\n")
        fh.write(driver.find_element(By.TAG_NAME, "body").get_attribute("outerHTML"))
print("Wrote debug_add.html")

# --- 3) Buttons (the per-row 'Add' and the final 'Add' button) ---
print("\n--- buttons ---")
for b in driver.find_elements(By.XPATH, "//button"):
    txt = (b.text or "").strip()
    al = b.get_attribute("aria-label")
    ti = b.get_attribute("title")
    if txt or al or ti:
        print(f"  text={txt!r} aria-label={al!r} title={ti!r} class={(b.get_attribute('class') or '')[:50]!r}")

# --- 4) Tick the row checkbox and see what happens to the 'إضافة' button ---
# (Still read-only re: enrollment -- we tick the box but NEVER click إضافة.)
print("\n--- إضافة button state BEFORE ticking ---")
for i, b in enumerate(driver.find_elements(By.XPATH, "//button[normalize-space(.)='إضافة']")):
    print(f"  [{i}] disabled={b.get_attribute('disabled')!r} "
          f"aria-disabled={b.get_attribute('aria-disabled')!r} "
          f"displayed={b.is_displayed()} enabled={b.is_enabled()}")
    print(f"      outerHTML={b.get_attribute('outerHTML')[:300]!r}")

row_cb_xpath = (
    f"//tr[.//td[normalize-space(.)='{TEST_ID}']]"
    "//button[@role='checkbox' and @aria-label='Select row']"
)
cbs = driver.find_elements(By.XPATH, row_cb_xpath)
print(f"\nRow checkbox(es) found for {TEST_ID}: {len(cbs)}")
if cbs:
    cb = cbs[0]
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", cb)
    print(f"  aria-checked BEFORE: {cb.get_attribute('aria-checked')!r}")
    try:
        cb.click()  # native click (full pointer events)
        print("  native click OK")
    except Exception as exc:  # pylint: disable=broad-except
        print(f"  native click failed ({exc}); JS click")
        driver.execute_script("arguments[0].click();", cb)
    time.sleep(1.5)
    # re-find (it may have re-rendered)
    cbs2 = driver.find_elements(By.XPATH, row_cb_xpath)
    if cbs2:
        print(f"  aria-checked AFTER:  {cbs2[0].get_attribute('aria-checked')!r}")

print("\n--- إضافة button state AFTER ticking ---")
for i, b in enumerate(driver.find_elements(By.XPATH, "//button[normalize-space(.)='إضافة']")):
    print(f"  [{i}] disabled={b.get_attribute('disabled')!r} "
          f"aria-disabled={b.get_attribute('aria-disabled')!r} "
          f"displayed={b.is_displayed()} enabled={b.is_enabled()}")
    print(f"      outerHTML={b.get_attribute('outerHTML')[:300]!r}")

print("\nLeaving the browser open for 25s so you can inspect it. (No student was added.)")
time.sleep(25)
driver.quit()
