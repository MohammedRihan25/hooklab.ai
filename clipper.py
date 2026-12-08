"""
Autonomous Viral Video Clipping Engine
Downloads long-form videos (Speed, Ronaldo, MrBeast, Kai Cenat, etc.) via yt-dlp,
cuts high-energy viral moments, reframes to 9:16 with blurred ambient background,
burns kinetic subtitles, and deposits directly into the 1-Click Approval Queue.
"""

import os
import sys
import json
import time
import shutil
import subprocess
import datetime
from concurrent.futures import ThreadPoolExecutor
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
import job_tracker
import ffmpeg_utils
import channel_profiles
import kivro_overlays

def load_config():
    import config_loader
    return config_loader.load_config()

def get_video_info(url):
    """Fetches video metadata via ffprobe (for local files) or yt-dlp (for URLs)."""
    if url and os.path.exists(str(url)):
        p = Path(str(url))
        dur = 60.0
        try:
            res = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
                capture_output=True, text=True, check=True,
            )
            dur = float(res.stdout.strip() or 60.0)
        except Exception:
            pass
        return {"title": p.stem, "duration": dur, "uploader": "Uploaded Video", "id": p.stem, "heatmap": []}

    cmd = ["yt-dlp", "--dump-json", "--no-warnings", "--js-runtimes", "node", url]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if res.returncode == 0 and res.stdout.strip():
        data = json.loads(res.stdout.splitlines()[0])
        return {
            "title": data.get("title", "Viral Clip"),
            "duration": data.get("duration", 0),
            "uploader": data.get("uploader", "Creator"),
            "id": data.get("id"),
            "heatmap": data.get("heatmap") or [],
        }
    return {"title": "Viral Moment", "duration": 60, "uploader": "Creator", "id": "clip", "heatmap": []}


def has_video_stream(file_path) -> bool:
    """Returns True only if file_path exists, is non-empty, and contains a valid video stream."""
    p = Path(file_path)
    if not p.exists() or p.stat().st_size < 1024:
        return False
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=codec_type,width,height",
                "-of", "csv=p=0",
                str(p),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.returncode == 0 and "video" in res.stdout
    except Exception:
        return False


def has_audio_stream(file_path) -> bool:
    """Returns True if file_path contains at least one audio stream."""
    p = Path(file_path)
    if not p.exists():
        return False
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(p)],
            capture_output=True, text=True, timeout=8,
        )
        return res.returncode == 0 and "audio" in (res.stdout or "")
    except Exception:
        return False


def cleanup_temp_work_dir(work_dir, max_age_hours: float = 2.0):
    """Removes temporary clip intermediates after staging and prunes old clip_* folders."""
    try:
        if work_dir and Path(work_dir).exists():
            shutil.rmtree(work_dir, ignore_errors=True)
    except Exception:
        pass

    try:
        cutoff = time.time() - (max_age_hours * 3600)
        for child in OUTPUT_DIR.glob("clip_*"):
            if child.is_dir() and child.stat().st_mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
    except Exception:
        pass

def parse_time_seconds(t_str):
    if isinstance(t_str, (int, float)):
        return max(0, int(round(float(t_str))))
    raw = str(t_str or "").strip()
    if not raw:
        return 0
    try:
        parts = [int(round(float(p))) for p in raw.split(":")]
        if len(parts) == 3:
            return max(0, parts[0] * 3600 + parts[1] * 60 + parts[2])
        if len(parts) == 2:
            return max(0, parts[0] * 60 + parts[1])
        return max(0, parts[0])
    except (TypeError, ValueError):
        return 0

def format_time(seconds):
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"

