"""
Apex / Prime Pulse - WhatsApp Notification & Mobile Approval Gateway
Sends direct WhatsApp updates to +91 8317487020 via CallMeBot API.
Allows 1-tap mobile review and publishing verification on the go.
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

def send_whatsapp(message):
    """
    Sends a WhatsApp message to the configured phone number.
    Uses CallMeBot free developer gateway.
    """
    config = load_config()
    phone = config.get("target_phone", "+918317487020").replace("+", "").replace(" ", "").replace("-", "")
    api_key = config.get("callmebot_api_key", "").strip()

    print(f"\n[WHATSAPP NOTIFIER] Preparing alert for +{phone}...")

    if not api_key:
        print("[WHATSAPP NOTICE] CallMeBot API Key is not set in config.json yet.")
        print(f"Message preview:\n--------------------\n{message}\n--------------------")
        print("💡 To enable real WhatsApp delivery to your phone in 10 seconds:")
        print("  1. Save +34 644 20 47 56 on WhatsApp as 'CallMeBot'")
        print("  2. Send WhatsApp message: 'I allow callmebot to send me messages'")
        print("  3. Bot will reply with your API Key.")
        print("  4. Save that API key in config.json under 'callmebot_api_key'!\n")
        return {"success": False, "reason": "no_api_key", "preview": message}

    try:
        encoded_text = urllib.parse.quote_plus(message)
        endpoint = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded_text}&apikey={api_key}"
        req = urllib.request.Request(endpoint, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as response:
            res_body = response.read().decode("utf-8")
            print(f"[WHATSAPP SUCCESS] Delivered to +{phone}!")
            return {"success": True, "response": res_body}
    except Exception as e:
        print(f"[WHATSAPP ERROR] Failed to transmit message: {e}")
        return {"success": False, "error": str(e)}

def notify_clip_scheduled(clip_title, scheduled_time_ist, staged_id):
    """Sends notification when a single Short is staged & scheduled."""
    msg = (
        f"🔥 *[PRIME PULSE] New Short Ready!*\n\n"
        f"🎬 *Title:* {clip_title}\n"
        f"📅 *Scheduled Release:* {scheduled_time_ist} (Peak Traffic)\n"
        f"🆔 *ID:* `{staged_id}`\n\n"
        f"👉 *1-Tap Approve / Preview:* http://localhost:5050"
    )
    return send_whatsapp(msg)

def notify_batch_completed(source_title, clip_count, schedule_range_str):
    """Sends notification when a 10+ batch has finished slicing."""
    msg = (
        f"⚡ *[PRIME PULSE] 10+ Clip Batch Created!* 🚀\n\n"
        f"📹 *Source:* {source_title}\n"
        f"✂️ *Total Shorts:* {clip_count} clips (9:16 Vertical)\n"
        f"📅 *Posting Schedule:* {schedule_range_str} (3 Shorts/Day)\n\n"
        f"All clips are queued & ready in your dashboard:\n"
        f"👉 http://localhost:5050"
    )
    return send_whatsapp(msg)

if __name__ == "__main__":
    test_msg = "🚀 Apex Viral Studio WhatsApp Gateway is active! Testing connection."
    send_whatsapp(test_msg)
