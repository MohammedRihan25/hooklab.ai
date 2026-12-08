"""
HookLab Auto Silence & Dead-Air Jump-Cut Engine
Uses FFmpeg silencedetect to trim leading silence and cut long pauses (>0.75s)
for snappy, high-retention Opus-style Shorts pacing.
"""

import re
import subprocess
from pathlib import Path


def get_media_duration(video_path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(res.stdout.strip() or 0.0)
    except Exception:
        return 0.0


def detect_speech_segments(video_path: str, noise_db: str = "-34dB", min_silence_sec: float = 0.75, pad_sec: float = 0.12) -> list[tuple[float, float]]:
    """Returns non-silent (start, end) segments in seconds."""
    duration = get_media_duration(video_path)
    if duration <= 2.0:
        return []

    cmd = [
        "ffmpeg", "-i", str(video_path),
        "-af", f"silencedetect=noise={noise_db}:d={min_silence_sec}",
        "-f", "null", "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    log = res.stderr or ""

    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", log)]

    if not starts:
        return [(0.0, duration)]

    silences = []
    for idx, s in enumerate(starts):
        e = ends[idx] if idx < len(ends) else duration
        if e > s:
            silences.append((s, e))

    speech = []
    cursor = 0.0
    for s, e in silences:
        seg_start = max(0.0, cursor - pad_sec) if cursor > 0 else 0.0
        seg_end = min(duration, s + pad_sec)
        if seg_end - seg_start >= 0.45:
            speech.append((round(seg_start, 3), round(seg_end, 3)))
        cursor = e

    if duration - cursor >= 0.45:
        speech.append((round(max(0.0, cursor - pad_sec), 3), round(duration, 3)))

    return speech


def trim_dead_air(video_path: str, output_path: str, min_silence_sec: float = 0.75) -> str:
    """
    Cuts long silences out of `video_path` and writes to `output_path`.
    Returns `output_path` if jump-cuts saved >= 1.2s, otherwise returns `video_path` unchanged.
    """
    duration = get_media_duration(video_path)
    segments = detect_speech_segments(video_path, min_silence_sec=min_silence_sec)
    if not segments or len(segments) > 18:
        return str(video_path)

    kept_dur = sum(e - s for s, e in segments)
    if duration - kept_dur < 1.2 or kept_dur < 6.0:
        return str(video_path)

    filter_parts = []
    concat_inputs = []
    for i, (s, e) in enumerate(segments):
        filter_parts.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS[v{i}]")
        filter_parts.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS[a{i}]")
        concat_inputs.append(f"[v{i}][a{i}]")

    filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(segments)}:v=1:a=1[vout][aout]")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        str(out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0 and out.exists() and out.stat().st_size > 10_000:
        print(f"[silence_trimmer] Jump-cut {duration:.1f}s -> {kept_dur:.1f}s ({len(segments)} segments)")
        return str(out)
    return str(video_path)
