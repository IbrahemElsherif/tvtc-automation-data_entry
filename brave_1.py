# -*- coding: utf-8 -*-
"""
Connect Selenium to an existing Brave profile via remote debugging.
"""

import os
import time
import json
import socket
import subprocess
from urllib.request import urlopen

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

# --------------------- CONFIG ---------------------
# محاولة تحديد مسار الـ User Data تلقائياً من USERPROFILE
USER_PROFILE = os.environ.get("USERPROFILE", r"C:\Users\ebrah")
DEFAULT_USER_DATA = os.path.join(
    USER_PROFILE, r"AppData\Local\BraveSoftware\Brave-Browser\User Data"
)

# غيّر دول حسب بيئتك:
BRAVE_PATH    = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
USER_DATA_DIR = DEFAULT_USER_DATA
PROFILE_DIR   = "Profile 6"        # "Default" أو "Profile 2" ... (شوف brave://version)
TARGET_URL    = "https://pt-web.tvtc.gov.sa/services"   # الموقع اللي عايز تفتحه بعد الاتصال

KILL_EXISTING_BRAVE = True  # اقفل أي Brave شغال قبل التشغيل (مُستحسن أوّل مرة)

def find_free_port(start=9222, end=9400):
    # يدور على بورت فاضي علشان نتجنب أي متصفح تاني ماسك بورت ثابت
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("لا يوجد بورت فاضي بين 9222 و 9400.")

def kill_brave():
    # يقفل كل عمليات brave.exe بالقوة (لو خيار KILL_EXISTING_BRAVE مفعّل)
    subprocess.run(["taskkill", "/IM", "brave.exe", "/F"], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.7)

def start_brave_with_profile(port: int):
    # يشغّل Brave على البروفايل المطلوب مع remote debugging
    if not os.path.exists(BRAVE_PATH):
        raise FileNotFoundError(f"BRAVE_PATH not found: {BRAVE_PATH}")
    if not os.path.isdir(USER_DATA_DIR):
        raise FileNotFoundError(f"USER_DATA_DIR not found: {USER_DATA_DIR}")
    cmd = [
        BRAVE_PATH,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={USER_DATA_DIR}",
        f"--profile-directory={PROFILE_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    print("Launching Brave:\n ", " ".join([f'"{c}"' if " " in c else c for c in cmd]))
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def wait_for_debugger(port: int, timeout: float = 12.0) -> str | None:
    # ينتظر endpoint /json/version ويرجع قيمة Browser (مثلاً Brave/140...)
    url = f"http://127.0.0.1:{port}/json/version"
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urlopen(url, timeout=1.0) as resp:
                data = json.load(resp)
            return data.get("Browser", "")
        except Exception:
            time.sleep(0.25)
    return None

def connect_selenium(port: int) -> webdriver.Chrome:
    # يوصّل Selenium بالمتصفح المفتوح على البورت بدل ما يفتح متصفح جديد
    opts = webdriver.ChromeOptions()
    opts.add_experimental_option("debuggerAddress", f"127.0.0.1:{port}")
    service = Service(ChromeDriverManager().install())
    return webdriver.Chrome(service=service, options=opts)

def main():
    if KILL_EXISTING_BRAVE:
        kill_brave()  # تأكد إن مفيش جلسة قديمة تمنع remote debugging

    port = find_free_port()        # اختَر بورت فاضي
    start_brave_with_profile(port) # شغّل Brave بالبروفايل على البورت ده

    product = wait_for_debugger(port, timeout=15.0)  # استنى /json/version
    if not product:
        raise RuntimeError(
            "مافيش متصفح بيسمع على /json/version.\n"
            "- تأكد إنك قفلت كل نوافذ Brave (مش مصغّرة بس).\n"
            "- جرّب تشغيل السكربت كمسؤول (Run as Administrator).\n"
            "- جرّب بورت مختلف (الكود بيختاره تلقائيًا، لكن ممكن firewall يمنع)."
        )
    if "brave" not in product.lower():
        raise RuntimeError(f"البورت {port} مستخدم لمتصفح آخر: {product} — اقفل Edge/Chrome أو جرّب تاني.")

    print(f"✓ Remote debugger جاهز على {port} — {product}")

    driver = connect_selenium(port)  # وصّل Selenium بالجلسة
    driver.get(TARGET_URL)           # افتح اللينك المستهدف
    print("✓ اتصلنا بالبروفايل، السيشن/الكوكيز جاهزة. تقدر تكمل الأوتوميشن.")

if __name__ == "__main__":
    main()