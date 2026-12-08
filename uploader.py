"""
Autonomous YouTube Uploader & Staging Module
Stages videos into a safe local queue for 1-click human verification before upload.
Integrates YouTube Data API v3 (OAuth 2.0) with automated fallback to local staging queue.
"""

import os
import shutil
import json
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STAGED_DIR = BASE_DIR / "staged"

import re
import channel_profiles

_SAFE_STAGE_RE = re.compile(r"^[a-zA-Z0-9_-]{3,90}$")


def _safe_stage_path(base_dir: Path, stage_id: str) -> Path | None:
    if not stage_id or not _SAFE_STAGE_RE.match(str(stage_id)):
        return None
    candidate = (base_dir / stage_id).resolve()
    if candidate.parent != base_dir.resolve():
        return None
    return candidate


def get_token_pickle_path(channel_id=None, user_id=None) -> Path:
    if user_id is not None:
        u_dir = _resolve_staged_dir(user_id=user_id)
        u_dir.mkdir(parents=True, exist_ok=True)
        return u_dir / "yt_token.pickle"
    return channel_profiles.get_profile(channel_id)["token_pickle"]

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube"
]

def load_config():
    config_path = BASE_DIR / "config.json"
    if config_path.exists():
        with open(config_path, "r") as f:
            return json.load(f)
    return {}

def _resolve_staged_dir(channel_id=None, user_id=None):
    if user_id is not None:
        return BASE_DIR / "staged_users" / f"user_{int(user_id)}"
    return channel_profiles.get_profile(channel_id)["staged_dir"]


def stage_video(video_path, thumbnail_path, package_manifest, topic_blueprint=None, channel_id=None, user_id=None):
    """
    Stages a completed video and its packaging into the user's or channel's local approval queue.
    """
    default_cid = "general" if load_config().get("saas_mode", True) else "football"
    active_cid = channel_id or package_manifest.get("channel_profile") or (topic_blueprint or {}).get("channel_profile") or default_cid
    staged_dir = _resolve_staged_dir(active_cid, user_id=user_id)
    staged_dir.mkdir(parents=True, exist_ok=True)
    import secrets
    timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    topic_id = (topic_blueprint or {}).get("id", "yt_short")
    stage_id = f"staged_{topic_id}_{timestamp_str}_{secrets.token_hex(2)}"
    
    target_dir = staged_dir / stage_id
    target_dir.mkdir(parents=True, exist_ok=True)

    # Copy video and thumbnail to staging directory
    dest_video = target_dir / "video.mp4"
    dest_thumb = target_dir / "thumbnail.jpg"

    if os.path.exists(video_path):
        shutil.copy2(video_path, dest_video)
    if os.path.exists(thumbnail_path):
        shutil.copy2(thumbnail_path, dest_thumb)
    clean_src = package_manifest.get("clean_video_path")
    if clean_src and os.path.exists(clean_src):
        shutil.copy2(clean_src, target_dir / "clean_no_subs.mp4")
    words_src = package_manifest.get("words_path")
    if words_src and os.path.exists(words_src):
        shutil.copy2(words_src, target_dir / "words.json")

    # Ensure synchronized slot for both YouTube and Instagram
    publish_at = package_manifest.get("publish_at")
    scheduled_display = package_manifest.get("scheduled_display")
    slot_index = package_manifest.get("scheduled_slot_index", 1)

    if not publish_at:
        try:
            import scheduler
            slots = scheduler.get_next_publishing_slots(1, channel_id=active_cid, user_id=user_id)
            if slots:
                publish_at = slots[0]["utc_rfc3339"]
                scheduled_display = slots[0]["ist_display"]
                slot_index = slots[0]["slot_index"]
        except Exception as se:
            print(f"[STAGING NOTICE] Could not auto-assign slot: {se}")

    staged_data = {
        "id": stage_id,
        "channel_profile": active_cid,
        "edit_style": package_manifest.get("edit_style", channel_profiles.get_profile(active_cid)["edit_style"]),
        "created_at": datetime.datetime.now().isoformat(),
        "status": "pending_approval",  # pending_approval | approved | published
        "title": package_manifest.get("title", "Untitled Short"),
        "title_alternatives": package_manifest.get("title_alternatives", []),
        "description": package_manifest.get("description", ""),
        "instagram_caption": package_manifest.get("instagram_caption", ""),
        "pinned_comment": package_manifest.get("pinned_comment", ""),
        "first_comment": package_manifest.get("first_comment", ""),
        "tags": package_manifest.get("tags", []),
        "category_id": package_manifest.get("category_id", "17" if active_cid == "football" else "24"),
        "privacy_status": package_manifest.get("privacy_status", "private"),
        "video_file": "video.mp4",
        "thumbnail_file": "thumbnail.jpg",
        "publish_at": publish_at,
        "scheduled_display": scheduled_display,
        "scheduled_slot_index": slot_index,
        "instagram_status": "pending_approval",
        "instagram_publish_at": publish_at,
        "instagram_scheduled_display": scheduled_display,
        "youtube_video_id": None,
        "youtube_url": None,
        "topic_blueprint": topic_blueprint or {},
        "transcript": package_manifest.get("transcript", ""),
        "duration": package_manifest.get("duration", 35),
        "audio_energy": package_manifest.get("audio_energy", 0),
        "virality_score": package_manifest.get("virality_score"),
        "aspect_ratio": package_manifest.get("aspect_ratio", "9:16"),
        "caption_preset": package_manifest.get("caption_preset", "opus_hormozi"),
        "highlight_color": package_manifest.get("highlight_color", ""),
        "watermark_text": package_manifest.get("watermark_text", "HOOKLAB"),
        "user_id": user_id,
    }

    manifest_path = target_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(staged_data, f, indent=2)

    print(f"[STAGING:{active_cid}] Video staged successfully: {stage_id}")
    print(f"[STAGING:{active_cid}] Safe Status: PENDING HUMAN APPROVAL")
    return staged_data

