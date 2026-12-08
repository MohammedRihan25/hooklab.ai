"""
Multi-Channel Profile Registry for Prime Pulse Clips Studio.
Keeps Football (@kivro_10 style) and IShowSpeed (@speedshor7s style)
100% isolated across staging queues, YouTube OAuth tokens, IG sessions, and watchdogs.
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.json"

CHANNEL_PROFILES = {
    "football": {
        "id": "football",
        "label": "⚽ Prime Pulse Football",
        "short_label": "Football",
        "edit_style": "kivro_football",
        "staged_dir": BASE_DIR / "staged",
        "token_pickle": BASE_DIR / "token.pickle",
        "ig_session": BASE_DIR / "ig_session.json",
        "channels_file": BASE_DIR / "output" / "monitored_channels.json",
        "watermark_text": "@pitchpulse10",
        "default_broll": None,
        "enable_split_screen": False,
        "enable_captions": False,
        "enable_bgm": False,
        "default_channels": [
            {"name": "Cristiano Ronaldo (UR Cristiano)", "url": "https://www.youtube.com/@cristiano/videos", "streams_url": None},
            {"name": "Lionel Messi & Inter Miami", "url": "https://www.youtube.com/@intermiamicf/videos", "streams_url": None},
            {"name": "FC Barcelona", "url": "https://www.youtube.com/@FCBarcelona/videos", "streams_url": None},
            {"name": "Real Madrid", "url": "https://www.youtube.com/@realmadrid/videos", "streams_url": None},
        ],
    },
    "speed": {
        "id": "speed",
        "label": "⚡ Prime Pulse Speed",
        "short_label": "IShowSpeed",
        "edit_style": "speed_edits",
        "staged_dir": BASE_DIR / "staged_speed",
        "token_pickle": BASE_DIR / "token_speed.pickle",
        "ig_session": BASE_DIR / "ig_session_speed.json",
        "channels_file": BASE_DIR / "output" / "monitored_channels_speed.json",
        "watermark_text": "@speedvaultshorts",
        "default_broll": None,
        "enable_split_screen": False,
        "enable_captions": True,
        "enable_bgm": False,
        "default_channels": [
            {"name": "IShowSpeed", "url": "https://www.youtube.com/@IShowSpeed/videos", "streams_url": "https://www.youtube.com/@IShowSpeed/streams"},
            {"name": "Kai Cenat Live", "url": "https://www.youtube.com/@KaiCenatLive/videos", "streams_url": "https://www.youtube.com/@KaiCenatLive/streams"},
        ],
    },
}


GENERAL_SAAS_PROFILE = {
    "id": "general",
    "label": "HookLab Creator",
    "short_label": "Creator",
    "edit_style": "speed_edits",
    "staged_dir": BASE_DIR / "staged",
    "token_pickle": BASE_DIR / "token.pickle",
    "ig_session": BASE_DIR / "ig_session.json",
    "channels_file": BASE_DIR / "output" / "monitored_channels.json",
    "watermark_text": "HOOKLAB",
    "default_broll": None,
    "enable_split_screen": False,
    "enable_captions": True,
    "enable_bgm": False,
    "default_channels": [],
}


def get_profile(channel_id: str | None = None) -> dict:
    """Returns normalized channel profile dictionary (supports 'general' SaaS mode)."""
    cid = (channel_id or "football").strip().lower()
    if cid == "general":
        return dict(GENERAL_SAAS_PROFILE)
    if cid not in CHANNEL_PROFILES:
        cid = "football"
    return dict(CHANNEL_PROFILES[cid])


def list_profiles() -> list[dict]:
    """Returns serializable metadata for all configured channel profiles."""
    out = []
    for cid, prof in CHANNEL_PROFILES.items():
        out.append({
            "id": cid,
            "label": prof["label"],
            "short_label": prof["short_label"],
            "edit_style": prof["edit_style"],
            "yt_connected": prof["token_pickle"].exists(),
            "ig_connected": prof["ig_session"].exists(),
        })
    return out


def infer_channel_from_stage_id(stage_id: str) -> str:
    """Finds which channel profile owns `stage_id` by checking manifest locations."""
    for cid, prof in CHANNEL_PROFILES.items():
        if (prof["staged_dir"] / stage_id / "manifest.json").exists():
            return cid
    return "football"


def infer_channel_from_source(source_title: str = "", url: str = "", saas_mode: bool = False) -> str:
    """Routes sources to 'speed', 'football', or 'general' (in SaaS mode for non-niche videos)."""
    text = f"{source_title} {url}".lower()
    if any(k in text for k in ["ishowspeed", "kaicenat", "kai cenat", "ishow speed"]):
        return "speed"
    football_keywords = [
        "football", "soccer", "ronaldo", "cr7", "cristiano", "messi",
        "inter miami", "barcelona", "barca", "real madrid", "laliga",
        "champions league", "ucl", "premier league", "golazo", "yamal",
        "mbappe", "bellingham", "haaland", "neymar", "fifa", "world cup",
    ]
    if any(k in text for k in football_keywords):
        return "football"
    if saas_mode:
        return "general"
    return "football"
