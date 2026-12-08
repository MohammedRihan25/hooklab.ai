"""
Brand Asset & Profile Copy Generator for Prime Pulse Dual-Channel Studio.
Generates high-contrast circular-crop-safe avatars (1080x1080) and YouTube
banners (2560x1440) for both 'football' and 'speed' channels.
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE_DIR = Path(__file__).resolve().parent
BRANDING_DIR = BASE_DIR / "branding"

BRAND_CONFIG = {
    "football": {
        "display_name": "PitchPulse 10",
        "suggested_handle": "@pitchpulse10",
        "yt_description": (
            "Daily football moments, iconic skills, last-minute winners & untold pitch stories.\n"
            "Edited for pure atmosphere — no filler.\n\n"
            "New Football Shorts every day — Subscribe so you never miss a legendary moment."
        ),
        "yt_keywords": (
            "football,soccer,football shorts,football edits,cristiano ronaldo,"
            "lionel messi,champions league,premier league,skills,goals"
        ),
        "ig_full_name": "PitchPulse 10",
        "ig_bio": (
            "Daily football moments & iconic edits\n"
            "Pure pitch greatness. No filler.\n"
            "New Reels every day"
        ),
        "watermark_text": "@pitchpulse10",
        "avatar_filename": "football_avatar.png",
        "banner_filename": "football_banner.png",
    },
    "speed": {
        "display_name": "SpeedVault",
        "suggested_handle": "@speedvaultshorts",
        "yt_description": (
            "Daily IShowSpeed highlights, IRL stream chaos, W moments & unscripted reactions.\n"
            "Fast-paced daily edits.\n\n"
            "Subscribe for non-stop Speed energy every single day."
        ),
        "yt_keywords": (
            "ishowspeed,speed,ishowspeed shorts,ishowspeed clips,speed irl,"
            "kai cenat,streamer highlights,viral shorts,funny clips"
        ),
        "ig_full_name": "SpeedVault",
        "ig_bio": (
            "Daily IShowSpeed IRL moments & chaos\n"
            "Best clips edited daily.\n"
            "Follow for non-stop Speed energy"
        ),
        "watermark_text": "@speedvaultshorts",
        "avatar_filename": "speed_avatar.png",
        "banner_filename": "speed_banner.png",
    },
}


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Loads the first available Windows TrueType font at `size`."""
    fonts_dir = Path("C:/Windows/Fonts")
    for name in candidates:
        fp = fonts_dir / name
        if fp.exists():
            try:
                return ImageFont.truetype(str(fp), size)
            except Exception:
                continue
    return ImageFont.load_default()


