"""
Shared FFmpeg Hardware Acceleration Helpers for Prime Pulse Clips Studio.
Automatically detects NVIDIA NVENC (h264_nvenc) and falls back to CPU libx264 on error.
"""

import subprocess
from functools import lru_cache


@lru_cache(maxsize=1)
def is_nvenc_available() -> bool:
    """Checks once per process whether h264_nvenc works on this machine."""
    try:
        res = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2",
                "-c:v", "h264_nvenc", "-preset", "p4",
                "-f", "null", "-",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.returncode == 0
    except Exception:
        return False


def get_h264_encode_args(use_nvenc: bool = True, quality: int = 23) -> list[str]:
    """Returns FFmpeg H.264 encoder flags for NVENC GPU or CPU libx264."""
    if use_nvenc and is_nvenc_available():
        return [
            "-c:v", "h264_nvenc",
            "-preset", "p4",
            "-rc", "vbr",
            "-cq", str(quality),
            "-b:v", "0",
            "-maxrate", "10M",
            "-bufsize", "20M",
            "-pix_fmt", "yuv420p",
        ]
    return [
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-threads", "0",
        "-crf", str(quality),
        "-pix_fmt", "yuv420p",
    ]


def run_ffmpeg_h264(build_cmd_fn, quality: int = 21, label: str = "ffmpeg") -> subprocess.CompletedProcess:
    """
    Runs an FFmpeg command built by `build_cmd_fn(encode_args)`.
    Tries NVENC first when available, falling back cleanly to libx264 if NVENC fails.
    """
    use_gpu = is_nvenc_available()
    cmd = build_cmd_fn(get_h264_encode_args(use_nvenc=use_gpu, quality=quality))
    res = subprocess.run(cmd, capture_output=True, text=True)

    if res.returncode != 0 and use_gpu:
        print(f"[{label}] NVENC failed (code {res.returncode}), falling back to CPU libx264...")
        cmd = build_cmd_fn(get_h264_encode_args(use_nvenc=False, quality=quality))
        res = subprocess.run(cmd, capture_output=True, text=True)

    return res
