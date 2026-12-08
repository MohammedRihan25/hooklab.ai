"""
0-View Reviver & Kinetic Re-Hook Engine for Prime Pulse Clips
Diagnoses low/zero-view Shorts & Reels, generates high-CTR hook variations,
applies kinetic dynamic punch-in zoom, and automatically re-stages them
into fresh calendar slots to give dormant content a 2nd viral explosion.
"""

import os
import sys
import json
import random
import datetime
import subprocess
from pathlib import Path

import ffmpeg_utils

BASE_DIR = Path(__file__).resolve().parent
STAGED_DIR = BASE_DIR / "staged_videos"
OUTPUT_DIR = BASE_DIR / "output" / "revived"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

VIRAL_HOOK_TEMPLATES = {
    "shock": [
        "WAIT TILL THE END 💀",
        "HE ACTUALLY DID THIS?! 😱",
        "NO WAY THIS JUST HAPPENED 🚨",
        "I STILL CAN'T BELIEVE THIS 🤯",
        "WATCH HIS REACTION AT 0:15 ⚡"
    ],
    "curiosity": [
        "99% OF PEOPLE MISSED THIS DETAIL 👁️",
        "NOBODY REALIZED WHAT HAPPENED HERE 🚨",
        "LOOK CLOSELY AT THE BACKGROUND 🔎",
        "THE PART THEY CUT FROM THE STREAM ✂️",
        "WHY EVERYONE IS TALKING ABOUT THIS 💬"
    ],
    "emotional": [
        "THIS CHANGED EVERYTHING 🔥",
        "HE WENT WAY TOO FAR 😭",
        "THE COLDEST MOMENT ON STREAM 🥶",
        "HE REGRETTED THIS IMMEDIATELY 💀",
        "THE ENTIRE CHAT WAS CRYING 😭"
    ]
}

def analyze_clip_retention(clip_id, user_id=None):
    """
    Diagnoses potential causes for 0 views or low views:
    1. Burst spam penalty (too many uploads in short window)
    2. Hook drop-off (initial 2 seconds lack tension/movement)
    3. Audio engagement
    Returns diagnostic analysis and 3 fresh viral hook options.
    """
    import uploader
    item = uploader.get_staged_video(clip_id, user_id=user_id)
    if not item:
        return {"error": f"Clip {clip_id} not found."}

    title = item.get("title", "")
    transcript = (item.get("transcript") or "").strip()
    created_at = item.get("created_at", "")
    duration = item.get("duration", 30.0)

    # Contextual hooks based on creator
    lower_t = title.lower()
    creator_name = "Creator"
    if "mrbeast" in lower_t or "beast" in lower_t:
        creator_name = "MrBeast"
        custom_hooks = [
            f"{creator_name.upper()} WENT TOO FAR WITH THIS 💀",
            f"WHAT {creator_name.upper()} DIDN'T SHOW YOU 😱",
            f"WAIT TILL YOU SEE WHO WON 🏆"
        ]
    elif "speed" in lower_t or "ishowspeed" in lower_t:
        creator_name = "Speed"
        custom_hooks = [
            "SPEED LOST HIS MIND IN PUBLIC 💀",
            "THE MOMENT SPEED REALIZED 😭",
            "CHAT WAS IN TEARS AT THIS MOMENT ⚡"
        ]
    elif "ronaldo" in lower_t or "cr7" in lower_t:
        creator_name = "Ronaldo"
        custom_hooks = [
            "RONALDO HUMBLED EVERYONE AGAIN 🐐",
            "THE COLDEST CR7 MOMENT YOU MISSED 🥶",
            "WHY RONALDO IS UNTOUCHABLE 👑"
        ]
    else:
        custom_hooks = [
            random.choice(VIRAL_HOOK_TEMPLATES["shock"]),
            random.choice(VIRAL_HOOK_TEMPLATES["curiosity"]),
            random.choice(VIRAL_HOOK_TEMPLATES["emotional"])
        ]

    recommended_fix = "Apply kinetic punch-in zoom, update hook overlay banner, and release in 8:30 PM peak IST slot."
    ai_generated = False
    try:
        import llm_router
        if llm_router.has_available_provider() and (title or transcript):
            ai_res = llm_router.chat_json(
                "You diagnose underperforming YouTube Shorts/Reels and write 3 punchy 3-second top-banner hooks (3-6 uppercase words each, max 1 emoji) grounded in the clip. Return JSON: {\"hooks\": [str, str, str], \"recommended_fix\": str}.",
                f"Current title: {title[:120]}\nDuration: {duration}s\nTranscript: {transcript[:700]}",
                temperature=0.55,
                max_tokens=220,
                timeout=8.0,
                task="smart",
            )
            if isinstance(ai_res, dict):
                ai_hooks = [str(h).strip()[:55] for h in (ai_res.get("hooks") or []) if str(h).strip()][:3]
                if ai_hooks:
                    custom_hooks = ai_hooks
                    ai_generated = True
                if str(ai_res.get("recommended_fix") or "").strip():
                    recommended_fix = str(ai_res["recommended_fix"]).strip()[:180]
    except Exception as exc:
        print(f"[rehook_reviver] AI hook fallback ({exc})")

    # Diagnosis report
    diagnosis = {
        "status": "diagnosed",
        "clip_id": clip_id,
        "title": title,
        "duration": duration,
        "ai_generated": ai_generated,
        "primary_causes": [
            "Instagram/YouTube Algorithm Initial Feed Throttle: Burst uploads in single window trigger bot safety gates.",
            "First 2-Second Swipe Rate: Without instant dynamic zoom or curiosity tension, viewers swipe within 0.8s.",
            "Sub-Optimal Posting Time: Releasing during off-peak hours limits seed impressions to inactive followers."
        ],
        "recommended_fix": recommended_fix,
        "hook_options": custom_hooks,
        "recommended_tags": "#viral #shorts #reels #trending #fyp #moment",
        "audio_strategy": "Layer trending Phonk / Bass-boosted audio with 70% ducking behind speech."
    }
    return diagnosis

