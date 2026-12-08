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

def normalize_clean_audio(video_path, output_path):
    """Applies broadcast loudness normalization (loudnorm) with zero video re-encode."""
    v_path = Path(video_path).resolve()
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-i", str(v_path),
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        import shutil
        shutil.copy2(str(v_path), str(out_path))
    return str(out_path)


def enhance_short_audio(video_path, output_path, bgm_type="phonk", add_boom_sfx=True, add_whoosh_sfx=True, title=""):
    """
    Layers:
    1. Creator Speech (Input 0) at 100% volume
    2. Background Beat (Input 1) looped and ducked at -20dB (volume=0.10) — skipped if bgm_type in ('none', 'clean')
    3. Whoosh / Vine Boom SFX (optional)
    Copies video stream directly with zero quality loss.
    """
    if not bgm_type or bgm_type.lower() in ("none", "clean"):
        return normalize_clean_audio(video_path, output_path)
    v_path = Path(video_path).resolve()
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    duration = get_media_duration(v_path)
    bgm_file = AUDIO_DIR / f"{bgm_type}_loop.mp3"
    boom_file = AUDIO_DIR / "vine_boom.mp3"
    whoosh_file = AUDIO_DIR / "whoosh.mp3"

    if not bgm_file.exists():
        mp3s = list(AUDIO_DIR.glob("*.mp3"))
        if mp3s:
            bgm_file = mp3s[0]
        else:
            print("[audio_enhancer] No BGM found, keeping original audio.")
            import shutil
            shutil.copy2(str(v_path), str(out_path))
            return str(out_path)

    # Check for narrative voice hook
    voice_hook_file = None
    cfg = {}
    config_file = BASE_DIR / "config.json"
    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            pass

    if cfg.get("enable_voice_hook", False) and title:
        try:
            import voice_hook
            vh_tmp = out_path.with_name(f"{out_path.stem}_vhook.mp3")
            voice_hook_file = voice_hook.generate_voice_hook(title, str(vh_tmp))
        except Exception as vhe:
            print(f"[audio_enhancer] Voice hook notice: {vhe}")

    print(f"[audio_enhancer] Enhancing audio with {bgm_file.name} (ducked at -20dB) + Foley SFX...")

    inputs = ["-i", str(v_path), "-stream_loop", "-1", "-i", str(bgm_file)]
    input_idx = 2

    filter_parts = [
        "[0:a]volume=1.0[speech]",
        f"[1:a]volume=0.10,atrim=end={duration}[bgm]"
    ]
    mix_labels = ["[speech]", "[bgm]"]

    # Whoosh SFX at t=0.05s
    if add_whoosh_sfx and whoosh_file.exists():
        inputs.extend(["-i", str(whoosh_file)])
        filter_parts.append(f"[{input_idx}:a]adelay=50|50,volume=0.45[whoosh]")
        mix_labels.append("[whoosh]")
        input_idx += 1

    # Vine Boom SFX at t=0.35s
    if add_boom_sfx and boom_file.exists():
        inputs.extend(["-i", str(boom_file)])
        filter_parts.append(f"[{input_idx}:a]adelay=350|350,volume=0.55[boom]")
        mix_labels.append("[boom]")
        input_idx += 1

    # Voice Hook Narrator
    if voice_hook_file and Path(voice_hook_file).exists():
        inputs.extend(["-i", str(voice_hook_file)])
        filter_parts.append(f"[{input_idx}:a]volume=1.15[vhook]")
        mix_labels.append("[vhook]")
        input_idx += 1

    mix_str = "".join(mix_labels)
    filter_parts.append(f"{mix_str}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2[outa]")
    filter_complex_str = ";".join(filter_parts)

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex_str,
        "-map", "0:v",
        "-map", "[outa]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_path)
    ]

    print("[audio_enhancer] Running FFmpeg audio mixing with Foley & Memes...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if voice_hook_file:
        try:
            Path(voice_hook_file).unlink(missing_ok=True)
        except Exception:
            pass
    if res.returncode != 0:
        print(f"[audio_enhancer] FFmpeg failed: {res.stderr[-300:]}")
        raise RuntimeError("Audio enhancement failed.")

    print(f"[audio_enhancer] Enhanced video saved -> {out_path} ({os.path.getsize(out_path):,} bytes)")
    return str(out_path)

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        enhance_short_audio(sys.argv[1], sys.argv[1].replace(".mp4", "_audio_boosted.mp4"))
