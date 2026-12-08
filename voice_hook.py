"""
AI Narrative Voice Hook Engine for Prime Pulse Clips
Generates a fast, punchy 1.5-2.0s cinematic narrator intro
before creator chaos begins, drastically reducing initial swipe-away rate.
"""

import os
import re
import asyncio
import random
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

HOOK_TEMPLATES = {
    "speed": [
        "Watch what Speed does right here.",
        "Speed really thought he was slick here.",
        "Wait till you see Speed's reaction at the end.",
        "Speed was fighting for his life right here."
    ],
    "ronaldo": [
        "Ronaldo had the entire stadium in complete silence.",
        "Watch what Ronaldo does to this defender.",
        "They celebrated too early against CR7.",
        "Why everyone fears Ronaldo in clutch moments."
    ],
    "mrbeast": [
        "Watch what happens when MrBeast drops the money.",
        "He had no idea what MrBeast was about to do.",
        "The craziest 30 seconds of this entire challenge."
    ],
    "gta": [
        "Wait for his getaway driving right here.",
        "He was not supposed to find this in Vice City.",
        "Watch the police reaction at the end."
    ],
    "general": [
        "Wait until you see how this ends.",
        "Nobody expected this to actually happen.",
        "Watch what happens in three seconds."
    ]
}

def get_hook_text_for_title(title: str) -> str:
    lower = title.lower()
    if "speed" in lower or "ishowspeed" in lower:
        return random.choice(HOOK_TEMPLATES["speed"])
    elif "ronaldo" in lower or "cr7" in lower:
        return random.choice(HOOK_TEMPLATES["ronaldo"])
    elif "mrbeast" in lower or "beast" in lower:
        return random.choice(HOOK_TEMPLATES["mrbeast"])
    elif "gta" in lower or "vice city" in lower:
        return random.choice(HOOK_TEMPLATES["gta"])
    return random.choice(HOOK_TEMPLATES["general"])

async def _synthesize_voice(text: str, output_path: str, voice: str = "en-US-ChristopherNeural"):
    import edge_tts
    comm = edge_tts.Communicate(text, voice)
    await comm.save(output_path)

def generate_voice_hook(title: str, output_path: str, voice: str = "en-US-ChristopherNeural") -> str:
    """
    Synthesizes a 1.5s voice hook into output_path. Returns output_path or None if failed.
    """
    out_file = Path(output_path).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    
    hook_text = get_hook_text_for_title(title)
    try:
        asyncio.run(_synthesize_voice(hook_text, str(out_file), voice))
        if out_file.exists() and os.path.getsize(str(out_file)) > 1000:
            print(f"[voice_hook] 🎙️ Generated voice hook: \"{hook_text}\" -> {out_file}")
            return str(out_file)
    except Exception as e:
        print(f"[voice_hook] Warning generating voice hook: {e}")
    return None
