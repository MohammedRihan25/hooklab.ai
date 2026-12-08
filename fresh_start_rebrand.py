"""
Fresh Start & Auto-Rebrand Utility for Prime Pulse Dual-Channel Studio.

What it automates per channel ('football' or 'speed'):
1. Remote Wipe (--wipe-remote):
   - YouTube: Deletes every uploaded Short/video on the connected channel.
   - Instagram: Deletes every Reel/post on the connected Instagram account.
2. Local Wipe (--wipe-local):
   - Clears the channel's staging queue (staged/ or staged_speed/), temp clip
     renders, and resets seen/sliced/performance logs while keeping credentials,
     monitored channels, audio assets, and AI models intact.
3. Auto-Rebrand (--rebrand):
   - Generates crisp 1080x1080 circular-safe avatar + 2560x1440 YouTube banner
     in branding/ via brand_assets.py.
   - YouTube: Updates description, channel keywords, and channel banner via API.
     (Note: YouTube Data API v3 blocks changing display name, @handle, and
     avatar photo programmatically — the exact values & avatar path are printed
     for a 30-second update in YouTube Studio.)
   - Instagram: Updates full_name, bio (biography), and profile photo via
     instagrapi (and username only if --ig-username is explicitly supplied).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from brand_assets import ensure_brand_assets, get_brand_config
from channel_profiles import get_profile


def _print_banner(title: str) -> None:
    print(f"\n{'=' * 64}\n  {title}\n{'=' * 64}")


def _list_youtube_uploads(youtube) -> tuple[dict | None, list[dict]]:
    """Returns `(channel_resource, [{'id': vid, 'title': title}, ...])`."""
    ch_resp = youtube.channels().list(
        part="id,snippet,contentDetails,brandingSettings",
        mine=True,
    ).execute()
    items = ch_resp.get("items") or []
    if not items:
        return None, []

    channel = items[0]
    uploads_pid = (
        channel.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads")
    )
    if not uploads_pid:
        return channel, []

    videos: list[dict] = []
    page_token: str | None = None
    while True:
        try:
            pl_resp = youtube.playlistItems().list(
                part="snippet,contentDetails",
                playlistId=uploads_pid,
                maxResults=50,
                pageToken=page_token,
            ).execute()
        except Exception as exc:
            if "playlistNotFound" in str(exc):
                break
            raise

        for item in pl_resp.get("items") or []:
            vid = item.get("contentDetails", {}).get("videoId")
            title = item.get("snippet", {}).get("title", "Untitled")
            if vid:
                videos.append({"id": vid, "title": title})

        page_token = pl_resp.get("nextPageToken")
        if not page_token:
            break

    return channel, videos


def resolve_remote_accounts(channel_id: str) -> dict:
    """Resolves connected YouTube channel & Instagram account IDs before destructive actions."""
    profile = get_profile(channel_id)
    result: dict[str, dict | None] = {"youtube": None, "instagram": None}

    if profile["token_pickle"].exists():
        try:
            from uploader import get_authenticated_service
            youtube = get_authenticated_service(channel_id=channel_id)
            if youtube:
                channel, videos = _list_youtube_uploads(youtube)
                if channel:
                    result["youtube"] = {
                        "id": str(channel.get("id") or ""),
                        "title": str(channel.get("snippet", {}).get("title") or "Unknown"),
                        "video_count": len(videos),
                    }
        except Exception as exc:
            result["youtube"] = {"id": "", "title": f"Error resolving ({exc})", "error": True}

    if profile["ig_session"].exists():
        try:
            from instagram_publisher import get_instagram_client
            cl = get_instagram_client(channel_id=channel_id)
            uid = getattr(cl, "user_id", None)
            if uid:
                uname = str(getattr(cl, "username", "") or "")
                try:
                    info = cl.account_info()
                    uname = str(getattr(info, "username", uname) or uname)
                except Exception:
                    pass
                result["instagram"] = {"id": str(uid), "username": uname or f"user_{uid}"}
        except Exception as exc:
            result["instagram"] = {"id": "", "username": f"Error resolving ({exc})", "error": True}

    return result


def _verify_expected_accounts(resolved: dict, expected_yt_id: str | None, expected_ig_id: str | None, unattended: bool) -> bool:
    """Verifies resolved remote account IDs against expected IDs (mandatory in --yes mode)."""
    yt = resolved.get("youtube")
    ig = resolved.get("instagram")

    if yt:
        if yt.get("error") or not yt.get("id"):
            print("[ABORT] Connected YouTube credentials could not be resolved cleanly before wipe.")
            return False
        if unattended and not expected_yt_id:
            print(f"[ABORT] Unattended --yes requires --expected-yt-id={yt['id']} to verify YouTube channel '{yt['title']}'.")
            return False
        if expected_yt_id and expected_yt_id.strip() != yt["id"]:
            print(f"[ABORT] YouTube channel mismatch: expected '{expected_yt_id.strip()}', resolved '{yt['id']}' ({yt['title']}).")
            return False

    if ig:
        if ig.get("error") or not ig.get("id"):
            print("[ABORT] Connected Instagram credentials could not be resolved cleanly before wipe.")
            return False
        if unattended and not expected_ig_id:
            print(f"[ABORT] Unattended --yes requires --expected-ig-id={ig['id']} (or @{ig['username']}) to verify Instagram account.")
            return False
        if expected_ig_id:
            exp = expected_ig_id.strip().lstrip("@").lower()
            if exp not in (ig["id"].lower(), ig["username"].lower()):
                print(f"[ABORT] Instagram account mismatch: expected '{expected_ig_id.strip()}', resolved id={ig['id']} (@{ig['username']}).")
                return False

    return True


def wipe_youtube(channel_id: str, dry_run: bool = False) -> tuple[bool, int]:
    """Deletes all videos on the authenticated YouTube channel for `channel_id`."""
    from uploader import get_authenticated_service

    profile = get_profile(channel_id)
    if not profile["token_pickle"].exists():
        print(f"[YT:{channel_id}] Skipped wipe: token not found ({profile['token_pickle'].name}).")
        return False, 0

    youtube = get_authenticated_service(channel_id=channel_id)
    if not youtube:
        print(f"[YT:{channel_id}] Failed to authenticate YouTube service.")
        return False, 0

    channel, videos = _list_youtube_uploads(youtube)
    if not channel:
        print(f"[YT:{channel_id}] No YouTube channel found on authenticated account.")
        return False, 0

    ch_title = channel.get("snippet", {}).get("title", "Unknown")
    print(f"[YT:{channel_id}] Connected channel: {ch_title} ({len(videos)} video(s) found)")

    deleted = 0
    for idx, vid in enumerate(videos, start=1):
        if dry_run:
            print(f"  [DRY-RUN YT {idx}/{len(videos)}] Would delete {vid['id']} | {vid['title'][:60]}")
            deleted += 1
            continue
        try:
            youtube.videos().delete(id=vid["id"]).execute()
            deleted += 1
            print(f"  [YT {idx}/{len(videos)}] Deleted {vid['id']} | {vid['title'][:60]}")
            time.sleep(0.4)
        except Exception as exc:
            print(f"  [YT {idx}/{len(videos)}] ERROR deleting {vid['id']}: {exc}")

    return True, deleted


def _fetch_all_ig_medias(cl) -> list:
    """Fetches all posts & Reels cleanly without sending invalid count=0 to IG."""
    uid = str(cl.user_id)
    found: dict[str, object] = {}

    # 1. Paginated Private API v1 with positive page size (33)
    try:
        cursor = ""
        for _ in range(30):
            page, cursor = cl.user_medias_paginated_v1(uid, 33, end_cursor=cursor)
            for m in page:
                found[str(m.pk)] = m
            if not cursor or not page:
                break
    except Exception as exc_v1:
        print(f"  [IG] user_medias_paginated_v1 note: {exc_v1}")
        try:
            for m in cl.user_medias_gql(uid, amount=50):
                found[str(m.pk)] = m
        except Exception as exc_gql:
            print(f"  [IG] user_medias_gql note: {exc_gql}")

    # 2. Also scan Reels tab specifically in case Reels aren't in main feed
    try:
        for m in cl.user_clips_v1(uid, amount=50):
            found[str(m.pk)] = m
    except Exception as exc_clips:
        print(f"  [IG] user_clips_v1 note: {exc_clips}")

    return list(found.values())


def wipe_instagram(channel_id: str, dry_run: bool = False) -> tuple[bool, int]:
    """Deletes all Reels/posts on the authenticated Instagram account for `channel_id`."""
    from instagram_publisher import get_instagram_client

    profile = get_profile(channel_id)
    if not profile["ig_session"].exists():
        print(f"[IG:{channel_id}] Skipped wipe: session not found ({profile['ig_session'].name}).")
        return False, 0

    cl = get_instagram_client(channel_id=channel_id)
    if not getattr(cl, "user_id", None):
        print(f"[IG:{channel_id}] Not logged in (session expired or invalid).")
        return False, 0

    try:
        info = cl.account_info()
        print(f"[IG:{channel_id}] Connected account: @{info.username}")
    except Exception as exc:
        print(f"[IG:{channel_id}] Connected user_id={cl.user_id} (account_info note: {exc})")

    medias = _fetch_all_ig_medias(cl)
    print(f"[IG:{channel_id}] Found {len(medias)} post(s)/Reel(s) to remove.")

    deleted = 0
    for idx, media in enumerate(medias, start=1):
        code = getattr(media, "code", media.pk)
        if dry_run:
            print(f"  [DRY-RUN IG {idx}/{len(medias)}] Would delete media id={media.id} (code={code})")
            deleted += 1
            continue
        try:
            ok = cl.media_delete(str(media.id))
            if ok:
                deleted += 1
                print(f"  [IG {idx}/{len(medias)}] Deleted media id={media.id} (code={code})")
            else:
                print(f"  [IG {idx}/{len(medias)}] media_delete returned False for {media.id}")
            time.sleep(1.2)
        except Exception as exc:
            print(f"  [IG {idx}/{len(medias)}] ERROR deleting {media.id}: {exc}")

    return True, deleted


def rebrand_youtube(
    channel_id: str,
    banner_path: Path,
    description: str,
    keywords: str,
    dry_run: bool = False,
) -> bool:
    """Updates YouTube description, keywords, and banner image via Data API v3."""
    from googleapiclient.http import MediaFileUpload
    from uploader import get_authenticated_service

    profile = get_profile(channel_id)
    if not profile["token_pickle"].exists():
        print(f"[YT:{channel_id}] Skipped rebrand: token not found ({profile['token_pickle'].name}).")
        return False

    youtube = get_authenticated_service(channel_id=channel_id)
    if not youtube:
        print(f"[YT:{channel_id}] Failed to authenticate YouTube service.")
        return False

    channel, _ = _list_youtube_uploads(youtube)
    if not channel:
        print(f"[YT:{channel_id}] No YouTube channel found on authenticated account.")
        return False

    ch_id = channel["id"]
    if dry_run:
        print(f"[DRY-RUN YT:{channel_id}] Would upload banner {banner_path.name} and update description/keywords for {ch_id}.")
        return True

    banner_url = None
    if banner_path.exists():
        banner_resp = youtube.channelBanners().insert(
            media_body=MediaFileUpload(str(banner_path), mimetype="image/png", resumable=False)
        ).execute()
        banner_url = banner_resp.get("url")
        print(f"[YT:{channel_id}] Uploaded banner -> {banner_url}")

    existing_channel = channel.get("brandingSettings", {}).get("channel", {})
    allowed_preserve = ("country", "defaultLanguage", "unsubscribedTrailer", "trackingAnalyticsAccountId")
    updated_channel = {k: v for k, v in existing_channel.items() if k in allowed_preserve}
    updated_channel["description"] = description
    updated_channel["keywords"] = keywords

    branding_body = {"channel": updated_channel}
    if banner_url:
        branding_body["image"] = {"bannerExternalUrl": banner_url}

    youtube.channels().update(
        part="brandingSettings",
        body={"id": ch_id, "brandingSettings": branding_body},
    ).execute()
    print(f"[YT:{channel_id}] Updated channel description, keywords, and banner successfully.")
    return True


def _rebrand_instagram_web(
    session_file: Path,
    avatar_path: Path,
    full_name: str,
    bio: str,
    username: str | None = None,
) -> bool:
    """
    Rebrands via www.instagram.com web endpoints using saved browser sessionid cookie.
    Avoids hitting mobile i.instagram.com/accounts/* endpoints that revoke web sessionids.
    """
    import urllib.parse
    import requests

    data = json.loads(session_file.read_text(encoding="utf-8"))
    raw_sid = (data.get("cookies") or {}).get("sessionid") or (data.get("authorization_data") or {}).get("sessionid")
    if not raw_sid:
        return False
    sid = urllib.parse.unquote(str(raw_sid).strip())
    uid = sid.split(":")[0] if ":" in sid else ""

    sess = requests.Session()
    sess.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "X-IG-App-ID": "936619743392459",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://www.instagram.com/accounts/edit/",
        "Origin": "https://www.instagram.com",
    })
    sess.cookies.set("sessionid", sid, domain=".instagram.com")
    if uid:
        sess.cookies.set("ds_user_id", uid, domain=".instagram.com")

    # Prime csrftoken & fetch current form fields so email/phone/username are preserved
    home_resp = sess.get("https://www.instagram.com/accounts/edit/", timeout=15)
    csrf = sess.cookies.get("csrftoken") or ""
    if csrf:
        sess.headers["X-CSRFToken"] = csrf

    form_resp = sess.get("https://www.instagram.com/api/v1/accounts/edit/web_form_data/", allow_redirects=False, timeout=15)
    if form_resp.status_code != 200:
        print(f"  [IG WEB] web_form_data returned status={form_resp.status_code} (web cookie may be expired or mobile-only)")
        return False

    form_data = form_resp.json().get("form_data") or {}
    payload = {
        "first_name": full_name,
        "biography": bio,
        "username": (username.lstrip("@").strip() if username else form_data.get("username", "")),
        "email": form_data.get("email", ""),
        "phone_number": form_data.get("phone_number", ""),
        "external_url": form_data.get("external_url", ""),
        "chaining_enabled": "on" if form_data.get("chaining_enabled", True) else "off",
    }
    edit_resp = sess.post("https://www.instagram.com/api/v1/web/accounts/edit/", data=payload, timeout=15)
    if edit_resp.status_code != 200 or edit_resp.json().get("status") != "ok":
        raise RuntimeError(f"IG web profile edit failed: {edit_resp.status_code} {edit_resp.text[:200]}")
    print(f"[IG WEB] Updated name & bio -> @{payload['username']} | {full_name}")

    if avatar_path.exists():
        time.sleep(1.5)
        with open(avatar_path, "rb") as img_f:
            pic_bytes = img_f.read()
        pic_resp = sess.post(
            "https://www.instagram.com/accounts/web_change_profile_picture/",
            files={"profile_pic": (avatar_path.name, pic_bytes, "image/png")},
            timeout=30,
        )
        if pic_resp.status_code != 200:
            raise RuntimeError(f"IG web photo upload failed: {pic_resp.status_code} {pic_resp.text[:200]}")
        print(f"[IG WEB] Updated profile picture -> {avatar_path.name}")

    return True


def rebrand_instagram(
    channel_id: str,
    avatar_path: Path,
    full_name: str,
    bio: str,
    username: str | None = None,
    dry_run: bool = False,
) -> bool:
    """Updates Instagram profile photo, full_name, bio, and optional username."""
    from instagram_publisher import get_instagram_client

    profile = get_profile(channel_id)
    if not profile["ig_session"].exists():
        print(f"[IG:{channel_id}] Skipped rebrand: session not found ({profile['ig_session'].name}).")
        return False

    if dry_run:
        uname_note = f", username=@{username.lstrip('@')}" if username else " (keeping current @username)"
        print(f"[DRY-RUN IG:{channel_id}] Would upload {avatar_path.name}, set full_name={full_name!r}, bio=({len(bio)} chars){uname_note}.")
        return True

    # Try safe web endpoint first (protects browser sessionid cookies from i.instagram.com 403 revocation)
    try:
        if _rebrand_instagram_web(profile["ig_session"], avatar_path, full_name, bio, username=username):
            return True
    except Exception as web_exc:
        print(f"[IG:{channel_id}] Web rebrand note: {web_exc}")

    # Fallback to mobile instagrapi only if session supports mobile account_info()
    cl = get_instagram_client(channel_id=channel_id)
    if not getattr(cl, "user_id", None):
        print(f"[IG:{channel_id}] Not logged in (session expired or invalid).")
        return False

    cl.account_info()  # Verify mobile session is valid before touching mobile account endpoints
    if avatar_path.exists():
        cl.account_change_picture(avatar_path)
        print(f"[IG:{channel_id}] Updated profile picture -> {avatar_path.name}")
        time.sleep(1.5)

    edit_payload: dict[str, str] = {
        "full_name": full_name,
        "biography": bio,
    }
    if username:
        edit_payload["username"] = username.lstrip("@").strip()

    updated = cl.account_edit(**edit_payload)
    print(f"[IG:{channel_id}] Updated profile -> @{updated.username} | {updated.full_name}")
    return True


def _clear_dir_contents(path: Path, dry_run: bool) -> int:
    """Deletes everything inside `path` while keeping `path` itself."""
    if not path.exists():
        return 0
    items = list(path.iterdir())
    if dry_run:
        print(f"  [DRY-RUN LOCAL] Would remove {len(items)} item(s) in {path}")
        return len(items)
    removed = 0
    for item in items:
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            item.unlink(missing_ok=True)
        removed += 1
    return removed


def wipe_local_studio(channel_id: str, reset_shared_logs: bool = True, dry_run: bool = False) -> None:
    """Clears local staging queue and resets fresh-start state files."""
    profile = get_profile(channel_id)
    staged_dir: Path = profile["staged_dir"]
    removed = _clear_dir_contents(staged_dir, dry_run=dry_run)
    if not dry_run:
        staged_dir.mkdir(parents=True, exist_ok=True)
        print(f"[LOCAL:{channel_id}] Cleared {removed} item(s) from {staged_dir.name}/")

    if not reset_shared_logs:
        return

    for sub in ("clips", "batch_clips", "revived"):
        sub_dir = OUTPUT_DIR / sub
        sub_removed = _clear_dir_contents(sub_dir, dry_run=dry_run)
        if not dry_run and sub_removed:
            print(f"[LOCAL] Cleared {sub_removed} temp item(s) from output/{sub}/")

    json_resets: dict[Path, object] = {
        OUTPUT_DIR / "seen_videos.json": [],
        OUTPUT_DIR / "sliced_catalog.json": {},
        OUTPUT_DIR / "video_performance_log.json": [],
        OUTPUT_DIR / "current_job.json": {
            "is_running": False,
            "stage": "idle",
            "stage_label": "Fresh start ready.",
            "progress_pct": 0,
        },
    }
    for json_path, default_val in json_resets.items():
        if dry_run:
            print(f"  [DRY-RUN LOCAL] Would reset {json_path.relative_to(BASE_DIR)}")
        else:
            json_path.parent.mkdir(parents=True, exist_ok=True)
            json_path.write_text(json.dumps(default_val, indent=2), encoding="utf-8")
            print(f"[LOCAL] Reset {json_path.relative_to(BASE_DIR)}")


def _print_manual_yt_checklist(brand: dict, avatar_path: Path, channel_id: str) -> None:
    """Prints the 3 fields Google blocks via YouTube Data API v3."""
    _print_banner(f"MANUAL YOUTUBE STUDIO STEPS ({channel_id.upper()} - ~30 SECONDS)")
    print("  YouTube Data API v3 does NOT allow third-party scripts to change")
    print("  Channel Name, @Handle, or Profile Avatar. Open YouTube Studio ->")
    print("  Customization -> Profile and set these 3 fields manually:\n")
    print(f"    1. Display Name : {brand['display_name']}")
    print(f"    2. Handle       : {brand['suggested_handle']}")
    print(f"    3. Avatar Image : {avatar_path}")
    print("\n  (Your YouTube Description, Keywords, and Channel Banner ARE updated automatically.)")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fresh Start & Auto-Rebrand for Prime Pulse Studio")
    parser.add_argument("--channel", choices=("football", "speed"), default="football", help="Target channel profile")
    parser.add_argument("--wipe-remote", action="store_true", help="Delete all live YouTube videos and Instagram posts")
    parser.add_argument("--wipe-local", action="store_true", help="Clear local staged queue and tracking logs")
    parser.add_argument("--rebrand", action="store_true", help="Generate assets and update YT/IG profile details")
    parser.add_argument("--all", action="store_true", help="Run --wipe-remote, --wipe-local, and --rebrand together")
    parser.add_argument("--name", default=None, help="Override display name")
    parser.add_argument("--description", default=None, help="Override YouTube description")
    parser.add_argument("--keywords", default=None, help="Override YouTube keywords")
    parser.add_argument("--bio", default=None, help="Override Instagram bio")
    parser.add_argument("--ig-username", default=None, help="Optional new Instagram @username (disabled by default)")
    parser.add_argument("--keep-shared-logs", action="store_true", help="Only wipe this channel's staged_dir locally")
    parser.add_argument("--dry-run", action="store_true", help="Preview every action without modifying anything")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt for destructive deletion (requires --expected-yt-id / --expected-ig-id)")
    parser.add_argument("--expected-yt-id", default=None, help="Expected YouTube channel ID to verify before remote wipe")
    parser.add_argument("--expected-ig-id", default=None, help="Expected Instagram user ID or @username to verify before remote wipe")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    do_wipe_remote = args.all or args.wipe_remote
    do_wipe_local = args.all or args.wipe_local
    do_rebrand = args.all or args.rebrand

    if not (do_wipe_remote or do_wipe_local or do_rebrand):
        print("No action selected. Pass --all or combine --wipe-remote / --wipe-local / --rebrand (use --dry-run to preview).")
        return 1

    brand = get_brand_config(args.channel)
    if args.name:
        brand["display_name"] = args.name
        brand["ig_full_name"] = args.name
    if args.description:
        brand["yt_description"] = args.description
    if args.keywords:
        brand["yt_keywords"] = args.keywords
    if args.bio:
        brand["ig_bio"] = args.bio

    if do_wipe_remote and not args.dry_run:
        resolved = resolve_remote_accounts(args.channel)
        yt_info = resolved.get("youtube")
        ig_info = resolved.get("instagram")
        print(f"Target profile '{args.channel}' resolved remote accounts:")
        print(f"  - YouTube  : {yt_info['title']} (ID: {yt_info['id']}, {yt_info.get('video_count', '?')} videos)" if yt_info else "  - YouTube  : (not connected)")
        print(f"  - Instagram: @{ig_info['username']} (ID: {ig_info['id']})" if ig_info else "  - Instagram: (not connected)")

        if not _verify_expected_accounts(resolved, args.expected_yt_id, args.expected_ig_id, unattended=bool(args.yes)):
            return 1

        if not args.yes:
            print(f"WARNING: This will PERMANENTLY DELETE all listed YouTube videos & Instagram posts on the resolved '{args.channel}' account(s) above.")
            confirm = input("Type YES to proceed: ").strip()
            if confirm != "YES":
                print("Aborted by user.")
                return 1

    assets = ensure_brand_assets(args.channel) if (do_rebrand and not args.dry_run) else {
        "avatar": BASE_DIR / "branding" / brand["avatar_filename"],
        "banner": BASE_DIR / "branding" / brand["banner_filename"],
    }

    had_error = False
    if do_wipe_remote:
        _print_banner(f"1. REMOTE WIPE ({args.channel.upper()})")
        for fn in (wipe_youtube, wipe_instagram):
            try:
                fn(args.channel, dry_run=args.dry_run)
            except Exception as exc:
                had_error = True
                print(f"[ERROR] {fn.__name__} failed: {exc}")

    if do_wipe_local:
        _print_banner(f"2. LOCAL QUEUE WIPE ({args.channel.upper()})")
        wipe_local_studio(
            args.channel,
            reset_shared_logs=not args.keep_shared_logs,
            dry_run=args.dry_run,
        )

    if do_rebrand:
        _print_banner(f"3. AUTO-REBRAND ({args.channel.upper()} -> {brand['display_name']})")
        try:
            rebrand_youtube(
                args.channel,
                banner_path=assets["banner"],
                description=brand["yt_description"],
                keywords=brand["yt_keywords"],
                dry_run=args.dry_run,
            )
        except Exception as exc:
            had_error = True
            print(f"[ERROR] rebrand_youtube failed: {exc}")

        try:
            rebrand_instagram(
                args.channel,
                avatar_path=assets["avatar"],
                full_name=brand["ig_full_name"],
                bio=brand["ig_bio"],
                username=args.ig_username,
                dry_run=args.dry_run,
            )
        except Exception as exc:
            had_error = True
            print(f"[ERROR] rebrand_instagram failed: {exc}")

        _print_manual_yt_checklist(brand, assets["avatar"], args.channel)

    print("\nDone." if not had_error else "\nFinished with warnings (see above).")
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
