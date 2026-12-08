"""
Autonomous Instagram Reels Publisher Module for Prime Pulse Clips
Integrates instagrapi for seamless, zero-manual-effort cross-posting:
- Secure local session caching (ig_session.json)
- Automatic 9:16 vertical Reel publishing
- 2FA / Challenge-aware authentication flow
- Automatic caption, hashtag, and sound optimization
- Fallback / companion to YouTube Uploader
"""

import os
import sys
import json
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SESSION_FILE = BASE_DIR / "ig_session.json"
CONFIG_PATH = BASE_DIR / "config.json"
STAGED_DIR = BASE_DIR / "staged"

import channel_profiles


def _session_file_for(channel_id=None, user_id=None) -> Path:
    if user_id is not None:
        u_dir = BASE_DIR / "staged_users" / f"user_{int(user_id)}"
        u_dir.mkdir(parents=True, exist_ok=True)
        return u_dir / "ig_session.json"
    return channel_profiles.get_profile(channel_id)["ig_session"]

def load_config():
    import config_loader
    return config_loader.load_config()

def save_config(updates):
    import config_loader
    cfg = load_config()
    cfg.update(updates)
    config_loader.save_config(cfg)
    return cfg

def get_instagram_client(channel_id=None):
    """Instantiates an instagrapi Client with cached session settings if available."""
    from instagrapi import Client
    cl = Client()
    cl.delay_range = [1, 3]
    sfile = _session_file_for(channel_id)
    if sfile.exists():
        try:
            cl.load_settings(str(sfile))
        except Exception as e:
            print(f"[instagram] Warning loading session settings: {e}")
    return cl

def is_logged_in(channel_id=None, user_id=None):
    """Checks whether the Instagram session is active and authenticated."""
    sfile = _session_file_for(channel_id, user_id=user_id)
    if not sfile.exists():
        return False
    try:
        from instagrapi import Client
        cl = Client()
        cl.load_settings(str(sfile))
        cl.get_timeline_feed()
        return True
    except Exception:
        try:
            from instagrapi import Client
            cl = Client()
            cl.load_settings(str(sfile))
            return bool(cl.user_id)
        except Exception:
            return False

def login_instagram(username, password, verification_code=None, channel_id=None, user_id=None):
    """
    Authenticates to Instagram, handles 2FA/challenge if needed, and saves session.
    """
    from instagrapi import Client
    from instagrapi.exceptions import (
        TwoFactorRequired,
        BadPassword,
        ChallengeRequired,
        FeedbackRequired,
    )

    cl = Client()
    cl.delay_range = [1, 3]
    sfile = _session_file_for(channel_id, user_id=user_id)

    if sfile.exists():
        try:
            cl.load_settings(str(sfile))
        except Exception:
            pass

    try:
        if verification_code:
            cl.login(username, password, verification_code=str(verification_code).strip())
        else:
            cl.login(username, password)

        cl.dump_settings(str(sfile))
        if user_id is None and (not channel_id or channel_id == "football"):
            save_config({
                "instagram_username": username,
                "enable_instagram_autopost": True
            })
        print(f"[instagram] ✅ Successfully logged in as @{username} and saved session!")
        return {"success": True, "message": f"Successfully authenticated as @{username}"}

    except TwoFactorRequired:
        print("[instagram] 🔐 Two-Factor Authentication (2FA) Required!")
        return {
            "success": False,
            "requires_2fa": True,
            "message": "Two-factor authentication code required. Please supply the 6-digit OTP code."
        }
    except BadPassword:
        return {"success": False, "message": "Incorrect password. Please verify credentials."}
    except ChallengeRequired as e:
        return {
            "success": False,
            "requires_challenge": True,
            "message": f"Instagram security challenge triggered: {e}. Check your Instagram app or email."
        }
    except Exception as e:
        init_str = str(getattr(e, "caa_initial_outcome", ""))
        err_msg = str(e)
        if "Incorrect password" in init_str or "wrong_password" in init_str or "Incorrect password" in err_msg:
            return {"success": False, "message": "Incorrect password. Instagram reported that the password entered is incorrect for this account."}
        return {"success": False, "message": f"Login failed: {str(e)}"}

def login_with_sessionid(sessionid, channel_id=None, user_id=None):
    """Logs in directly using a web sessionid cookie from instagram.com without password."""
    from instagrapi import Client
    cl = Client()
    sfile = _session_file_for(channel_id, user_id=user_id)
    try:
        cl.login_by_sessionid(sessionid.strip())
        cl.dump_settings(str(sfile))
        username = cl.username or "instagram_user"
        if user_id is None and (not channel_id or channel_id == "football"):
            save_config({
                "instagram_username": username,
                "enable_instagram_autopost": True
            })
        print(f"[instagram] ✅ Successfully authenticated via sessionid as @{username}!")
        return {"success": True, "message": f"Successfully authenticated via sessionid as @{username}"}
    except Exception as e:
        return {"success": False, "message": f"Session ID authentication failed: {str(e)}"}


