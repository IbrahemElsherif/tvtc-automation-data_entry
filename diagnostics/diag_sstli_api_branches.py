import requests
import json


response = requests.get("https://api1.sstli.com/api/branches/all")
print(response.status_code)


data = response.json()
with open('data/data.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False)
