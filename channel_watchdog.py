"""
Autonomous 24/7 Channel Watchdog & Perpetual Generation Engine for Prime Pulse Clips
Monitors target top viral creators (IShowSpeed, Ronaldo, MrBeast, Kai Cenat, CaseOh).
- Detects new uploads/streams -> Automatically triggers 10+ clip batch slicing
- Continuous Generation Fallback: If no new video today, automatically slices top recent viral streams to keep review queue full!
- Smart Reminders: Sends 1-tap approval alerts & peak-hour reminders to Telegram & WhatsApp!
"""

import os
import sys
import time
import json
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from datetime import datetime, timedelta, timezone

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import uploader
import telegram_bot_daemon
import whatsapp_notifier
import channel_profiles

CHANNELS_FILE = BASE_DIR / "output" / "monitored_channels.json"
SEEN_VIDEOS_FILE = BASE_DIR / "output" / "seen_videos.json"
SLICED_CATALOG_FILE = BASE_DIR / "output" / "sliced_catalog.json"
CONFIG_FILE = BASE_DIR / "config.json"

IST_TZ = timezone(timedelta(hours=5, minutes=30))

DEFAULT_CHANNELS = channel_profiles.CHANNEL_PROFILES["football"]["default_channels"]


def load_config():
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def get_monitored_channels(channel_id=None):
    if channel_id:
        prof = channel_profiles.get_profile(channel_id)
        cfile = prof["channels_file"]
        if cfile.exists():
            try:
                with open(cfile, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return prof["default_channels"]

    # Merged list across all channel profiles with `channel_profile` attached
    merged = []
    for cid in channel_profiles.CHANNEL_PROFILES:
        for ch in get_monitored_channels(channel_id=cid):
            entry = dict(ch)
            entry["channel_profile"] = cid
            merged.append(entry)
    return merged

def add_channel_to_watchdog(name, url, streams_url=None):
    channels = get_monitored_channels()
    for ch in channels:
        if ch["url"].lower() == url.lower() or ch["name"].lower() == name.lower():
            return ch
    new_ch = {"name": name, "url": url, "streams_url": streams_url}
    channels.append(new_ch)
    CHANNELS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CHANNELS_FILE, "w", encoding="utf-8") as f:
        json.dump(channels, f, indent=2)
    print(f"[watchdog] ✅ Added new creator to 24/7 Watchdog: {name} ({url})")
    return new_ch

def load_seen_videos():
    if SEEN_VIDEOS_FILE.exists():
        try:
            with open(SEEN_VIDEOS_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def save_seen_videos(seen_set):
    SEEN_VIDEOS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SEEN_VIDEOS_FILE, "w", encoding="utf-8") as f:
        json.dump(list(seen_set), f, indent=2)

def load_sliced_catalog():
    if SLICED_CATALOG_FILE.exists():
        try:
            with open(SLICED_CATALOG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_sliced_catalog(catalog):
    SLICED_CATALOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SLICED_CATALOG_FILE, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2)

def fetch_latest_channel_videos(channel_url, max_results=3):
    """Uses yt-dlp to grab latest video metadata without downloading video stream."""
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-single-json",
        "--playlist-end", str(max_results),
        "--no-update",
        channel_url
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=20)
        data = json.loads(res.stdout)
        entries = data.get("entries", [])
        videos = []
        for e in entries:
            vid_id = e.get("id")
            vid_title = e.get("title", "")
            if vid_id and vid_title:
                videos.append({
                    "id": vid_id,
                    "title": vid_title,
                    "url": f"https://www.youtube.com/watch?v={vid_id}",
                    "duration": e.get("duration", 0)
                })
        return videos
    except Exception as e:
        print(f"[watchdog] Error querying channel {channel_url}: {e}")
        return []

