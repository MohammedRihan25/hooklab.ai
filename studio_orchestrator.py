"""
Prime Pulse Clips Studio - Master Unified Orchestrator
Brings ALL studio engines online under a single unified supervisor:
1. Approval Dashboard (Flask on port 5050)
2. 24/7 Channel Watchdog (Speed, Ronaldo, MrBeast, Kai Cenat, etc.)
3. 2-Way Interactive Telegram Bot Daemon (@PrimePulseClipsbot)
4. Public Cloudflare Tunnel & URL Auto-Sync
"""

import sys
import os
import re
import json
import threading
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import approval_dashboard
import channel_watchdog
import telegram_bot_daemon

CONFIG_PATH = BASE_DIR / "config.json"
CLOUDFLARED = BASE_DIR / "cloudflared.exe"
URL_FILE = BASE_DIR / "output" / "tunnel_url.txt"

def load_config():
    import config_loader
    cfg = config_loader.load_config()
    cfg.setdefault("approval_port", 5050)
    return cfg

def update_tunnel_url(url):
    try:
        cfg = load_config()
        cfg["public_tunnel_url"] = url
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        URL_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(URL_FILE, "w", encoding="utf-8") as f:
            f.write(url.strip())
        print(f"\n=======================================================", flush=True)
        print(f"🌐 PUBLIC MOBILE TUNNEL ONLINE: {url}", flush=True)
        print(f"=======================================================\n", flush=True)
    except Exception as e:
        print(f"[orchestrator] Error updating config with tunnel URL: {e}", flush=True)

def start_tunnel_worker(port=5050):
    cfg = load_config()
    if not cfg.get("enable_tunnel", False):
        print("[orchestrator] Cloudflare tunnel disabled by configuration (Local only).", flush=True)
        return

    if not CLOUDFLARED.exists():
        print("[orchestrator] cloudflared.exe not found, skipping public tunnel.", flush=True)
        return

    def run_tunnel():
        print(f"[orchestrator] 🚇 Starting Cloudflare Tunnel for port {port}...", flush=True)
        cmd = [str(CLOUDFLARED), "tunnel", "--url", f"http://localhost:{port}"]
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            for line in proc.stdout:
                match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", line)
                if match:
                    tunnel_url = match.group(0)
                    update_tunnel_url(tunnel_url)
            proc.wait()
        except Exception as e:
            print(f"[orchestrator] Tunnel error: {e}", flush=True)

    t = threading.Thread(target=run_tunnel, daemon=True)
    t.start()

def main():
    cfg = load_config()
    port = cfg.get("approval_port", 5050)

    print("\n" + "=" * 62)
    print("HOOKLAB STUDIO - OPUS-GRADE AI CLIPPING SAAS")
    print(f"   Local Dashboard:   http://localhost:{port}")
    print(f"   Pricing & Plans:   http://localhost:{port}/pricing")
    print(f"   SaaS Mode:         {cfg.get('saas_mode', True)}")
    print("=" * 62 + "\n", flush=True)

    try:
        import instagram_scheduler
        instagram_scheduler.scheduler_daemon.start()
    except Exception as e:
        print(f"[orchestrator] Warning: Could not start Instagram Scheduler: {e}", flush=True)

    if not cfg.get("saas_mode", True):
        # Personal channel daemons (disabled in pure HookLab SaaS mode)
        try:
            tg_daemon = telegram_bot_daemon.TelegramBotDaemon()
            tg_daemon.start()
        except Exception as e:
            print(f"[orchestrator] Warning: Could not start Telegram Daemon: {e}", flush=True)

        try:
            if cfg.get("enable_watchdog", False):
                channel_watchdog.watchdog_daemon.start()
        except Exception as e:
            print(f"[orchestrator] Warning: Could not start Watchdog Daemon: {e}", flush=True)

        try:
            import comment_reply_daemon
            if cfg.get("enable_auto_comment_reply", True):
                comment_reply_daemon.reply_daemon.start()
        except Exception as e:
            print(f"[orchestrator] Warning: Could not start Comment Reply Daemon: {e}", flush=True)

        try:
            import ab_title_reviver
            if cfg.get("enable_ab_title_reviver", True):
                ab_title_reviver.ab_reviver.start()
        except Exception as e:
            print(f"[orchestrator] Warning: Could not start A/B Title Reviver: {e}", flush=True)

        try:
            import algorithm_brain
            algorithm_brain.algo_daemon.start()
        except Exception as e:
            print(f"[orchestrator] Warning: Could not start Algorithm Brain Daemon: {e}", flush=True)

        try:
            import system_immune_guard
            system_immune_guard.immune_guard_daemon.start()
        except Exception as e:
            print(f"[orchestrator] Warning: Could not start Immune Guard: {e}", flush=True)

    # 8. Start Public Cloudflare Tunnel (Disabled for local-only hosting)
    if cfg.get("enable_tunnel", False):
        try:
            start_tunnel_worker(port)
        except Exception as e:
            print(f"[orchestrator] Warning: Could not start Tunnel: {e}", flush=True)
    else:
        print("[orchestrator] 🔒 Cloudflare Tunnel is DISABLED. Hosting strictly locally.", flush=True)

    print(f"[orchestrator] Starting HookLab Studio on port {port}...", flush=True)
    try:
        import waitress
        print("[orchestrator] Serving with production Waitress WSGI server", flush=True)
        waitress.serve(approval_dashboard.app, host="0.0.0.0", port=port, threads=8)
    except ImportError:
        approval_dashboard.app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

if __name__ == "__main__":
    main()
