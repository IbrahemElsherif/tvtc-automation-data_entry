# -*- coding: utf-8 -*-
from selenium import webdriver                     # استيراد WebDriver
from selenium.webdriver.chrome.service import Service  # خدمة تشغيل الدرايفر
from webdriver_manager.chrome import ChromeDriverManager # تنزيل/إدارة chromedriver تلقائيًا
import urllib.request, json                         # للتحقق من /json/version قبل الاتصال

DEBUG_PORT = 9223                                   # ← البورت اللي شوفت عليه /json/version في لقطة الشاشة
TARGET_URL = "https://pt-web.tvtc.gov.sa/services"              # ← غيّره لصفحتك بعد اللوجين

# (اختياري) تحقق سريع إن في متصفح بيسمع على البورت قبل ما نكمل
with urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json/version", timeout=3) as r:  # يطلب /json/version
    info = json.load(r)                               # يقرأ JSON
    print("Remote target:", info.get("Browser", ""), "| WS:", info.get("webSocketDebuggerUrl", "")[:60], "...")

# جهّز خيارات كروم للاتصال بمتصفح موجود (بدل فتح واحد جديد)
opts = webdriver.ChromeOptions()                    # ينشئ كائن خيارات
opts.add_experimental_option("debuggerAddress", f"127.0.0.1:{DEBUG_PORT}")  # يحدّد عنوان الـ debugger

# شغّل WebDriver وهو “متصل” بالجلسة الموجودة
driver = webdriver.Chrome(                          # ينشئ متصفح مربوط بالجلسة الحالية
    service=Service(ChromeDriverManager().install()),  # يضمن وجود chromedriver متوافق
    options=opts                                        # يمرر خيار الاتصال بالـ debugger
)

driver.get(TARGET_URL)                              # يفتح الرابط المطلوب داخل نفس البروفايل/السيشن
print("Title:", driver.title)                       # يطبع العنوان للتأكد إنه فتح
# ملاحظة: driver.quit() هنا هيقفل جلسة WebDriver فقط، مش نافذة Brave المفتوحة.
