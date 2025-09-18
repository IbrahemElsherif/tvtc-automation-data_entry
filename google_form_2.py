from __future__ import annotations
import re, time, os, subprocess
from typing import List, Tuple
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
import sys
sys.stdout.reconfigure(encoding="utf-8")
# ================ إعدادات ================
MODE = "answer"   # "discover" لعرض الأسئلة والاختيارات، "answer" للإجابة تلقائيًا
FORM_URL = "https://docs.google.com/forms/d/e/1FAIpQLSeQDBBXdXnWwu0eZ7-FoDjZxADf1biCQe695GwxdX1fhGiqBQ/viewform"
USE_BRAVE = False
BRAVE_PATH = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
DETACH = True

NAME_VALUE = "تجربة Selenium"
LINEAR_SCALE_RATING = "9"   # 1..10

# ===================== الأسئلة كما ظهرت في الاكتشاف =====================
Q_NAME      = "اكتب/ي اسمك"
Q_XLSX      = "ما هو الامتداد الافتراضي لملفات برنامج الاكسيل؟"
Q_SUM       = "ما هي الداله التي تستخدم لجمع مجموعه من القيم؟"
Q_AVG_FIND  = "لايجاد المتوسط الحسابي لمجموعه من الارقام تستخدم الداله:"
Q_MAX       = "اي داله تعيد اعلي قيمه في نطاق محدد؟"
Q_MIN       = "اذا اردت ايجاد اقل قيمه في قايمه ارقام تستخدم الداله:"
Q_SECONDMIN = "اذا اردت ايجاد ثاني اقل قيمه في قايمه ارقام تستخدم الداله"
Q_PRODUCT   = "اذا اردت ضرب جميع القيم داخل النطاق A1:A5 تستخدم الداله:"
Q_SIMPLE_IF = "اي من التالي يعبر عن صيغه شرطيه بسيطه؟"
Q_IF_USE    = "الصيغه IF تستخدم من اجل:"
Q_MULTI_IF  = "اذا اردت اختبار اكثر من شرط معا في نفس الصيغه، تستخدم:"
Q_IF_FORM   = "في داله IF ما هي الصيغه الصحيحه الاساسيه؟"
Q_AND_USE   = "داله AND تستخدم من اجل:"
Q_AND_OR    = "ما الفرق بين AND و OR"
Q_OR_TWO    = "اي من الدوال التاليه يمكن استخدامها لاختبار شرطين معا بحيث يكفي تحقق اي منهما؟"
Q_AVG_RET   = "داله AVERAGE تعيد:"
Q_RATING    = "كيف تقيم مستوي سهوله استخدام مايكروسوفت اكسيل؟"

# ===================== الإجابات الصحيحة (مطابقة مقطع من نص الخيار) =====================
RADIO_ANSWERS = {
    Q_XLSX:      ".xlsx",
    Q_SUM:       "SUM",
    Q_AVG_FIND:  "AVERAGE",
    Q_MAX:       "MAX",
    Q_MIN:       "MIN",
    Q_SECONDMIN: "SMALL",
    Q_PRODUCT:   "PRODUCT",
    Q_SIMPLE_IF: "=IF()",
    Q_IF_USE:    "اختبار شرط منطقي ثم ارجاع قيمه",
    Q_MULTI_IF:  "IFS",
    Q_AND_USE:   "اختبار عده شروط وجميعها يجب ان تكون صحيحه",
    Q_AND_OR:    "AND تتحقق اذا كل الشروط صحيحه، OR تتحقق اذا شرط واحد صحيح",
    Q_OR_TWO:    "OR",
    Q_AVG_RET:   "متوسط الارقام",
}

# =========================================

def make_driver(detach: bool = True) -> webdriver.Chrome:
    opts = webdriver.ChromeOptions()
    if detach: opts.add_experimental_option("detach", True)
    opts.add_experimental_option("excludeSwitches", ["enable-logging"])
    opts.add_argument("--start-maximized")
    if USE_BRAVE:
        if not os.path.exists(BRAVE_PATH):
            raise FileNotFoundError(f"Brave not found at: {BRAVE_PATH}")
        opts.binary_location = BRAVE_PATH
    service = Service(ChromeDriverManager().install(), log_output=subprocess.DEVNULL)
    drv = webdriver.Chrome(service=service, options=opts)
    return drv

def W(driver, t=25): return WebDriverWait(driver, t)

# --- ضع هذا بدلاً من normalize_ar/contains_norm القديمة ---
import re

_AR_DIAC = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")

