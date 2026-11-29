"""
B-Roll & Split-Screen Engine for Prime Pulse Clips
Combines creator clips with viral satisfying background loops (Subway Surfers, GTA V Ramp)
Targeting the #1 highest-retention Short format (50/50 vertical split).
"""

import os
import subprocess
import json
import random
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BROLL_DIR = BASE_DIR / "output" / "broll"

def get_video_info(video_path):
    """Returns duration, width, height using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=width,height",
        "-of", "json",
        str(video_path)
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(res.stdout)
        duration = float(data.get("format", {}).get("duration", 0))
        streams = data.get("streams", [])
        width, height = 1920, 1080
        for s in streams:
            if "width" in s and "height" in s:
                width = int(s["width"])
                height = int(s["height"])
                break
        return {"duration": duration, "width": width, "height": height}
    except Exception as e:
        print(f"[broll_manager] Error probing video {video_path}: {e}")
        return {"duration": 30.0, "width": 1920, "height": 1080}

def list_available_broll():
    """Returns list of existing b-roll video paths."""
    if not BROLL_DIR.exists():
        return []
    brolls = []
    for ext in ("*.mp4", "*.mkv", "*.mov", "*.webm"):
        brolls.extend(list(BROLL_DIR.glob(ext)))
    return [str(b) for b in brolls if os.path.getsize(b) > 1024 * 1024]

def create_split_screen(creator_video_path, output_path, broll_type=None):
    """
    Renders a vertical 9:16 (1080x1920) split-screen video:
    - Top (1080x960): Creator footage, scaled with aspect ratio preserved, letterboxed/padded.
    - Bottom (1080x960): Viral satisfying B-roll (Subway Surfers / GTA Ramp), cropped to 1080x960.
    - Audio: 100% creator audio.
    """
    creator_path = Path(creator_video_path).resolve()
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    
    info = get_video_info(creator_path)
    duration = info["duration"]
    if duration <= 0:
        duration = 30.0

    broll_candidates = list_available_broll()
    selected_broll = None

    if broll_type:
        for b in broll_candidates:
            if broll_type.lower() in Path(b).stem.lower():
                selected_broll = b
                break

    if not selected_broll and broll_candidates:
        selected_broll = random.choice(broll_candidates)

    if not selected_broll:
        print("[broll_manager] No B-roll found! Falling back to blurred background reframe.")
        from clipper import reframe_to_vertical
        return reframe_to_vertical(str(creator_path), str(out_path))

    print(f"[broll_manager] Creating split-screen using B-roll: {Path(selected_broll).name}")
    print(f"[broll_manager] Creator duration: {duration:.2f}s")

    # Top: AI Face Tracking auto-reframe to 1080x960
    try:
        import face_tracker
        top_filter = face_tracker.get_smart_crop_filter(str(creator_path), 1080, 960)
    except Exception as fe:
        print(f"[broll_manager] Face tracking skipped ({fe}), using letterbox.")
        top_filter = "scale=1080:960:force_original_aspect_ratio=decrease,pad=1080:960:(ow-iw)/2:(oh-ih)/2:black"

    # FFmpeg complex filter:
    # Top: AI Face-centered crop to 1080x960 (no black bars!)
    # Bottom: loop b-roll, scale and crop to 1080x960
    # Stack them vertically to form 1080x1920
    filter_complex = (
        f"[0:v]{top_filter}[top];"
        "[1:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[bottom];"
        "[top][bottom]vstack=inputs=2[outv]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", str(creator_path),
        "-stream_loop", "-1", "-i", str(selected_broll),
        "-filter_complex", filter_complex,
        "-map", "[outv]",
        "-map", "0:a?",
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "22",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_path)
    ]

    print("[broll_manager] Running FFmpeg split-screen render...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[broll_manager] FFmpeg failed with code {res.returncode}:\n{res.stderr[-500:]}")
        raise RuntimeError(f"FFmpeg split screen failed: {res.stderr[-300:]}")

    print(f"[broll_manager] Split-screen successfully generated: {out_path} ({os.path.getsize(out_path):,} bytes)")
    return str(out_path)

if __name__ == "__main__":
    print("Available B-Roll:", list_available_broll())