class ChannelWatchdog:
    def __init__(self, check_interval_seconds=900):
        self.check_interval = check_interval_seconds
        self.is_running = False
        self._thread = None
        self.last_check_time = None
        self.last_reminder_time = None
        self.recent_events = []
        self._creator_rotation_idx = 0

    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="ChannelWatchdogDaemon")
        self._thread.start()
        print(f"[watchdog] 🚀 Channel Watchdog & Continuous Engine started! Checking every {self.check_interval}s.")

    def stop(self):
        self.is_running = False
        print("[watchdog] Channel Watchdog stopped.")

    def get_status(self):
        channels = get_monitored_channels()
        pending = [i for i in uploader.list_staged_videos() if i.get("status") != "published"]
        return {
            "running": self.is_running,
            "check_interval_seconds": self.check_interval,
            "last_check_time": self.last_check_time,
            "pending_queue_count": len(pending),
            "monitored_channels": [c["name"] for c in channels],
            "recent_events": self.recent_events[-10:]
        }

    def check_once(self):
        """
        Scans monitored channels for new uploads.
        If no new uploads found, automatically triggers Continuous Fallback Slicer to keep queue filled!
        """
        seen = load_seen_videos()
        channels = get_monitored_channels()
        self.last_check_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[watchdog] 🔍 Scanning {len(channels)} target creators for new content...")
        
        new_found = []
        scan_targets = []
        for ch in channels:
            cid = ch.get("channel_profile", "football")
            scan_targets.append((ch["name"], ch["url"], cid))
            if ch.get("streams_url"):
                scan_targets.append((ch["name"], ch["streams_url"], cid))

        is_initial_seed = not seen
        with ThreadPoolExecutor(max_workers=5) as pool:
            future_map = {
                pool.submit(fetch_latest_channel_videos, u, 2): (name, u, cid)
                for name, u, cid in scan_targets
            }
            for fut in as_completed(future_map):
                name, _, cid = future_map[fut]
                try:
                    vids = fut.result()
                except Exception:
                    vids = []
                for v in vids:
                    vid_id = v["id"]
                    if is_initial_seed:
                        seen.add(vid_id)
                        continue

                    if vid_id not in seen:
                        print(f"[watchdog:{cid}] 🚨 NEW VIRAL DROP DETECTED from {name}: {v['title']} ({v['url']})")
                        seen.add(vid_id)
                        new_found.append((name, v, cid))
                        self.recent_events.append({
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "channel": name,
                            "profile": cid,
                            "title": v["title"],
                            "url": v["url"]
                        })

        save_seen_videos(seen)

        # 1. Process at most 1 new drop per channel profile per scan tick so startup never floods queue
        if new_found:
            processed_profiles = set()
            for name, v, cid in new_found:
                if cid in processed_profiles:
                    continue
                processed_profiles.add(cid)
                self._process_video(name, v, is_brand_new=True, channel_id=cid)
            return new_found

        # 2. Per-channel Continuous Video Generation Fallback:
        cfg = load_config()
        if cfg.get("enable_continuous_generation", True):
            target_min = cfg.get("min_continuous_queue", 6)
            for cid in channel_profiles.CHANNEL_PROFILES:
                pending_items = [i for i in uploader.list_staged_videos(channel_id=cid) if i.get("status") != "published"]
                if len(pending_items) < target_min:
                    ch_list = get_monitored_channels(channel_id=cid)
                    print(f"[watchdog:{cid}] ⚡ Continuous Engine: {len(pending_items)}/{target_min} pending. Slicing top viral stream...")
                    self._process_continuous_fallback(ch_list, channel_id=cid)

        return new_found

    def _process_continuous_fallback(self, channels, channel_id="football"):
        """Picks top recent viral video from channel profile's catalog and slices fresh Shorts."""
        top_creators = channels or DEFAULT_CHANNELS
        
        sliced_catalog = load_sliced_catalog()
        chosen_video = None
        chosen_creator = None

        # Rotate through creators so we don't repeat the same creator continuously
        for i in range(len(top_creators)):
            c_idx = (self._creator_rotation_idx + i) % len(top_creators)
            creator = top_creators[c_idx]
            c_url = creator.get("streams_url") or creator["url"]
            print(f"[watchdog:{channel_id}] 🔍 Checking recent viral catalog for: {creator['name']}...")
            recent_vids = fetch_latest_channel_videos(c_url, max_results=5)
            
            for v in recent_vids:
                vid_id = v["id"]
                if vid_id not in sliced_catalog:
                    chosen_video = v
                    chosen_creator = creator["name"]
                    self._creator_rotation_idx = (c_idx + 1) % len(top_creators)
                    break
            
            if chosen_video:
                break

        if not chosen_video and top_creators:
            creator = top_creators[self._creator_rotation_idx % len(top_creators)]
            recent_vids = fetch_latest_channel_videos(creator["url"], max_results=3)
            if recent_vids:
                chosen_video = recent_vids[0]
                chosen_creator = creator["name"]
                self._creator_rotation_idx = (self._creator_rotation_idx + 1) % len(top_creators)

        if chosen_video:
            print(f"[watchdog:{channel_id}] 🔥 Selected Viral Drop: '{chosen_video['title']}' from {chosen_creator}")
            sliced_catalog[chosen_video["id"]] = {
                "title": chosen_video["title"],
                "creator": chosen_creator,
                "channel_profile": channel_id,
                "sliced_at": datetime.now().isoformat()
            }
            save_sliced_catalog(sliced_catalog)
            self._process_video(chosen_creator, chosen_video, is_brand_new=False, channel_id=channel_id)
        else:
            print(f"[watchdog:{channel_id}] All recent creator videos up to date.")

    def _process_video(self, channel_name, video_data, is_brand_new=True, channel_id="football"):
        prefix = "🚨 NEW DROP DETECTED" if is_brand_new else "⚡ CONTINUOUS ENGINE"
        prof = channel_profiles.get_profile(channel_id)
        print(f"[watchdog:{channel_id}] {prefix}: Launching {prof['edit_style']} Slicer for: {video_data['title']}")

        try:
            import telegram_notifier
            telegram_notifier.send_telegram(
                f"<b>{prefix} [{prof['short_label']}]: {channel_name}</b>\n\n"
                f"📹 <b>Title:</b> {video_data['title']}\n"
                f"🎬 <i>Style: {prof['edit_style']} (1080x1920 Full-Screen)</i>\n"
                f"📲 <i>Approval card arriving once rendered!</i>"
            )
        except Exception as e:
            print(f"[watchdog telegram alert error] {e}")

        try:
            from batch_clipper import run_batch_clipping
            staged_results = run_batch_clipping(
                video_data["url"],
                num_clips=4 if prof["edit_style"] == "kivro_football" else 6,
                clip_duration=28,
                channel_id=channel_id,
                edit_style=prof["edit_style"],
            )
            print(f"[watchdog:{channel_id}] ✅ Finished batch processing for {channel_name} ({len(staged_results)} clips staged)!")

            pending_items = [i for i in uploader.list_staged_videos(channel_id=channel_id) if i.get("status") != "published"]
            telegram_bot_daemon.send_batch_approval_reminder(len(pending_items))

            # Send WhatsApp alert
            whatsapp_msg = (
                f"🔥 PRIME PULSE - SHORTS READY FOR APPROVAL!\n\n"
                f"Creator: {channel_name}\n"
                f"Title: {video_data['title'][:40]}...\n"
                f"Queue: {len(pending_items)} videos waiting for 1-click scheduling!\n\n"
                f"👉 Approve at: http://localhost:5050"
            )
            whatsapp_notifier.send_whatsapp(whatsapp_msg)

        except Exception as e:
            print(f"[watchdog] ❌ Error processing video {video_data['url']}: {e}")

    def _check_peak_hour_reminders(self):
        """Sends a proactive reminder 45 minutes before peak publishing hours (12:00, 16:30, 20:30 IST)."""
        now_ist = datetime.now(IST_TZ)
        cur_min = now_ist.hour * 60 + now_ist.minute

        # Peak slots in minutes of day:
        # 12:00 -> 720 (Window: 11:15 - 11:45 -> 675 to 705)
        # 16:30 -> 990 (Window: 15:45 - 16:15 -> 945 to 975)
        # 20:30 -> 1230 (Window: 19:45 - 20:15 -> 1185 to 1215)
        reminder_windows = [
            (675, 705, "Today @ 12:00 PM IST"),
            (945, 975, "Today @ 04:30 PM IST"),
            (1185, 1215, "Tonight @ 08:30 PM IST")
        ]

        for start_min, end_min, slot_label in reminder_windows:
            if start_min <= cur_min <= end_min:
                # Check cooldown: at least 2.5 hours since last reminder
                if self.last_reminder_time:
                    elapsed_hours = (datetime.now() - self.last_reminder_time).total_seconds() / 3600
                    if elapsed_hours < 2.5:
                        return

                pending = [i for i in uploader.list_staged_videos() if i.get("status") != "published"]
                if pending:
                    print(f"[watchdog] ⏰ Peak Hour Reminder: Sending 1-tap approval reminder for {slot_label} ({len(pending)} pending clips)...")
                    self.last_reminder_time = datetime.now()
                    telegram_bot_daemon.send_batch_approval_reminder(len(pending), next_slot=slot_label)
                    whatsapp_notifier.send_whatsapp(
                        f"⏰ PRIME PULSE PEAK HOUR REMINDER!\n\n"
                        f"Peak traffic slot: {slot_label}\n"
                        f"You have {len(pending)} Shorts ready in queue.\n"
                        f"Authorize in 1 click at: http://localhost:5050"
                    )
                break

    def _run_loop(self):
        check_counter = 0
        while self.is_running:
            try:
                # Every 60 seconds check peak hour reminders
                self._check_peak_hour_reminders()

                # Every check_interval seconds run channel scan & continuous fallback
                if check_counter % self.check_interval == 0:
                    self.check_once()
            except Exception as e:
                print(f"[watchdog] Loop error: {e}")

            time.sleep(60)
            check_counter += 60

# Global watchdog instance
watchdog_daemon = ChannelWatchdog(check_interval_seconds=900)

if __name__ == "__main__":
    print("Testing Watchdog check...")
    res = watchdog_daemon.check_once()
    print("New videos found:", res)