def normalize_ar(s: str) -> str:
    if s is None: 
        return ""
    s = s.strip()
    # توحيد الحروف العربية/الفارسية الشائعة
    trans = str.maketrans({
        "أ":"ا","إ":"ا","آ":"ا","ٱ":"ا","ى":"ي","ئ":"ي","ؤ":"و",
        "ة":"ه","ۀ":"ه","ہ":"ه","ھ":"ه",
        "ک":"ك","ڪ":"ك","ﮎ":"ك","ﮐ":"ك",  # كاف فارسية بأشكالها
        "ی":"ي",  # ياء فارسية
        "ـ":"",   # تطويل
        # الأرقام العربية/الفارسية → عربية (0-9)
        "٠":"0","١":"1","٢":"2","٣":"3","٤":"4","٥":"5","٦":"6","٧":"7","٨":"8","٩":"9",
        "۰":"0","۱":"1","۲":"2","۳":"3","۴":"4","۵":"5","۶":"6","۷":"7","۸":"8","۹":"9",
    })
    s = s.translate(trans)
    # إزالة التشكيل والترقيم الشائع
    s = _AR_DIAC.sub("", s)
    s = re.sub(r"[؟?،,:؛;()\[\]{}=+\-/*<>%]", " ", s)
    # مسافات موحّدة
    s = re.sub(r"\s+", " ", s).strip()
    return s

def contains_norm(big: str, small: str) -> bool:
    return normalize_ar(small) in normalize_ar(big)


# --------- أدوات DOM ---------
def scroll_down(driver, steps=1, pause=0.2):
    for _ in range(steps):
        driver.execute_script("window.scrollBy(0, Math.floor(window.innerHeight*0.9));")
        time.sleep(pause)

def scroll_into_view(driver, el):
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)

def get_all_questions(driver) -> List[webdriver.remote.webelement.WebElement]:
    return driver.find_elements(By.XPATH, "//div[@role='listitem']")

def find_question_container(driver, question_snippet: str, max_scrolls=30):
    # جرّب الموجود
    for it in get_all_questions(driver):
        if contains_norm(it.text, question_snippet):
            return it
    # انزل ودوّر
    last_y = -1
    for _ in range(max_scrolls):
        scroll_down(driver, 1)
        for it in get_all_questions(driver):
            if contains_norm(it.text, question_snippet):
                return it
        y = driver.execute_script("return window.pageYOffset;")
        if y == last_y: break
        last_y = y
    raise RuntimeError(f"لم أجد السؤال الذي يحتوي: {question_snippet!r}")

def discover(driver):
    print("\n=== اكتشاف الأسئلة والاختيارات ===")
    idx = 0
    seen_end = False
    last_y = -1
    while not seen_end:
        items = get_all_questions(driver)
        for it in items:
            txt = it.text.replace("\n", " ").strip()
            print(f"[Q] {normalize_ar(txt)}")
            # نوع الحقل
            radios = it.find_elements(By.XPATH, ".//*[@role='radio']")
            if radios:
                for r in radios:
                    t = r.text.replace("\n"," ").strip()
                    if t:
                        print(f"   - (opt) {normalize_ar(t)}")
            inputs = it.find_elements(By.XPATH, ".//input[not(@type='hidden')] | .//textarea")
            if inputs:
                print("   - (input) text/textarea")
        # انزل كمان
        scroll_down(driver, 2)
        y = driver.execute_script("return window.pageYOffset;")
        if y == last_y: seen_end = True
        last_y = y
    print("=== نهاية الصفحة ===\n")

# --------- تفاعلات ---------
def fill_short_answer(driver, question_snippet: str, value: str):
    container = find_question_container(driver, question_snippet)
    scroll_into_view(driver, container)
    # جرّب aria-label ثم أي input ظاهر
    candidates = container.find_elements(By.CSS_SELECTOR, f"input[aria-label*='{question_snippet}']")
    candidates += container.find_elements(By.CSS_SELECTOR, "input[aria-label='إجابتك'], input[aria-label='Your answer']")
    if not candidates:
        candidates = container.find_elements(By.XPATH, ".//input[not(@type='hidden')] | .//textarea")
    if not candidates:
        raise RuntimeError("لا يوجد input لهذا السؤال")
    target = candidates[0]
    try:
        W(driver, 8).until(EC.visibility_of(target))
        try: W(driver, 8).until(EC.element_to_be_clickable(target))
        except: pass
        target.click()
        target.send_keys(Keys.CONTROL, "a"); target.send_keys(Keys.DELETE)
        target.send_keys(value)
    except Exception:
        # fallback JS
        driver.execute_script("""
            const el = arguments[0], val = arguments[1];
            el.value = val;
            el.dispatchEvent(new Event('input', {bubbles:true}));
            el.dispatchEvent(new Event('change', {bubbles:true}));
        """, target, value)

