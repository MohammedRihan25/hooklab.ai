"""
Kinetic Auto-Captions Engine for Prime Pulse Clips
Powered by Faster-Whisper + FFmpeg libass
Generates viral, TikTok/MrBeast/Alex Hormozi-style punchy animated captions:
- Massive, ultra-readable 72pt Impact / Arial Black typography
- Vibrant Electric Gold/Yellow active-word highlight with bouncy pop animation
- Heavy 9px contrast black outline + drop shadow (readable on any background)
- Fast 2-word dopamine bursts centered right at the visual focus line (zero clutter)
"""

import os
import re
import random
import subprocess
import threading
from pathlib import Path
from faster_whisper import WhisperModel

import ffmpeg_utils

BASE_DIR = Path(__file__).resolve().parent

VIRAL_HOOKS = [
    "WAIT TILL THE END 💀",
    "HE DID NOT JUST DO THAT 😭",
    "NO WAY HE SAID THIS 🚨",
    "WATCH HIS REACTION 😱",
    "THE CRAZIEST PART ⚡",
    "HE ACTUALLY LOST HIS MIND 💀",
    "WAIT FOR THE DROP 🤯",
    "NOBODY EXPECTED THIS 🚨"
]

def load_config():
    import config_loader
    return config_loader.load_config()

def get_viral_hook_text(title=""):
    """Selects an ultra-retention scroll-stopping hook banner based on title/creator."""
    lower = (title or "").lower()
    if "speed" in lower or "ishowspeed" in lower:
        return random.choice([
            "SPEED LOST HIS MIND 💀",
            "SPEED WENT TOO FAR 😭",
            "NO WAY SPEED DID THIS 🚨",
            "WAIT FOR SPEED'S REACTION ⚡"
        ])
    elif "ronaldo" in lower or "cr7" in lower:
        return random.choice([
            "RONALDO PROVED EVERYONE WRONG 🐐",
            "THE COLDEST RONALDO MOMENT 🥶",
            "WAIT FOR HIS REACTION 👑",
            "WHY EVERYONE RESPECTS RONALDO ⚡"
        ])
    elif "mrbeast" in lower:
        return random.choice([
            "MRBEAST GAVE AWAY $100,000 🤯",
            "WAIT TILL THE END 💰",
            "THE CRAZIEST PART OF THIS VIDEO 🚨"
        ])
    elif "kai" in lower or "cenat" in lower:
        return random.choice([
            "KAI CENAT BROKE HIS STREAM 😭",
            "KAI COULD NOT BELIEVE THIS 💀",
            "WAIT FOR KAI'S REACTION 🚨"
        ])
    return random.choice(VIRAL_HOOKS)

# Global model cache to avoid reloading
_WHISPER_MODEL = None
_WHISPER_LOCK = threading.Lock()

def _register_nvidia_cuda_dlls():
    """Registers pip-installed nvidia/*/bin DLL paths on Windows so CTranslate2 finds cublas64_12.dll & cudnn."""
    import site
    roots = []
    try:
        roots.extend(site.getsitepackages())
    except Exception:
        pass
    try:
        user_sp = site.getusersitepackages()
        if user_sp:
            roots.append(user_sp)
    except Exception:
        pass

    for root in roots:
        nv_root = Path(root) / "nvidia"
        if not nv_root.exists():
            continue
        for bin_dir in nv_root.glob("*/bin"):
            if bin_dir.is_dir():
                b_str = str(bin_dir)
                if b_str not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = b_str + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    try:
                        os.add_dll_directory(b_str)
                    except Exception:
                        pass


