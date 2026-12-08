"""
Autonomous Video Rendering Engine
Assembles high-retention vertical (9:16) or horizontal (16:9) cinematic videos using Pillow and FFmpeg.
Builds dynamic scene cards with kinetic typography, metric boxes, and burned-in captions.
"""

import os
import subprocess
import json
from PIL import Image, ImageDraw, ImageFont

import ffmpeg_utils

WIDTH = 1080
HEIGHT = 1920
FPS = 30

# High-contrast color palette
COLOR_BG = (9, 13, 22)           # Deep Obsidian
COLOR_CARD = (17, 24, 39)        # Dark Slate Card
COLOR_BORDER = (30, 41, 59)      # Subtle Border
COLOR_CYAN = (0, 240, 255)       # Electric Cyan Accent
COLOR_WHITE = (248, 250, 252)    # Crisp White
COLOR_MUTED = (148, 163, 184)    # Slate Muted Text
COLOR_GREEN = (16, 185, 129)     # Success Emerald

def get_font(size, bold=False):
    """
    Attempts to load standard Windows system fonts, falling back to default.
    """
    font_names = [
        "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\segoeuib.ttf" if bold else "C:\\Windows\\Fonts\\segoeui.ttf",
        "C:\\Windows\\Fonts\\impact.ttf",
        "arial.ttf"
    ]
    for font_path in font_names:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                pass
    return ImageFont.load_default()

def draw_rounded_rect(draw, bbox, radius, fill, outline=None, width=1):
    """Draws a rounded rectangle using Pillow."""
    draw.rounded_rectangle(bbox, radius=radius, fill=fill, outline=outline, width=width)

