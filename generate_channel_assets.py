"""
YouTube Channel Brand Asset Generator
Generates high-resolution Channel Avatar (800x800) and YouTube Banner (2560x1440)
tailored for a viral Speed / Ronaldo / MrBeast clipping empire.
"""

import os
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "branding"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

# Color Palette
COLOR_BG = (10, 14, 23)           # Dark Obsidian
COLOR_CYAN = (0, 240, 255)        # Electric Cyan
COLOR_GOLD = (250, 204, 21)       # Trophy Gold (Ronaldo / MrBeast)
COLOR_PURPLE = (168, 85, 247)     # Twitch / Streamer Purple
COLOR_WHITE = (255, 255, 255)     # Crisp White
COLOR_MUTED = (148, 163, 184)     # Slate Muted

def get_font(size, bold=True):
    font_names = [
        "C:\\Windows\\Fonts\\impact.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\segoeuib.ttf" if bold else "C:\\Windows\\Fonts\\segoeui.ttf",
        "arial.ttf"
    ]
    for font_path in font_names:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                pass
    return ImageFont.load_default()

def generate_avatar(channel_name="PRIME PULSE", tag="CLIPS"):
    """Generates 800x800 circular avatar."""
    size = 800
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Circular mask background
    draw.ellipse([20, 20, size - 20, size - 20], fill=COLOR_BG, outline=COLOR_CYAN, width=6)

    # Ambient radial aura
    for r in range(320, 0, -20):
        alpha = int(22 * (1 - r / 320))
        glow_box = [size // 2 - r, size // 2 - r, size // 2 + r, size // 2 + r]
        draw.ellipse(glow_box, fill=(0, min(255, 50 + alpha * 2), min(255, 90 + alpha * 3), alpha))

    # Center Lightning / Play Crest
    # Draw geometric lightning bolt
    bolt_points = [
        (420, 180),
        (330, 410),
        (410, 410),
        (370, 620),
        (490, 360),
        (410, 360),
    ]
    draw.polygon(bolt_points, fill=COLOR_GOLD)

    # Neon Outline on bolt
    draw.line(bolt_points + [bolt_points[0]], fill=COLOR_WHITE, width=3)

    # Brand Title Pill
    font_title = get_font(52, bold=True)
    draw.text((size // 2, 670), channel_name, font=font_title, fill=COLOR_WHITE, anchor="mm")

    font_sub = get_font(24, bold=True)
    draw.text((size // 2, 725), "• VIRAL CREATOR NETWORK •", font=font_sub, fill=COLOR_CYAN, anchor="mm")

    avatar_path = ASSETS_DIR / "channel_avatar.png"
    img.save(avatar_path)
    print(f"[BRAND] Avatar generated: {avatar_path}")
    return avatar_path

def generate_banner(channel_name="PRIME PULSE", subtitle="SPEED • RONALDO • MRBEAST • KAI"):
    """Generates 2560x1440 YouTube Banner with 1546x423 safe mobile/desktop zone."""
    width, height = 2560, 1440
    img = Image.new("RGB", (width, height), COLOR_BG)
    draw = ImageDraw.Draw(img)

    # Background Cyber Grid Lines
    for x in range(0, width, 120):
        draw.line([(x, 0), (x, height)], fill=(18, 26, 40), width=1)
    for y in range(0, height, 120):
        draw.line([(0, y), (width, y)], fill=(18, 26, 40), width=1)

    # Center Glowing Spotlight (Safe Zone: y=508 to y=932)
    center_y = height // 2
    for r in range(650, 0, -30):
        alpha = int(18 * (1 - r / 650))
        glow_box = [width // 2 - r, center_y - r, width // 2 + r, center_y + r]
        draw.ellipse(glow_box, fill=(min(255, alpha * 2), min(255, 30 + alpha * 2), min(255, 60 + alpha * 3)))

    # Safe Zone Accent Borders
    safe_top = center_y - 210
    safe_bottom = center_y + 210
    draw.line([(0, safe_top), (width, safe_top)], fill=(30, 41, 59), width=2)
    draw.line([(0, safe_bottom), (width, safe_bottom)], fill=(30, 41, 59), width=2)

    # Top Category Pill
    pill_w, pill_h = 580, 56
    pill_x = (width - pill_w) // 2
    pill_y = center_y - 140
    draw.rounded_rectangle([pill_x, pill_y, pill_x + pill_w, pill_y + pill_h], radius=28, fill=(17, 24, 39), outline=COLOR_CYAN, width=2)
    font_badge = get_font(26, bold=True)
    draw.text((width // 2, pill_y + pill_h // 2), "🔥 THE #1 VIRAL CLIPPING HUB", font=font_badge, fill=COLOR_CYAN, anchor="mm")

    # Giant Brand Name
    font_hero = get_font(132, bold=True)
    draw.text((width // 2, center_y), channel_name, font=font_hero, fill=COLOR_WHITE, anchor="mm")

    # Subtitle with featured creators
    font_sub = get_font(36, bold=True)
    draw.text((width // 2, center_y + 90), subtitle, font=font_sub, fill=COLOR_GOLD, anchor="mm")

    # Upload schedule & CTA tag
    font_foot = get_font(26, bold=True)
    draw.text((width // 2, center_y + 150), "DAILY 9:16 SHORTS • NEVER MISS A LEGENDARY MOMENT", font=font_foot, fill=COLOR_MUTED, anchor="mm")

    banner_path = ASSETS_DIR / "channel_banner.png"
    img.save(banner_path, quality=95)
    print(f"[BRAND] Banner generated: {banner_path}")
    return banner_path

if __name__ == "__main__":
    generate_avatar("PRIME PULSE")
    generate_banner("PRIME PULSE", "SPEED • RONALDO • MRBEAST • KAI")
