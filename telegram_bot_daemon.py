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
import instagram_publisher
import instagram_scheduler

CONFIG_PATH = BASE_DIR / "config.json"

def load_config():
    import config_loader
    return config_loader.load_config()

def get_dashboard_url():
    cfg = load_config()
    return cfg.get("public_tunnel_url") or "http://localhost:5050"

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

    ig_connected = instagram_publisher.is_logged_in()
    inline_keyboard = {
        "inline_keyboard": [
            [
                {"text": "🚀 1-Tap Approve (YT" + (" + IG)" if ig_connected else ")"), "callback_data": f"approve:{stage_id}"}
            ],
            [
                {"text": "📸 Post Reel to IG", "callback_data": f"ig_only:{stage_id}"},
                {"text": "🔄 Next Title", "callback_data": f"retitle:{stage_id}"}
            ],
            [
                {"text": "🗑️ Delete Clip", "callback_data": f"delete:{stage_id}"},
                {"text": "🌐 Open Dashboard", "url": get_dashboard_url()}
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

def send_batch_approval_reminder(pending_count, next_slot=None, chat_id=None):
    """Sends an actionable 1-tap batch approval reminder with inline buttons."""
    cfg = load_config()
    token = cfg.get("telegram_bot_token")
    target_chat = chat_id or cfg.get("telegram_chat_id")
    if not token or not target_chat:
        return False

    slot_info = f"\n⏰ <b>Next Optimal Release:</b> {next_slot}" if next_slot else ""
    msg = (
        f"🔥 <b>PRIME PULSE - 1-CLICK APPROVAL REMINDER</b>\n\n"
        f"⚡ <b>{pending_count} fresh high-retention Shorts</b> are ready in your review queue!{slot_info}\n\n"
        f"<i>Tap below to authorize and schedule all to YouTube & Instagram Reels with 1 tap:</i>"
    )

    inline_keyboard = {
        "inline_keyboard": [
            [
                {"text": "🚀 1-Tap Schedule All (YT & Reels)", "callback_data": "schedule_all:batch"}
            ],
            [
                {"text": "🌐 Review in Dashboard", "url": get_dashboard_url()}
            ]
        ]
    }

    try:
        res = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": target_chat,
                "text": msg,
                "parse_mode": "HTML",
                "reply_markup": inline_keyboard
            },
            timeout=10
        )
        return res.json().get("ok", False)
    except Exception as e:
        print(f"[telegram_bot] Error sending reminder: {e}")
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

    def _edit_message_text(self, token, chat_id, message_id, new_text, reply_markup=None):
        try:
            payload = {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": new_text,
                "parse_mode": "HTML"
            }
            if reply_markup is not None:
                payload["reply_markup"] = reply_markup
            requests.post(
                f"https://api.telegram.org/bot{token}/editMessageText",
                json=payload,
                timeout=8
            )
        except Exception as e:
            print(f"[telegram_bot] Edit message text error: {e}")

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
            self._answer_callback(token, cb_id, "🚀 Scheduling to YouTube & Instagram...", show_alert=False)
            res = uploader.publish_to_youtube(stage_id)
            if res.get("success"):
                yt_url = res.get("youtube_url", "https://youtube.com")
                
                # Check for Instagram scheduling or immediate auto-post
                ig_info_text = ""
                inline_buttons = [[{"text": "📺 View on YouTube", "url": yt_url}]]
                cfg = load_config()
                if cfg.get("enable_instagram_autopost", True) and instagram_publisher.is_logged_in():
                    staged = uploader.get_staged_video(stage_id) or {}
                    pub_at = staged.get("publish_at")
                    target_utc = instagram_scheduler.parse_utc_timestamp(pub_at) if pub_at else None
                    import datetime
                    now_utc = datetime.datetime.now(datetime.timezone.utc)

                    if target_utc and target_utc > now_utc:
                        # Schedule to Instagram for the exact slot
                        ig_sched = instagram_scheduler.schedule_reel(stage_id)
                        slot_str = staged.get("scheduled_display", "Peak Slot")
                        ig_info_text = f"⏰ <b>Instagram Reel:</b> Scheduled for {slot_str}\n"
                    else:
                        # Immediate post
                        ig_res = instagram_publisher.publish_staged_to_instagram(stage_id)
                        if ig_res.get("success"):
                            ig_url = ig_res.get("reel_url")
                            ig_info_text = f"📸 <b>Instagram Reel:</b> {ig_url}\n"
                            inline_buttons.append([{"text": "📸 View on Instagram", "url": ig_url}])

                new_caption = (
                    f"✅ <b>APPROVED & SYNDICATED!</b>\n\n"
                    f"🎬 <b>Staged ID:</b> <code>{stage_id}</code>\n"
                    f"▶️ <b>YouTube:</b> {yt_url}\n"
                    f"{ig_info_text}"
                    f"⏰ Content is scheduled across optimal audience slots."
                )

                inline_buttons.append([{"text": "🌐 Dashboard Queue", "url": get_dashboard_url()}])

                approved_keyboard = {"inline_keyboard": inline_buttons}
                self._edit_caption(token, chat_id, msg_id, new_caption, approved_keyboard)
            else:
                self._answer_callback(token, cb_id, f"Error: {res.get('error')}", show_alert=True)

        elif action == "ig_only":
            if not instagram_publisher.is_logged_in():
                self._answer_callback(token, cb_id, "⚠️ Instagram not connected! Send /ig_login user pass", show_alert=True)
            else:
                self._answer_callback(token, cb_id, "📸 Uploading to Instagram Reels...", show_alert=False)
                ig_res = instagram_publisher.publish_staged_to_instagram(stage_id)
                if ig_res.get("success"):
                    ig_url = ig_res.get("reel_url")
                    new_caption = (
                        f"📸 <b>PUBLISHED TO INSTAGRAM REELS!</b>\n\n"
                        f"🎬 <b>Staged ID:</b> <code>{stage_id}</code>\n"
                        f"🔗 <b>Reel Link:</b> {ig_url}\n"
                    )
                    approved_keyboard = {
                        "inline_keyboard": [
                            [{"text": "📸 View on Instagram", "url": ig_url}],
                            [{"text": "🌐 Dashboard Queue", "url": get_dashboard_url()}]
                        ]
                    }
                    self._edit_caption(token, chat_id, msg_id, new_caption, approved_keyboard)
                else:
                    self._answer_callback(token, cb_id, f"IG Error: {ig_res.get('error')}", show_alert=True)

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

        elif action == "schedule_all":
            self._answer_callback(token, cb_id, "🚀 Scheduling all pending Shorts to YouTube & Reels...", show_alert=False)
            items = uploader.list_staged_videos()
            count = 0
            for it in items:
                if it.get("status") != "published":
                    res = uploader.publish_to_youtube(it["id"])
                    if res.get("success"):
                        count += 1
            ig_sched = instagram_scheduler.schedule_all_pending()
            ig_count = ig_sched.get("count", 0)

            msg_text = (
                f"🎉 <b>SUCCESS! ALL SHORTS SCHEDULED</b>\n\n"
                f"✅ <b>YouTube Shorts:</b> {count} scheduled across peak slots\n"
                f"📸 <b>Instagram Reels:</b> {ig_count} queued for automated 3/day release\n\n"
                f"⏰ Content is distributed across 12:00 PM, 04:30 PM, and 08:30 PM IST!"
            )
            keyboard = {"inline_keyboard": [[{"text": "🌐 Dashboard Queue", "url": get_dashboard_url()}]]}
            if msg.get("photo"):
                self._edit_caption(token, chat_id, msg_id, msg_text, keyboard)
            else:
                self._edit_message_text(token, chat_id, msg_id, msg_text, keyboard)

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
                f"🌐 <b>Mobile Dashboard:</b> {get_dashboard_url()}\n\n"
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
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "🚀 <b>Authorizing batch schedule...</b> Scheduling all pending Shorts to YouTube & Instagram Reels!"})
            items = uploader.list_staged_videos()
            count = 0
            for it in items:
                if it.get("status") != "published":
                    res = uploader.publish_to_youtube(it["id"])
                    if res.get("success"):
                        count += 1
            # Also schedule all for Instagram
            ig_sched_res = instagram_scheduler.schedule_all_pending()
            ig_count = ig_sched_res.get("count", 0)
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"✅ <b>Success!</b> Scheduled {count} Shorts to YouTube AND queued {ig_count} Reels across optimal Instagram slots (3/day)!"})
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

        # 6. Instagram Commands (/ig_status, /ig_login, /ig_session, /ig_logout, /ig_code)
        if lower.startswith("/ig_session") or lower.startswith("ig session"):
            parts = raw.split()
            if len(parts) < 2:
                msg = "⚠️ Usage: <code>/ig_session your_sessionid_cookie</code>"
            else:
                sid = parts[1]
                requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "⏳ Authenticating via session ID..."})
                res = instagram_publisher.login_with_sessionid(sid)
                if res.get("success"):
                    msg = f"🎉 <b>Instagram Connected!</b>\n\n{res.get('message')}"
                else:
                    msg = f"❌ <b>Session Failed:</b> {res.get('message')}"
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"})
            return

        if lower.startswith("/ig_login") or lower.startswith("ig login"):
            parts = raw.split()
            if len(parts) < 3:
                msg = "⚠️ Usage: <code>/ig_login username password [2fa_code]</code>"
            else:
                u = parts[1]
                p = parts[2]
                c = parts[3] if len(parts) > 3 else None
                requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": f"⏳ Authenticating as @{u}..."})
                res = instagram_publisher.login_instagram(u, p, c)
                if res.get("success"):
                    msg = f"🎉 <b>Instagram Connected!</b>\n\nLogged in as <b>@{u}</b>.\nAuto-posting to Reels on approval is ENABLED."
                elif res.get("requires_2fa"):
                    msg = f"🔐 <b>2FA Required!</b>\nPlease reply with:\n<code>/ig_login {u} {p} &lt;6-digit-code&gt;</code>"
                else:
                    msg = f"❌ <b>Login Failed:</b> {res.get('message')}"
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"})
            return

        if any(w in lower for w in ["/ig_status", "ig status", "instagram status"]):
            logged = instagram_publisher.is_logged_in()
            cfg = load_config()
            u = cfg.get("instagram_username", "None")
            status_text = f"✅ CONNECTED (@{u})" if logged else "❌ DISCONNECTED"
            msg = (
                f"📸 <b>INSTAGRAM STATUS</b>\n\n"
                f"Status: <b>{status_text}</b>\n"
                f"Auto-Reels Posting: <b>{'ENABLED' if cfg.get('enable_instagram_autopost', True) else 'DISABLED'}</b>\n\n"
                f"To connect from chat, send:\n"
                f"<code>/ig_login username password</code>\n"
                f"Or connect in the Web Dashboard: {get_dashboard_url()}"
            )
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"})
            return

        if lower.startswith("/ig_logout") or lower.startswith("ig logout"):
            instagram_publisher.logout_instagram()
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": "✅ Logged out from Instagram."})
            return

        # 7. Dashboard Link ("dashboard", "link", "url", "open")
        if any(w in lower for w in ["dashboard", "link", "url", "website"]):
            msg = (
                f"🌐 <b>YOUR PUBLIC CONTROL DASHBOARD:</b>\n\n"
                f"👉 {get_dashboard_url()}\n\n"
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
