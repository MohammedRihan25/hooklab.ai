"""
Kinetic Auto-Captions Engine for Prime Pulse Clips
Powered by Faster-Whisper + FFmpeg libass
Generates viral, TikTok/MrBeast-style punchy animated captions with word-level highlights.
"""

import os
import re
import subprocess
from pathlib import Path
from faster_whisper import WhisperModel

BASE_DIR = Path(__file__).resolve().parent

# Global model cache to avoid reloading
_WHISPER_MODEL = None

def get_whisper_model():
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        print("[subtitles_engine] Initializing Whisper tiny.en model on CPU...")
        _WHISPER_MODEL = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        print("[subtitles_engine] Whisper model loaded successfully.")
    return _WHISPER_MODEL

def format_ass_time(seconds):
    """Converts seconds float to ASS time format: H:MM:SS.cs"""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"

def extract_words_from_video(video_path):
    """Extracts word-level timestamps using FFmpeg audio decode + Faster-Whisper."""
    import numpy as np
    model = get_whisper_model()
    print(f"[subtitles_engine] Decoding audio from {Path(video_path).name} using FFmpeg...")
    
    # Extract 16kHz mono PCM directly via FFmpeg
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-i", str(video_path),
        "-f", "s16le",
        "-ac", "1",
        "-ar", "16000",
        "-"
    ]
    res = subprocess.run(cmd, capture_output=True, check=True)
    audio = np.frombuffer(res.stdout, np.int16).flatten().astype(np.float32) / 32768.0

    print(f"[subtitles_engine] Transcribing {len(audio)/16000:.1f}s of audio...")
    segments, info = model.transcribe(
        audio,
        word_timestamps=True,
        language="en",
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=400)
    )

    all_words = []
    for segment in segments:
        if not segment.words:
            continue
        for w in segment.words:
            cleaned = w.word.strip().upper()
            if cleaned:
                all_words.append({
                    "word": cleaned,
                    "start": max(0.0, w.start),
                    "end": max(w.start + 0.1, w.end)
                })
    
    print(f"[subtitles_engine] Extracted {len(all_words)} words.")
    return all_words

def generate_kinetic_ass(words, output_ass_path, font_size=28, position="lower_center"):
    """
    Builds an ASS subtitle script with dynamic word-by-word highlight.
    Words are grouped in 2-3 word chunks.
    The active word is highlighted in Vibrant Gold/Yellow (&H0000FFFF) with thick outline.
    Inactive words in the chunk are Crisp White (&H00FFFFFF).
    """
    ass_path = Path(output_ass_path).resolve()
    ass_path.parent.mkdir(parents=True, exist_ok=True)

    margin_v = 480 if position == "lower_center" else 850  # 850 is dead-center for 1080x1920

    ass_header = f"""[Script Info]
Title: Prime Pulse Kinetic Captions
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ViralCaption,Arial Black,{font_size},&H00FFFFFF,&H0000FFFF,&H00000000,&H90000000,-1,0,0,0,100,100,2,0,1,5,3,2,40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    if not words:
        with open(ass_path, "w", encoding="utf-8") as f:
            f.write(ass_header)
        return str(ass_path)

    # Group words into bursts of 2-3 words
    groups = []
    chunk_size = 3
    for i in range(0, len(words), chunk_size):
        chunk = words[i:i + chunk_size]
        groups.append(chunk)

    dialogue_lines = []
    for chunk in groups:
        # For each word within this chunk, create a dialogue line spanning that word's duration
        # where that word is highlighted yellow and the rest are white.
        for active_idx, active_word in enumerate(chunk):
            start_str = format_ass_time(active_word["start"])
            end_str = format_ass_time(active_word["end"])

            # Build text formatted with ASS tags
            formatted_words = []
            for j, w in enumerate(chunk):
                raw_word = w["word"]
                if j == active_idx:
                    # Highlight active word in Gold/Yellow + slight enlarge
                    formatted_words.append(f"{{\\c&H0000FFFF&\\fscx108\\fscy108}}{raw_word}{{\\fscx100\\fscy100}}")
                else:
                    # Normal White
                    formatted_words.append(f"{{\\c&H00FFFFFF&}}{raw_word}")

            line_text = " ".join(formatted_words)
            dialogue_lines.append(f"Dialogue: 0,{start_str},{end_str},ViralCaption,,0,0,0,,{line_text}")

    full_ass = ass_header + "\n".join(dialogue_lines) + "\n"
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(full_ass)

    print(f"[subtitles_engine] Generated kinetic ASS with {len(dialogue_lines)} events -> {ass_path}")
    return str(ass_path)

def burn_captions_to_video(video_path, output_video_path, position="lower_center"):
    """
    Full pipeline:
    1. Transcribes words with Faster-Whisper.
    2. Builds kinetic ASS file.
    3. Burns subtitles into the video with FFmpeg libass filter.
    """
    v_path = Path(video_path).resolve()
    out_path = Path(output_video_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    words = extract_words_from_video(v_path)
    if not words:
        print("[subtitles_engine] No spoken words detected. Copying source video directly.")
        import shutil
        shutil.copy2(str(v_path), str(out_path))
        return str(out_path)

    ass_path = out_path.with_suffix(".ass")
    generate_kinetic_ass(words, ass_path, font_size=28, position=position)

    # Format ASS path for FFmpeg filter on Windows
    # FFmpeg subtitles filter requires escaping colons and backslashes
    clean_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")

    cmd = [
        "ffmpeg", "-y",
        "-i", str(v_path),
        "-vf", f"ass='{clean_ass}'",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "22",
        "-c:a", "copy",
        str(out_path)
    ]

    print(f"[subtitles_engine] Burning kinetic subtitles with FFmpeg...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[subtitles_engine] FFmpeg failed code {res.returncode}:\n{res.stderr[-500:]}")
        raise RuntimeError(f"FFmpeg caption burn failed: {res.stderr[-300:]}")

    # Clean up temp .ass file
    try:
        ass_path.unlink(missing_ok=True)
    except Exception:
        pass

    print(f"[subtitles_engine] Captioned video successfully saved -> {out_path} ({os.path.getsize(out_path):,} bytes)")
    return str(out_path)

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        burn_captions_to_video(sys.argv[1], sys.argv[1].replace(".mp4", "_subbed.mp4"))
