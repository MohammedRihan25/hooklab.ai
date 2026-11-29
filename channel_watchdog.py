"""
Autonomous 24/7 Channel Watchdog Daemon for Prime Pulse Clips
Monitors target top viral creators (IShowSpeed, Ronaldo, MrBeast, Kai Cenat).
Detects new uploads/streams -> Automatically triggers 10+ clip batch slicing -> Schedules 3/day -> Alerts WhatsApp!
"""

import os
import sys
import time
import json
import subprocess
import threading
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
CHANNELS_FILE = BASE_DIR / "output" / "monitored_channels.json"
SEEN_VIDEOS_FILE = BASE_DIR / "output" / "seen_videos.json"
CONFIG_FILE = BASE_DIR / "config.json"

DEFAULT_CHANNELS = [
    {"name": "IShowSpeed", "url": "https://www.youtube.com/@IShowSpeed/videos", "streams_url": "https://www.youtube.com/@IShowSpeed/streams"},
    {"name": "Cristiano Ronaldo (UR Cristiano)", "url": "https://www.youtube.com/@UR_Cristiano/videos", "streams_url": None},
    {"name": "MrBeast", "url": "https://www.youtube.com/@MrBeast/videos", "streams_url": None},
    {"name": "Kai Cenat Live", "url": "https://www.youtube.com/@KaiCenatLive/videos", "streams_url": "https://www.youtube.com/@KaiCenatLive/streams"},
    {"name": "CaseOh", "url": "https://www.youtube.com/@CaseOh_/videos", "streams_url": "https://www.youtube.com/@CaseOhLive/videos"},
    {"name": "Jynxzi", "url": "https://www.youtube.com/@Jynxzi/videos", "streams_url": "https://www.youtube.com/@JynxziLive/videos"},
    {"name": "Sketch", "url": "https://www.youtube.com/@thesketchreal/videos", "streams_url": None},
    {"name": "The Sidemen", "url": "https://www.youtube.com/@Sidemen/videos", "streams_url": "https://www.youtube.com/@MoreSidemen/videos"},
    {"name": "Lionel Messi & Inter Miami", "url": "https://www.youtube.com/@intermiamicf/videos", "streams_url": None},
    {"name": "Stokes Twins", "url": "https://www.youtube.com/@StokesTwins/videos", "streams_url": None},
    {"name": "Logan Paul (IMPAULSIVE)", "url": "https://www.youtube.com/@Impaulsive/videos", "streams_url": None}
]

def get_monitored_channels():
    if CHANNELS_FILE.exists():
        try:
            with open(CHANNELS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return DEFAULT_CHANNELS

def add_channel_to_watchdog(name, url, streams_url=None):
    channels = get_monitored_channels()
    # Check if already present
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

def fetch_latest_channel_videos(channel_url, max_results=3):
    """Uses yt-dlp to grab top 3 latest video metadata without downloading video stream."""
    cmd = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-single-json",
        "--playlist-end", str(max_results),
        "--no-update",
        channel_url
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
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
        self.recent_events = []

    def start(self):
        if self.is_running:
            return
        self.is_running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        print(f"[watchdog] 🚀 Channel Watchdog started! Checking every {self.check_interval}s.")

    def stop(self):
        self.is_running = False
        print("[watchdog] Channel Watchdog stopped.")

    def get_status(self):
        channels = get_monitored_channels()
        return {
            "running": self.is_running,
            "check_interval_seconds": self.check_interval,
            "last_check_time": self.last_check_time,
            "monitored_channels": [c["name"] for c in channels],
            "recent_events": self.recent_events[-10:]
        }

    def check_once(self):
        """Scans all monitored channels for new uploads."""
        seen = load_seen_videos()
        channels = get_monitored_channels()
        self.last_check_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[watchdog] 🔍 Scanning {len(channels)} target creators for new content...")
        
        new_found = []

        for ch in channels:
            name = ch["name"]
            urls = [ch["url"]]
            if ch.get("streams_url"):
                urls.append(ch["streams_url"])

            for u in urls:
                vids = fetch_latest_channel_videos(u, max_results=2)
                for v in vids:
                    vid_id = v["id"]
                    # If first run and seen is empty, seed it to avoid backlog explosion
                    if not seen:
                        seen.add(vid_id)
                        continue

                    if vid_id not in seen:
                        print(f"[watchdog] 🚨 NEW VIRAL DROP DETECTED from {name}: {v['title']} ({v['url']})")
                        seen.add(vid_id)
                        new_found.append((name, v))
                        self.recent_events.append({
                            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "channel": name,
                            "title": v["title"],
                            "url": v["url"]
                        })

        save_seen_videos(seen)

        # Trigger batch slicer for new drops
        for name, v in new_found:
            self._process_new_video(name, v)

        return new_found

    def _process_new_video(self, channel_name, video_data):
        print(f"[watchdog] ⚡ Launching Autonomous 10+ Batch Slicer for: {video_data['title']}")
        try:
            import telegram_notifier
            telegram_notifier.send_telegram(
                f"🚨 <b>NEW STREAM DETECTED: {channel_name}</b>\n\n"
                f"📹 <b>Title:</b> {video_data['title']}\n"
                f"⚡ <i>Auto-slicing 10+ viral Shorts with 50/50 B-Roll & Kinetic Captions in background...</i>\n\n"
                f"📲 <b>Mobile Dashboard:</b> http://192.168.1.11:5050"
            )
        except Exception as e:
            print(f"[watchdog telegram alert error] {e}")

        try:
            from batch_clipper import run_batch_clipping
            staged_dirs = run_batch_clipping(video_data["url"], num_clips=10, clip_duration=35)
            print(f"[watchdog] ✅ Finished processing {len(staged_dirs)} shorts for {channel_name}!")
        except Exception as e:
            print(f"[watchdog] ❌ Error processing video {video_data['url']}: {e}")

    def _run_loop(self):
        while self.is_running:
            try:
                self.check_once()
            except Exception as e:
                print(f"[watchdog] Loop error: {e}")
            for _ in range(self.check_interval):
                if not self.is_running:
                    break
                time.sleep(1)

# Global watchdog instance
watchdog_daemon = ChannelWatchdog(check_interval_seconds=900)

if __name__ == "__main__":
    print("Testing Watchdog check...")
    res = watchdog_daemon.check_once()
    print("New videos found:", res)
