"""
24/7 Automated Comment Reply Engine for Prime Pulse Clips
Monitors published YouTube Shorts and Instagram Reels,
detects incoming viewer comments, and auto-replies with
natural creator banter to trigger secondary views & algorithm push.
"""

import os
import re
import sys
import time
import json
import random
import threading
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
HISTORY_FILE = BASE_DIR / "output" / "comment_replies_history.json"
CONFIG_PATH = BASE_DIR / "config.json"

def load_config():
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def load_history():
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "replied_ids": [],
        "total_replies_youtube": 0,
        "total_replies_instagram": 0,
        "recent_replies": []
    }

def save_history(history):
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        # Keep last 500 IDs to avoid huge file
        if len(history["replied_ids"]) > 500:
            history["replied_ids"] = history["replied_ids"][-500:]
        if len(history.get("recent_replies", [])) > 50:
            history["recent_replies"] = history["recent_replies"][-50:]
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2)
    except Exception as e:
        print(f"[comment_reply] Warning saving history: {e}")

SPAM_PATTERNS = [
    r"https?://",
    r"t\.me/",
    r"telegram",
    r"whatsapp",
    r"check\s*bio",
    r"free\s*robux",
    r"crypto",
    r"dm\s*me",
    r"follow\s*me\s*back",
    r"sub\s*4\s*sub",
    r"onlyfans",
    r"promot"
]

def is_spam_or_toxic(text: str) -> bool:
    if not text or len(text.strip()) < 2:
        return True
    lower = text.lower()
    for pat in SPAM_PATTERNS:
        if re.search(pat, lower):
            return True
    return False

def generate_smart_reply(comment_text: str, video_title: str = "", platform: str = "youtube") -> str:
    """
    Generates natural, human-written Gen-Z creator banter based on comment intent.
    """
    lower = comment_text.lower().strip()
    
    # 1. Early gang
    if any(k in lower for k in ["first", "early", "1st", "notification", "notif"]):
        options = [
            "W early gang 👑",
            "legend for being here early 🔥",
            "first to witness the chaos ⚡",
            "early squad never misses 🤝"
        ]
        return random.choice(options)
    
    # 2. Laughter / Wild moment
    if any(k in lower for k in ["lmao", "lmfao", "lol", "crying", "dead", "dying", "😭", "💀", "wild", "insane", "crazy", "wheezing"]):
        options = [
            "bro was fighting for his life fr 😭",
            "he really thought he had it lmaooo 💀",
            "the end had me in tears 😭",
            "crying at this reaction fr 💀",
            "bro was not ready for that 😭",
            "still can't get over his face at the end 💀"
        ]
        return random.choice(options)
        
    # 3. Questions about stream / song / part 2
    if any(k in lower for k in ["song", "track", "music", "beat", "bgm"]):
        options = [
            "track is phonk beat layered by @prime.pulse.clips 🔥",
            "phonk loop in bio! ⚡ more dropping today",
            "beat goes crazy right? follow for daily clips 🔥"
        ]
        return random.choice(options)

    if any(k in lower for k in ["part 2", "part 3", "next part", "more", "full"]):
        options = [
            "next part is already queued for today! 🔔 make sure to follow",
            "dropping the next part at peak time today ⚡ stay tuned!",
            "queued up in the studio right now! 🔥"
        ]
        return random.choice(options)

    if any(k in lower for k in ["who", "stream", "creator", "speed", "gta"]):
        options = [
            "from his vice city stream! more chaos queued on the channel 🎮",
            "speed's streams are unhinged lmaooo 💀 part 2 coming up!",
            "check out our feed for more daily unfiltered moments ⚡"
        ]
        return random.choice(options)

    # 4. Hype / Appreciation
    if re.search(r"\b(?:goat|w|fire|clean|best|good|love)\b", lower) or any(e in lower for e in ["🔥", "👑", "⚡"]):
        options = [
            "appreciate you watching! ⚡ more dropping today",
            "W viewer 👑 stay tuned for daily drops!",
            "respect brother! 🔥",
            "you already know 🤝"
        ]
        return random.choice(options)

    # 5. Skeptical / Debate
    if any(k in lower for k in ["fake", "scripted", "cap", "nah", "no way"]):
        options = [
            "bro watching in 144p 💀",
            "still got you watching though 😭",
            "honestly valid point lmaooo 🤝",
            "he really did that live though 💀"
        ]
        return random.choice(options)

    # 6. Contextual AI reply via free LLM router (fallback to natural banter)
    try:
        import llm_router
        if llm_router.has_available_provider() and len(comment_text.strip()) >= 6:
            ai_reply = llm_router.chat_completion(
                "Reply to a short-form video viewer comment in 1 natural casual sentence (max 12 words, no hashtags, friendly creator tone).",
                f"Video title: {video_title[:100]}\nPlatform: {platform}\nViewer comment: {comment_text[:240]}",
                temperature=0.65,
                max_tokens=45,
                timeout=6.0,
                task="fast",
            )
            if ai_reply:
                return ai_reply.strip().strip('"')[:140]
    except Exception:
        pass

    # 7. Default natural banter
    general_replies = [
        "honestly facts 💀",
        "nah you're not wrong lmaooo 😭",
        "valid point fr 🤝",
        "bro noticed that too 💀",
        "appreciate you tuning in ⚡"
    ]
    return random.choice(general_replies)

