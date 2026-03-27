import requests
import json

url = "http://localhost:8001/research"
payload = {"topic": "ai trends in next 5 years"}
headers = {"Content-Type": "application/json"}

print("Triggering research pipeline...")
try:
    response = requests.post(url, json=payload)
    print("Status:", response.status_code)
    try:
        print(json.dumps(response.json(), indent=2))
    except:
        print(response.text)
except Exception as e:
    print("Error:", str(e))
