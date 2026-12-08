"""
HookLab Studio - Shared Configuration & Environment Loader
Loads .env secrets cleanly and merges them with config.json without
storing sensitive tokens inside tracked JSON files.
"""

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
ENV_PATH = BASE_DIR / ".env"

_ENV_LOADED = False


def load_dotenv_once():
    """Lightweight .env loader (checks studio .env, then workspace .env.local / .env)."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    root_dir = BASE_DIR.parent.parent
    candidates = [ENV_PATH, root_dir / ".env.local", root_dir / ".env"]
    for env_file in candidates:
        if not env_file.exists():
            continue
        try:
            for raw_line in env_file.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and not os.environ.get(key):
                    os.environ[key] = val
        except Exception:
            pass


def load_config() -> dict:
    """Loads config.json and overlays secret keys from environment variables."""
    load_dotenv_once()
    cfg = {}
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}

    env_map = {
        "TELEGRAM_BOT_TOKEN": "telegram_bot_token",
        "TELEGRAM_CHAT_ID": "telegram_chat_id",
        "TARGET_PHONE": "target_phone",
        "CALLMEBOT_API_KEY": "callmebot_api_key",
    }
    for env_key, cfg_key in env_map.items():
        env_val = os.environ.get(env_key)
        if env_val:
            cfg[cfg_key] = env_val

    cfg.setdefault("studio_name", "HookLab")
    return cfg


def save_config(cfg: dict):
    """Saves non-secret studio settings back to config.json."""
    secret_keys = {"telegram_bot_token", "telegram_chat_id", "callmebot_api_key", "target_phone"}
    clean_cfg = {k: v for k, v in cfg.items() if k not in secret_keys}
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(clean_cfg, f, indent=2)
