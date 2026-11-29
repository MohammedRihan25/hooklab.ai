"""
2-Way Interactive Telegram Bot Daemon for Prime Pulse Clips
Enables zero-friction mobile approval directly inside Telegram chat:
- Inline action buttons: [ 🚀 1-Tap Approve ], [ 🔄 Cycle Title ], [ 🗑️ Delete ]
- Interactive slash commands: /review, /status, /schedule_all, /clip <url>, /batch <url>
- Automatically delivers new clip review cards as soon as they are sliced!
"""

import os
import sys
import json
import time
import threading
import requests
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import uploader
import clipper

CONFIG_PATH = BASE_DIR / "config.json"
DASHBOARD_PUBLIC_URL = "https://retired-fat-vhs-elimination.trycloudflare.com"

def load_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def send_staged_card(stage_id, chat_id=None):
    """Sends a rich review card with photo and interactive inline action buttons."""
    cfg = load_config()
    token = cfg.get("telegram_bot_token")
    target_chat = chat_id or cfg.get("telegram_chat_id")
    if not token or not target_chat:
        print("[telegram_bot] Token or chat_id missing.")
        return False

    staged = uploader.get_staged_video(stage_id)
    if not staged:
        return False

    thumb_path = Path(staged["dir_path"]) / staged.get("thumbnail_file", "thumbnail.jpg")
    title = staged.get("title", "Viral Short")
    slot = staged.get("scheduled_display", "Next Available Slot")
    status = staged.get("status", "pending_approval").replace("_", " ").upper()

    caption = (
        f"🎬 <b>NEW SHORT READY FOR APPROVAL</b>\n\n"
        f"📌 <b>Title:</b> {title}\n"
        f"⏰ <b>Scheduled Slot:</b> {slot}\n"
        f"📊 <b>Status:</b> {status}\n"
        f"⚡ <b>Format:</b> 9:16 (50/50 B-Roll + Kinetic Captions)\n\n"
        f"<i>Tap below to approve and schedule directly to YouTube:</i>"
    )

    inline_keyboard = {
        "inline_keyboard": [
            [
                {"text": "🚀 1-Tap Approve & Schedule", "callback_data": f"approve:{stage_id}"}
            ],
            [
                {"text": "🔄 Next Title", "callback_data": f"retitle:{stage_id}"},
                {"text": "🗑️ Delete Clip", "callback_data": f"delete:{stage_id}"}
            ],
            [
                {"text": "🌐 Open Full Dashboard", "url": DASHBOARD_PUBLIC_URL}
            ]
        ]
    }

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    try:
        if thumb_path.exists():
            with open(thumb_path, "rb") as photo:
                res = requests.post(
                    url,
                    data={
                        "chat_id": target_chat,
                        "caption": caption,
                        "parse_mode": "HTML",
                        "reply_markup": json.dumps(inline_keyboard)
                    },
                    files={"photo": photo},
                    timeout=12
                )
                return res.json().get("ok", False)
        else:
            msg_url = f"https://api.telegram.org/bot{token}/sendMessage"
            res = requests.post(
                msg_url,
                json={
                    "chat_id": target_chat,
                    "text": caption,
                    "parse_mode": "HTML",
                    "reply_markup": inline_keyboard
                },
                timeout=12
            )
            return res.json().get("ok", False)
    except Exception as e:
        print(f"[telegram_bot] Error sending staged card: {e}")
        return False

