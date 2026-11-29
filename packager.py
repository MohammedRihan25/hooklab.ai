"""
Autonomous Packaging & Thumbnail Generation Engine
Generates high-CTR titles (3 tested variations), SEO descriptions with timestamps,
optimized tags, and programmatic high-impact thumbnail graphics using Pillow.
"""

import os
import json
from PIL import Image, ImageDraw, ImageFont

# Canvas dimensions (Vertical 1080x1920 for Shorts or standard 1280x720)
THUMB_WIDTH = 1080
THUMB_HEIGHT = 1920

# Palette
COLOR_BG = (9, 13, 22)           # Deep Obsidian
COLOR_CARD = (17, 24, 39)        # Dark Slate Card
COLOR_BORDER = (30, 41, 59)      # Border
COLOR_CYAN = (0, 240, 255)       # Electric Cyan
COLOR_YELLOW = (250, 204, 21)    # High-CTR Amber/Yellow
COLOR_RED = (239, 68, 68)        # Urgent Coral Red
COLOR_WHITE = (255, 255, 255)    # Crisp White
COLOR_MUTED = (148, 163, 184)    # Slate Muted

def get_font(size, bold=False):
    """Loads system fonts with fallback."""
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

def generate_packaging(topic_blueprint, script_data, output_dir):
    """
    Creates complete metadata package and generates high-impact thumbnail.
    """
    os.makedirs(output_dir, exist_ok=True)
    title_concept = topic_blueprint.get("title_concept", "The Secret Protocol")
    core_premise = topic_blueprint.get("core_premise", "What they aren't telling you.")
    topic_id = topic_blueprint.get("id", "general")

    print(f"[PACKAGE] Generating packaging & metadata for: {title_concept}")

    # 1. Generate 3 Click-Tested Title Variations (Under 60 chars for mobile Shorts)
    if "email" in topic_id or "b2b" in topic_id:
        titles = [
            "The 2026 Email Glitch (98% Are Failing) ⚠️",
            "Why Your Cold Emails Go To Spam (Fixed) 🚨",
            "Stop Blasting Emails Before Watching This ⚡"
        ]
        thumb_headline = "98% BOUNCING"
        thumb_subtext = "THE NEW 2026 EMAIL GLITCH"
        thumb_badge = "⚠️ CRITICAL SYSTEM ALERT"
        thumb_badge_color = COLOR_YELLOW
        hashtags = ["#Shorts", "#ColdEmail", "#B2BLeadGeneration", "#ApexLeads", "#TechTrends"]
    elif "scalp" in topic_id or "photo" in topic_id or "folli" in topic_id:
        titles = [
            "The 14-Year Dermatologist Secret 🧬",
            "Why 70% of Hair Serums Get Wasted 🔬",
            "Don't Apply Rosemary Oil Until You See This 🌿"
        ]
        thumb_headline = "70% WASTED"
        thumb_subtext = "THE 14-YEAR DERM PROTOCOL"
        thumb_badge = "🧬 CLINICAL DISCOVERY"
        thumb_badge_color = COLOR_CYAN
        hashtags = ["#Shorts", "#HairCareTips", "#FolliRoot", "#Dermatology", "#ScalpCare"]
    else:
        titles = [
            f"The Untold Truth About {title_concept[:30]} ⚡",
            f"Why Everyone Is Wrong About {title_concept[:28]} 🚨",
            f"The Secret Blueprint Nobody Explains 🔒"
        ]
        thumb_headline = "THE SECRET"
        thumb_subtext = title_concept[:28].upper()
        thumb_badge = "⚡ BREAKING ANALYSIS"
        thumb_badge_color = COLOR_CYAN
        hashtags = ["#Shorts", "#TechNews", "#AIAutomation", "#Trending"]

    selected_title = titles[0]

    # 2. Generate Chapters / Timestamps from Script Lines
    chapters = []
    current_time = 0.0
    for line in script_data.get("lines", []):
        m = int(current_time // 60)
        s = int(current_time % 60)
        chapters.append(f"{m:02d}:{s:02d} - {line.get('beat_type', 'intel').title()}: {line.get('on_screen_text', '')}")
        current_time += line.get("duration", 4.0)

    # 3. Generate High-Retention Description
    description_lines = [
        f"{core_premise}",
        "",
        "In this video, we break down the exact mechanism and real data that industry insiders aren't talking about.",
        "",
        "📌 TIMESTAMPS & CHAPTERS:",
        "\n".join(chapters),
        "",
        "🔗 RESOURCES & LIVE PROTOCOL:",
        "Inspect the live system sheet and access verified data: https://mohammedrihan25.github.io/apexleads-ai/",
        "",
        "🔔 Subscribe to Apex Visual Studio for daily data-backed industry breakdowns.",
        "",
        " ".join(hashtags)
    ]
    description = "\n".join(description_lines)

    # 4. Generate High-Impact Thumbnail Image
    thumbnail_path = os.path.join(output_dir, "thumbnail.jpg")
    img = Image.new("RGB", (THUMB_WIDTH, THUMB_HEIGHT), COLOR_BG)
    draw = ImageDraw.Draw(img)

    # Ambient radial glow behind the text
    for r in range(500, 0, -25):
        alpha = int(14 * (1 - r / 500))
        glow_box = [THUMB_WIDTH // 2 - r, 750 - r, THUMB_WIDTH // 2 + r, 750 + r]
        draw.ellipse(glow_box, fill=(0, min(255, 40 + alpha), min(255, 80 + alpha * 2)))

    # Top Alert Badge
    badge_w, badge_h = 560, 68
    badge_x = (THUMB_WIDTH - badge_w) // 2
    badge_y = 220
    draw.rounded_rectangle([badge_x, badge_y, badge_x + badge_w, badge_y + badge_h], radius=34, fill=COLOR_CARD, outline=thumb_badge_color, width=3)
    font_badge = get_font(30, bold=True)
    draw.text((THUMB_WIDTH // 2, badge_y + badge_h // 2), thumb_badge, font=font_badge, fill=thumb_badge_color, anchor="mm")

    # Giant Warning Card
    card_x = 60
    card_y = 360
    card_w = THUMB_WIDTH - 120
    card_h = 1050
    draw.rounded_rectangle([card_x, card_y, card_x + card_w, card_y + card_h], radius=40, fill=COLOR_CARD, outline=COLOR_BORDER, width=3)

    # Subtext / Category Label
    font_sub = get_font(38, bold=True)
    draw.text((THUMB_WIDTH // 2, card_y + 120), thumb_subtext, font=font_sub, fill=COLOR_MUTED, anchor="mm")

    # Massive 1-2 Word Hook (Maximum Visibility on Mobile feed)
    font_hero = get_font(108, bold=True)
    draw.text((THUMB_WIDTH // 2, card_y + 360), thumb_headline, font=font_hero, fill=COLOR_YELLOW, anchor="mm")

    # Secondary punchline
    draw.line([(card_x + 80, card_y + 540), (card_x + card_w - 80, card_y + 540)], fill=COLOR_BORDER, width=2)
    font_punch = get_font(52, bold=True)
    draw.text((THUMB_WIDTH // 2, card_y + 680), "DON'T GET FLAGGED", font=font_punch, fill=COLOR_WHITE, anchor="mm")

    font_cta = get_font(36, bold=True)
    draw.text((THUMB_WIDTH // 2, card_y + 820), "FULL BREAKDOWN INSIDE ▸", font=font_cta, fill=COLOR_CYAN, anchor="mm")

    # Bottom Studio Branding
    font_foot = get_font(32, bold=True)
    draw.text((THUMB_WIDTH // 2, THUMB_HEIGHT - 180), "APEX VISUAL STUDIO • 2026 INTEL", font=font_foot, fill=COLOR_MUTED, anchor="mm")

    img.save(thumbnail_path, quality=95)
    print(f"[PACKAGE] Generated thumbnail: {thumbnail_path}")

    # Build full package manifest
    package_manifest = {
        "title": selected_title,
        "title_alternatives": titles,
        "description": description,
        "tags": [tag.replace("#", "") for tag in hashtags] + ["AI", "Technology", "Automation"],
        "category_id": "28",  # Science & Technology
        "thumbnail_path": thumbnail_path,
        "privacy_status": "private"
    }

    manifest_path = os.path.join(output_dir, "package.json")
    with open(manifest_path, "w") as f:
        json.dump(package_manifest, f, indent=2)

    return package_manifest

if __name__ == "__main__":
    test_blueprint = {
        "id": "b2b_email_glitch",
        "title_concept": "The 2026 Email Deliverability Glitch",
        "core_premise": "Google & Microsoft quiet updates bounce 98% of cold outreach.",
        "curiosity_hook": "If you send cold emails, Google and Microsoft just quietly changed one hidden setting."
    }
    test_script = {
        "lines": [
            {"spoken": "If you send cold emails...", "duration": 4.5, "beat_type": "hook", "on_screen_text": "THE 2026 EMAIL GLITCH"},
            {"spoken": "And it bounces 98%...", "duration": 4.0, "beat_type": "stakes", "on_screen_text": "98% BOUNCE RATE"},
            {"spoken": "Check the live sheet...", "duration": 3.5, "beat_type": "cta", "on_screen_text": "INSPECT LIVE SHEET"}
        ]
    }
    out_dir = os.path.join("workspace", "youtube_factory", "output", "package_test")
    pkg = generate_packaging(test_blueprint, test_script, out_dir)
    print("[TEST] Packaging completed successfully:", pkg["title"])
