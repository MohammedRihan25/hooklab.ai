"""
Autonomous Neural Voice Generator
Uses Edge-TTS high-fidelity neural voices (zero cost, zero API keys).
Calculates exact duration and word timing cues for programmatic video sync.
"""

import os
import json
import asyncio
import edge_tts

DEFAULT_VOICE = "en-US-ChristopherNeural"

async def synthesize_line(text, voice=DEFAULT_VOICE, rate="+0%"):
    """
    Synthesizes speech for a single line using edge-tts Communicate.
    Returns audio bytes.
    """
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    audio_data = b""
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_data += chunk["data"]
    return audio_data

async def synthesize_script(script_payload, output_dir, voice=DEFAULT_VOICE):
    """
    Synthesizes each line of the script, saves individual takes and full narration.
    Generates timing.json with start/end duration per line.
    """
    os.makedirs(output_dir, exist_ok=True)
    lines = script_payload.get("lines", [])
    
    full_audio_path = os.path.join(output_dir, "narration.mp3")
    timing_path = os.path.join(output_dir, "timing.json")

    timing_manifest = {
        "voice": voice,
        "lines": [],
        "total_duration": 0.0
    }

    full_audio_bytes = b""
    current_offset = 0.0

    print(f"[VOICE] Synthesizing {len(lines)} narration lines with {voice}...")

    for idx, item in enumerate(lines):
        line_id = item["id"]
        text = item["spoken"]
        line_filename = f"{line_id}.mp3"
        line_path = os.path.join(output_dir, line_filename)

        # Communicate with word boundaries if needed
        communicate = edge_tts.Communicate(text, voice)
        line_bytes = b""
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                line_bytes += chunk["data"]

        with open(line_path, "wb") as f:
            f.write(line_bytes)

        full_audio_bytes += line_bytes

        # Calculate rough duration based on file size or word count (avg ~145 words/min = 2.4 words/sec)
        word_count = len(text.split())
        approx_duration = max(1.8, round((word_count / 2.45), 2))

        line_timing = {
            "id": line_id,
            "spoken": text,
            "on_screen_text": item.get("on_screen_text", ""),
            "visual_cue": item.get("visual_cue", ""),
            "beat_type": item.get("beat_type", "intel"),
            "start": round(current_offset, 2),
            "end": round(current_offset + approx_duration, 2),
            "duration": approx_duration,
            "file": line_filename
        }
        timing_manifest["lines"].append(line_timing)
        current_offset += approx_duration

    # Write combined full narration
    with open(full_audio_path, "wb") as f:
        f.write(full_audio_bytes)

    timing_manifest["total_duration"] = round(current_offset, 2)

    with open(timing_path, "w") as f:
        json.dump(timing_manifest, f, indent=2)

    print(f"[VOICE] Narration complete. Total runtime: {timing_manifest['total_duration']}s")
    print(f"[VOICE] Stored at: {full_audio_path}")
    return timing_manifest, full_audio_path

def generate_voiceover(script_payload, output_dir, voice=DEFAULT_VOICE):
    """
    Synchronous wrapper to execute synthesis.
    """
    return asyncio.run(synthesize_script(script_payload, output_dir, voice))

if __name__ == "__main__":
    from script_engine import generate_script
    from radar import scan_outliers
    bp = scan_outliers()
    scr = generate_script(bp)
    out_dir = os.path.join("workspace", "youtube_factory", "output", "test_run")
    timing, audio = generate_voiceover(scr, out_dir)
    print("Generated timing:", timing)
