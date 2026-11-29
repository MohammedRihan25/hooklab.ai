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

def stage_video(video_path, thumbnail_path, package_manifest, topic_blueprint=None):
    """
    Stages a completed video and its packaging into the local approval queue.
    Guarantees no video is published publicly without explicit human approval.
    """
    STAGED_DIR.mkdir(parents=True, exist_ok=True)
    timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    topic_id = (topic_blueprint or {}).get("id", "yt_short")
    stage_id = f"staged_{topic_id}_{timestamp_str}"
    
    target_dir = STAGED_DIR / stage_id
    target_dir.mkdir(parents=True, exist_ok=True)

    # Copy video and thumbnail to staging directory
    dest_video = target_dir / "video.mp4"
    dest_thumb = target_dir / "thumbnail.jpg"

    if os.path.exists(video_path):
        shutil.copy2(video_path, dest_video)
    if os.path.exists(thumbnail_path):
        shutil.copy2(thumbnail_path, dest_thumb)

    staged_data = {
        "id": stage_id,
        "created_at": datetime.datetime.now().isoformat(),
        "status": "pending_approval",  # pending_approval | approved | published
        "title": package_manifest.get("title", "Untitled Short"),
        "title_alternatives": package_manifest.get("title_alternatives", []),
        "description": package_manifest.get("description", ""),
        "tags": package_manifest.get("tags", []),
        "category_id": package_manifest.get("category_id", "28"),
        "privacy_status": package_manifest.get("privacy_status", "private"),
        "video_file": "video.mp4",
        "thumbnail_file": "thumbnail.jpg",
        "youtube_video_id": None,
        "youtube_url": None,
        "topic_blueprint": topic_blueprint or {}
    }

    manifest_path = target_dir / "manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(staged_data, f, indent=2)

    print(f"[STAGING] Video staged successfully: {stage_id}")
    print(f"[STAGING] Safe Status: PENDING HUMAN APPROVAL")
    print(f"[STAGING] Staged Directory: {target_dir}")
    return staged_data

def list_staged_videos():
    """Lists all videos in the staging queue."""
    if not STAGED_DIR.exists():
        return []
    
    items = []
    for item_dir in STAGED_DIR.iterdir():
        if item_dir.is_dir():
            manifest_file = item_dir / "manifest.json"
            if manifest_file.exists():
                try:
                    with open(manifest_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        data["dir_path"] = str(item_dir)
                        items.append(data)
                except Exception as e:
                    print(f"[STAGING ERROR] Failed to read {manifest_file}: {e}")
    
    # Sort newest first
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items

def get_staged_video(stage_id):
    """Retrieves a specific staged video by ID."""
    manifest_path = STAGED_DIR / stage_id / "manifest.json"
    if manifest_path.exists():
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            data["dir_path"] = str(STAGED_DIR / stage_id)
            return data
    return None

def update_staged_video(stage_id, updates):
    """Updates metadata of a staged video."""
    manifest_path = STAGED_DIR / stage_id / "manifest.json"
    if manifest_path.exists():
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.update(updates)
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        return data
    return None

def delete_staged_video(stage_id):
    """Permanently deletes a staged video directory."""
    target_dir = STAGED_DIR / stage_id
    if target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
        return True
    return False

def authenticate_youtube(credentials_path):
    """
    Authenticates with YouTube Data API v3.
    Returns service object or None if credentials are not configured.
    """
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        import pickle

        token_pickle = BASE_DIR / "token.pickle"
        creds = None

        if token_pickle.exists():
            with open(token_pickle, "rb") as token:
                creds = pickle.load(token)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(credentials_path):
                    return None
                flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
                creds = flow.run_local_server(port=0)
            
            with open(token_pickle, "wb") as token:
                pickle.dump(creds, token)

        return build("youtube", "v3", credentials=creds)
    except Exception as e:
        print(f"[YOUTUBE AUTH NOTICE] OAuth client not yet initialized or interactive ({e}).")
        return None

def publish_to_youtube(stage_id, privacy_status="private"):
    """
    Publishes or stages live to YouTube upon 1-click human approval.
    If YouTube API credentials exist, uploads video directly.
    Otherwise, marks approved in local staging repository.
    """
    staged = get_staged_video(stage_id)
    if not staged:
        return {"success": False, "error": f"Staged ID {stage_id} not found."}

    config = load_config()
    creds_path = BASE_DIR / config.get("youtube_credentials_path", "client_secret.json")

    video_path = Path(staged["dir_path"]) / staged["video_file"]
    thumb_path = Path(staged["dir_path"]) / staged["thumbnail_file"]

    youtube = authenticate_youtube(str(creds_path))

    if youtube:
        try:
            from googleapiclient.http import MediaFileUpload

            print(f"[YOUTUBE] Uploading to YouTube API as {privacy_status}...")
            status_obj = {
                "privacyStatus": "private" if staged.get("publish_at") else privacy_status,
                "selfDeclaredMadeForKids": False
            }
            if staged.get("publish_at"):
                status_obj["publishAt"] = staged["publish_at"]
                print(f"[YOUTUBE] Setting Scheduled Release: {staged['publish_at']}")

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
                "published_at": datetime.datetime.now().isoformat()
            })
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
        })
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
