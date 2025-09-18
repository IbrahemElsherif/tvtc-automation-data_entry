from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import TimeoutException
import time


# ================== إعدادات/نصوص قابلة للتعديل ==================
FORM_URL = "https://docs.google.com/forms/d/e/1FAIpQLSeQDBBXdXnWwu0eZ7-FoDjZxADf1biCQe695GwxdX1fhGiqBQ/viewform"

NAME_VALUE = "تجربة Selenium"
LINEAR_SCALE_RATING = "9"  # تقييم النجوم 1..10

# نستخدم "مقاطع" نصية من السؤال والاختيار لزيادة الثبات
Q_NAME     = "اكتب/ي اسمك"
Q_XLSX     = "الامتداد الافتراضي"
Q_SUM      = "تستخدم لجمع مجموعة من القيم"
Q_2ND_MIN1 = "ثاني أقل قيمة"
Q_2ND_MIN2 = "ثاني اقل قيمة"   # احتياط لصياغة مختلفة
Q_PRODUCT  = "ضرب جميع القيم داخل النطاق"
Q_SIMPLE_IF= "صيغة شرطية بسيطة"
Q_MAX      = "أعلى قيمة في نطاق محدد"
Q_MIN      = "أقل قيمة في قائمة أرقام"
Q_IF_USE   = "الصيغة IF تُستخدم"
Q_MULTI_IF = "أكثر من شرط معًا"
Q_IF_FORM  = "في دالة IF ما هي الصيغة الصحيحة الأساسية"
Q_AND_USE  = "دالة AND تُستخدم"
Q_RATING   = "كيف تقيم مستوى سهولة استخدام مايكروسوفت"

# خرائط السؤال ← الاختيار
RADIO_ANSWERS = {
    Q_XLSX:     ".xlsx",
    Q_SUM:      "SUM",
    Q_2ND_MIN1: "SMALL",
    Q_2ND_MIN2: "SMALL",
    Q_PRODUCT:  "PRODUCT",
    Q_SIMPLE_IF:"IF(",
    Q_MAX:      "MAX",
    Q_MIN:      "MIN",
    Q_MULTI_IF: "IFS",
    Q_AND_USE:  "شروط متعددة ويجب أن تكون صحيحة",  # جزء من نص الاختيار
    Q_IF_USE:   "اختبار شرط منطقي ثم إرجاع قيمة",   # جزء من نص الاختيار
}
# ================================================================



def chrome_driver(detach=True):
    opts = webdriver.ChromeOptions()
    if detach:
        opts.add_experimental_option("detach", True)
    opts.add_argument("--start-maximized")
    # يقلل لوجات مزعجة
    opts.add_experimental_option("excludeSwitches", ["enable-logging"])
    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=opts)

def find_question_container(driver, question_text, timeout=20):
    """
    brings the listitme that contain the question text
    """
    xp = f"//div[@role='listitem'][.//div[contains(normalize-space(.), '{question_text}')]]"
    return WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((By.XPATH, xp))
    )

def fill_short_answer(driver, question_text, value):
    container = find_question_container(driver, question_text)
    # input النص غالباً: //input[@type='text'] داخل نفس الـ listitem
    inp = container.find_element(By.XPATH, ".//input[@type='text' or @type='email' or @type='tel']")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", inp)
    inp.clear()
    inp.send_keys(value)

def choose_radio_option(driver, question_text, option_text):
    container = find_question_container(driver, question_text)
    # الليبل بتاع الراديو موجود كنص داخل عنصر له role="radio" أو label
    # نعمل XPath يستهدف الـdiv/label اللي فيه النص ونضغط على أقرب عنصر role="radio"
    # بعض النُسخ بتحتاج الضغط على عنصر الـlabel نفسه.
    label_xp = f".//*[self::div or self::span][contains(normalize-space(.), '{option_text}')]"
    label = container.find_element(By.XPATH, label_xp)
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", label)
    try:
        radio_parent = label.find_element(By.XPATH, "./ancestor::div[@role='radio'][1]")
        radio_parent.click()
    except Exception:
        # fallback: اضغط على النص نفسه
        label.click()

def submit_form(driver):
    # زر الإرسال: role="button" ونصه يحتوي "إرسال" (أو "Submit" لو واجهة إنجليزي)
    try:
        btn = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((
                By.XPATH,
                "//div[@role='button'][.//span[contains(normalize-space(.), 'إرسال')] or .//*[contains(normalize-space(.), 'Submit')]]"
            ))
        )
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
        btn.click()
    except TimeoutException:
        raise RuntimeError("لم أجد زر الإرسال. تأكد من لغة الواجهة أو نص الزر.")

def main():
    driver = chrome_driver(detach=True)
    driver.get(FORM_URL)
    WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.XPATH, "//form")))
    # املأ الحقول
    fill_short_answer(driver, QUESTION_NAME, "تجربة Selenium")
    choose_radio_option(driver, QUESTION_EXCEL, OPTION_EXCEL)

    # إرسال
    submit_form(driver)

    # انتظر تشوف صفحة التأكيد
    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.XPATH, "//*[contains(normalize-space(.),'تم تسجيل ردك') or contains(normalize-space(.),'Your response has been recorded')]"))
        )
        print("✓ تم الإرسال.")
    except TimeoutException:
        print("⚠️ مش متأكد إذا كان اتبعت — راجع المتصفح.")
    # سيظل المتصفح مفتوح بسبب detach=True
    time.sleep(2)

if __name__ == "__main__":
    main()
    