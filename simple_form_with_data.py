# -*- coding: utf-8 -*-
import sys, time
import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

# لو التيرمينال محتاج UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ========= 1) قراءة Excel =========
df = pd.read_excel("test_1.xlsx")  # لو احتجت: pip install openpyxl
names = [str(v).strip() for v in df["Name_Column"].dropna()]
if not names:
    raise SystemExit("Excel فارغ أو العمود Name_Column بدون قيم.")

# ========= 2) إعداد المتصفح =========
opts = webdriver.ChromeOptions()
opts.add_experimental_option("detach", True)   # سيب المتصفح مفتوح بعد السكربت
opts.add_experimental_option("excludeSwitches", ["enable-logging"])
opts.add_argument("--start-maximized")
driver = webdriver.Chrome(options=opts)
wait = WebDriverWait(driver, 25)

FORM_URL = "https://docs.google.com/forms/d/e/1FAIpQLSc_cPX7wmXhVf1mRFLfabS8lIgFW7EgZ5uY1nuUifp5Iuf9Cg/viewform"
QUESTION_SNIPPET = "write your name"  # جزء من نص السؤال

def fill_and_submit(name: str) -> bool:
    driver.get(FORM_URL)
    wait.until(EC.presence_of_element_located((By.XPATH, "//form")))

    # 1) بلوك السؤال بالاعتماد على نصه (case-insensitive)
    q_block = wait.until(EC.presence_of_element_located((
        By.XPATH,
        "//div[@role='listitem'][contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'write your name')]"
    )))

    # 2) الـ input داخل نفس السؤال (input أو textarea احتياطيًا)
    try:
        name_input = q_block.find_element(By.CSS_SELECTOR, "input[aria-label='Your answer']")
    except Exception:
        try:
            name_input = q_block.find_element(By.XPATH, ".//input[@type='text' or @type='email' or @type='tel']")
        except Exception:
            name_input = q_block.find_element(By.XPATH, ".//textarea")

    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", name_input)
    try:
        WebDriverWait(driver, 8).until(EC.element_to_be_clickable(name_input))
    except Exception:
        pass

    # 3) اكتب القيمة + تحقّق أن اتكتبت؛ وإلا استخدم JS
    try:
        name_input.click()
        name_input.send_keys(Keys.CONTROL, "a", Keys.DELETE)
        name_input.send_keys(name)
    except Exception:
        pass

    val = (name_input.get_attribute("value") or "").strip()
    if not val:
        # fallback JS مع firing للأحداث
        driver.execute_script("""
            const el = arguments[0], v = arguments[1];
            el.value = v;
            el.dispatchEvent(new Event('input', {bubbles:true}));
            el.dispatchEvent(new Event('change', {bubbles:true}));
        """, name_input, name)
        val = (name_input.get_attribute("value") or "").strip()

    if not val:
        print("⚠️ لم أستطع الكتابة في الحقل؛ أوقف للتشخيص.")
        return False

    # 4) اضغط Submit (يدعم إنجليزي/عربي)
    submit_btn = wait.until(EC.element_to_be_clickable((
        By.XPATH, "//div[@role='button'][.//span[contains(normalize-space(),'Submit')] or .//span[contains(normalize-space(),'إرسال')]]"
    )))
    try:
        submit_btn.click()
    except Exception:
        driver.execute_script("arguments[0].click();", submit_btn)

    # 5) تحقّق من الإرسال أو التنبّه لرسالة required
    try:
        wait.until(EC.presence_of_element_located((
            By.XPATH, "//*[contains(normalize-space(.),'Your response has been recorded') or contains(normalize-space(.),'تم تسجيل ردك')]"
        )))
        print(f"✓ تم الإرسال للاسم: {name}")
        # حاول فتح "Submit another response" إن كان متاحًا؛ وإلا نرجع للرابط يدويًا
        try:
            another = WebDriverWait(driver, 5).until(EC.element_to_be_clickable((
                By.XPATH, "//a[contains(., 'Submit another response') or contains(., 'إرسال رد آخر')]"
            )))
            another.click()
        except TimeoutException:
            driver.get(FORM_URL)
        return True
    except TimeoutException:
        # شوف لو ظهر تنبيه Required
        required = driver.find_elements(By.XPATH, "//*[contains(., 'This is a required question') or contains(., 'هذا السؤال مطلوب')]")
        if required:
            print("✗ لم يُرسَل: الحقل مطلوب ولم تُكتب القيمة (تحقق من السلكتور/الكتابة).")
        else:
            print("✗ لم أجد صفحة التأكيد—ربما لم يُنقر الزر. راجع المتصفح.")
        return False

# ========= 3) لف على الأسماء =========
all_ok = True
for name in names:
    print(f"Submitting form for: {name!r}")
    ok = fill_and_submit(name)
    all_ok = all_ok and ok
    time.sleep(1)   # هدنة بسيطة

print("تمت المحاولة على كل الأسماء." if all_ok else "انتهى مع بعض الإخفاقات—راجع الرسائل أعلاه.")
# سيظل المتصفح مفتوح بسبب detach=True
# لو عايز تقفله تلقائيًا، فك تعليق السطر التالي:
# driver.quit()
