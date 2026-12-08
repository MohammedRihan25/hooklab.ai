"""
Smart Monetization Profanity Censor Shield for Prime Pulse Clips
Protects YouTube Shorts & Instagram Reels from demonetization and
algorithm suppression by detecting profanity (especially in the first 7 seconds)
and applying a classic 1000Hz TV censor beep with subtitle masking.
"""

import os
import re
import json
import subprocess
from pathlib import Path
from typing import List, Dict, Tuple

BASE_DIR = Path(__file__).resolve().parent
BEEP_ASSET = BASE_DIR / "output" / "audio_assets" / "censor_beep.mp3"

PROFANITY_LIST = {
    "fuck", "fucking", "fucked", "fucker", "fucks",
    "bitch", "bitches", "bitching",
    "shit", "shitty", "shitting",
    "nigga", "nigger", "niggas", "niggers",
    "cunt", "pussy", "dick", "cock", "asshole", "motherfucker"
}

def is_profane(word: str) -> bool:
    clean = re.sub(r"[^\w]", "", word).lower()
    return clean in PROFANITY_LIST

def mask_profane_word(word: str) -> str:
    clean = re.sub(r"[^\w]", "", word).lower()
    if clean in PROFANITY_LIST:
        if len(clean) <= 3:
            return "*" * len(clean)
        return clean[0] + ("*" * (len(clean) - 2)) + clean[-1]
    return word

def filter_subtitles_words(words: List[Dict], censor_window: float = 7.0) -> List[Dict]:
    """
    Masks profane words in the transcription list so subtitles display 'f***' or '[BLEEP]'
    especially during the critical first 7 seconds.
    """
    censored_words = []
    for w in words:
        item = dict(w)
        if item.get("start", 0) <= censor_window and is_profane(item.get("word", "")):
            item["word"] = "[BLEEP]"
        elif is_profane(item.get("word", "")):
            item["word"] = mask_profane_word(item.get("word", ""))
        censored_words.append(item)
    return censored_words

def apply_censor_shield(video_path: str, words: List[Dict], output_path: str = None, censor_window: float = 7.0) -> Tuple[str, List[Dict]]:
    """
    Applies audio muting and censor beep over profanity in the specified time window (default first 7s).
    Returns (result_video_path, sanitized_words).
    """
    v_path = Path(video_path).resolve()
    if not output_path:
        out_path = v_path.with_name(f"{v_path.stem}_censored{v_path.suffix}")
    else:
        out_path = Path(output_path).resolve()
        
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Find profane words in the censor window
    flagged = []
    for w in words:
        if w.get("start", 0) <= censor_window and is_profane(w.get("word", "")):
            flagged.append(w)

    sanitized_words = filter_subtitles_words(words, censor_window=censor_window)

    if not flagged or not BEEP_ASSET.exists():
        # No profanity in critical window, video is clean!
        return str(v_path), sanitized_words

    print(f"[censor_shield] 🛡️ Found {len(flagged)} profane words in opening {censor_window}s window. Applying 1000Hz censor beep...")

    # Build audio filter: mute volume during profane intervals
    # and overlay censor beep at exact timestamps
    volume_conditions = []
    for f in flagged:
        st = max(0.0, f["start"] - 0.05)
        en = f["end"] + 0.05
        volume_conditions.append(f"between(t,{st:.2f},{en:.2f})")
    
    vol_filter = "+".join(volume_conditions)
    
    # Generate beep overlays
    # If multiple, create multiple delayed beep inputs
    filter_complex_parts = [
        f"[0:a]volume=enable='{vol_filter}':volume=0[muted_voice]"
    ]
    
    beep_inputs = []
    for i, f in enumerate(flagged):
        st_ms = int(max(0, f["start"] - 0.05) * 1000)
        dur = max(0.2, (f["end"] - f["start"]) + 0.1)
        beep_inputs.extend(["-i", str(BEEP_ASSET)])
        filter_complex_parts.append(f"[{i+1}:a]atrim=0:{dur:.2f},adelay={st_ms}|{st_ms},volume=0.35[beep_{i}]")

    mix_inputs = "[muted_voice]" + "".join([f"[beep_{i}]" for i in range(len(flagged))])
    total_inputs = len(flagged) + 1
    filter_complex_parts.append(f"{mix_inputs}amix=inputs={total_inputs}:duration=first:dropout_transition=0[aout]")

    filter_complex_str = ";".join(filter_complex_parts)

    cmd = [
        "ffmpeg", "-y",
        "-i", str(v_path),
        *beep_inputs,
        "-filter_complex", filter_complex_str,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        str(out_path)
    ]

    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            print(f"[censor_shield] ✅ Monetization shield applied successfully -> {out_path}")
            return str(out_path), sanitized_words
        else:
            print(f"[censor_shield WARNING] FFmpeg censor failed: {res.stderr[-300:]}")
            return str(v_path), sanitized_words
    except Exception as e:
        print(f"[censor_shield WARNING] Exception during censor: {e}")
        return str(v_path), sanitized_words
