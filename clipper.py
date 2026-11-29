"""
Autonomous Viral Video Clipping Engine
Downloads long-form videos (Speed, Ronaldo, MrBeast, Kai Cenat, etc.) via yt-dlp,
cuts high-energy viral moments, reframes to 9:16 with blurred ambient background,
burns kinetic subtitles, and deposits directly into the 1-Click Approval Queue.
"""

import os
import sys
import json
import subprocess
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output" / "clips"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(BASE_DIR))
import packager
import uploader
import broll_manager
import subtitles_engine
import audio_enhancer

def load_config():
    cfg_file = BASE_DIR / "config.json"
    if cfg_file.exists():
        try:
            with open(cfg_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def get_video_info(url):
    """Fetches video metadata using yt-dlp without downloading."""
    cmd = ["yt-dlp", "--dump-json", "--no-warnings", url]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if res.returncode == 0 and res.stdout.strip():
        data = json.loads(res.stdout.splitlines()[0])
        return {
            "title": data.get("title", "Viral Clip"),
            "duration": data.get("duration", 0),
            "uploader": data.get("uploader", "Creator"),
            "id": data.get("id")
        }
    return {"title": "Viral Moment", "duration": 60, "uploader": "Creator", "id": "clip"}

def parse_time_seconds(t_str):
    parts = list(map(int, t_str.split(":")))
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    elif len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return int(parts[0])

def format_time(seconds):
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"

def download_and_clip(url, start_time="00:01:15", duration=45, layout="blur_stack"):
    """
    Downloads and extracts a high-retention 9:16 vertical Short from any long-form video.
    layout: 'blur_stack' (Industry standard: blurred full background + crisp center foreground)
            or 'center_crop' (tight center crop)
    """
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    clip_id = f"clip_{timestamp}"
    work_dir = OUTPUT_DIR / clip_id
    work_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n[CLIPPER] Inspecting video source: {url}")
    info = get_video_info(url)
    source_title = info.get("title", "Viral Stream Moment")
    print(f"[CLIPPER] Source Title: {source_title}")

    start_sec = parse_time_seconds(start_time)
    end_sec = start_sec + duration
    section_arg = f"*{format_time(start_sec)}-{format_time(end_sec)}"
    print(f"[CLIPPER] Clipping section {section_arg} ({duration}s)...")

    raw_clip_path = str(work_dir / "raw_cut.mp4")
    final_short_path = str(work_dir / "viral_short_9x16.mp4")

    # Step 1: Download exact time range with yt-dlp & FFmpeg
    ytdlp_cmd = [
        "yt-dlp",
        "--no-warnings",
        "--download-sections", section_arg,
        "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--merge-output-format", "mp4",
        "-o", raw_clip_path,
        url
    ]

    res = subprocess.run(ytdlp_cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(raw_clip_path):
        # Fallback to general download if section download is unsupported
        print("[CLIPPER NOTICE] Section download fell back to stream cut...")
        subprocess.run([
            "yt-dlp",
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio/best[height<=1080]",
            "-o", str(work_dir / "source.mp4"),
            url
        ], capture_output=True)
        source_file = str(work_dir / "source.mp4")
        if os.path.exists(source_file):
            subprocess.run([
                "ffmpeg", "-y", "-ss", start_time, "-i", source_file, "-t", str(duration),
                "-c:v", "libx264", "-c:a", "aac", raw_clip_path
            ], capture_output=True)

    if not os.path.exists(raw_clip_path):
        raise RuntimeError("Failed to download video clip slice.")

    print(f"[CLIPPER] Raw cut completed: {raw_clip_path}")

    cfg = load_config()
    use_split = (layout == "split_screen") or (layout == "auto" and cfg.get("enable_split_screen", False)) or cfg.get("enable_split_screen", False)

    if use_split and broll_manager.list_available_broll():
        print(f"[CLIPPER] Applying #1 Viral Format: 50/50 Split-Screen with Satisfying B-Roll...")
        broll_type = cfg.get("default_broll", "subway")
        broll_manager.create_split_screen(raw_clip_path, final_short_path, broll_type=broll_type)
    else:
        print(f"[CLIPPER] Reframing to 1080x1920 9:16 ({layout} layout)...")
        if layout == "blur_stack" or use_split:
            # Blurred atmospheric background + sharp centered foreground + top header banner
            filter_complex = (
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[bg];"
                "[0:v]scale=1080:-1[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2[v]"
            )
        else:
            # Tight center crop
            filter_complex = "[0:v]crop=ih*9/16:ih:(iw-ow)/2:0,scale=1080:1920[v]"

        reframe_cmd = [
            "ffmpeg", "-y",
            "-i", raw_clip_path,
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "0:a?",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-r", "30",
            "-c:a", "aac",
            "-b:a", "192k",
            final_short_path
        ]

        subprocess.run(reframe_cmd, capture_output=True)

    if not os.path.exists(final_short_path):
        raise RuntimeError("FFmpeg 9:16 reframing failed.")

    # Step 2.5: Auto-burn Kinetic Captions (Word-by-Word Gold Highlights)
    if cfg.get("enable_kinetic_captions", True):
        print("[CLIPPER] Burning Kinetic Animated Captions (Whisper + libass)...")
        captioned_tmp = str(work_dir / "captioned_short.mp4")
        try:
            subtitles_engine.burn_captions_to_video(final_short_path, captioned_tmp)
            if os.path.exists(captioned_tmp) and os.path.getsize(captioned_tmp) > 1000:
                os.replace(captioned_tmp, final_short_path)
                print("[CLIPPER] Kinetic captions burned successfully!")
        except Exception as e:
            print(f"[CLIPPER WARNING] Kinetic captions failed: {e}. Using uncaptioned video.")

    # Step 2.8: Dynamic Background Music & Hook SFX Boost
    if cfg.get("enable_audio_boost", True):
        print("[CLIPPER] Layering Ducked Phonk Beat & Hook SFX...")
        audio_tmp = str(work_dir / "audio_boosted_short.mp4")
        try:
            audio_enhancer.enhance_short_audio(final_short_path, audio_tmp, bgm_type="phonk", add_boom_sfx=True)
            if os.path.exists(audio_tmp) and os.path.getsize(audio_tmp) > 1000:
                os.replace(audio_tmp, final_short_path)
                print("[CLIPPER] Audio enhancement layered successfully!")
        except Exception as e:
            print(f"[CLIPPER WARNING] Audio enhancement skipped: {e}")

    print(f"[CLIPPER] 9:16 vertical Short ready: {final_short_path}")

    # Step 3: Extract High-Impact Thumbnail from peak middle frame
    thumb_path = str(work_dir / "thumbnail.jpg")
    mid_second = max(1, duration // 2)
    subprocess.run([
        "ffmpeg", "-y", "-ss", str(mid_second), "-i", final_short_path,
        "-vframes", "1", "-q:v", "2", thumb_path
    ], capture_output=True)

    # Step 4: Generate High-CTR Packaging
    lower_title = source_title.lower()
    if "speed" in lower_title or "ishowspeed" in lower_title:
        titles = [
            f"Speed Actually Did This Live On Stream 💀",
            f"IShowSpeed Went Too Far Here... 😭",
            f"Speed Meets Ronaldo (Unseen Angle) ⚡"
        ]
        tags = ["IShowSpeed", "Speed", "SpeedLive", "Shorts", "Trending", "KaiCenat", "Ronaldo"]
    elif "ronaldo" in lower_title or "cr7" in lower_title:
        titles = [
            f"Ronaldo Had The Whole Room In Silence 🐐",
            f"Cristiano Ronaldo Reveals His Biggest Secret ⚡",
            f"Why Everyone Respects Ronaldo After This 👑"
        ]
        tags = ["Ronaldo", "CR7", "CristianoRonaldo", "Football", "Shorts", "GOAT", "AlNassr"]
    elif "mrbeast" in lower_title or "beast" in lower_title:
        titles = [
            f"MrBeast Gave Him $100,000 For THIS?! 🤯",
            f"The Dark Secret Behind MrBeast Videos 🔒",
            f"MrBeast Reveals What He Spent $10,000,000 On 💰"
        ]
        tags = ["MrBeast", "Beast", "Feastables", "Shorts", "Challenge", "Trending", "Viral"]
    else:
        titles = [
            f"{source_title[:45]} 💀",
            f"Wait Until The End... (UNBELIEVABLE) 😱",
            f"Nobody Expected This To Happen 🚨"
        ]
        tags = ["Shorts", "Viral", "Trending", "Moments", "Clips"]

    import commenter
    first_comment = commenter.generate_viral_comment_hook(titles[0], source_title)

    package_manifest = {
        "title": titles[0],
        "title_alternatives": titles,
        "first_comment": first_comment,
        "description": f"{source_title}\n\n🔔 Subscribe to Prime Pulse Clips for daily unfiltered internet moments!\n\n" + " ".join([f"#{t}" for t in tags[:5]]),
        "tags": tags,
        "category_id": "24",  # Entertainment
        "thumbnail_path": thumb_path,
        "privacy_status": "private"
    }

    # Step 5: Deposit into Safe Staging Queue for 1-Click Publishing
    staged_data = uploader.stage_video(
        video_path=final_short_path,
        thumbnail_path=thumb_path,
        package_manifest=package_manifest,
        topic_blueprint={"id": "viral_clip", "source_title": source_title, "url": url}
    )

    print(f"\n[CLIPPER SUCCESS] Staged to Approval Dashboard!")
    print(f"Staged ID: {staged_data['id']}")
    print(f"Watch and publish at: http://localhost:5050\n")
    return staged_data

if __name__ == "__main__":
    test_url = sys.argv[1] if len(sys.argv) > 1 else None
    if test_url:
        download_and_clip(test_url)
    else:
        print("Usage: python clipper.py <YOUTUBE_URL> [START_TIME] [DURATION]")
