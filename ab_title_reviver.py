"""
Automated A/B Title Reviver Engine for Prime Pulse Clips
Monitors published YouTube Shorts after 3 hours. If view velocity
is below threshold, automatically swaps to Alternative Title #2
via YouTube Data API to trigger a fresh algorithm recommendation push!
"""

import os
import sys
import time
import json
import threading
from pathlib import Path
from datetime import datetime, timedelta

BASE_DIR = Path(__file__).resolve().parent
STAGED_DIR = BASE_DIR / "staged"
CONFIG_PATH = BASE_DIR / "config.json"
HISTORY_FILE = BASE_DIR / "output" / "ab_title_history.json"

def load_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def load_ab_history():
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"rotations": [], "last_check": None}

def save_ab_history(history):
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2)
    except Exception as e:
        print(f"[ab_reviver] Warning saving history: {e}")

class ABTitleReviver(threading.Thread):
    def __init__(self, interval_seconds=600):
        super().__init__(daemon=True)
        self.interval_seconds = interval_seconds
        self.is_running = False
        self._stop_event = threading.Event()
        self.last_check_time = None

    def run(self):
        self.is_running = True
        print(f"[ab_reviver] 🚀 Automated A/B Title Reviver started! (Checking every {self.interval_seconds}s)", flush=True)

        while not self._stop_event.is_set():
            try:
                cfg = load_config()
                if cfg.get("enable_ab_title_reviver", True):
                    self.check_and_rotate_titles()
            except Exception as e:
                print(f"[ab_reviver] Error in cycle: {e}", flush=True)

            self._stop_event.wait(self.interval_seconds)

        self.is_running = False
        print("[ab_reviver] Daemon stopped.", flush=True)

    def stop(self):
        self._stop_event.set()

    def check_and_rotate_titles(self):
        self.last_check_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        import uploader
        service = uploader.get_authenticated_service()
        if not service:
            return

        staged_items = uploader.list_staged_videos()
        history = load_ab_history()
        history["last_check"] = self.last_check_time

        now = datetime.now()
        rotated_count = 0

        for item in staged_items:
            if item.get("status") != "published" or not item.get("youtube_video_id"):
                continue

            # Check if video was published at least 3 hours ago
            pub_at_str = item.get("published_at")
            if not pub_at_str:
                continue

            try:
                pub_dt = datetime.fromisoformat(pub_at_str.replace("Z", ""))
                age_hours = (now - pub_dt).total_seconds() / 3600.0
            except Exception:
                age_hours = 4.0

            # Only review videos between 2.5 and 36 hours old
            if not (2.5 <= age_hours <= 36.0):
                continue

            # Check if already rotated
            rotations = item.get("title_rotations", 0)
            if rotations >= 2:
                continue

            alts = item.get("title_alternatives", [])
            has_ai = False
            try:
                import llm_router
                has_ai = llm_router.has_available_provider()
            except Exception:
                has_ai = False
            if len(alts) < 2 and not has_ai:
                continue

            video_id = item["youtube_video_id"]
            current_title = item.get("title", "")

            # Query current video performance from YouTube API
            try:
                res = service.videos().list(part="snippet,statistics", id=video_id).execute()
                items = res.get("items", [])
                if not items:
                    continue

                stats = items[0].get("statistics", {})
                views = int(stats.get("viewCount", 0))

                # If view velocity is low (< 350 views after 3+ hours)
                if views < 350:
                    new_title = None
                    if has_ai:
                        try:
                            import llm_router
                            transcript_snip = (item.get("transcript") or "")[:600]
                            ai_title = llm_router.chat_completion(
                                "Rewrite an underperforming YouTube Shorts title into 1 high-CTR curiosity title (<= 70 chars, natural tone, include #Shorts at end, return ONLY the title text).",
                                f"Old title: {current_title}\nViews after {age_hours:.1f}h: {views}\nTranscript: {transcript_snip}",
                                temperature=0.6,
                                max_tokens=45,
                                timeout=8.0,
                                task="smart",
                            )
                            if ai_title:
                                first_line = " ".join(ai_title.splitlines()[:1]).strip()
                                if first_line.lower().startswith("title:"):
                                    first_line = first_line[6:].strip()
                                cleaned = first_line.strip('"').strip("'")[:95]
                                if cleaned and cleaned.lower() != current_title.lower():
                                    new_title = cleaned
                        except Exception:
                            pass

                    if not new_title and len(alts) >= 2:
                        # Select alternative title (Variant #2 or #3)
                        next_idx = (rotations + 1) % len(alts)
                        new_title = alts[next_idx]
                        if new_title == current_title and len(alts) > next_idx + 1:
                            new_title = alts[next_idx + 1]

                    if not new_title or new_title == current_title:
                        continue

                    print(f"[ab_reviver] 🎯 Video '{current_title}' has low traction ({views} views in {age_hours:.1f}h). Swapping title to: '{new_title}'...")

                    # Update snippet on YouTube
                    snippet = items[0]["snippet"]
                    snippet["title"] = new_title[:100]

                    service.videos().update(part="snippet", body={"id": video_id, "snippet": snippet}).execute()

                    # Record in staged manifest
                    item["title"] = new_title
                    item["title_rotations"] = rotations + 1
                    item["last_title_rotation"] = now.isoformat()
                    uploader.update_staged_video(item["id"], {
                        "title": new_title,
                        "title_rotations": item["title_rotations"],
                        "last_title_rotation": item["last_title_rotation"]
                    })

                    # Record history
                    rotation_record = {
                        "video_id": video_id,
                        "old_title": current_title,
                        "new_title": new_title,
                        "views_at_rotation": views,
                        "age_hours": round(age_hours, 1),
                        "rotated_at": now.strftime("%Y-%m-%d %I:%M %p")
                    }
                    history["rotations"].append(rotation_record)
                    rotated_count += 1

                    # Send Telegram Push alert
                    try:
                        import telegram_notifier
                        telegram_notifier.notify_ab_title_rotated(current_title, new_title, views, round(age_hours, 1))
                    except Exception:
                        pass

                    time.sleep(3)

            except Exception as e:
                print(f"[ab_reviver] Error inspecting video {video_id}: {e}")

        if rotated_count > 0:
            save_ab_history(history)
            print(f"[ab_reviver] ✅ A/B Title Reviver cycle complete: Rotated {rotated_count} titles!", flush=True)

    def get_status(self):
        history = load_ab_history()
        return {
            "is_running": self.is_running,
            "last_check_time": self.last_check_time or history.get("last_check"),
            "total_rotations": len(history.get("rotations", [])),
            "recent_rotations": history.get("rotations", [])[-5:]
        }

ab_reviver = ABTitleReviver(interval_seconds=600)