def get_whisper_model():
    global _WHISPER_MODEL
    if _WHISPER_MODEL is not None:
        return _WHISPER_MODEL

    with _WHISPER_LOCK:
        if _WHISPER_MODEL is not None:
            return _WHISPER_MODEL

        _register_nvidia_cuda_dlls()
        use_cuda = False
        try:
            import ctranslate2
            use_cuda = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            use_cuda = False

        cfg = load_config()
        model_name = cfg.get("whisper_model", "base")

        if use_cuda:
            try:
                import numpy as np
                print(f"[subtitles_engine] Initializing multilingual Whisper {model_name} on CUDA GPU (float16)...")
                candidate = WhisperModel(model_name, device="cuda", compute_type="float16")
                segs, _ = candidate.transcribe(np.zeros(3200, dtype=np.float32), beam_size=1)
                list(segs)
                _WHISPER_MODEL = candidate
                print("[subtitles_engine] Whisper CUDA model loaded and verified.")
                return _WHISPER_MODEL
            except Exception as cuda_err:
                print(f"[subtitles_engine] CUDA unavailable ({cuda_err}), falling back to CPU int8...")

        cpu_threads = min(8, os.cpu_count() or 4)
        print(f"[subtitles_engine] Initializing multilingual Whisper {model_name} on CPU (int8, {cpu_threads} threads)...")
        _WHISPER_MODEL = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=cpu_threads)
        print("[subtitles_engine] Whisper CPU model loaded successfully.")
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

def extract_words_from_video(video_path, language=None, task="transcribe"):
    """Extracts word-level timestamps in any of 99+ languages using Faster-Whisper."""
    import numpy as np
    model = get_whisper_model()
    print(f"[subtitles_engine] Decoding audio from {Path(video_path).name} using FFmpeg...")
    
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

    lang_arg = None if (not language or str(language).lower() == "auto") else str(language).lower()
    task_arg = "translate" if str(task).lower() == "translate" else "transcribe"

    print(f"[subtitles_engine] Transcribing {len(audio)/16000:.1f}s of audio (lang={lang_arg or 'auto'}, task={task_arg})...")
    segments, info = model.transcribe(
        audio,
        word_timestamps=True,
        language=lang_arg,
        task=task_arg,
        beam_size=1,
        condition_on_previous_text=False,
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=300)
    )
    detected_lang = getattr(info, "language", lang_arg or "unknown")

    all_words = []
    for segment in segments:
        if not segment.words:
            continue
        for w in segment.words:
            # Preserve all Unicode scripts (Hindi, Arabic, CJK, Cyrillic, Latin accents, etc.)
            cleaned = re.sub(r"^[^\w]+|[^\w]+$", "", w.word, flags=re.UNICODE).strip()
            if cleaned:
                all_words.append({
                    "word": cleaned,
                    "start": max(0.0, w.start),
                    "end": max(w.start + 0.1, w.end)
                })
    
    print(f"[subtitles_engine] Extracted {len(all_words)} words (detected language: {detected_lang}).")
    return all_words

