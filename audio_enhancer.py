"""
Viral Audio & SFX Enhancer for Prime Pulse Clips
Adds dynamic hype background beats (Phonk/Lo-fi) ducked cleanly under speech,
plus high-retention impact sound effects (Vine Boom / Whoosh) at the hook.
"""

import os
import subprocess
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
AUDIO_DIR = BASE_DIR / "output" / "audio_assets"

def get_media_duration(file_path):
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(file_path)
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(res.stdout)
        return float(data.get("format", {}).get("duration", 30.0))
    except Exception:
        return 30.0

def enhance_short_audio(video_path, output_path, bgm_type="phonk", add_boom_sfx=True):
    """
    Layers:
    1. Creator Speech (Input 0) at 100% volume
    2. Background Beat (Input 1) looped and ducked at -20dB (volume=0.10)
    3. Hook Sound Effect (Input 2, Vine Boom) at t=0.3s
    Copies video stream directly with zero quality loss.
    """
    v_path = Path(video_path).resolve()
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    duration = get_media_duration(v_path)
    bgm_file = AUDIO_DIR / f"{bgm_type}_loop.mp3"
    sfx_file = AUDIO_DIR / "vine_boom.mp3"

    if not bgm_file.exists():
        # Fallback to any mp3 in audio_assets
        mp3s = list(AUDIO_DIR.glob("*.mp3"))
        if mp3s:
            bgm_file = mp3s[0]
        else:
            print("[audio_enhancer] No BGM found, keeping original audio.")
            import shutil
            shutil.copy2(str(v_path), str(out_path))
            return str(out_path)

    print(f"[audio_enhancer] Enhancing audio with {bgm_file.name} (ducked at -20dB)...")

    inputs = ["-i", str(v_path), "-stream_loop", "-1", "-i", str(bgm_file)]
    
    if add_boom_sfx and sfx_file.exists():
        inputs.extend(["-i", str(sfx_file)])
        # 3 inputs: speech (0), bgm (1), sfx (2)
        filter_str = (
            f"[0:a]volume=1.0[speech];"
            f"[1:a]volume=0.10,atrim=end={duration}[bgm];"
            f"[2:a]adelay=300|300,volume=0.55[sfx];"
            f"[speech][bgm][sfx]amix=inputs=3:duration=first:dropout_transition=2[outa]"
        )
    else:
        # 2 inputs: speech (0), bgm (1)
        filter_str = (
            f"[0:a]volume=1.0[speech];"
            f"[1:a]volume=0.10,atrim=end={duration}[bgm];"
            f"[speech][bgm]amix=inputs=2:duration=first:dropout_transition=2[outa]"
        )

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_str,
        "-map", "0:v",
        "-map", "[outa]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_path)
    ]

    print("[audio_enhancer] Running FFmpeg audio mixing...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[audio_enhancer] FFmpeg failed: {res.stderr[-300:]}")
        raise RuntimeError("Audio enhancement failed.")

    print(f"[audio_enhancer] Enhanced video saved -> {out_path} ({os.path.getsize(out_path):,} bytes)")
    return str(out_path)

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        enhance_short_audio(sys.argv[1], sys.argv[1].replace(".mp4", "_audio_boosted.mp4"))