class CommentReplyDaemon(threading.Thread):
    def __init__(self, interval_seconds=180):
        super().__init__(daemon=True)
        self.interval_seconds = interval_seconds
        self.is_running = False
        self._stop_event = threading.Event()
        self.last_check_time = None
        self.last_replies_batch = []

    def run(self):
        self.is_running = True
        print(f"[comment_reply] 🚀 24/7 Auto-Comment Reply Daemon started! (Polling every {self.interval_seconds}s)", flush=True)

        while not self._stop_event.is_set():
            try:
                cfg = load_config()
                if cfg.get("enable_auto_comment_reply", True):
                    self.process_replies_cycle()
            except Exception as e:
                print(f"[comment_reply] Error in cycle: {e}", flush=True)

            self._stop_event.wait(self.interval_seconds)

        self.is_running = False
        print("[comment_reply] Daemon stopped.", flush=True)

    def stop(self):
        self._stop_event.set()

    def process_replies_cycle(self):
        self.last_check_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        history = load_history()
        replied_set = set(history.get("replied_ids", []))
        new_replies_this_cycle = 0

        # 1. Process YouTube Comments
        try:
            import uploader
            youtube_service = uploader.get_authenticated_service()
            if youtube_service:
                yt_count = self._reply_youtube(youtube_service, history, replied_set)
                new_replies_this_cycle += yt_count
        except Exception as yte:
            pass

        # 2. Process Instagram Comments
        try:
            import instagram_publisher
            if instagram_publisher.is_logged_in():
                ig_cl = instagram_publisher.get_instagram_client()
                if ig_cl:
                    ig_count = self._reply_instagram(ig_cl, history, replied_set)
                    new_replies_this_cycle += ig_count
        except Exception as ige:
            pass

        if new_replies_this_cycle > 0:
            save_history(history)
            print(f"[comment_reply] ✅ Cycle completed: Sent {new_replies_this_cycle} human replies across platforms!", flush=True)

    def _reply_youtube(self, service, history, replied_set, max_replies=3):
        import uploader
        count = 0
        staged_items = uploader.list_staged_videos()
        published_items = [it for it in staged_items if it.get("status") == "published" and it.get("youtube_video_id")]

        # Check latest 5 published videos
        for item in published_items[:5]:
            if count >= max_replies:
                break
            video_id = item["youtube_video_id"]
            video_title = item.get("title", "")

            try:
                threads_res = service.commentThreads().list(
                    part="snippet",
                    videoId=video_id,
                    maxResults=8,
                    order="time"
                ).execute()

                for thread in threads_res.get("items", []):
                    if count >= max_replies:
                        break
                    
                    comment_id = thread["id"]
                    if comment_id in replied_set:
                        continue

                    # If thread already has replies, skip
                    if thread["snippet"].get("totalReplyCount", 0) > 0:
                        replied_set.add(comment_id)
                        continue

                    top_comment = thread["snippet"]["topLevelComment"]["snippet"]
                    author_name = top_comment.get("authorDisplayName", "viewer")
                    text = top_comment.get("textDisplay", "")

                    # Safety check: ignore spam or toxic
                    if is_spam_or_toxic(text):
                        replied_set.add(comment_id)
                        continue

                    reply_text = generate_smart_reply(text, video_title, platform="youtube")
                    
                    # Post reply
                    body = {
                        "snippet": {
                            "parentId": comment_id,
                            "textOriginal": reply_text
                        }
                    }
                    service.comments().insert(part="snippet", body=body).execute()

                    replied_set.add(comment_id)
                    history["replied_ids"].append(comment_id)
                    history["total_replies_youtube"] = history.get("total_replies_youtube", 0) + 1
                    
                    entry = {
                        "platform": "youtube",
                        "video_title": video_title[:35],
                        "author": author_name,
                        "comment": text[:60],
                        "reply": reply_text,
                        "timestamp": datetime.now().strftime("%I:%M %p")
                    }
                    history.setdefault("recent_replies", []).append(entry)
                    self.last_replies_batch.append(entry)
                    count += 1
                    print(f"[comment_reply] [YouTube] Replied to '{author_name}': \"{reply_text}\"", flush=True)
                    time.sleep(random.uniform(5.0, 12.0))

            except Exception as e:
                # Quota or disabled comments
                pass

        return count

    def _reply_instagram(self, cl, history, replied_set, max_replies=3):
        import uploader
        count = 0
        cfg = load_config()
        my_username = cfg.get("instagram_username", "prime.pulse.clips").lower()
        staged_items = uploader.list_staged_videos()
        ig_items = [it for it in staged_items if it.get("instagram_status") == "published" and it.get("instagram_media_id")]

        for item in ig_items[:5]:
            if count >= max_replies:
                break
            media_id = item["instagram_media_id"]
            video_title = item.get("title", "")

            try:
                comments = cl.media_comments(media_id, amount=8)
                for c in comments:
                    if count >= max_replies:
                        break
                    
                    comment_pk = str(c.pk)
                    if comment_pk in replied_set:
                        continue

                    author_username = getattr(c.user, "username", "").lower()
                    if author_username == my_username:
                        replied_set.add(comment_pk)
                        continue

                    text = c.text or ""
                    if is_spam_or_toxic(text):
                        replied_set.add(comment_pk)
                        continue

                    reply_text = generate_smart_reply(text, video_title, platform="instagram")
                    
                    try:
                        # Like comment
                        cl.comment_like(c.pk)
                    except Exception:
                        pass

                    # Reply to comment
                    cl.comment_reply(media_id, c.pk, reply_text)

                    replied_set.add(comment_pk)
                    history["replied_ids"].append(comment_pk)
                    history["total_replies_instagram"] = history.get("total_replies_instagram", 0) + 1

                    entry = {
                        "platform": "instagram",
                        "video_title": video_title[:35],
                        "author": author_username,
                        "comment": text[:60],
                        "reply": reply_text,
                        "timestamp": datetime.now().strftime("%I:%M %p")
                    }
                    history.setdefault("recent_replies", []).append(entry)
                    self.last_replies_batch.append(entry)
                    count += 1
                    print(f"[comment_reply] [Instagram] Replied to '@{author_username}': \"{reply_text}\"", flush=True)
                    time.sleep(random.uniform(5.0, 12.0))

            except Exception:
                pass

        return count

    def get_status(self):
        history = load_history()
        return {
            "is_running": self.is_running,
            "last_check_time": self.last_check_time,
            "total_replies_youtube": history.get("total_replies_youtube", 0),
            "total_replies_instagram": history.get("total_replies_instagram", 0),
            "total_replies_all": history.get("total_replies_youtube", 0) + history.get("total_replies_instagram", 0),
            "recent_replies": history.get("recent_replies", [])[-6:]
        }

reply_daemon = CommentReplyDaemon(interval_seconds=180)