SUBTITLE_PRESETS = {
    "opus_hormozi": {
        "name": "🔥 Opus Hormozi Pro (Yellow/Green Pop)",
        "font": "Impact",
        "font_size": 78,
        "primary_color": "&H00FFFFFF",
        "active_color": "&H0000FF7F",  # Vibrant Spring Green / Hormozi Pop
        "outline_color": "&H00000000",
        "outline": 9,
        "shadow": 5,
        "tilt": False,
        "casing": "upper",
        "shake_on_hype": True,
        "sfx_tags": True,
        "auto_emoji": True,
    },
    "organic_handwritten": {
        "name": "⚡ Bold Modern Sports (Bahnschrift)",
        "font": "Bahnschrift",
        "font_size": 76,
        "primary_color": "&H00FFFFFF",
        "active_color": "&H0000F6FF",  # Electric Neon Yellow / Cyan
        "outline_color": "&H00000000",
        "outline": 8,
        "shadow": 4,
        "tilt": True,  # Subtle -2° / +2° hand-drawn sticker tilt
        "casing": "natural",  # Lowercase base, UPPERCASE on emotional words
        "shake_on_hype": True,
        "sfx_tags": True
    },
    "neon_kinetic": {
        "name": "⚡ Neon Kinetic Pop (MrBeast / Hormozi)",
        "font": "Impact",
        "font_size": 72,
        "primary_color": "&H00FFFFFF",
        "active_color": "&H0000F6FF",
        "outline_color": "&H00000000",
        "outline": 9,
        "shadow": 4,
        "tilt": False,
        "casing": "upper",
        "shake_on_hype": False,
        "sfx_tags": False
    },
    "streamer_chaos": {
        "name": "🎮 Streamer / Discord Chaos",
        "font": "Comic Sans MS",
        "font_size": 76,
        "primary_color": "&H00FFFFFF",
        "active_color": "&H00FF00FF",  # Hot Magenta
        "outline_color": "&H00000000",
        "outline": 8,
        "shadow": 4,
        "tilt": True,
        "casing": "lower",
        "shake_on_hype": True,
        "sfx_tags": True
    },
    "minimalist_glow": {
        "name": "📰 Sleek Minimalist Glow",
        "font": "Segoe UI",
        "font_size": 60,
        "primary_color": "&H00FFFFFF",
        "active_color": "&H00F0FF00",  # Soft Cyan Glow
        "outline_color": "&H00000000",
        "outline": 4,
        "shadow": 6,
        "tilt": False,
        "casing": "natural",
        "shake_on_hype": False,
        "sfx_tags": False
    }
}

EMPHASIS_WORDS = {
    "what", "bro", "no", "dead", "deadass", "insane", "crazy", "run", "caught",
    "lmao", "slick", "omg", "god", "heist", "huge", "nah", "cooked", "lost", "fr",
    "shocked", "wow", "look", "wait", "omgggg", "hell", "screaming", "crying", "fast",
    "million", "dollar", "goal", "win", "secret", "never", "stop", "listen", "goat"
}

KEYWORD_EMOJIS = {
    "insane": "🤯", "crazy": "🤯", "cooked": "💀", "dead": "💀", "goal": "⚽",
    "win": "🏆", "million": "💰", "dollar": "💸", "money": "💰", "fire": "🔥",
    "goat": "🐐", "fast": "⚡", "stop": "🛑", "warning": "🚨", "secret": "🤫",
    "omg": "😱", "shocked": "😱", "laugh": "😂", "crying": "😭",
}

def format_caption_word(word: str, casing_mode: str = "natural", add_emoji: bool = False) -> str:
    clean = word.strip()
    if not clean:
        return ""
    base = re.sub(r"[^\w]", "", clean).lower()
    if casing_mode == "upper":
        out = clean.upper()
    elif casing_mode == "lower":
        out = clean.lower()
    else:  # natural
        out = clean.upper() if base in EMPHASIS_WORDS else clean.lower()

    if add_emoji and base in KEYWORD_EMOJIS:
        out = f"{out} {KEYWORD_EMOJIS[base]}"
    return out

def select_unicode_safe_font(words, default_font: str) -> str:
    """Picks a Unicode-capable font when non-Latin scripts (Hindi, Arabic, CJK, etc.) are present."""
    sample = " ".join(w.get("word", "") for w in (words or [])[:60])
    if any("\u0900" <= ch <= "\u097F" for ch in sample):
        return "Nirmala UI"
    if any("\u0600" <= ch <= "\u06FF" for ch in sample):
        return "Tahoma"
    if any("\u4E00" <= ch <= "\u9FFF" or "\u3040" <= ch <= "\u30FF" for ch in sample):
        return "Microsoft YaHei"
    if any("\uAC00" <= ch <= "\uD7AF" for ch in sample):
        return "Malgun Gothic"
    if any(ord(ch) > 127 for ch in sample):
        return "Segoe UI"
    return default_font