def find_distinct_audio_peaks(
    source_path,
    count: int = 4,
    cut_len: float = 6.0,
    exclude_head: int = 8,
    exclude_tail: int = 12,
    heatmap: list | None = None,
) -> list[int]:
    """
    Scans `source_path` ONCE and picks up to `count` strictly non-overlapping,
    high-action timestamps separated by >= (cut_len + 2.5s), excluding intro/outro slates.
    """
    import numpy as np

    total_dur = 0.0
    try:
        pr = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(source_path)],
            capture_output=True, text=True, timeout=10,
        )
        if pr.returncode == 0 and pr.stdout.strip():
            total_dur = float(pr.stdout.strip())
    except Exception:
        total_dur = 0.0

    if total_dur <= cut_len + 4:
        return [0]

    usable_start = min(int(exclude_head), max(2, int(total_dur * 0.06)))
    usable_end = max(usable_start + 1, int(total_dur - exclude_tail - cut_len))
    min_gap = max(cut_len + 2.5, (usable_end - usable_start) / max(1, count * 1.75))

    energies = None
    try:
        res = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(source_path), "-vn", "-ac", "1", "-ar", "4000", "-f", "s16le", "-"],
            capture_output=True, timeout=25,
        )
        if res.returncode == 0 and len(res.stdout) > 8000:
            pcm = np.frombuffer(res.stdout, dtype=np.int16)
            secs = len(pcm) // 4000
            if secs > 5:
                energies = np.array([float(np.mean(np.abs(pcm[i * 4000 : (i + 1) * 4000]))) for i in range(secs)])
    except Exception:
        energies = None

    scores: list[tuple[float, int]] = []
    hm_buckets = [b for b in (heatmap or []) if isinstance(b, dict) and b.get("value", 0) > 0]

    for sec in range(usable_start, usable_end + 1):
        # Measure peak energy across the cut window (lead-in 1.5s before peak)
        audio_score = 0.5
        if energies is not None and sec + int(cut_len) < len(energies):
            win = energies[sec : sec + max(2, int(cut_len))]
            audio_score = float(np.max(win))

        hm_bonus = 0.0
        for b in hm_buckets:
            st = float(b.get("start_time", -999))
            et = float(b.get("end_time", st + 5))
            if st - 2 <= sec <= et:
                hm_bonus = max(hm_bonus, float(b.get("value", 0)))

        # Weight heatmap spikes strongly when YouTube provides them
        combined = audio_score * (1.0 + hm_bonus * 2.5)
        scores.append((combined, sec))

    scores.sort(key=lambda pair: pair[0], reverse=True)
    chosen: list[int] = []
    strict_gap = max(cut_len + 2.0, min_gap)

    for _, cand in scores:
        if len(chosen) >= count:
            break
        if all(abs(cand - existing) >= strict_gap for existing in chosen):
            chosen.append(cand)

    # Relax only down to bare cut_len + 1.5s if needed, NEVER allowing overlapping cuts
    if len(chosen) < count:
        bare_gap = cut_len + 1.5
        for sec in range(usable_start, usable_end + 1, max(2, int(cut_len // 2))):
            if len(chosen) >= count:
                break
            if all(abs(sec - existing) >= bare_gap for existing in chosen):
                chosen.append(sec)

    return sorted(chosen)


def find_audio_peak_start(url_or_file, target_start_sec, search_span=60, lead_in=3):
    """
    Scans a search_span window around target_start_sec to locate the highest audio energy peak (screams, shouts, laughter, hype).
    Returns an optimized start second positioned lead_in seconds before the peak for maximum retention hook.
    """
    # If it is a web URL, skip FFmpeg direct probe to avoid 15s timeout
    if str(url_or_file).startswith("http://") or str(url_or_file).startswith("https://"):
        return target_start_sec

    import numpy as np
    window_start = max(0, int(target_start_sec - (search_span // 3)))
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", str(window_start),
        "-t", str(search_span),
        "-i", str(url_or_file),
        "-vn", "-ac", "1", "-ar", "8000",
        "-f", "s16le", "-"
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=15)
        if res.returncode == 0 and len(res.stdout) > 8000:
            data = np.frombuffer(res.stdout, dtype=np.int16)
            steps = len(data) // 8000
            if steps > 5:
                energies = [np.mean(np.abs(data[i*8000:(i+1)*8000])) for i in range(steps)]
                peak_offset = int(np.argmax(energies))
                optimized_sec = max(0, (window_start + peak_offset) - lead_in)
                print(f"[audio_hype] ⚡ Peak energy detected at {window_start + peak_offset}s (Energy: {energies[peak_offset]:.1f}). Optimizing clip start to {optimized_sec}s.")
                return optimized_sec
    except Exception as e:
        print(f"[audio_hype] Peak detection fallback ({e}), using default start {target_start_sec}s.")
    return target_start_sec

def download_full_source(url, dest_path):
    """Downloads full source video once (or copies if local file)."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if url and os.path.exists(str(url)):
        if Path(str(url)).resolve() != dest.resolve():
            import shutil
            shutil.copy2(str(url), str(dest))
        return str(dest)
    cmd = [
        "yt-dlp",
        "--no-warnings",
        "--js-runtimes", "node",
        "--concurrent-fragments", "4",
        "-f", "bestvideo[height<=1080][protocol!*=m3u8]+bestaudio[protocol!*=m3u8]/bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--merge-output-format", "mp4",
        "-o", str(dest),
        url,
    ]
    subprocess.run(cmd, capture_output=True, text=True)
    if not has_video_stream(dest):
        dest.unlink(missing_ok=True)
        raise RuntimeError("Full source download failed or lacked a video stream.")
    return str(dest)


def slice_local_source(source_path, start_time="00:01:00", duration=35, work_dir=None, cfg=None, skip_hype_seek: bool = False):
    """Slices a moment from an already-downloaded local source video cleanly at exact timestamps."""
    if work_dir is None:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        work_dir = OUTPUT_DIR / f"clip_{timestamp}"
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    if cfg is None:
        cfg = load_config()

    start_sec = parse_time_seconds(start_time) if isinstance(start_time, str) else int(start_time)
    if (not skip_hype_seek) and cfg.get("enable_hype_detector", True):
        start_sec = find_audio_peak_start(str(source_path), start_sec, search_span=40, lead_in=3)

    # Guard against slicing past end of file (prevents frozen trailing frames)
    try:
        pr = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(source_path)],
            capture_output=True, text=True, timeout=8,
        )
        if pr.returncode == 0 and pr.stdout.strip():
            src_dur = float(pr.stdout.strip())
            if src_dur > duration + 1:
                start_sec = max(0, min(int(start_sec), int(src_dur - duration - 0.5)))
    except Exception:
        pass

    raw_clip_path = str(work_dir / "raw_cut.mp4")
    # Fast keyframe-seek + hardware encode so exact timestamps work cleanly
    res = ffmpeg_utils.run_ffmpeg_h264(
        lambda encode_args: [
            "ffmpeg", "-y",
            "-ss", format_time(start_sec),
            "-i", str(source_path),
            "-t", str(duration),
            *encode_args,
            "-c:a", "aac", "-b:a", "192k",
            raw_clip_path,
        ],
        quality=21,
        label="clipper_local_slice",
    )
    if res.returncode != 0 or not has_video_stream(raw_clip_path):
        raise RuntimeError(f"Local slice failed for {source_path} at {start_sec}s")
    return raw_clip_path


def download_raw_slice(url, start_time="00:01:15", duration=45, work_dir=None, cfg=None):
    """
    Downloads the requested [start_time, start_time + duration] slice via yt-dlp
    (or slices directly if `url` is a local uploaded file).
    """
    if url and os.path.exists(str(url)):
        return slice_local_source(str(url), start_time=start_time, duration=duration, work_dir=work_dir, cfg=cfg)
    if work_dir is None:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        work_dir = OUTPUT_DIR / f"clip_{timestamp}"
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    if cfg is None:
        cfg = load_config()

    start_sec = parse_time_seconds(start_time)
    if cfg.get("enable_hype_detector", True):
        start_sec = find_audio_peak_start(url, start_sec, search_span=50, lead_in=3)

    end_sec = start_sec + duration
    section_arg = f"*{format_time(start_sec)}-{format_time(end_sec)}"
    print(f"[CLIPPER] Clipping section {section_arg} ({duration}s)...")

    raw_clip_path = str(work_dir / "raw_cut.mp4")

    ytdlp_cmd = [
        "yt-dlp",
        "--no-warnings",
        "--js-runtimes", "node",
        "--concurrent-fragments", "4",
        "--download-sections", section_arg,
        "-f", "bestvideo[height<=1080][protocol!*=m3u8]+bestaudio[protocol!*=m3u8]/bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--merge-output-format", "mp4",
        "-o", raw_clip_path,
        url
    ]

    res = subprocess.run(ytdlp_cmd, capture_output=True, text=True)
    if res.returncode != 0 or not has_video_stream(raw_clip_path):
        if os.path.exists(raw_clip_path):
            Path(raw_clip_path).unlink(missing_ok=True)
        print("[CLIPPER NOTICE] Section download invalid or audio-only; falling back to direct stream cut...")
        source_file = str(work_dir / "source.mp4")
        try:
            download_full_source(url, source_file)
            return slice_local_source(source_file, start_time=start_time, duration=duration, work_dir=work_dir, cfg=cfg)
        except Exception as fb_err:
            print(f"[CLIPPER FALLBACK ERROR] {fb_err}")

    if not has_video_stream(raw_clip_path):
        raise RuntimeError("Failed to download a valid video clip slice (no video stream).")

    return raw_clip_path


def measure_audio_energy(video_path) -> float:
    """Returns mean absolute 16-bit PCM audio energy (fast <0.2s quality/hype check)."""
    try:
        import numpy as np
        res = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
            capture_output=True,
            timeout=10,
        )
        if res.returncode == 0 and len(res.stdout) > 1600:
            samples = np.frombuffer(res.stdout, dtype=np.int16)
            return float(np.mean(np.abs(samples)))
    except Exception:
        pass
    return 500.0


def _kivro_cinema_filter_steps(src_lbl: str, overlay_idx: int, out_lbl: str) -> list[str]:
    """
    Shared blurred-ambient 16:9->9:16 football cinema filter:
    - Dark blurred stadium backdrop (1080x1920, zero harsh black bars)
    - Wide 1080x720 foreground keeping 86% pitch width so ball/players stay in frame
    - 4K Football CC grade + crisp overlay strictly above/below y=540..1260
    """
    return [
        f"[{src_lbl}]split=2[kbg_src][kfg_src]",
        "[kbg_src]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,gblur=sigma=32,eq=brightness=-0.24:saturation=1.20[kbg]",
        "[kfg_src]crop=iw*0.86:ih:(iw-iw*0.86)/2:0,scale=1080:720:force_original_aspect_ratio=increase,crop=1080:720,setsar=1,"
        "eq=contrast=1.10:saturation=1.22:brightness=0.01,unsharp=5:5:0.85:5:5:0.0[kfg]",
        "[kbg][kfg]overlay=0:540[kcomp]",
        f"[kcomp][{overlay_idx}:v]overlay=0:0:format=auto[{out_lbl}]",
    ]


def build_kivro_montage_short(
    slice_paths: list[str],
    output_path: str,
    source_title: str = "",
    watermark_text: str = "@pitchpulse10",
):
    """
    Combines 3-5 peak football moments into a single fast-paced @kivro_10-style
    multi-cut Short with wide blurred-ambient cinema framing, 4K Football CC,
    unobstructed overlay, and loudnorm audio in one single NVENC pass.
    """
    valid_slices = [str(Path(p).resolve()) for p in slice_paths if has_video_stream(p)]
    if not valid_slices:
        raise RuntimeError("No valid video slices for Kivro montage.")

    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    overlay_png = out_path.with_name("kivro_overlay.png")
    kivro_overlays.generate_kivro_overlay(
        str(overlay_png),
        source_title=source_title,
        watermark_text=watermark_text,
    )

    inputs = []
    filter_parts = []
    concat_refs = []
    for idx, sp in enumerate(valid_slices):
        inputs.extend(["-i", sp])
        filter_parts.append(
            f"[{idx}:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,fps=30,format=yuv420p[v{idx}]"
        )
        filter_parts.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo[a{idx}]"
        )
        concat_refs.append(f"[v{idx}][a{idx}]")

    overlay_idx = len(valid_slices)
    inputs.extend(["-i", str(overlay_png)])

    n = len(valid_slices)
    filter_parts.append(f"{''.join(concat_refs)}concat=n={n}:v=1:a=1[catv][cata]")
    filter_parts.extend(_kivro_cinema_filter_steps("catv", overlay_idx, "outv"))
    filter_parts.append("[cata]loudnorm=I=-14:TP=-1.5:LRA=11[outa]")

    filter_complex = ";".join(filter_parts)
    res = ffmpeg_utils.run_ffmpeg_h264(
        lambda encode_args: [
            "ffmpeg", "-y",
            *inputs,
            "-filter_complex", filter_complex,
            "-map", "[outv]",
            "-map", "[outa]",
            *encode_args,
            "-c:a", "aac", "-b:a", "192k",
            str(out_path),
        ],
        quality=22,
        label="kivro_montage",
    )
    overlay_png.unlink(missing_ok=True)
    if res.returncode != 0 or not has_video_stream(out_path):
        raise RuntimeError(f"Kivro montage render failed: {res.stderr[-300:]}")
    return str(out_path)


def download_and_clip(
    url,
    start_time="00:01:15",
    duration=45,
    layout="auto",
    clip_index=None,
    broll_type=None,
    video_info=None,
    pre_downloaded_raw_path=None,
    work_dir=None,
    channel_id=None,
    edit_style=None,
    enforce_quality_gate=False,
    montage_slice_paths=None,
    caption_preset=None,
    language=None,
    caption_task="transcribe",
    user_id=None,
    aspect_ratio="9:16",
    brand_watermark=None,
    brand_color=None,
):
    """
    Downloads and renders a viral Short using channel-specific editorial presets:
    - 'kivro_football': Full-screen 1080x1920 4K Football CC + glassmorphic overlay + loudnorm (no split-screen/subtitles)
    - 'speed_edits': Full-screen 1080x1920 AI face-tracked + punch-in zoom + bold lower-third captions + loudnorm
    - legacy 'split_screen': Only when explicitly requested
    """
    own_work_dir = work_dir is None
    if own_work_dir:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        clip_id = f"clip_{timestamp}" + (f"_{clip_index}" if clip_index is not None else "")
        work_dir = OUTPUT_DIR / clip_id
    else:
        work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        return _download_and_clip_impl(
            url=url,
            start_time=start_time,
            duration=duration,
            layout=layout,
            clip_index=clip_index,
            broll_type=broll_type,
            video_info=video_info,
            pre_downloaded_raw_path=pre_downloaded_raw_path,
            work_dir=work_dir,
            channel_id=channel_id,
            edit_style=edit_style,
            enforce_quality_gate=enforce_quality_gate,
            montage_slice_paths=montage_slice_paths,
            caption_preset=caption_preset,
            language=language,
            caption_task=caption_task,
            user_id=user_id,
            aspect_ratio=aspect_ratio,
            brand_watermark=brand_watermark,
            brand_color=brand_color,
        )
    except Exception:
        if own_work_dir:
            cleanup_temp_work_dir(work_dir)
        raise


def _download_and_clip_impl(
    url,
    start_time="00:01:15",
    duration=45,
    layout="auto",
    clip_index=None,
    broll_type=None,
    video_info=None,
    pre_downloaded_raw_path=None,
    work_dir=None,
    channel_id=None,
    edit_style=None,
    enforce_quality_gate=False,
    montage_slice_paths=None,
    caption_preset=None,
    language=None,
    caption_task="transcribe",
    user_id=None,
    aspect_ratio="9:16",
    brand_watermark=None,
    brand_color=None,
):

    if video_info:
        info = video_info
    else:
        print(f"\n[CLIPPER] Inspecting video source: {url}")
        info = get_video_info(url)
    source_title = info.get("title", "Viral Stream Moment")
    print(f"[CLIPPER] Source Title: {source_title}")

    cfg = load_config()
    saas_mode = cfg.get("saas_mode", True)
    active_cid = channel_id or channel_profiles.infer_channel_from_source(source_title, url, saas_mode=saas_mode)
    profile = channel_profiles.get_profile(active_cid)
    if saas_mode:
        active_style = edit_style or "speed_edits"
        watermark_str = brand_watermark or cfg.get("brand_watermark") or cfg.get("watermark_text", "HOOKLAB")
    else:
        active_style = edit_style or profile["edit_style"]
        watermark_str = profile["watermark_text"]

    # Track standalone job if not already part of an active batch
    is_standalone_job = not job_tracker.get_job_status(user_id=user_id).get("is_running", False)
    if is_standalone_job:
        job_tracker.start_job(
            job_type="single_clipping",
            total_clips=1,
            source_title=source_title,
            user_id=user_id,
        )
        job_tracker.update_progress(
            clip_num=1,
            stage="downloading",
            stage_label=f"Slicing moment from: {source_title[:45]}...",
            sub_step="Downloading stream slice via yt-dlp",
            sub_progress=0.1,
            user_id=user_id,
        )

    cfg = load_config()
    final_short_path = str(work_dir / "viral_short_9x16.mp4")
    transcript_text = ""

    # Fast path: Multi-cut Football Highlight Montage (Kivro style)
    if montage_slice_paths and active_style == "kivro_football":
        print(f"[CLIPPER] Building Kivro Multi-Cut Football Montage ({len(montage_slice_paths)} peaks)...")
        job_tracker.update_progress(
            stage="splitting",
            sub_step="Kivro 4K CC + Glassmorphic Pills (Multi-Cut GPU Render)",
            sub_progress=0.65,
            user_id=user_id,
        )
        build_kivro_montage_short(
            montage_slice_paths,
            final_short_path,
            source_title=source_title,
            watermark_text=watermark_str,
        )
    else:
        if pre_downloaded_raw_path and os.path.exists(pre_downloaded_raw_path):
            raw_clip_path = str(pre_downloaded_raw_path)
        else:
            raw_clip_path = download_raw_slice(url, start_time=start_time, duration=duration, work_dir=work_dir, cfg=cfg)

        video_has_audio = has_audio_stream(raw_clip_path)
        if video_has_audio and cfg.get("enable_auto_jump_cuts", True) and active_style != "kivro_football":
            try:
                import silence_trimmer
                trimmed_path = str(work_dir / "raw_jumpcut.mp4")
                raw_clip_path = silence_trimmer.trim_dead_air(raw_clip_path, trimmed_path)
            except Exception as jce:
                print(f"[CLIPPER] Jump-cut skipped: {jce}")

        print(f"[CLIPPER] Raw cut ready: {raw_clip_path} (Style: {active_style}, audio={video_has_audio})")

        use_split = (layout == "split_screen") or (cfg.get("enable_split_screen", False) and layout != "full_screen")
        has_broll = bool(use_split and broll_manager.list_available_broll())
        enable_zoom = bool(cfg.get("enable_kinetic_zoom", True))
        enable_captions = video_has_audio and (active_style != "kivro_football") and bool(cfg.get("enable_kinetic_captions", True))

        prepared_video_path = raw_clip_path
        ass_path = None
        top_filter_override = None

        job_tracker.update_progress(
            stage="subtitles",
            sub_step="AI Face Tracking & Prep" if not enable_captions else "Parallel Whisper Transcription & Face Tracking",
            sub_progress=0.4,
            user_id=user_id,
        )

        ratio_map = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}
        out_w, out_h = ratio_map.get(str(aspect_ratio or "9:16"), (1080, 1920))
        effective_watermark = brand_watermark if brand_watermark is not None else watermark_str
        words_json_path = str(work_dir / "words.json")
        clean_no_subs_path = str(work_dir / "clean_no_subs.mp4")

        def _prep_captions():
            target_ass = work_dir / "captions.ass"
            pos = "center_junction" if has_broll else "lower_center"
            chosen_preset = caption_preset or cfg.get("subtitle_preset", "opus_hormozi")
            v_p, a_p, _, txt = subtitles_engine.prepare_captions_and_censor(
                raw_clip_path,
                target_ass,
                position=pos,
                title=source_title,
                watermark_text=effective_watermark,
                preset_name=chosen_preset,
                language=language or cfg.get("caption_language"),
                task=caption_task or cfg.get("caption_task", "transcribe"),
                highlight_hex=brand_color,
                words_output_path=words_json_path,
            )
            return v_p, a_p, txt

        def _prep_face_crop():
            target_h = 960 if has_broll else out_h
            try:
                import face_tracker
                if hasattr(face_tracker, "get_auto_reframe_filter") and layout in ("auto", "split_screen") and not has_broll:
                    return face_tracker.get_auto_reframe_filter(raw_clip_path, out_w, target_h)
                return face_tracker.get_smart_crop_filter(raw_clip_path, out_w, target_h)
            except Exception as fe:
                print(f"[CLIPPER] Face tracking fallback ({fe}), using center crop.")
                return f"scale={out_w}:{target_h}:force_original_aspect_ratio=increase,crop={out_w}:{target_h}"

        with ThreadPoolExecutor(max_workers=2) as prep_pool:
            cap_future = prep_pool.submit(_prep_captions) if enable_captions else None
            face_future = prep_pool.submit(_prep_face_crop)

            if cap_future is not None:
                try:
                    prepared_video_path, ass_path, transcript_text = cap_future.result()
                except Exception as ce:
                    print(f"[CLIPPER WARNING] Caption prep failed: {ce}. Rendering without captions.")
                    ass_path = None

            top_filter_override = face_future.result()

        # Quality Gate: reject silent/lobby dead-air slices in personal batches (keep clip #1 in SaaS mode)
        if enforce_quality_gate and active_style == "speed_edits" and not (cfg.get("saas_mode", True) and (clip_index is None or clip_index == 1)):
            word_count = len(transcript_text.split())
            energy = measure_audio_energy(raw_clip_path)
            if word_count < 10 and energy < 250:
                cleanup_temp_work_dir(work_dir)
                raise RuntimeError(f"Quality gate rejected dead-air clip (words={word_count}, energy={energy:.1f})")

        job_tracker.update_progress(
            stage="splitting",
            sub_step=f"Single-pass GPU render ({active_style})",
            sub_progress=0.7,
            user_id=user_id,
        )

        if has_broll:
            print("[CLIPPER] Applying 50/50 Split-Screen + Zoom + Captions...")
            active_broll = broll_type or cfg.get("default_broll", "auto_rotate")
            broll_manager.create_split_screen(
                prepared_video_path,
                final_short_path,
                broll_type=active_broll,
                clip_index=clip_index,
                top_filter_override=top_filter_override,
                enable_kinetic_zoom=enable_zoom,
                ass_path=ass_path,
            )
        elif active_style == "kivro_football":
            print("[CLIPPER] Applying Kivro Cinema Wide Framing + 4K CC + Overlay (1080x1920)...")
            overlay_png = work_dir / "kivro_overlay.png"
            kivro_overlays.generate_kivro_overlay(
                str(overlay_png),
                source_title=source_title,
                watermark_text=watermark_str,
            )
            filter_parts = [
                "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1,fps=30,format=yuv420p[vpre]",
                *_kivro_cinema_filter_steps("vpre", 1, "v"),
            ]
            audio_map_args = []
            if video_has_audio:
                filter_parts.append("[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
                audio_map_args = ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
            res = ffmpeg_utils.run_ffmpeg_h264(
                lambda encode_args: [
                    "ffmpeg", "-y",
                    "-i", prepared_video_path,
                    "-i", str(overlay_png),
                    "-filter_complex", ";".join(filter_parts),
                    "-map", "[v]",
                    *audio_map_args,
                    *encode_args,
                    "-r", "30",
                    final_short_path,
                ],
                quality=22,
                label="clipper_kivro",
            )
            overlay_png.unlink(missing_ok=True)
            if res.returncode != 0:
                raise RuntimeError(f"Kivro Football render failed: {res.stderr[-300:]}")
        else:
            print(f"[CLIPPER] Applying Full-Screen Speed/Creator Edit (1080x1920, captions={'ON' if ass_path else 'OFF'})...")
            has_ass = bool(ass_path and os.path.exists(ass_path))
            base_out = "zoom_in" if (enable_zoom or has_ass) else "v"
            filter_parts = [
                f"[0:v]{top_filter_override},setsar=1,eq=contrast=1.06:saturation=1.12[{base_out}]"
            ]
            cur_lbl = base_out
            if enable_zoom:
                z_out = "cap_in" if has_ass else "v"
                filter_parts.append(
                    f"[{cur_lbl}]crop=w='if(lte(t,2.5),in_w*(1-0.08*t/2.5),in_w*0.92)':"
                    "h='if(lte(t,2.5),in_h*(1-0.08*t/2.5),in_h*0.92)':"
                    f"x='(in_w-out_w)/2':y='(in_h-out_h)/2',scale={out_w}:{out_h},setsar=1[{z_out}]"
                )
                cur_lbl = z_out

            extra_clean_outputs = []
            if has_ass:
                clean_ass = str(Path(ass_path).resolve()).replace("\\", "/").replace(":", "\\:")
                filter_parts.append(f"[{cur_lbl}]split=2[clean_v][sub_v];[sub_v]ass='{clean_ass}'[v]")

            audio_map_args = []
            if video_has_audio:
                if has_ass:
                    filter_parts.append("[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,asplit=2[a][aclean]")
                    extra_clean_outputs = ["-map", "[clean_v]", "-map", "[aclean]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-r", "30", "-c:a", "aac", "-b:a", "192k", clean_no_subs_path]
                else:
                    filter_parts.append("[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
                audio_map_args = ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
            elif has_ass:
                extra_clean_outputs = ["-map", "[clean_v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-r", "30", clean_no_subs_path]

            res = ffmpeg_utils.run_ffmpeg_h264(
                lambda encode_args: [
                    "ffmpeg", "-y",
                    "-i", prepared_video_path,
                    "-filter_complex", ";".join(filter_parts),
                    "-map", "[v]",
                    *audio_map_args,
                    *encode_args,
                    "-r", "30",
                    final_short_path,
                    *extra_clean_outputs,
                ],
                quality=22,
                label="clipper_speed",
            )
            if res.returncode != 0:
                raise RuntimeError(f"Full-screen creator render failed: {res.stderr[-300:]}")

    if not has_video_stream(final_short_path):
        raise RuntimeError("FFmpeg 9:16 composite render failed.")

    # Optional BGM only if explicitly enabled in config and profile
    if cfg.get("enable_audio_boost", False) and profile.get("enable_bgm", False):
        print("[CLIPPER] Layering optional BGM & Hook SFX...")
        job_tracker.update_progress(stage="audio", sub_step="Mixing background track", sub_progress=0.9, user_id=user_id)
        audio_tmp = str(work_dir / "audio_boosted_short.mp4")
        try:
            audio_enhancer.enhance_short_audio(final_short_path, audio_tmp, bgm_type="phonk", add_boom_sfx=False)
            if os.path.exists(audio_tmp) and os.path.getsize(audio_tmp) > 1000:
                os.replace(audio_tmp, final_short_path)
        except Exception as e:
            print(f"[CLIPPER WARNING] Audio enhancement skipped: {e}")

    print(f"[CLIPPER] 9:16 vertical Short ready: {final_short_path}")

    # Step 3: Extract High-Impact Thumbnail
    thumb_path = str(work_dir / "thumbnail.jpg")
    try:
        import thumbnail_engine
        thumbnail_engine.generate_viral_thumbnail(
            video_path=final_short_path,
            output_thumb_path=thumb_path,
            title=source_title
        )
    except Exception as te:
        print(f"[CLIPPER] Thumbnail engine fallback: {te}")
        mid_second = max(1, int(duration) // 2)
        subprocess.run([
            "ffmpeg", "-y", "-ss", str(mid_second), "-i", final_short_path,
            "-vframes", "1", "-q:v", "2", thumb_path
        ], capture_output=True)

    import human_copywriter
    import virality_scorer
    copy_handle = watermark_str if cfg.get("saas_mode", True) else profile["watermark_text"]
    copy_pkg = human_copywriter.generate_human_social_package(
        source_title, 1, 1, transcript=transcript_text, channel_handle=copy_handle
    )
    clip_energy = 800.0 if montage_slice_paths else measure_audio_energy(final_short_path)
    v_score = virality_scorer.score_clip(
        transcript_text=transcript_text,
        duration=duration,
        audio_energy=clip_energy,
        title=copy_pkg["selected_title"],
        has_face=True,
        use_ai=True,
    )

    package_manifest = {
        "title": copy_pkg["selected_title"],
        "title_alternatives": copy_pkg["titles"],
        "first_comment": copy_pkg["pinned_comment"],
        "pinned_comment": copy_pkg["pinned_comment"],
        "description": copy_pkg["yt_description"],
        "instagram_caption": copy_pkg["ig_caption"],
        "hook_banner": copy_pkg["hook_banner"],
        "tags": copy_pkg["tags"],
        "category_id": copy_pkg.get("category_id", "17" if active_cid == "football" else "24"),
        "thumbnail_path": thumb_path,
        "privacy_status": "private",
        "channel_profile": active_cid,
        "edit_style": active_style,
        "transcript": transcript_text,
        "duration": duration,
        "audio_energy": clip_energy,
        "virality_score": v_score,
        "aspect_ratio": aspect_ratio or "9:16",
        "caption_preset": caption_preset or cfg.get("subtitle_preset", "opus_hormozi"),
        "highlight_color": brand_color or "",
        "watermark_text": effective_watermark if 'effective_watermark' in locals() else watermark_str,
        "clean_video_path": clean_no_subs_path if 'clean_no_subs_path' in locals() and os.path.exists(clean_no_subs_path) else "",
        "words_path": words_json_path if 'words_json_path' in locals() and os.path.exists(words_json_path) else "",
    }

    # Step 5: Deposit into Safe Staging Queue for 1-Click Publishing
    staged_data = uploader.stage_video(
        video_path=final_short_path,
        thumbnail_path=thumb_path,
        package_manifest=package_manifest,
        topic_blueprint={"id": "viral_clip", "source_title": source_title, "url": url, "channel_profile": active_cid},
        channel_id=active_cid,
        user_id=user_id,
    )
    staged_data["transcript"] = transcript_text
    cleanup_temp_work_dir(work_dir)

    if is_standalone_job:
        job_tracker.add_completed_clip({
            "id": staged_data["id"],
            "title": staged_data["title"],
            "clip_num": 1,
            "slot": "Ready for 1-Click Approval"
        }, user_id=user_id)
        job_tracker.finish_job(success=True, user_id=user_id)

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