class TelegramBotDaemon:
    def __init__(self):
        self.is_running = False
        self._thread = None
        self.last_update_id = 0

    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        print("[telegram_bot] 🤖 2-Way Interactive Telegram Bot Daemon started!")

    def stop(self):
        self.is_running = False
        print("[telegram_bot] Telegram Bot Daemon stopped.")

    def _answer_callback(self, token, callback_id, text, show_alert=False):
        try:
            requests.post(
                f"https://api.telegram.org/bot{token}/answerCallbackQuery",
                json={"callback_query_id": callback_id, "text": text, "show_alert": show_alert},
                timeout=8
            )
        except Exception:
            pass

    def _edit_caption(self, token, chat_id, message_id, new_caption, reply_markup=None):
        try:
            payload = {
                "chat_id": chat_id,
                "message_id": message_id,
                "caption": new_caption,
                "parse_mode": "HTML"
            }
            if reply_markup is not None:
                payload["reply_markup"] = reply_markup
            requests.post(
                f"https://api.telegram.org/bot{token}/editMessageCaption",
                json=payload,
                timeout=8
            )
        except Exception as e:
            print(f"[telegram_bot] Edit caption error: {e}")

    def _handle_callback_query(self, token, cb):
        cb_id = cb["id"]
        data = cb.get("data", "")
        msg = cb.get("message", {})
        chat_id = msg.get("chat", {}).get("id")
        msg_id = msg.get("message_id")

        if not data:
            return

        parts = data.split(":", 1)
        action = parts[0]
        stage_id = parts[1] if len(parts) > 1 else ""

        if action == "approve":
            self._answer_callback(token, cb_id, "🚀 Scheduling to YouTube...", show_alert=False)
            res = uploader.publish_to_youtube(stage_id)
            if res.get("success"):
                yt_url = res.get("youtube_url", "https://youtube.com")
                new_caption = (
                    f"✅ <b>APPROVED & SCHEDULED TO YOUTUBE!</b>\n\n"
                    f"🎬 <b>Staged ID:</b> <code>{stage_id}</code>\n"
                    f"🔗 <b>Watch Link:</b> {yt_url}\n"
                    f"⏰ Video will premiere automatically at its peak release slot."
                )
                approved_keyboard = {
                    "inline_keyboard": [
                        [{"text": "📺 View on YouTube", "url": yt_url}],
                        [{"text": "🌐 Dashboard Queue", "url": DASHBOARD_PUBLIC_URL}]
                    ]
                }
                self._edit_caption(token, chat_id, msg_id, new_caption, approved_keyboard)
            else:
                self._answer_callback(token, cb_id, f"Error: {res.get('error')}", show_alert=True)

        elif action == "retitle":
            staged = uploader.get_staged_video(stage_id)
            if staged:
                alts = staged.get("title_alternatives", [])
                current = staged.get("title")
                if alts and len(alts) > 1:
                    try:
                        curr_idx = alts.index(current)
                        next_idx = (curr_idx + 1) % len(alts)
                    except ValueError:
                        next_idx = 0
                    new_title = alts[next_idx]
                    uploader.update_staged_video(stage_id, {"title": new_title})
                    self._answer_callback(token, cb_id, f"Title changed to variant {next_idx + 1}!")
                    
                    slot = staged.get("scheduled_display", "Peak Slot")
                    new_caption = (
                        f"🎬 <b>NEW SHORT READY FOR APPROVAL</b>\n\n"
                        f"📌 <b>Title:</b> {new_title}\n"
                        f"⏰ <b>Scheduled Slot:</b> {slot}\n"
                        f"📊 <b>Status:</b> PENDING APPROVAL\n"
                        f"⚡ <b>Format:</b> 9:16 (50/50 B-Roll + Kinetic Captions)\n\n"
                        f"<i>Tap below to approve and schedule directly to YouTube:</i>"
                    )
                    self._edit_caption(token, chat_id, msg_id, new_caption)
                else:
                    self._answer_callback(token, cb_id, "No other title variants available.", show_alert=True)

        elif action == "delete":
            uploader.delete_staged_video(stage_id)
            self._answer_callback(token, cb_id, "🗑️ Short removed from queue.")
            new_caption = (
                f"🗑️ <b>SHORT DELETED FROM QUEUE</b>\n\n"
                f"Video ID <code>{stage_id}</code> was deleted and will not be published."
            )
            self._edit_caption(token, chat_id, msg_id, new_caption, {"inline_keyboard": []})

    def _handle_text_command(self, token, text, chat_id):
        raw = text.strip()
        lower = raw.lower()

        # Helper to extract YouTube URL if present
        import re
        yt_urls = re.findall(r'(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/[^\s]+)', raw)
        has_url = len(yt_urls) > 0
        yt_url = yt_urls[0] if has_url else None

        # 1. URL Slicing Instructions (Natural Language or /clip, /batch)
        if has_url:
            is_batch = any(w in lower for w in ["batch", "10", "multiple", "all", "full", "clips", "/batch"])
            if is_batch:
                requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={
                    "chat_id": chat_id,
                    "text": f"🔥 <b>Got your instruction!</b>\n\nLaunching <b>Batch Slicer for 10+ Shorts</b> from:\n<code>{yt_url}</code>\n\n⚡ <i>Applying 50/50 B-Roll, Kinetic Captions & peak 3/day scheduling. Review cards will arrive as they render!</i>",
                    "parse_mode": "HTML"
                })
                def run_batch():
                    try:
                        from batch_clipper import run_batch_clipping
                        run_batch_clipping(yt_url, num_clips=10, clip_duration=35)
                    except Exception as e:
                        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"❌ Batch error: {e}"})
                threading.Thread(target=run_batch, daemon=True).start()
                return
            else:
                requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={
                    "chat_id": chat_id,
                    "text": f"✂️ <b>Instruction received!</b>\n\nSlicing 1 high-retention Short from:\n<code>{yt_url}</code>\n\n⚡ <i>Your 1-tap review card will arrive in ~20s...</i>",
                    "parse_mode": "HTML"
                })
                def run_single():
                    try:
                        res = clipper.download_and_clip(yt_url, start_time="00:01:00", duration=35)
                        send_staged_card(res["id"], chat_id=chat_id)
                    except Exception as e:
                        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"❌ Slicing error: {e}"})
                threading.Thread(target=run_single, daemon=True).start()
                return

        # 2. Status & Queue Queries ("status", "how many", "queue", "ready")
        if any(w in lower for w in ["status", "queue", "how many", "progress", "ready", "count", "/status", "/queue"]):
            import channel_watchdog
            channels = channel_watchdog.get_monitored_channels()
            items = uploader.list_staged_videos()
            pending = [i for i in items if i.get("status") != "published"]
            published = [i for i in items if i.get("status") == "published"]
            channel_names = ", ".join([c["name"] for c in channels[:6]]) + (f" + {len(channels)-6} more" if len(channels) > 6 else "")
            msg = (
                f"📊 <b>PRIME PULSE STUDIO STATUS</b>\n\n"
                f"⏳ <b>Pending Review:</b> {len(pending)} Shorts\n"
                f"✅ <b>Scheduled/Live on YouTube:</b> {len(published)} Shorts\n"
                f"🛰️ <b>24/7 Watchdog ({len(channels)} creators):</b> {channel_names}\n"
                f"🌐 <b>Mobile Dashboard:</b> {DASHBOARD_PUBLIC_URL}\n\n"
                f"<i>Reply 'review' to see the next video card with 1-tap action buttons!</i>"
            )
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"})
            return

        # 2.5 Add New Creator to Watchdog ("/add", "add creator", "monitor")
        if lower.startswith("/add") or "add creator" in lower or "add channel" in lower or "monitor" in lower and has_url:
            cand_url = yt_url or (args[0] if args else None)
            if cand_url:
                try:
                    import channel_watchdog
                    name = cand_url.split("@")[-1].split("/")[0] if "@" in cand_url else "Creator"
                    channel_watchdog.add_channel_to_watchdog(name, cand_url)
                    requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={
                        "chat_id": chat_id,
                        "text": f"✅ <b>Added to 24/7 Watchdog!</b>\n\n📌 <b>Creator:</b> @{name}\n🔗 <b>Channel:</b> {cand_url}\n\n<i>Now automatically tracking this creator for viral moments!</i>",
                        "parse_mode": "HTML"
                    })
                except Exception as ce:
                    requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"❌ Error adding channel: {ce}"})
            else:
                requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "Usage: <code>/add https://youtube.com/@channel_name</code>"})
            return

        # 3. Schedule / Publish All Instructions ("publish all", "schedule all", "launch all", "go")
        if any(w in lower for w in ["publish all", "schedule all", "upload all", "approve all", "/schedule_all", "launch all"]):
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "🚀 <b>Authorizing batch upload...</b> Scheduling all pending Shorts to YouTube!"})
            items = uploader.list_staged_videos()
            count = 0
            for it in items:
                if it.get("status") != "published":
                    res = uploader.publish_to_youtube(it["id"])
                    if res.get("success"):
                        count += 1
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"✅ <b>Success!</b> Scheduled {count} Shorts across future peak release slots on YouTube!"})
            return

        # 4. Review Next Clip Instructions ("review", "next", "show me", "card")
        if any(w in lower for w in ["review", "next", "show", "/review", "check"]):
            items = uploader.list_staged_videos()
            pending = [i for i in items if i.get("status") != "published"]
            if not pending:
                requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "🎉 All caught up! No pending Shorts waiting for review."})
            else:
                send_staged_card(pending[0]["id"], chat_id=chat_id)
            return

        # 5. Scan / Check Creators ("scan", "watchdog", "check creators", "find new")
        if any(w in lower for w in ["scan", "check creators", "watchdog", "search"]):
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "🔍 <b>Scanning Speed, Ronaldo, MrBeast & Kai Cenat</b> for new streams/videos in background..."})
            def run_scan():
                try:
                    import channel_watchdog
                    found = channel_watchdog.watchdog_daemon.check_once()
                    if found:
                        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"🚨 Detected {len(found)} new drops! Batch slicing initiated."})
                    else:
                        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "✅ Scan complete: Target channels are up to date."})
                except Exception as e:
                    requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"Scan error: {e}"})
            threading.Thread(target=run_scan, daemon=True).start()
            return

        # 6. Dashboard Link ("dashboard", "link", "url", "open")
        if any(w in lower for w in ["dashboard", "link", "url", "website"]):
            msg = (
                f"🌐 <b>YOUR PUBLIC CONTROL DASHBOARD:</b>\n\n"
                f"👉 {DASHBOARD_PUBLIC_URL}\n\n"
                f"<i>Access from anywhere in the world on your phone.</i>"
            )
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"})
            return

        # Default Help / Overview
        msg = (
            f"⚡ <b>PRIME PULSE CLIPS · AI ASSISTANT</b> ⚡\n\n"
            f"I understood your message: <i>\"{raw}\"</i>\n\n"
            f"Here is what you can tell me directly in chat:\n"
            f"• <b>Paste any YouTube link:</b> I will slice and send you the review card\n"
            f"• <i>\"batch slice 10 clips from [link]\"</i>\n"
            f"• <i>\"status\"</i> or <i>\"how many clips are ready?\"</i>\n"
            f"• <i>\"review next\"</i> to get the 1-tap approval card\n"
            f"• <i>\"schedule all\"</i> to release everything on YouTube\n"
            f"• <i>\"scan creators\"</i> to check for new streams\n"
            f"• <i>\"dashboard link\"</i> to get your web control link"
        )
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"})

    def _poll_loop(self):
        while self.is_running:
            cfg = load_config()
            token = cfg.get("telegram_bot_token")
            if not token:
                time.sleep(5)
                continue

            try:
                url = f"https://api.telegram.org/bot{token}/getUpdates?offset={self.last_update_id + 1}&timeout=20"
                resp = requests.get(url, timeout=25)
                data = resp.json()
                if data.get("ok"):
                    for update in data.get("result", []):
                        self.last_update_id = max(self.last_update_id, update.get("update_id", 0))
                        
                        # Handle button taps
                        if "callback_query" in update:
                            self._handle_callback_query(token, update["callback_query"])
                        
                        # Handle text messages & slash commands
                        elif "message" in update and "text" in update["message"]:
                            msg = update["message"]
                            chat_id = msg.get("chat", {}).get("id")
                            text = msg.get("text", "")
                            self._handle_text_command(token, text, chat_id)
            except Exception as e:
                # brief pause on connection hiccup
                time.sleep(2)

# Global bot daemon instance
interactive_bot = TelegramBotDaemon()

if __name__ == "__main__":
    interactive_bot.start()
    while True:
        time.sleep(1)