def choose_radio_option(driver, question_snippet: str, option_snippet: str):
    container = find_question_container(driver, question_snippet)
    scroll_into_view(driver, container)
    radios = container.find_elements(By.XPATH, ".//*[@role='radio']")
    # دور بأقوى تطابق بعد التطبيع
    for r in radios:
        txt = r.text.replace("\n"," ").strip()
        if contains_norm(txt, option_snippet):
            scroll_into_view(driver, r); r.click(); return
    # fallback: اضغط على الليبل بالنص
    label_candidates = container.find_elements(By.XPATH, ".//*[self::div or self::span]")
    for lab in label_candidates:
        t = lab.text.replace("\n"," ").strip()
        if contains_norm(t, option_snippet):
            scroll_into_view(driver, lab); lab.click(); return
    # لو فشل، اطبع خيارات السؤال للمساعدة
    opts = [normalize_ar(r.text) for r in radios if r.text.strip()]
    raise RuntimeError(f"ما لقيتش خيار يحتوي: {option_snippet!r}\nالمتاح: {opts}")

def choose_if_correct_syntax(driver, question_snippet: str):
    container = find_question_container(driver, question_snippet)
    scroll_into_view(driver, container)
    options = container.find_elements(By.XPATH, ".//*[@role='radio']")
    best, score_best = None, -1
    for o in options:
        t = normalize_ar(o.text.replace("\n"," "))
        s = 0
        for token in ["if", "شرط", "صحيحه", "خطا", "قيمة", "قيمة اذا صحيحه", "قيمة اذا خطا"]:
            if token in normalize_ar(t): s += 1
        # ترتيب منطقي تقريبي
        try:
            t0 = normalize_ar(t)
            i_if=t0.index("if"); i_c=t0.index("شرط"); i_t=t0.index("صحيحه"); i_f=t0.index("خطا")
            if i_if < i_c < i_t < i_f: s += 3
        except ValueError: pass
        if s > score_best: best, score_best = o, s
    if not best:
        # fallback: اختَر أول خيار فيه "IF("
        for o in options:
            if "IF(" in o.text:
                best = o; break
    if not best:
        raise RuntimeError("لم أستطع تحديد صيغة IF الصحيحة.")
    scroll_into_view(driver, best); best.click()

def choose_linear_scale(driver, question_snippet: str, rating_str: str):
    container = find_question_container(driver, question_snippet)
    scroll_into_view(driver, container)
    # جرّب aria-label بالرقم
    try:
        radio = container.find_element(By.XPATH, f".//*[@role='radio'][@aria-label='{rating_str}']")
    except Exception:
        radio = container.find_element(By.XPATH, f".//*[@role='radio'][.//span[normalize-space(text())='{rating_str}']]")
    scroll_into_view(driver, radio); radio.click()

def submit_form(driver):
    btn = W(driver).until(EC.element_to_be_clickable((
        By.XPATH, "//div[@role='button'][.//span[contains(normalize-space(.), 'إرسال')] or .//*[contains(normalize-space(.), 'Submit')]]"
    )))
    scroll_into_view(driver, btn); btn.click()

# --------------- Main ---------------
def main():
    driver = make_driver(detach=DETACH)
    driver.get(FORM_URL)
    W(driver, 30).until(EC.presence_of_element_located((By.XPATH, "//form")))

    if MODE.lower().startswith("discover"):
        discover(driver)
        print("🛈 انتهى وضع الاكتشاف. غيّر MODE='answer' ثم شغّل السكربت للإجابة التلقائية.")
        return

    # الإجابة:
    fill_short_answer(driver, Q_NAME, NAME_VALUE)
    for q_snip, opt_snip in RADIO_ANSWERS.items():
        choose_radio_option(driver, q_snip, opt_snip)

    choose_if_correct_syntax(driver, Q_IF_FORM)
    choose_linear_scale(driver, Q_RATING, LINEAR_SCALE_RATING)
    submit_form(driver)

    try:
        W(driver, 15).until(EC.presence_of_element_located((
            By.XPATH, "//*[contains(normalize-space(.),'تم تسجيل ردك') or contains(normalize-space(.),'Your response has been recorded')]"
        )))
        print("✓ تم الإرسال بنجاح.")
    except TimeoutException:
        print("⚠️ لم أتأكد من الإرسال—راجع المتصفح.")
    time.sleep(1)

if __name__ == "__main__":
    main()