def apply_kinetic_zoom_and_hook(input_video_path, output_video_path, hook_banner_text="WAIT TILL THE END 💀"):
    """
    Renders a remastered video with:
    1. Smooth kinetic punch-in zoom during first 2.5 seconds (in_w down to 0.92*in_w, scaling to 1080x1920)
    2. Bold high-contrast hook banner at the top to kill scroll swipe-away
    """
    in_path = Path(input_video_path).resolve()
    out_path = Path(output_video_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not in_path.exists():
        raise FileNotFoundError(f"Input video not found: {in_path}")

    # FFmpeg filter:
    # 1. Smooth dynamic punch-in zoom on first 2.5s:
    #    t <= 2.5: zooms into center by 8% smoothly, then stays punchy
    # 2. Re-scale to 1080x1920
    # 3. Top hook banner pill overlay (deep obsidian box with bright gold/white text)
    safe_banner = " ".join(str(hook_banner_text or "").split())
    for ch in ("'", '"', ":", "\\", "%", ";", "[", "]"):
        safe_banner = safe_banner.replace(ch, "")
    safe_banner = safe_banner[:55] or "WAIT TILL THE END"
    
    # Check if drawtext font is available
    font_file = "C\\:/Windows/Fonts/impact.ttf"
    if not os.path.exists("C:/Windows/Fonts/impact.ttf"):
        font_file = "C\\:/Windows/Fonts/arialbd.ttf"

    filter_complex = (
        "[0:v]crop=w='if(lte(t,2.5),in_w*(1-0.08*t/2.5),in_w*0.92)':"
        "h='if(lte(t,2.5),in_h*(1-0.08*t/2.5),in_h*0.92)':"
        "x='(in_w-out_w)/2':y='(in_h-out_h)/2',"
        "scale=1080:1920,"
        # Top Hook Banner Pill Box (y=120, height=110, width=960, centered)
        "drawbox=x=60:y=120:w=960:h=110:color=black@0.85:t=fill,"
        "drawbox=x=60:y=120:w=960:h=110:color=0x00F0FF@0.9:t=4,"
        f"drawtext=fontfile='{font_file}':text='{safe_banner}':"
        "fontcolor=0xFFD700:fontsize=52:x=(w-text_w)/2:y=150:shadowcolor=black@0.9:shadowx=3:shadowy=3[v]"
    )

    res = ffmpeg_utils.run_ffmpeg_h264(
        lambda encode_args: [
            "ffmpeg", "-y",
            "-i", str(in_path),
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "0:a?",
            *encode_args,
            "-c:a", "copy",
            str(out_path),
        ],
        quality=21,
        label="rehook_reviver",
    )
    if res.returncode != 0 or not out_path.exists():
        # Fallback without font file or simple scale
        simple_filter = (
            "[0:v]crop=w='if(lte(t,2.5),in_w*(1-0.08*t/2.5),in_w*0.92)':"
            "h='if(lte(t,2.5),in_h*(1-0.08*t/2.5),in_h*0.92)':"
            "x='(in_w-out_w)/2':y='(in_h-out_h)/2',"
            "scale=1080:1920[v]"
        )
        res_fb = ffmpeg_utils.run_ffmpeg_h264(
            lambda encode_args: [
                "ffmpeg", "-y",
                "-i", str(in_path),
                "-filter_complex", simple_filter,
                "-map", "[v]",
                "-map", "0:a?",
                *encode_args,
                "-c:a", "copy",
                str(out_path),
            ],
            quality=22,
            label="rehook_reviver_fallback",
        )
        if res_fb.returncode != 0:
            raise RuntimeError(f"Kinetic remaster failed: {res_fb.stderr[-300:]}")

    return str(out_path)

def remaster_and_restage_clip(clip_id, chosen_hook=None, user_id=None):
    """
    1. Loads clip metadata.
    2. Applies kinetic punch-in zoom & new hook banner.
    3. Finds next available calendar opening (strict 3/day pacing).
    4. Registers as new active staged clip for review or auto-schedule.
    """
    import uploader
    import scheduler

    item = uploader.get_staged_video(clip_id, user_id=user_id)
    if not item:
        raise ValueError(f"Clip {clip_id} not found.")

    dir_path = item.get("dir_path")
    original_video_path = None
    if dir_path:
        cand = Path(dir_path) / item.get("video_file", "video.mp4")
        if cand.exists():
            original_video_path = str(cand)
    if not original_video_path:
        vp = item.get("video_path")
        if vp and os.path.exists(vp):
            original_video_path = vp
    if not original_video_path:
        raise FileNotFoundError(f"Original video file for {clip_id} no longer exists.")

    if not chosen_hook:
        diag = analyze_clip_retention(clip_id, user_id=user_id)
        chosen_hook = diag["hook_options"][0]

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    output_video_path = OUTPUT_DIR / f"remaster_{ts}.mp4"
    thumb_path = OUTPUT_DIR / f"remaster_{ts}.jpg"

    # Apply kinetic zoom & hook banner
    apply_kinetic_zoom_and_hook(original_video_path, str(output_video_path), hook_banner_text=chosen_hook)

    # Generate thumbnail
    try:
        subprocess.run([
            "ffmpeg", "-y", "-ss", "00:00:01", "-i", str(output_video_path),
            "-vframes", "1", "-q:v", "2", str(thumb_path)
        ], capture_output=True)
    except Exception:
        pass

    active_cid = item.get("channel_profile") or "general"
    slots = scheduler.get_next_publishing_slots(1, channel_id=active_cid, user_id=user_id)
    next_slot = slots[0] if slots else {"utc_rfc3339": None, "ist_display": "Next Available Slot", "slot_index": 1}

    new_title = f"{chosen_hook} 🤯 #Shorts"
    watermark = item.get("watermark_text") or "HOOKLAB"
    follow_line = f"Follow {watermark} for daily clips!\n.\n" if watermark.upper() != "HOOKLAB" else ""

    package_manifest = {
        "title": new_title,
        "title_alternatives": [
            new_title,
            f"{item.get('title', 'Viral Clip')} (Revived Remaster)",
            "Wait For It... 😱 #Shorts"
        ],
        "description": f"{chosen_hook}\n\nLike & Subscribe for daily high-energy moments!\n\n#Shorts #Reels #Viral #Trending",
        "instagram_caption": f"{chosen_hook} 💀\n.\n{follow_line}#reels #viral #explorepage #fyp",
        "pinned_comment": "What was your reaction to this? 👇",
        "first_comment": "What was your reaction to this? 👇",
        "tags": item.get("tags") or ["shorts", "reels", "viral", "trending"],
        "category_id": item.get("category_id", "24"),
        "privacy_status": item.get("privacy_status", "private"),
        "publish_at": next_slot["utc_rfc3339"],
        "scheduled_display": next_slot["ist_display"],
        "scheduled_slot_index": next_slot["slot_index"],
        "channel_profile": active_cid,
        "edit_style": item.get("edit_style", "speed_edits"),
        "transcript": item.get("transcript", ""),
        "duration": item.get("duration", 30.0),
        "aspect_ratio": item.get("aspect_ratio", "9:16"),
        "caption_preset": item.get("caption_preset", "opus_hormozi"),
        "highlight_color": item.get("highlight_color", ""),
        "watermark_text": watermark,
    }

    staged = uploader.stage_video(
        video_path=str(output_video_path),
        thumbnail_path=str(thumb_path),
        package_manifest=package_manifest,
        topic_blueprint={"id": "revived", "parent_clip_id": clip_id, "revive_hook": chosen_hook},
        channel_id=active_cid,
        user_id=user_id,
    )
    uploader.update_staged_video(staged["id"], {
        "is_revived_remaster": True,
        "parent_clip_id": clip_id,
        "revive_hook": chosen_hook,
    }, channel_id=active_cid, user_id=user_id)

    output_video_path.unlink(missing_ok=True)
    thumb_path.unlink(missing_ok=True)
    return staged

if __name__ == "__main__":
    if len(sys.argv) > 1:
        cid = sys.argv[1]
        print(f"Diagnosing clip: {cid}")
        diag = analyze_clip_retention(cid)
        print(json.dumps(diag, indent=2))
