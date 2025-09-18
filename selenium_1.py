from selenium import webdriver
from selenium.webdriver.common.by import By
import time

driver = webdriver.Chrome()

driver.get("https://www.selenium.dev/selenium/web/web-form.html")

# Informtaion about the browser
title = driver.title

# Synchronizing the code with the current state of the browser
driver.implicitly_wait(60)

# Find the element to interact with 
text_box = driver.find_element(by=By.NAME, value="my-text")
submit_button = driver.find_element(by=By.CSS_SELECTOR, value="button")

# Take action
text_box.send_keys("Selenium")
submit_button.click()

message = driver.find_element(by=By.ID, value="message")
text = message.text

# End and close the browser
input("Enter to close the browser")
# time.sleep(30)
driver.quit()

# to keep browser open
# options = webdriver.ChromeOptions()
# options.add_experimental_option("detach", True)  # يخلي المتصفح يفضل مفتوح
# driver = webdriver.Chrome(options=options)