def logout_instagram(channel_id=None, user_id=None):
    """Removes cached session."""
    sfile = _session_file_for(channel_id, user_id=user_id)
    if sfile.exists():
        try:
            sfile.unlink()
        except Exception:
            pass
    if user_id is None and (not channel_id or channel_id == "football"):
        save_config({"instagram_username": ""})
    return {"success": True, "message": "Instagram session cleared."}

def format_instagram_caption(title, description="", tags=None):
    """Formats viral Instagram Reel caption with authentic human tone, line breaks, and hashtags."""
    try:
        import human_copywriter
        pkg = human_copywriter.generate_human_social_package(title)
        return pkg["ig_caption"]
    except Exception:
        pass

    tags = tags or ["reels", "viral", "trending", "explore", "reelsinstagram"]
    clean_tags = []
    for t in tags:
        t_clean = t.replace("#", "").strip()
        if t_clean:
            clean_tags.append(f"#{t_clean}")

    for default_tag in ["#reels", "#viral", "#explorepage", "#fyp", "#trending"]:
        if default_tag not in clean_tags:
            clean_tags.append(default_tag)

    tag_str = " ".join(clean_tags[:8])

    caption = (
        f"{title}\n\n"
        f"rate his reaction 1-10 honestly 💀\n\n"
        f".\n"
        f".\n"
        f"{tag_str}"
    )
    return caption

def publish_reel(video_path, caption="", thumbnail_path=None, channel_id=None, user_id=None):
    """Uploads a vertical 9:16 video as an Instagram Reel using cached session."""
    from instagrapi import Client
    sfile = _session_file_for(channel_id, user_id=user_id)
    if not sfile.exists():
        return {"success": False, "error": "Instagram not connected. Please login first."}

    cl = Client()
    cl.load_settings(str(sfile))

    vpath = Path(video_path)
    if not vpath.exists():
        return {"success": False, "error": f"Video file not found at {video_path}"}

    tpath = Path(thumbnail_path) if thumbnail_path and Path(thumbnail_path).exists() else None

    try:
        print(f"[instagram] 📤 Uploading Reel: {vpath.name}...")
        media = cl.clip_upload(
            path=str(vpath),
            caption=caption,
            thumbnail=str(tpath) if tpath else None
        )

        media_code = getattr(media, "code", "")
        media_id = getattr(media, "id", "")
        reel_url = f"https://www.instagram.com/reel/{media_code}/" if media_code else "https://www.instagram.com"

        print(f"[instagram] 🚀 REEL PUBLISHED SUCCESSFULLY: {reel_url}")
        return {
            "success": True,
            "media_id": str(media_id),
            "media_code": media_code,
            "reel_url": reel_url
        }
    except Exception as e:
        print(f"[instagram] ❌ Reel upload error: {e}")
        return {"success": False, "error": str(e)}

def publish_staged_to_instagram(stage_id, channel_id=None, user_id=None):
    """
    Publishes a staged video folder to Instagram Reels and updates manifest.json.
    """
    import uploader
    data = uploader.get_staged_video(stage_id, channel_id=channel_id, user_id=user_id)
    if not data:
        return {"success": False, "error": f"Staged clip {stage_id} not found"}

    active_cid = channel_id or data.get("channel_profile") or channel_profiles.infer_channel_from_stage_id(stage_id)
    target_dir = Path(data["dir_path"])
    manifest_path = target_dir / "manifest.json"

    video_file = target_dir / data.get("video_file", "video.mp4")
    thumbnail_file = target_dir / data.get("thumbnail_file", "thumbnail.jpg")

    caption = data.get("instagram_caption")
    if not caption:
        caption = format_instagram_caption(
            title=data.get("title", "Viral Clip"),
            description=data.get("description", ""),
            tags=data.get("tags", [])
        )

    res = publish_reel(
        video_path=video_file,
        caption=caption,
        thumbnail_path=thumbnail_file,
        channel_id=active_cid,
        user_id=user_id,
    )

    if res.get("success"):
        import datetime
        data["instagram_status"] = "published"
        data["instagram_reel_url"] = res.get("reel_url")
        data["instagram_media_id"] = res.get("media_id")
        data["instagram_published_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    return res

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Instagram Reels Autonomous Publisher")
    parser.add_argument("--login", action="store_true", help="Log in to Instagram")
    parser.add_argument("--username", type=str, help="Instagram username")
    parser.add_argument("--password", type=str, help="Instagram password")
    parser.add_argument("--code", type=str, help="2FA code")
    parser.add_argument("--status", action="store_true", help="Check login status")
    parser.add_argument("--stage_id", type=str, help="Staged video ID to publish")
    args = parser.parse_args()

    if args.login:
        if not args.username or not args.password:
            print("Please provide --username and --password")
        else:
            result = login_instagram(args.username, args.password, args.code)
            print(json.dumps(result, indent=2))
    elif args.status:
        logged = is_logged_in()
        cfg = load_config()
        print(f"Instagram Logged In: {logged} (User: {cfg.get('instagram_username', 'None')})")
    elif args.stage_id:
        res = publish_staged_to_instagram(args.stage_id)
        print(json.dumps(res, indent=2))
