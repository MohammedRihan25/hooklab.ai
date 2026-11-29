"""
Links Telegram Bot to Prime Pulse Clips
Polls getUpdates for the incoming chat_id from @PrimePulseClipsbot,
saves it to config.json, and fires a test notification with image preview.
"""

import sys
import json
import time
import urllib.request
import urllib.parse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
BOT_TOKEN = "8928982083:AAE7IQAVobSqVNVWqvWtGgQQDPPXMOKktUQ"

def poll_for_chat_id():
    print(f"[TELEGRAM] Waiting for message sent to @PrimePulseClipsbot...")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    
    for attempt in range(30):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                results = data.get("result", [])
                if results:
                    last_msg = results[-1]
                    chat = last_msg.get("message", {}).get("chat", {})
                    chat_id = chat.get("id")
                    username = chat.get("username", "User")
                    first_name = chat.get("first_name", "")
                    if chat_id:
                        print(f"🎉 SUCCESS! Found chat_id: {chat_id} ({first_name} @{username})")
                        save_telegram_config(str(chat_id))
                        send_welcome_alert(str(chat_id), first_name)
                        return str(chat_id)
        except Exception as e:
            print(f"Poll error: {e}")
        time.sleep(2)
    return None

def save_telegram_config(chat_id):
    cfg = {}
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    cfg["telegram_bot_token"] = BOT_TOKEN
    cfg["telegram_chat_id"] = chat_id
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    print(f"[CONFIG] Saved telegram_bot_token and telegram_chat_id: {chat_id} to config.json")

def send_welcome_alert(chat_id, user_name):
    print("[TELEGRAM] Sending welcome test notification...")
    import requests
    
    # Check for a preview thumbnail
    thumb_path = BASE_DIR / "staged" / "staged_viral_clip_20261130_031041" / "thumbnail.jpg"
    
    caption = (
        f"⚡ <b>PRIME PULSE CLIPS · SYSTEM ONLINE</b> ⚡\n\n"
        f"Hey {user_name}! Your mobile notifications are now officially connected to Prime Pulse Clips.\n\n"
        f"📱 <b>Connected Device:</b> Telegram Mobile\n"
        f"🤖 <b>Bot:</b> @PrimePulseClipsbot\n"
        f"🎬 <b>Staged Queue:</b> 12 Viral Shorts ready\n"
        f"📅 <b>Schedule Cadence:</b> 3 Shorts/Day (12:00, 16:30, 20:30 IST)\n"
        f"🛰️ <b>24/7 Watchdog:</b> Speed, Ronaldo, MrBeast, Kai Cenat\n\n"
        f"🔗 <b>Local Dashboard:</b> http://localhost:5050\n"
        f"📲 <b>Mobile Dashboard:</b> http://192.168.1.11:5050\n\n"
        f"<i>Reply /approve to confirm your first autonomous launch!</i>"
    )
    
    if thumb_path.exists():
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
        with open(thumb_path, "rb") as photo:
            res = requests.post(url, data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}, files={"photo": photo}, timeout=12)
            print("Photo send response:", res.status_code)
    else:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        res = requests.post(url, json={"chat_id": chat_id, "text": caption, "parse_mode": "HTML"}, timeout=12)
        print("Message send response:", res.status_code)

if __name__ == "__main__":
    poll_for_chat_id()
