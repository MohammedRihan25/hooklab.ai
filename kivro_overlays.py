"""
Kivro-Style Football Graphic Overlay Generator (Pillow RGBA -> FFmpeg single-pass overlay).
Creates glowing glassmorphic player/club pills, glowing top moment headers,
and minimalist centered watermarks matching @kivro_10's 594K-view aesthetic.
"""

import os
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

WIDTH = 1080
HEIGHT = 1920

KNOWN_FOOTBALL_ENTITIES = [
    ("ronaldo", "CRISTIANO RONALDO"),
    ("cr7", "CRISTIANO RONALDO"),
    ("messi", "LIONEL MESSI"),
    ("yamal", "LAMINE YAMAL"),
    ("mbappe", "KYLIAN MBAPPE"),
    ("pedri", "PEDRI"),
    ("bellingham", "BELLINGHAM"),
    ("vinicius", "VINICIUS JR"),
    ("neymar", "NEYMAR JR"),
    ("haaland", "HAALAND"),
    ("barcelona", "FC BARCELONA"),
    ("barca", "FC BARCELONA"),
    ("real madrid", "REAL MADRID"),
    ("inter miami", "INTER MIAMI"),
    ("manchester", "MAN UNITED"),
    ("arsenal", "ARSENAL"),
    ("liverpool", "LIVERPOOL"),
    ("bayern", "BAYERN"),
    ("psg", "PSG"),
    ("portugal", "PORTUGAL"),
    ("france", "FRANCE"),
    ("spain", "SPAIN"),
    ("argentina", "ARGENTINA"),
]


def _load_font(size: int, bold: bool = True):
    candidates = [
        "C:\\Windows\\Fonts\\bahnschrift.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\segoeuib.ttf",
        "C:\\Windows\\Fonts\\impact.ttf",
    ]
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def extract_football_callout(source_title: str) -> tuple[str, str, str]:
    """
    Extracts (top_accent, top_rest, pill_label) from match/video title without
    generic filler like 'KEY MOMENT'.
    """
    raw = (source_title or "").strip()
    lower = raw.lower()

    # Detect minute tag or scoreline
    minute_match = re.search(r"\b(\d{1,3})\s*['’]\s*(?:min|minute)?", lower)
    score_match = re.search(r"\b(\d{1,2})\s*(?:-|vs)\s*(\d{1,2})\b", lower)
    if minute_match:
        top_accent = f"{minute_match.group(1)}'"
        top_rest = "MINUTE DRAMA"
    elif "training" in lower:
        top_accent = "INSIDE"
        top_rest = "TRAINING"
    elif any(k in lower for k in ["comeback", "remontada", "pressure"]):
        top_accent = "CLUTCH"
        top_rest = "COMEBACK"
    elif any(k in lower for k in ["free kick", "freekick", "screamer", "golazo", "golazos"]):
        top_accent = "PURE"
        top_rest = "CLASS"
    elif any(k in lower for k in ["skill", "dribble", "control", "nutmeg"]):
        top_accent = "INSANE"
        top_rest = "CONTROL"
    elif score_match:
        s1, s2 = score_match.group(1), score_match.group(2)
        top_accent = f"{s1}-{s2}"
        top_rest = "MATCH HIGHLIGHTS"
    elif "highlight" in lower:
        top_accent = "MATCHDAY"
        top_rest = "HIGHLIGHTS"
    else:
        top_accent = "UNREAL"
        top_rest = "FOOTBALL"

    matched_entities: list[str] = []
    for kw, label in KNOWN_FOOTBALL_ENTITIES:
        if kw in lower and label not in matched_entities:
            matched_entities.append(label)

    if len(matched_entities) >= 2:
        pill_label = f"{matched_entities[0]} vs {matched_entities[1]}"
    elif len(matched_entities) == 1:
        pill_label = matched_entities[0]
    else:
        clean = re.sub(r"[^A-Za-z0-9\s]", " ", raw or "FOOTBALL").strip()
        words = [w.upper() for w in clean.split() if len(w) > 1][:3]
        pill_label = " ".join(words) if words else "MATCHDAY"

    return top_accent, top_rest, pill_label[:26]


