"""
Prime Pulse Clips - Autonomous Instagram Reels Scheduler Daemon
Monitors staged video queue and automatically publishes Reels according to
algorithmic peak-time schedule slots (3/day at 12:00, 16:30, 20:30 IST) or custom times.
"""

import os
import sys
import json
import time
import threading
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import instagram_publisher
import uploader
import telegram_bot_daemon
import whatsapp_notifier

CONFIG_PATH = BASE_DIR / "config.json"
IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def load_config():
    import config_loader
    return config_loader.load_config()

def parse_utc_timestamp(ts_str):
    """Parses ISO 8601 / RFC 3339 string into timezone-aware UTC datetime."""
    if not ts_str:
        return None
    try:
        clean = ts_str.strip().replace("Z", "+00:00")
        dt = datetime.datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    except Exception as e:
        print(f"[ig_scheduler] Timestamp parse error for '{ts_str}': {e}")
        return None

def schedule_reel(stage_id, target_utc_iso=None, target_ist_display=None, user_id=None):
    """
    Schedules an individual staged video for automated Instagram Reel release.
    """
    staged = uploader.get_staged_video(stage_id, user_id=user_id)
    if not staged:
        return {"success": False, "error": f"Staged clip {stage_id} not found."}

    # If target timestamp not specified, use video's existing publish_at or calculate next slot
    publish_at = target_utc_iso or staged.get("instagram_publish_at") or staged.get("publish_at")
    display_slot = target_ist_display or staged.get("scheduled_display")

    if not publish_at:
        import scheduler
        slots = scheduler.get_next_publishing_slots(1, channel_id=staged.get("channel_profile"), user_id=user_id)
        if slots:
            publish_at = slots[0]["utc_rfc3339"]
            display_slot = slots[0]["ist_display"]

    updates = {
        "instagram_status": "scheduled",
        "instagram_publish_at": publish_at,
        "instagram_scheduled_display": display_slot or "Peak-Hour Release Slot",
        "instagram_error": None
    }
    uploader.update_staged_video(stage_id, updates, user_id=user_id)
    print(f"[ig_scheduler] ⏰ Staged clip {stage_id} scheduled for Instagram Reel at: {display_slot} ({publish_at})")
    return {"success": True, "message": f"Reel scheduled for {display_slot}", "slot": display_slot, "publish_at": publish_at}

def cancel_schedule(stage_id, user_id=None):
    """Cancels Instagram scheduled release for a staged video."""
    staged = uploader.get_staged_video(stage_id, user_id=user_id)
    if not staged:
        return {"success": False, "error": f"Staged clip {stage_id} not found."}
    
    if staged.get("instagram_status") == "published":
        return {"success": False, "error": "Cannot cancel schedule: Reel has already been published."}

    updates = {
        "instagram_status": "pending_approval",
        "instagram_publish_at": None,
        "instagram_scheduled_display": None
    }
    uploader.update_staged_video(stage_id, updates, user_id=user_id)
    print(f"[ig_scheduler] ❌ Cancelled Instagram schedule for {stage_id}")
    return {"success": True, "message": "Instagram scheduled release cancelled."}

def schedule_all_pending(channel_id=None, user_id=None):
    """
    Schedules all pending staged videos for Instagram Reels according to their assigned slots.
    """
    items = uploader.list_staged_videos(channel_id=channel_id or "all", user_id=user_id)
    count = 0
    scheduled_items = []

    for item in items:
        # If not published yet, schedule for Instagram
        if item.get("instagram_status") not in ["published", "scheduled"]:
            res = schedule_reel(item["id"], user_id=user_id)
            if res.get("success"):
                count += 1
                scheduled_items.append({
                    "id": item["id"],
                    "title": item.get("title"),
                    "slot": res.get("slot")
                })

    return {
        "success": True,
        "count": count,
        "scheduled_items": scheduled_items,
        "message": f"Successfully scheduled {count} Reels to Instagram matching optimal 3/day slots!"
    }