def hex_to_ass_color(hex_color: str, fallback: str = "&H0000FF7F") -> str:
    """Converts #RRGGBB hex string to ASS &H00BBGGRR color."""
    raw = (hex_color or "").strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", raw):
        return fallback
    r, g, b = raw[0:2], raw[2:4], raw[4:6]
    return f"&H00{b}{g}{r}".upper()


def _escape_ass_text(text: str) -> str:
    return re.sub(r"[{}\r\n]+", " ", str(text or "")).strip()


def generate_kinetic_ass(
    words,
    output_ass_path,
    font_size=None,
    position="center_junction",
    hook_text=None,
    watermark_text="HOOKLAB",
    total_duration=35.0,
    preset_name=None,
    highlight_hex=None,
):
    """
    Builds an ASS subtitle script with dynamic word-by-word highlight & natural human styling:
    - Presets: organic_handwritten, neon_kinetic, streamer_chaos, minimalist_glow
    - Natural Casing & Voice Inflections (No robotic all-caps)
    - Organic hand-placed sticker tilt (-2° to +2°)
    - Dynamic Bouncy Pop on active word
    - Audio-reactive shake on high-hype moments
    - Reaction SFX tags ([💀 WHEEZING], [BRO WHAT 😭]) during intense moments
    - 3-Second Scroll-Stopper Hook banner
    - Subtle Brand Watermark badge
    """
    ass_path = Path(output_ass_path).resolve()
    ass_path.parent.mkdir(parents=True, exist_ok=True)

    cfg = load_config()
    chosen_preset = preset_name or cfg.get("subtitle_preset", "organic_handwritten")
    preset = SUBTITLE_PRESETS.get(chosen_preset, SUBTITLE_PRESETS["organic_handwritten"])

    font_name = select_unicode_safe_font(words, preset["font"])
    active_font_size = font_size or preset["font_size"]
    primary_color = preset["primary_color"]
    active_color = hex_to_ass_color(highlight_hex, preset["active_color"]) if highlight_hex else preset["active_color"]
    outline_color = preset["outline_color"]
    outline = preset["outline"]
    shadow = preset["shadow"]
    use_tilt = preset["tilt"]
    casing_mode = preset["casing"]
    shake_on_hype = preset["shake_on_hype"] and cfg.get("enable_text_shake", True)
    enable_sfx = preset["sfx_tags"] and cfg.get("enable_sfx_subtitles", True)
    enable_emojis = preset.get("auto_emoji", False) and cfg.get("enable_auto_emojis", True)

    # In 1080x1920:
    # lower_center (MarginV=420) keeps captions crisp in lower third above Shorts UI, never over faces
    margin_v = 920 if position == "center_junction" else (420 if position == "lower_center" else 850)

    ass_header = f"""[Script Info]
Title: Prime Pulse Elite Natural Captions
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ViralCaption,{font_name},{active_font_size},{primary_color},{active_color},{outline_color},&H80000000,-1,0,0,0,100,100,2,0,1,{outline},{shadow},2,30,30,{margin_v},1
Style: HookBanner,{font_name},50,&H0000F6FF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,2,0,1,8,4,8,40,40,240,1
Style: BrandWatermark,Impact,30,&H70FFFFFF,&H00FFFFFF,&H70000000,&H00000000,-1,0,0,0,100,100,2,0,1,3,0,7,40,40,120,1
Style: ReactionSFX,{font_name},62,&H0030E5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,7,4,2,30,30,{margin_v + 80},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    dialogue_lines = []

    # 1. Subtle Semi-Transparent Watermark Badge (Layer 0, Entire Duration — ASCII clean)
    if watermark_text:
        end_time_str = format_ass_time(total_duration)
        clean_wm = _escape_ass_text(re.sub(r"[^\x20-\x7E]+", "", watermark_text))
        if clean_wm:
            dialogue_lines.append(f"Dialogue: 0,0:00:00.00,{end_time_str},BrandWatermark,,0,0,0,,{{\\fad(200,200)}}{clean_wm}")

    # 2. 3-Second Scroll-Stopper Hook Banner (Layer 1, First 2.8 seconds — ASCII clean so libass never draws empty boxes)
    if hook_text:
        clean_hook = _escape_ass_text(re.sub(r"[^\x20-\x7E]+", "", hook_text.upper().replace('"', '').replace("'", "")))
        if clean_hook:
            dialogue_lines.append(f"Dialogue: 1,0:00:00.00,0:00:02.80,HookBanner,,0,0,0,,{{\\t(0,180,\\fscx108\\fscy108)\\t(180,300,\\fscx100\\fscy100)\\fad(100,350)}}{clean_hook}")

    if not words:
        full_ass = ass_header + "\n".join(dialogue_lines) + "\n"
        with open(ass_path, "w", encoding="utf-8") as f:
            f.write(full_ass)
        return str(ass_path)

    # Group words into natural 2-word bursts
    groups = []
    chunk_size = 2
    for i in range(0, len(words), chunk_size):
        chunk = words[i:i + chunk_size]
        groups.append(chunk)

    tilt_toggle = False
    sfx_inserted_count = 0

    for group_idx, chunk in enumerate(groups):
        # Determine organic sticker tilt
        tilt_str = ""
        if use_tilt:
            angle = -2 if tilt_toggle else 2
            tilt_str = f"\\frz{angle}"
            tilt_toggle = not tilt_toggle

        # Check for pause gap to insert natural human reaction SFX tag
        if enable_sfx and group_idx > 0 and sfx_inserted_count < 2:
            prev_chunk = groups[group_idx - 1]
            gap = chunk[0]["start"] - prev_chunk[-1]["end"]
            if 0.9 < gap < 2.5:
                sfx_options = ["[WHEEZING]", "[NO WAY]", "[WAIT FOR IT]", "[CLUTCH]"]
                chosen_sfx = sfx_options[sfx_inserted_count % len(sfx_options)]
                sfx_start = format_ass_time(prev_chunk[-1]["end"] + 0.1)
                sfx_end = format_ass_time(chunk[0]["start"] - 0.1)
                dialogue_lines.append(
                    f"Dialogue: 2,{sfx_start},{sfx_end},ReactionSFX,,0,0,0,,{{\\t(0,80,\\fscx115\\fscy115)\\t(80,180,\\fscx100\\fscy100)\\fad(60,100)}}{chosen_sfx}"
                )
                sfx_inserted_count += 1

        for active_idx, active_word in enumerate(chunk):
            start_str = format_ass_time(active_word["start"])
            end_str = format_ass_time(active_word["end"])

            formatted_words = []
            for j, w in enumerate(chunk):
                raw_word = w["word"]
                styled_word = _escape_ass_text(format_caption_word(raw_word, casing_mode, add_emoji=(enable_emojis and j == active_idx)))

                if j == active_idx:
                    # Check if emphasis word or loud scream to apply comic shake
                    shake_tag = ""
                    base_word = re.sub(r"[^\w]", "", raw_word).lower()
                    if shake_on_hype and base_word in EMPHASIS_WORDS:
                        shake_tag = "\\t(0,50,\\frz4)\\t(50,100,\\frz-4)\\t(100,150,\\frz0)"

                    # Bouncy pop: starts at 122% scale, settles to 110%, active highlighter color
                    formatted_words.append(
                        f"{{{tilt_str}{shake_tag}\\c{active_color}&\\fscx120\\fscy120\\t(0,70,\\fscx110\\fscy110)}}{styled_word}{{\\fscx100\\fscy100}}"
                    )
                else:
                    # Crisp primary color
                    formatted_words.append(f"{{{tilt_str}\\c{primary_color}&\\fscx100\\fscy100}}{styled_word}")

            line_text = " ".join(formatted_words)
            dialogue_lines.append(f"Dialogue: 0,{start_str},{end_str},ViralCaption,,0,0,0,,{line_text}")

    full_ass = ass_header + "\n".join(dialogue_lines) + "\n"
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(full_ass)

    print(f"[subtitles_engine] Generated {chosen_preset} ASS with {len(dialogue_lines)} events (Font: '{font_name}', Hook: '{hook_text}') -> {ass_path}")
    return str(ass_path)

def prepare_captions_and_censor(video_path, ass_output_path, position="center_junction", hook_text=None, title="", watermark_text=None, preset_name=None, language=None, task="transcribe", highlight_hex=None, words_output_path=None):
    """
    Transcribes words with Faster-Whisper, applies the profanity censor shield if needed,
    and writes the ASS subtitle file without encoding video.
    Returns (prepared_video_path, ass_file_path).
    """
    v_path = Path(video_path).resolve()
    ass_path = Path(ass_output_path).resolve()
    ass_path.parent.mkdir(parents=True, exist_ok=True)

    cfg = load_config()
    active_preset = preset_name or cfg.get("subtitle_preset", "organic_handwritten")

    active_hook = hook_text
    if active_hook is None and cfg.get("enable_hook_banner", True):
        active_hook = get_viral_hook_text(title)

    active_watermark = watermark_text
    if active_watermark is None and cfg.get("enable_watermark", True):
        active_watermark = cfg.get("watermark_text", "HOOKLAB")

    try:
        import json
        cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(v_path)]
        probe_res = subprocess.run(cmd, capture_output=True, text=True)
        total_duration = float(json.loads(probe_res.stdout).get("format", {}).get("duration", 35.0))
    except Exception:
        total_duration = 35.0

    words = extract_words_from_video(v_path, language=language, task=task)

    if cfg.get("enable_profanity_censor", True):
        try:
            import profanity_censor
            censored_video_path, words = profanity_censor.apply_censor_shield(v_path, words, censor_window=7.0)
            v_path = Path(censored_video_path).resolve()
        except Exception as pe:
            print(f"[subtitles_engine] Censor notice: {pe}")

    if words_output_path:
        try:
            import json
            Path(words_output_path).write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    generate_kinetic_ass(
        words,
        ass_path,
        font_size=None,
        position=position,
        hook_text=active_hook,
        watermark_text=active_watermark,
        total_duration=total_duration,
        preset_name=active_preset,
        highlight_hex=highlight_hex,
    )

    transcript_text = " ".join(w.get("word", "") for w in words).strip()
    return str(v_path), str(ass_path), active_preset, transcript_text


def burn_captions_to_video(video_path, output_video_path, position="center_junction", hook_text=None, title="", watermark_text=None, preset_name=None):
    """
    Full pipeline:
    1. Transcribes words with Faster-Whisper.
    2. Builds natural ASS file with selected subtitle personality preset.
    3. Adds 3s scroll-stopping top hook banner & channel watermark.
    4. Burns subtitles into the video with FFmpeg libass filter (NVENC when available).
    """
    out_path = Path(output_video_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    prepared_video_path, ass_file_str, active_preset, _ = prepare_captions_and_censor(
        video_path=video_path,
        ass_output_path=out_path.with_suffix(".ass"),
        position=position,
        hook_text=hook_text,
        title=title,
        watermark_text=watermark_text,
        preset_name=preset_name,
    )
    ass_path = Path(ass_file_str)

    # Format ASS path for FFmpeg filter on Windows
    clean_ass = ass_file_str.replace("\\", "/").replace(":", "\\:")

    print(f"[subtitles_engine] Burning {active_preset} natural subtitles, hook banner & watermark with FFmpeg...")
    res = ffmpeg_utils.run_ffmpeg_h264(
        lambda encode_args: [
            "ffmpeg", "-y",
            "-i", prepared_video_path,
            "-vf", f"ass='{clean_ass}'",
            *encode_args,
            "-c:a", "copy",
            str(out_path),
        ],
        quality=20,
        label="subtitles_engine",
    )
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
