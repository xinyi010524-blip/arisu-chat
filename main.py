import subprocess
subprocess.run(["pip", "install", "openai", "requests"])

import requests
import time
from openai import OpenAI

TELEGRAM_TOKEN = "YOUR_TOKEN_HERE"
client = OpenAI(
    api_key="YOUR_TOKEN_HERE",
    base_url="https://www.packyapi.com/v1"
)

BASE_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
last_update_id = None

def get_updates():
    global last_update_id
    params = {"timeout": 30, "offset": last_update_id}
    r = requests.get(f"{BASE_URL}/getUpdates", params=params)
    return r.json().get("result", [])

def send_message(chat_id, text):
    requests.post(f"{BASE_URL}/sendMessage", json={"chat_id": chat_id, "text": text})

def ask_claude(text):
    response = client.chat.completions.create(
        model="claude-opus-4-6",
         max_tokens=1000,
        messages=[{"role": "user", "content": text}]
    )
    return response.choices[0].message.content

print("Bot启动中...")
while True:
    updates = get_updates()
    for update in updates:
        last_update_id = update["update_id"] + 1
        if "message" in update and "text" in update["message"]:
            chat_id = update["message"]["chat"]["id"]
            text = update["message"]["text"]
            print(f"收到消息: {text}")
            reply = ask_claude(text)
            send_message(chat_id, reply)
    time.sleep(1)