class InstagramSchedulerDaemon:
    def __init__(self, check_interval_seconds=30):
        self.check_interval = check_interval_seconds
        self.is_running = False
        self._thread = None
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self.is_running:
                return
            self.is_running = True
            self._thread = threading.Thread(target=self._run_loop, daemon=True, name="InstagramSchedulerDaemon")
            self._thread.start()
            print(f"[ig_scheduler] 🚀 Instagram Reels Scheduler Daemon started! (Polling every {self.check_interval}s)")

    def stop(self):
        with self._lock:
            self.is_running = False
        print("[ig_scheduler] Instagram Scheduler Daemon stopped.")

    def _run_loop(self):
        while self.is_running:
            try:
                self.check_due_reels()
            except Exception as e:
                print(f"[ig_scheduler] Error during schedule check: {e}")
            time.sleep(self.check_interval)

    def check_due_reels(self):
        """Scans staged clips across all channel profiles and publishes any scheduled Reel whose release time has arrived."""
        import channel_profiles
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        today_ist = datetime.datetime.now(IST_TZ).date()
        items = list(uploader.list_staged_videos(channel_id="all"))
        users_root = BASE_DIR / "staged_users"
        if users_root.exists():
            for udir in users_root.iterdir():
                if udir.is_dir() and udir.name.startswith("user_"):
                    try:
                        uid_val = int(udir.name.split("_", 1)[1])
                        items.extend(uploader.list_staged_videos(user_id=uid_val))
                    except Exception:
                        pass
        published_in_pass = []

        # Track logged-in status & daily limit per (channel_profile, user_id)
        import scheduler
        logged_in_cache = {}
        settings_cache = {}
        today_count_by_account = {}
        for it in items:
            cid = it.get("channel_profile", "football")
            item_uid = it.get("user_id")
            acct_key = (cid, item_uid)
            if item_uid not in settings_cache:
                settings_cache[item_uid] = scheduler.get_user_schedule_settings(item_uid)
            acct_tz = settings_cache[item_uid]["tz"]
            if it.get("instagram_status") == "published":
                pub_time = it.get("instagram_published_at") or it.get("published_at")
                if pub_time:
                    try:
                        clean_ts = pub_time.strip().replace("Z", "+00:00")
                        p_dt = datetime.datetime.fromisoformat(clean_ts).astimezone(acct_tz)
                        if p_dt.date() == datetime.datetime.now(acct_tz).date():
                            today_count_by_account[acct_key] = today_count_by_account.get(acct_key, 0) + 1
                    except Exception:
                        pass

        for item in items:
            status = item.get("instagram_status")
            if status != "scheduled":
                continue

            cid = item.get("channel_profile") or channel_profiles.infer_channel_from_stage_id(item["id"])
            item_uid = item.get("user_id")
            acct_key = (cid, item_uid)
            if acct_key not in logged_in_cache:
                logged_in_cache[acct_key] = instagram_publisher.is_logged_in(channel_id=cid, user_id=item_uid)
            if not logged_in_cache[acct_key]:
                continue

            publish_at_str = item.get("instagram_publish_at") or item.get("publish_at")
            if not publish_at_str:
                continue

            target_utc = parse_utc_timestamp(publish_at_str)
            if not target_utc:
                continue

            today_published_count = today_count_by_account.get(acct_key, 0)

            # Check if scheduled time has arrived (or is within 10 seconds)
            if now_utc >= target_utc:
                # Anti-Spam Rate Limit Shield: Enforce user's daily cap (default 3 Reels/day)
                daily_limit = settings_cache.get(item_uid, {}).get("shorts_per_day", 3)
                if today_published_count >= daily_limit:
                    print(f"\n[ig_scheduler] 🛡️ RATE LIMIT SHIELD: Already published {today_published_count}/{daily_limit} Reels today!")
                    print(f"[ig_scheduler] 🛡️ Postponing '{item.get('title')}' to protect account reach & prevent 0-view shadowbans.")
                    next_slots = scheduler.get_next_publishing_slots(1, channel_id=cid, user_id=item_uid)
                    if next_slots:
                        new_slot = next_slots[0]
                        uploader.update_staged_video(item["id"], {
                            "instagram_status": "scheduled",
                            "instagram_publish_at": new_slot["utc_rfc3339"],
                            "instagram_scheduled_display": new_slot["ist_display"]
                        }, channel_id=cid, user_id=item_uid)
                        print(f"[ig_scheduler] 📅 Cleanly rescheduled {item['id']} to: {new_slot['ist_display']}\n")
                    continue
                print(f"\n=======================================================")
                print(f"⏰ [INSTAGRAM SCHEDULER] Scheduled Time Arrived!")
                print(f"   Clip ID:    {item['id']}")
                print(f"   Title:      {item.get('title')}")
                print(f"   Target UTC: {publish_at_str}")
                print(f"   Now UTC:    {now_utc.isoformat()}")
                print(f"=======================================================\n")

                # Set status to publishing to prevent duplicate concurrent publishes
                uploader.update_staged_video(item["id"], {"instagram_status": "publishing"}, channel_id=cid, user_id=item_uid)

                try:
                    res = instagram_publisher.publish_staged_to_instagram(item["id"], channel_id=cid, user_id=item_uid)
                    if res.get("success"):
                        today_count_by_account[acct_key] = today_published_count + 1
                        reel_url = res.get("reel_url", "https://instagram.com/prime.pulse.clips")
                        slot_str = item.get("instagram_scheduled_display") or item.get("scheduled_display", "Peak Hour")
                        print(f"[ig_scheduler] 🎉 Successfully auto-published scheduled Reel: {reel_url}")

                        published_in_pass.append({
                            "id": item["id"],
                            "title": item.get("title"),
                            "reel_url": reel_url
                        })

                        # Dispatch Telegram notification
                        try:
                            self._send_telegram_alert(item, reel_url, slot_str)
                        except Exception as tge:
                            print(f"[ig_scheduler] Telegram alert error: {tge}")

                        # Dispatch WhatsApp notification
                        try:
                            self._send_whatsapp_alert(item, reel_url, slot_str)
                        except Exception as wae:
                            print(f"[ig_scheduler] WhatsApp alert error: {wae}")

                    else:
                        err = res.get("error", "Unknown publish error")
                        print(f"[ig_scheduler] ❌ Scheduled publish failed for {item['id']}: {err}")
                        uploader.update_staged_video(item["id"], {
                            "instagram_status": "failed",
                            "instagram_error": err
                        }, channel_id=cid, user_id=item_uid)
                except Exception as ex:
                    print(f"[ig_scheduler] ❌ Exception during auto-publish: {ex}")
                    uploader.update_staged_video(item["id"], {
                        "instagram_status": "failed",
                        "instagram_error": str(ex)
                    }, channel_id=cid, user_id=item_uid)

        return published_in_pass

    def _send_telegram_alert(self, item, reel_url, slot_str):
        cfg = load_config()
        token = cfg.get("telegram_bot_token")
        chat_id = cfg.get("telegram_chat_id")
        if not token or not chat_id:
            return

        import requests
        msg = (
            f"📸 <b>[INSTAGRAM REEL PUBLISHED]</b>\n\n"
            f"🎯 <b>{item.get('title', 'Viral Short')}</b>\n"
            f"⏰ <b>Scheduled Slot:</b> {slot_str}\n"
            f"🚀 <b>Channel:</b> @prime.pulse.clips\n\n"
            f"👉 <a href='{reel_url}'><b>Watch Reel Live on Instagram</b></a>"
        )
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML"},
            timeout=8
        )

    def _send_whatsapp_alert(self, item, reel_url, slot_str):
        msg = (
            f"📸 PRIME PULSE CLIPS - Instagram Reel Live!\n\n"
            f"🎯 Title: {item.get('title', 'Viral Short')}\n"
            f"⏰ Scheduled Slot: {slot_str}\n"
            f"🔗 Reel: {reel_url}"
        )
        whatsapp_notifier.send_whatsapp(msg)

    def get_status(self, user_id=None):
        items = uploader.list_staged_videos(user_id=user_id)
        scheduled = []
        for it in items:
            if it.get("instagram_status") == "scheduled":
                scheduled.append({
                    "id": it["id"],
                    "title": it.get("title"),
                    "publish_at": it.get("instagram_publish_at") or it.get("publish_at"),
                    "scheduled_display": it.get("instagram_scheduled_display") or it.get("scheduled_display")
                })
        return {
            "running": self.is_running,
            "scheduled_count": len(scheduled),
            "scheduled_reels": scheduled
        }

# Global singleton daemon instance
scheduler_daemon = InstagramSchedulerDaemon(check_interval_seconds=30)
