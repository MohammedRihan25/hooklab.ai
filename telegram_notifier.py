"""
Telegram Notification Engine for Prime Pulse Clips
Instant, zero-delay mobile push notifications with Short thumbnails and 1-tap approval links.
"""

import os
import sys
import json
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def load_config():
    config_path = BASE_DIR / "config.json"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def send_telegram(message, photo_path=None):
    """
    Sends an instant push notification to Telegram.
    Takes bot_token and chat_id from config.json.
    """
    config = load_config()
    bot_token = config.get("telegram_bot_token", "").strip()
    chat_id = config.get("telegram_chat_id", "").strip()

    if not bot_token or not chat_id:
        print("[TELEGRAM NOTICE] Telegram bot_token or chat_id not configured in config.json yet.")
        return {"success": False, "reason": "not_configured"}

    try:
        if photo_path and os.path.exists(photo_path):
            # Send photo with caption
            url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
            import requests
            with open(photo_path, "rb") as img:
                res = requests.post(url, data={"chat_id": chat_id, "caption": message, "parse_mode": "HTML"}, files={"photo": img}, timeout=12)
                return res.json()
        else:
            # Send text message
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            data = urllib.parse.urlencode({
                "chat_id": chat_id,
                "text": message,
                "parse_mode": "HTML"
            }).encode("utf-8")
            req = urllib.request.Request(url, data=data)
            with urllib.request.urlopen(req, timeout=12) as response:
                return json.loads(response.read().decode("utf-8"))
    except Exception as e:
        print(f"[TELEGRAM ERROR] Failed to send message: {e}")
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    print("Telegram notifier module ready.")