def _radial_bg(size: tuple[int, int], inner_rgb: tuple[int, int, int], outer_rgb: tuple[int, int, int]) -> Image.Image:
    """Builds a smooth radial vignette RGBA canvas."""
    w, h = size
    # Render at 1/4 resolution for speed and smooth bicubic upscaling
    sw, sh = max(64, w // 4), max(64, h // 4)
    img = Image.new("RGBA", (sw, sh))
    px = img.load()
    cx, cy = sw / 2.0, sh / 2.0
    max_d = (cx * cx + cy * cy) ** 0.5
    for y in range(sh):
        dy = y - cy
        for x in range(sw):
            dx = x - cx
            t = min(1.0, ((dx * dx + dy * dy) ** 0.5) / max_d)
            t = t ** 0.85
            r = int(inner_rgb[0] * (1 - t) + outer_rgb[0] * t)
            g = int(inner_rgb[1] * (1 - t) + outer_rgb[1] * t)
            b = int(inner_rgb[2] * (1 - t) + outer_rgb[2] * t)
            px[x, y] = (r, g, b, 255)
    return img.resize((w, h), Image.Resampling.BICUBIC)


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    center: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    """Draws text centered around `center` and returns bounding box."""
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = center[0] - tw // 2 - bbox[0]
    y = center[1] - th // 2 - bbox[1]
    draw.text((x, y), text, font=font, fill=fill)
    return (x, y, x + tw, y + th)


def _generate_football_avatar(out_path: Path) -> Path:
    size = 1080
    cx = cy = size // 2
    img = _radial_bg((size, size), (14, 38, 30), (6, 9, 14))

    # Subtle glowing emerald ring + crisp gold inner ring (safe inside YT/IG circular crop)
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((110, 110, size - 110, size - 110), outline=(16, 185, 129, 170), width=26)
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    # Outer crisp emerald ring and subtle gold hair-ring
    draw.ellipse((115, 115, size - 115, size - 115), outline=(16, 185, 129, 255), width=14)
    draw.ellipse((145, 145, size - 145, size - 145), outline=(245, 196, 81, 165), width=5)

    # Geometric shield / pitch badge lines
    draw.line([(cx - 190, cy + 165), (cx + 190, cy + 165)], fill=(16, 185, 129, 220), width=8)
    draw.line([(cx - 110, cy - 195), (cx + 110, cy - 195)], fill=(245, 196, 81, 220), width=6)

    font_big = _load_font(["impact.ttf", "bahnschrift.ttf", "arialbd.ttf"], 330)
    font_sub = _load_font(["bahnschrift.ttf", "segoeuib.ttf", "arialbd.ttf"], 62)

    # Slight shadow for depth + crisp white "10" centerpiece
    _draw_centered_text(draw, (cx + 6, cy - 18), "10", font_big, (0, 0, 0, 160))
    _draw_centered_text(draw, (cx, cy - 24), "10", font_big, (248, 250, 252, 255))
    _draw_centered_text(draw, (cx, cy + 230), "PITCHPULSE", font_sub, (16, 185, 129, 255))

    img.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def _generate_speed_avatar(out_path: Path) -> Path:
    size = 1080
    cx = cy = size // 2
    img = _radial_bg((size, size), (45, 10, 16), (6, 6, 9))

    # Electric crimson-red glow ring
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((110, 110, size - 110, size - 110), outline=(239, 68, 68, 190), width=28)
    glow = glow.filter(ImageFilter.GaussianBlur(20))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    draw.ellipse((115, 115, size - 115, size - 115), outline=(239, 68, 68, 255), width=16)
    draw.ellipse((145, 145, size - 145, size - 145), outline=(250, 204, 21, 180), width=5)

    # Stylized electric lightning bolt centered behind / above badge
    bolt = [
        (cx + 35, cy - 285),
        (cx - 105, cy - 15),
        (cx - 5, cy - 15),
        (cx - 55, cy + 205),
        (cx + 125, cy - 70),
        (cx + 20, cy - 70),
    ]
    draw.polygon(bolt, fill=(250, 204, 21, 255))

    font_sub = _load_font(["impact.ttf", "bahnschrift.ttf", "arialbd.ttf"], 90)
    _draw_centered_text(draw, (cx + 4, cy + 258), "SPEEDVAULT", font_sub, (0, 0, 0, 180))
    _draw_centered_text(draw, (cx, cy + 252), "SPEEDVAULT", font_sub, (255, 255, 255, 255))

    img.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def _generate_banner(channel_id: str, out_path: Path) -> Path:
    w, h = 2560, 1440
    cx, cy = w // 2, h // 2
    if channel_id == "speed":
        img = _radial_bg((w, h), (48, 10, 16), (6, 6, 9))
        accent = (239, 68, 68, 255)
        accent_alt = (250, 204, 21, 255)
        title = "SPEEDVAULT"
        tagline = "DAILY ISHOWSPEED HIGHLIGHTS  •  IRL CHAOS  •  W MOMENTS"
    else:
        img = _radial_bg((w, h), (13, 38, 29), (6, 9, 14))
        accent = (16, 185, 129, 255)
        accent_alt = (245, 196, 81, 255)
        title = "PITCHPULSE 10"
        tagline = "ICONIC FOOTBALL MOMENTS  •  SKILLS  •  DAILY SHORTS"

    draw = ImageDraw.Draw(img)
    # YouTube mobile/desktop center safe zone is ~1546x423 centered at (1280, 720)
    draw.rectangle((cx - 520, cy - 125, cx + 520, cy - 118), fill=accent)
    draw.rectangle((cx - 320, cy + 125, cx + 320, cy + 131), fill=accent_alt)

    font_title = _load_font(["impact.ttf", "bahnschrift.ttf", "arialbd.ttf"], 145)
    font_tag = _load_font(["bahnschrift.ttf", "segoeuib.ttf", "arialbd.ttf"], 40)

    _draw_centered_text(draw, (cx + 5, cy - 18), title, font_title, (0, 0, 0, 180))
    _draw_centered_text(draw, (cx, cy - 22), title, font_title, (248, 250, 252, 255))
    _draw_centered_text(draw, (cx, cy + 72), tagline, font_tag, (203, 213, 225, 255))

    img.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def get_brand_config(channel_id: str) -> dict:
    """Returns copy & asset config for `channel_id` ('football' or 'speed')."""
    cid = (channel_id or "football").strip().lower()
    if cid not in BRAND_CONFIG:
        cid = "football"
    return dict(BRAND_CONFIG[cid])


def ensure_brand_assets(channel_id: str, out_dir: Path | None = None) -> dict[str, Path]:
    """Generates avatar + banner PNGs for `channel_id` and returns their Paths."""
    cid = (channel_id or "football").strip().lower()
    if cid not in BRAND_CONFIG:
        cid = "football"
    cfg = BRAND_CONFIG[cid]
    target_dir = Path(out_dir) if out_dir else BRANDING_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    avatar_path = target_dir / cfg["avatar_filename"]
    banner_path = target_dir / cfg["banner_filename"]

    if cid == "speed":
        _generate_speed_avatar(avatar_path)
    else:
        _generate_football_avatar(avatar_path)
    _generate_banner(cid, banner_path)

    return {"avatar": avatar_path, "banner": banner_path}