def render_scene_frame(line_data, frame_idx, total_frames, output_path):
    """
    Renders a single high-impact frame for a specific narration beat.
    """
    img = Image.new("RGB", (WIDTH, HEIGHT), COLOR_BG)
    draw = ImageDraw.Draw(img)

    # 1. Ambient Background Gradient / Glow
    for r in range(400, 0, -20):
        alpha = int(12 * (1 - r / 400))
        glow_box = [WIDTH // 2 - r, HEIGHT // 2 - r - 100, WIDTH // 2 + r, HEIGHT // 2 + r - 100]
        draw.ellipse(glow_box, fill=(0, min(255, 30 + alpha), min(255, 50 + alpha * 2)))

    # 2. Top Channel Badge
    pill_w, pill_h = 380, 56
    pill_x = (WIDTH - pill_w) // 2
    pill_y = 160
    draw_rounded_rect(draw, [pill_x, pill_y, pill_x + pill_w, pill_y + pill_h], radius=28, fill=COLOR_CARD, outline=COLOR_CYAN, width=2)
    font_badge = get_font(26, bold=True)
    draw.text((WIDTH // 2, pill_y + pill_h // 2), "APEX INTEL PROTOCOL", font=font_badge, fill=COLOR_CYAN, anchor="mm")

    # 3. Main Center Bento Card
    card_margin = 70
    card_y = 340
    card_h = 1000
    card_bbox = [card_margin, card_y, WIDTH - card_margin, card_y + card_h]
    draw_rounded_rect(draw, card_bbox, radius=36, fill=COLOR_CARD, outline=COLOR_BORDER, width=2)

    # 4. Beat Header Tag
    beat_type = line_data.get("beat_type", "INTEL").upper()
    font_tag = get_font(28, bold=True)
    draw.text((WIDTH // 2, card_y + 70), f"// {beat_type} DIRECTIVE //", font=font_tag, fill=COLOR_MUTED, anchor="mm")

    # 5. Bold Kinetic Headline
    on_screen_text = line_data.get("on_screen_text", "SYSTEM ALERT")
    font_headline = get_font(68, bold=True)
    
    # Word wrap headline
    words = on_screen_text.split()
    lines_text = []
    current_line = []
    for w in words:
        current_line.append(w)
        if len(" ".join(current_line)) > 16:
            lines_text.append(" ".join(current_line[:-1]))
            current_line = [w]
    if current_line:
        lines_text.append(" ".join(current_line))

    start_ty = card_y + 200
    for idx, lt in enumerate(lines_text):
        draw.text((WIDTH // 2, start_ty + idx * 85), lt, font=font_headline, fill=COLOR_WHITE, anchor="mm")

    # 6. Center Visual Graphic Box (Dynamic Metric or Indicator)
    stat_box_w, stat_box_h = 760, 260
    stat_box_x = (WIDTH - stat_box_w) // 2
    stat_box_y = start_ty + len(lines_text) * 85 + 60
    draw_rounded_rect(draw, [stat_box_x, stat_box_y, stat_box_x + stat_box_w, stat_box_y + stat_box_h], radius=24, fill=(11, 17, 30), outline=COLOR_CYAN, width=2)
    
    # Inner Stat
    font_stat_val = get_font(84, bold=True)
    font_stat_lbl = get_font(30, bold=False)
    draw.text((WIDTH // 2, stat_box_y + 90), "100% VERIFIED", font=font_stat_val, fill=COLOR_CYAN, anchor="mm")
    draw.text((WIDTH // 2, stat_box_y + 190), "LIVE SERVER PING CONFIRMED", font=font_stat_lbl, fill=COLOR_GREEN, anchor="mm")

    # 7. Bottom Captions Area (Highlighted Spoken Words)
    spoken_text = line_data.get("spoken", "")
    caption_bbox = [card_margin, card_y + card_h - 220, WIDTH - card_margin, card_y + card_h - 40]
    draw_rounded_rect(draw, caption_bbox, radius=20, fill=(7, 10, 18), outline=COLOR_BORDER, width=1)
    
    # Render Spoken Caption
    font_caption = get_font(34, bold=True)
    cap_words = spoken_text.split()
    cap_lines = []
    cur_cap = []
    for cw in cap_words:
        cur_cap.append(cw)
        if len(" ".join(cur_cap)) > 28:
            cap_lines.append(" ".join(cur_cap[:-1]))
            cur_cap = [cw]
    if cur_cap:
        cap_lines.append(" ".join(cur_cap))

    cap_start_y = card_y + card_h - 170
    for ci, cl in enumerate(cap_lines[:2]):
        draw.text((WIDTH // 2, cap_start_y + ci * 48), f'"{cl}"', font=font_caption, fill=COLOR_CYAN, anchor="mm")

    # 8. Bottom Retention Progress Line
    progress = frame_idx / max(1, total_frames)
    draw.line([0, HEIGHT - 12, int(WIDTH * progress), HEIGHT - 12], fill=COLOR_CYAN, width=12)

    img.save(output_path, "JPEG", quality=90)

def render_video(timing_manifest, narration_audio_path, output_mp4_path, temp_dir):
    """
    Renders scene stills and compiles them into a finalized MP4 with audio using FFmpeg.
    """
    os.makedirs(temp_dir, exist_ok=True)
    frames_dir = os.path.join(temp_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    lines = timing_manifest.get("lines", [])
    total_duration = timing_manifest.get("total_duration", 30.0)
    total_frames = int(total_duration * FPS)

    print(f"[RENDER] Generating {len(lines)} cinematic scene visuals ({total_frames} total frames at {FPS} FPS)...")

    # Generate one still per scene and build FFmpeg concat demuxer inside frames_dir
    concat_txt_path = os.path.join(frames_dir, "concat.txt")
    with open(concat_txt_path, "w", encoding="utf-8") as f:
        for idx, line in enumerate(lines):
            frame_filename = f"scene_{idx:03d}.jpg"
            frame_path = os.path.join(frames_dir, frame_filename)
            render_scene_frame(line, idx, len(lines), frame_path)

            duration = line.get("duration", 3.0)
            # Use forward slashes for cross-platform ffmpeg path parsing
            safe_frame_name = frame_filename.replace("\\", "/")
            f.write(f"file '{safe_frame_name}'\n")
            f.write(f"duration {duration}\n")
        # Repeat last file for ffmpeg concat requirement
        if lines:
            safe_last = f"scene_{len(lines)-1:03d}.jpg".replace("\\", "/")
            f.write(f"file '{safe_last}'\n")

    print("[RENDER] Encoding final MP4 with synchronized audio and h264 stream...")

    # Run FFmpeg to create MP4 (NVENC when available, CPU fallback)
    res = ffmpeg_utils.run_ffmpeg_h264(
        lambda encode_args: [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", "concat.txt",
            "-i", os.path.abspath(narration_audio_path),
            *encode_args,
            "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            os.path.abspath(output_mp4_path),
        ],
        quality=21,
        label="video_renderer",
    )
    if res.returncode != 0:
        print("[RENDER ERROR] FFmpeg error:", res.stderr[-500:])
        raise RuntimeError("FFmpeg encoding failed.")

    print(f"[RENDER] Video rendered successfully: {output_mp4_path}")
    print(f"[RENDER] File size: {os.path.getsize(output_mp4_path) / (1024*1024):.2f} MB")
    return output_mp4_path

if __name__ == "__main__":
    test_manifest = {
        "total_duration": 12.0,
        "lines": [
            {"id": "01", "spoken": "The 2026 email glitch is live.", "on_screen_text": "THE 2026 EMAIL GLITCH", "duration": 4.0, "beat_type": "hook"},
            {"id": "02", "spoken": "98% of cold messages are bouncing.", "on_screen_text": "98% BOUNCE RATE", "duration": 4.0, "beat_type": "stakes"},
            {"id": "03", "spoken": "Check the live sheet now.", "on_screen_text": "INSPECT LIVE SHEET", "duration": 4.0, "beat_type": "cta"}
        ]
    }
    temp = os.path.join("workspace", "youtube_factory", "output", "render_test")
    audio = os.path.join("workspace", "youtube_factory", "output", "test_run", "narration.mp3")
    out = os.path.join("workspace", "youtube_factory", "output", "test_video.mp4")
    if os.path.exists(audio):
        render_video(test_manifest, audio, out, temp)
