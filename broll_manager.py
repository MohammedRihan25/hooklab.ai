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

import ffmpeg_utils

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

def create_split_screen(
    creator_video_path,
    output_path,
    broll_type=None,
    clip_index=None,
    top_filter_override=None,
    enable_kinetic_zoom=False,
    ass_path=None,
):
    """
    Renders a vertical 9:16 (1080x1920) split-screen video in a single FFmpeg pass:
    - Top (1080x960): Creator footage, AI face-centered crop with zero black bars.
    - Bottom (1080x960): Viral satisfying B-roll (Subway Surfers / GTA Ramp), full-bleed.
    - Divider: Sleek neon cyan seam accent line (0x00F0FF@0.75) with zero gaps.
    - Optional: 2.5s kinetic punch-in zoom and ASS kinetic caption burn-in in the same pass.
    - Encoder: Hardware NVENC (h264_nvenc) with automatic CPU libx264 fallback.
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

    if broll_type and broll_type.lower() not in ["auto", "auto_rotate", "random"]:
        for b in broll_candidates:
            if broll_type.lower() in Path(b).stem.lower():
                selected_broll = b
                break

    if not selected_broll and broll_candidates:
        if clip_index is not None and len(broll_candidates) >= 2:
            # Alternating rotation across batch clips:
            selected_broll = broll_candidates[(clip_index - 1) % len(broll_candidates)]
        else:
            selected_broll = random.choice(broll_candidates)

    if not selected_broll:
        print("[broll_manager] No B-roll found! Rendering single-pass blurred-ambient 9:16 fallback.")
        has_ass = bool(ass_path and Path(ass_path).exists())
        bg_parts = [
            "[0:v]split=2[bg_src][fg_src]",
            "[bg_src]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,gblur=sigma=28,eq=brightness=-0.2[bg]",
            "[fg_src]scale=1080:960:force_original_aspect_ratio=decrease,setsar=1[fg]",
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[{'sub_in' if has_ass else 'outv'}]",
        ]
        if has_ass:
            clean_ass = str(Path(ass_path).resolve()).replace("\\", "/").replace(":", "\\:")
            bg_parts.append(f"[sub_in]ass='{clean_ass}'[outv]")
        res = ffmpeg_utils.run_ffmpeg_h264(
            lambda encode_args: [
                "ffmpeg", "-y",
                "-i", str(creator_path),
                "-filter_complex", ";".join(bg_parts),
                "-map", "[outv]",
                "-map", "0:a?",
                *encode_args,
                "-c:a", "aac", "-b:a", "192k",
                str(out_path),
            ],
            quality=21,
            label="broll_fallback",
        )
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg 9:16 fallback failed: {res.stderr[-300:]}")
        return str(out_path)

    print(f"[broll_manager] Creating split-screen using B-roll: {Path(selected_broll).name}")
    print(f"[broll_manager] Creator duration: {duration:.2f}s")

    # Top: AI Face Tracking auto-reframe to 1080x960 (ZERO BLACK BARS)
    if top_filter_override:
        top_filter = top_filter_override
    else:
        try:
            import face_tracker
            top_filter = face_tracker.get_smart_crop_filter(str(creator_path), 1080, 960)
        except Exception as fe:
            print(f"[broll_manager] Face tracking fallback ({fe}), using full-bleed center crop.")
            top_filter = "scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960"

    # Build unified single-pass filtergraph: Split-Screen + Optional Kinetic Zoom + Optional ASS Captions
    has_ass = bool(ass_path and Path(ass_path).exists())
    use_zoom = bool(enable_kinetic_zoom)

    box_out = "boxed" if (use_zoom or has_ass) else "outv"
    filter_parts = [
        f"[0:v]{top_filter},setsar=1[top]",
        "[1:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960,setsar=1[bottom]",
        "[top][bottom]vstack=inputs=2[stacked]",
        f"[stacked]drawbox=y=958:color=0x00F0FF@0.75:width=iw:height=4:t=fill[{box_out}]",
    ]
    current_label = box_out

    if use_zoom:
        zoom_out = "zoomed" if has_ass else "outv"
        filter_parts.append(
            f"[{current_label}]crop=w='if(lte(t,2.5),in_w*(1-0.08*t/2.5),in_w*0.92)':"
            "h='if(lte(t,2.5),in_h*(1-0.08*t/2.5),in_h*0.92)':"
            f"x='(in_w-out_w)/2':y='(in_h-out_h)/2',scale=1080:1920[{zoom_out}]"
        )
        current_label = zoom_out

    if has_ass:
        clean_ass = str(Path(ass_path).resolve()).replace("\\", "/").replace(":", "\\:")
        filter_parts.append(f"[{current_label}]ass='{clean_ass}'[outv]")

    filter_complex = ";".join(filter_parts)

    print("[broll_manager] Running single-pass FFmpeg composite render...")
    res = ffmpeg_utils.run_ffmpeg_h264(
        lambda encode_args: [
            "ffmpeg", "-y",
            "-i", str(creator_path),
            "-stream_loop", "-1", "-i", str(selected_broll),
            "-filter_complex", filter_complex,
            "-map", "[outv]",
            "-map", "0:a?",
            "-t", str(duration),
            *encode_args,
            "-c:a", "aac",
            "-b:a", "192k",
            str(out_path),
        ],
        quality=21,
        label="broll_manager",
    )
    if res.returncode != 0:
        print(f"[broll_manager] FFmpeg failed with code {res.returncode}:\n{res.stderr[-500:]}")
        raise RuntimeError(f"FFmpeg split screen failed: {res.stderr[-300:]}")

    print(f"[broll_manager] Split-screen successfully generated: {out_path} ({os.path.getsize(out_path):,} bytes)")
    return str(out_path)

if __name__ == "__main__":
    print("Available B-Roll:", list_available_broll())