def list_staged_videos(channel_id=None, user_id=None):
    """Lists all videos in the staging queue (isolated per user_id when provided)."""
    if user_id is not None:
        dirs = [_resolve_staged_dir(user_id=user_id)]
    elif channel_id == "all":
        dirs = [p["staged_dir"] for p in channel_profiles.CHANNEL_PROFILES.values()]
    else:
        dirs = [_resolve_staged_dir(channel_id)]

    items = []
    for s_dir in dirs:
        if not s_dir.exists():
            continue
        for item_dir in s_dir.iterdir():
            if item_dir.is_dir():
                manifest_file = item_dir / "manifest.json"
                if manifest_file.exists():
                    try:
                        with open(manifest_file, "r", encoding="utf-8") as f:
                            data = json.load(f)
                            data["dir_path"] = str(item_dir)
                            data.setdefault("channel_profile", "football" if s_dir == STAGED_DIR else "speed")
                            items.append(data)
                    except Exception as e:
                        print(f"[STAGING ERROR] Failed to read {manifest_file}: {e}")

    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items

def get_staged_video(stage_id, channel_id=None, user_id=None):
    """Retrieves a specific staged video by ID (scoped to user_id when provided)."""
    if user_id is not None:
        s_dir = _resolve_staged_dir(user_id=user_id)
        item_dir = _safe_stage_path(s_dir, stage_id)
        if not item_dir:
            return None
        manifest_path = item_dir / "manifest.json"
        if manifest_path.exists():
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                data["dir_path"] = str(item_dir)
                return data
        return None
    cid = channel_id or channel_profiles.infer_channel_from_stage_id(stage_id)
    s_dir = _resolve_staged_dir(cid)
    item_dir = _safe_stage_path(s_dir, stage_id)
    if not item_dir:
        return None
    manifest_path = item_dir / "manifest.json"
    if manifest_path.exists():
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            data["dir_path"] = str(item_dir)
            data.setdefault("channel_profile", cid)
            return data
    return None

def update_staged_video(stage_id, updates, channel_id=None, user_id=None):
    """Updates metadata of a staged video."""
    if user_id is not None:
        s_dir = _resolve_staged_dir(user_id=user_id)
        item_dir = _safe_stage_path(s_dir, stage_id)
        if not item_dir:
            return None
        manifest_path = item_dir / "manifest.json"
        if manifest_path.exists():
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            data.update(updates)
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            return data
        return None
    cid = channel_id or channel_profiles.infer_channel_from_stage_id(stage_id)
    s_dir = _resolve_staged_dir(cid)
    item_dir = _safe_stage_path(s_dir, stage_id)
    if not item_dir:
        return None
    manifest_path = item_dir / "manifest.json"
    if manifest_path.exists():
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.update(updates)
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        return data
    return None

def delete_staged_video(stage_id, channel_id=None, user_id=None):
    """Permanently deletes a staged video directory."""
    if user_id is not None:
        target_dir = _safe_stage_path(_resolve_staged_dir(user_id=user_id), stage_id)
        if target_dir and target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
            return True
        return False
    cid = channel_id or channel_profiles.infer_channel_from_stage_id(stage_id)
    target_dir = _safe_stage_path(_resolve_staged_dir(cid), stage_id)
    if target_dir and target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
        return True
    return False

def authenticate_youtube(credentials_path, channel_id=None, user_id=None, interactive=False):
    """
    Authenticates with YouTube Data API v3 for the selected user/channel profile.
    Never blocks web requests with local browser OAuth unless interactive=True.
    """
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        import pickle

        token_pickle = get_token_pickle_path(channel_id=channel_id, user_id=user_id)
        creds = None

        if token_pickle.exists():
            with open(token_pickle, "rb") as token:
                creds = pickle.load(token)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
                with open(token_pickle, "wb") as token:
                    pickle.dump(creds, token)
            elif interactive and os.path.exists(credentials_path):
                flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
                creds = flow.run_local_server(port=0)
                with open(token_pickle, "wb") as token:
                    pickle.dump(creds, token)
            else:
                return None

        return build("youtube", "v3", credentials=creds)
    except Exception as e:
        print(f"[YOUTUBE AUTH NOTICE] OAuth client not yet initialized ({e}).")
        return None

