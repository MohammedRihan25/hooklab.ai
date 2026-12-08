"""
Cloudflare Tunnel Auto-Detector and Sync for Prime Pulse Clips
Launches cloudflared, captures the generated trycloudflare.com URL,
and automatically updates config.json and output/tunnel_url.txt so
the Telegram Bot and Mobile cards always point to the active public tunnel.
"""

import sys
import re
import json
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CLOUDFLARED = BASE_DIR / "cloudflared.exe"
CONFIG_PATH = BASE_DIR / "config.json"
URL_FILE = BASE_DIR / "output" / "tunnel_url.txt"

def update_config(url):
    try:
        cfg = {}
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        cfg["public_tunnel_url"] = url
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        URL_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(URL_FILE, "w", encoding="utf-8") as f:
            f.write(url.strip())
        print(f"\n=======================================================", flush=True)
        print(f"🌐 LIVE CLOUDFLARE TUNNEL DETECTED & SYNCED:", flush=True)
        print(f"👉 {url}", flush=True)
        print(f"=======================================================\n", flush=True)
    except Exception as e:
        print(f"[tunnel_launcher] Error writing config: {e}", flush=True)

def main():
    cfg = {}
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    if not cfg.get("enable_tunnel", False):
        print("[tunnel_launcher] 🔒 Cloudflare Tunnel is disabled in config.json ('enable_tunnel': false).", flush=True)
        print("[tunnel_launcher] YouTube Studio is running strictly locally at http://localhost:5050.", flush=True)
        return

    if not CLOUDFLARED.exists():
        print(f"[tunnel_launcher] Error: {CLOUDFLARED} not found!", flush=True)
        sys.exit(1)

    cmd = [str(CLOUDFLARED), "tunnel", "--url", "http://localhost:5050"]
    print(f"[tunnel_launcher] Launching Cloudflare Tunnel for http://localhost:5050...", flush=True)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )

    url_found = False
    for line in proc.stdout:
        print(line, end="", flush=True)
        if not url_found:
            match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", line)
            if match:
                tunnel_url = match.group(0)
                url_found = True
                update_config(tunnel_url)

    proc.wait()

if __name__ == "__main__":
    main()