def generate_kivro_overlay(
    output_png_path: str,
    source_title: str = "",
    watermark_text: str = "@pitchpulse10",
    top_accent: str | None = None,
    top_rest: str | None = None,
    pill_label: str | None = None,
) -> str:
    """
    Renders a clean 1080x1920 transparent RGBA overlay positioned strictly ABOVE
    and BELOW the 1080x720 cinema action frame (y=540..1260) so zero text ever
    covers players' faces, the ball, or the pitch.
    """
    out_path = Path(output_png_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    auto_accent, auto_rest, auto_pill = extract_football_callout(source_title)
    accent = (top_accent or auto_accent).upper()
    rest = (top_rest or auto_rest).upper()
    pill = (pill_label or auto_pill).upper()

    base = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)

    # 1. Glassmorphic Club/Player Pill above the video (y = 230..304)
    pill_font = _load_font(38, bold=True)
    tb = glow_draw.textbbox((0, 0), pill, font=pill_font)
    text_w = tb[2] - tb[0]
    text_h = tb[3] - tb[1]

    pad_x = 40
    pill_w = max(250, min(920, text_w + pad_x * 2))
    pill_h = 72
    px1 = (WIDTH - pill_w) // 2
    py1 = 232
    px2 = px1 + pill_w
    py2 = py1 + pill_h
    radius = 22

    glow_draw.rounded_rectangle([px1 - 2, py1 - 2, px2 + 2, py2 + 2], radius=radius + 2, outline=(16, 185, 129, 150), width=5)

    # 2. Clean 2-Tone Hook Headline below pill, cleanly above y=540 video edge
    header_font = _load_font(56, bold=True)
    full_header = f"{accent} {rest}".strip()
    bbox_full = glow_draw.textbbox((0, 0), full_header, font=header_font)
    bbox_acc = glow_draw.textbbox((0, 0), accent + " ", font=header_font)
    total_w = bbox_full[2] - bbox_full[0]
    if total_w > 960:
        header_font = _load_font(44, bold=True)
        bbox_full = glow_draw.textbbox((0, 0), full_header, font=header_font)
        bbox_acc = glow_draw.textbbox((0, 0), accent + " ", font=header_font)
        total_w = bbox_full[2] - bbox_full[0]
    acc_w = bbox_acc[2] - bbox_acc[0]
    start_x = (WIDTH - total_w) // 2
    header_y = 350

    glow_draw.text((start_x, header_y), accent, font=header_font, fill=(16, 235, 145, 180))
    glow_draw.text((start_x + acc_w, header_y), rest, font=header_font, fill=(255, 255, 255, 160))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=9))

    base = Image.alpha_composite(base, glow_layer)
    draw = ImageDraw.Draw(base)

    # Translucent dark glass pill + emerald/gold subtle border
    draw.rounded_rectangle([px1, py1, px2, py2], radius=radius, fill=(10, 14, 20, 200))
    draw.rounded_rectangle([px1, py1, px2, py2], radius=radius, outline=(16, 185, 129, 235), width=3)
    draw.text((WIDTH // 2, py1 + (pill_h - text_h) // 2 - 4), pill, font=pill_font, fill=(248, 250, 252, 255), anchor="mt")

    # Crisp headline text
    draw.text((start_x + 2, header_y + 2), full_header, font=header_font, fill=(0, 0, 0, 190))
    draw.text((start_x, header_y), accent, font=header_font, fill=(52, 245, 158, 255))
    draw.text((start_x + acc_w, header_y), rest, font=header_font, fill=(255, 255, 255, 255))

    # 3. Clean watermark strictly BELOW the video frame (y = 1335, safe above Shorts UI)
    if watermark_text:
        wm_font = _load_font(28, bold=True)
        draw.text((WIDTH // 2 + 2, 1337), watermark_text, font=wm_font, fill=(0, 0, 0, 190), anchor="mm")
        draw.text((WIDTH // 2, 1335), watermark_text, font=wm_font, fill=(226, 232, 240, 200), anchor="mm")

    base.save(str(out_path), "PNG")
    return str(out_path)