def get_authenticated_service(channel_id=None):
    """Returns an authenticated YouTube Data API v3 service or None."""
    config = load_config()
    creds_path = BASE_DIR / config.get("youtube_credentials_path", "client_secret.json")
    return authenticate_youtube(str(creds_path), channel_id=channel_id)

def publish_to_youtube(stage_id, privacy_status="private", channel_id=None, user_id=None):
    """
    Publishes or stages live to YouTube upon 1-click human approval.
    """
    staged = get_staged_video(stage_id, channel_id=channel_id, user_id=user_id)
    if not staged:
        return {"success": False, "error": f"Staged ID {stage_id} not found."}

    active_cid = channel_id or staged.get("channel_profile") or channel_profiles.infer_channel_from_stage_id(stage_id)
    config = load_config()
    creds_path = BASE_DIR / config.get("youtube_credentials_path", "client_secret.json")

    video_path = Path(staged["dir_path"]) / staged["video_file"]
    thumb_path = Path(staged["dir_path"]) / staged["thumbnail_file"]

    youtube = authenticate_youtube(str(creds_path), channel_id=active_cid, user_id=user_id, interactive=False)

    if youtube:
        try:
            from googleapiclient.http import MediaFileUpload

            print(f"[YOUTUBE] Uploading to YouTube API as {privacy_status}...")
            status_obj = {
                "privacyStatus": "private" if staged.get("publish_at") else privacy_status,
                "selfDeclaredMadeForKids": False
            }
            if staged.get("publish_at"):
                try:
                    raw_pub = staged["publish_at"].strip().replace("Z", "+00:00")
                    pub_dt = datetime.datetime.fromisoformat(raw_pub)
                    if pub_dt.tzinfo is None:
                        pub_dt = pub_dt.replace(tzinfo=datetime.timezone.utc)
                    now_utc = datetime.datetime.now(datetime.timezone.utc)
                    if pub_dt > now_utc + datetime.timedelta(seconds=60):
                        status_obj["publishAt"] = pub_dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                        print(f"[YOUTUBE] Setting Scheduled Release: {status_obj['publishAt']}")
                    else:
                        status_obj["privacyStatus"] = privacy_status
                except Exception:
                    status_obj["publishAt"] = staged["publish_at"]

            body = {
                "snippet": {
                    "title": staged["title"],
                    "description": staged["description"],
                    "tags": staged["tags"],
                    "categoryId": staged.get("category_id", "24")
                },
                "status": status_obj
            }

            media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True)
            request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
            response = request.execute()
            video_id = response.get("id")

            # Upload thumbnail if available
            if thumb_path.exists():
                try:
                    thumb_media = MediaFileUpload(str(thumb_path))
                    youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
                except Exception as te:
                    print(f"[YOUTUBE NOTICE] Thumbnail upload skipped: {te}")

            youtube_url = f"https://youtu.be/{video_id}"
            
            # Post viral engagement first comment
            try:
                import commenter
                commenter.post_first_comment(youtube, video_id, staged.get("first_comment"), title=staged["title"])
            except Exception as ce:
                print(f"[YOUTUBE NOTICE] First comment skipped: {ce}")

            update_staged_video(stage_id, {
                "status": "published",
                "youtube_video_id": video_id,
                "youtube_url": youtube_url,
                "published_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }, channel_id=active_cid, user_id=user_id)

            # Register live YouTube ID with Algorithm Brain for post-upload profiling
            try:
                import algorithm_brain
                staged_data = get_staged_video(stage_id, channel_id=active_cid, user_id=user_id) or {}
                dna = staged_data.get("algo_dna", {})
                dna["published_at"] = datetime.datetime.now().isoformat()
                dna["youtube_video_id"] = video_id
                algorithm_brain.record_video_dna(stage_id, dna)
            except Exception as b_err:
                print(f"[algo_brain notice] {b_err}")

            return {"success": True, "published": True, "youtube_url": youtube_url, "video_id": video_id}
        except Exception as e:
            print(f"[YOUTUBE UPLOAD ERROR] {e}")
            return {"success": False, "error": str(e)}
    else:
        # Graceful fallback: Mark approved & simulated publish in staging manifest
        print(f"[STAGING] Approved locally. Credentials file '{creds_path.name}' not yet configured.")
        update_staged_video(stage_id, {
            "status": "approved",
            "approved_at": datetime.datetime.now().isoformat(),
            "notice": "Approved by user. Ready for automated broadcast once client_secret.json is linked."
        }, channel_id=active_cid, user_id=user_id)
        return {
            "success": True,
            "published": False,
            "status": "approved",
            "message": "Video marked APPROVED in local queue. Ready for upload whenever YouTube API credentials are provided."
        }

if __name__ == "__main__":
    print("[TEST] Listing staged videos...")
    staged_list = list_staged_videos()
    print(f"[TEST] Found {len(staged_list)} staged videos.")
