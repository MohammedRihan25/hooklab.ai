"""
Apex Visual Studio - 1-Click Human Approval Dashboard
Dark-mode local web control room on port 5050.
Enables review of generated 9:16 vertical Shorts, click-tested title selection,
integrated web OAuth YouTube channel connection, and 1-click publishing authorization.
"""

import os
import sys
import json
import shutil
import pickle
import secrets
import threading
from pathlib import Path
from flask import Flask, request, jsonify, send_file, render_template, render_template_string, redirect, session

BASE_DIR = Path(__file__).resolve().parent
STAGED_DIR = BASE_DIR / "staged"

app = Flask(__name__, template_folder=str(BASE_DIR / "templates"))

# Import sibling modules
sys.path.insert(0, str(BASE_DIR))
import config_loader
import saas_db
import saas_billing


def _get_or_create_secret_key() -> str:
    config_loader.load_dotenv_once()
    env_key = os.environ.get("FLASK_SECRET_KEY", "").strip()
    if env_key:
        return env_key
    secret_file = BASE_DIR / "output" / ".flask_secret"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    new_key = secrets.token_hex(32)
    secret_file.write_text(new_key, encoding="utf-8")
    return new_key


app.secret_key = _get_or_create_secret_key()
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB max upload


@app.errorhandler(413)
def handle_file_too_large(e):
    return jsonify({"success": False, "error": "Uploaded file exceeds 500MB limit."}), 413


def get_current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return saas_db.get_user_by_id(uid)


def _is_safe_public_url(url: str) -> tuple[bool, str]:
    """Allows only public http/https URLs; blocks local file paths, private IPs, and DNS-to-private SSRF targets."""
    import urllib.parse
    import ipaddress
    import socket
    raw = (url or "").strip()
    if not raw:
        return False, "No URL provided."
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False, "Please provide a valid http:// or https:// video URL."
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".local") or host.endswith(".internal"):
        return False, "Private or local URLs are not allowed."

    def _is_blocked_ip(ip_obj) -> bool:
        return bool(
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        )

    try:
        ip = ipaddress.ip_address(host)
        if _is_blocked_ip(ip):
            return False, "Private IP addresses are not allowed."
        return True, "OK"
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            addr = info[4][0]
            ip_obj = ipaddress.ip_address(addr.split("%")[0])
            if _is_blocked_ip(ip_obj):
                return False, "URL resolves to a private or local network address."
    except socket.gaierror:
        return False, "Could not resolve video URL hostname."
    return True, "OK"


def _resolve_staged_file(dir_path: str, filename: str) -> Path | None:
    """Safely resolves a file inside a staged clip directory, blocking path traversal."""
    if not dir_path or not filename:
        return None
    base = Path(dir_path).resolve()
    candidate = (base / str(filename)).resolve()
    try:
        candidate.relative_to(base)
    except ValueError:
        return None
    return candidate


def _require_owner_in_saas():
    cfg = load_config()
    if cfg.get("saas_mode", True):
        u = get_current_user()
        if not u or u.get("role") != "owner":
            return jsonify({"success": False, "error": "Forbidden in SaaS mode"}), 403
    return None


def _require_saas_user():
    """Returns (user, error_response). In saas_mode, requires an authenticated user."""
    u = get_current_user()
    if load_config().get("saas_mode", True) and not u:
        return None, (jsonify({"success": False, "error": "Please sign up or log in to continue.", "login_url": "/login"}), 401)
    return u, None
import uploader
import radar
import channel_watchdog
import broll_manager
import subtitles_engine
import instagram_publisher
import instagram_scheduler
import comment_reply_daemon
import analytics_engine
import ab_title_reviver
import job_tracker
import algorithm_brain
import trend_radar
import system_immune_guard
import channel_profiles
import datetime

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube"
]

def load_config():
    import config_loader
    cfg = config_loader.load_config()
    cfg.setdefault("approval_port", 5050)
    cfg.setdefault("studio_name", "HookLab")
    return cfg

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>HookLab Studio - AI Viral Clipping & Shorts Engine</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #090d16;
      --card: #111827;
      --card-hover: #162032;
      --border: #1e293b;
      --border-accent: #00f0ff33;
      --cyan: #00f0ff;
      --yellow: #facc15;
      --emerald: #10b981;
      --rose: #f43f5e;
      --text: #f8fafc;
      --muted: #94a3b8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      background-color: var(--bg);
      color: var(--text);
      font-family: 'Plus Jakarta Sans', sans-serif;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }
    header {
      background: rgba(17, 24, 39, 0.85);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
      padding: 18px 36px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      position: sticky;
      top: 0;
      z-index: 50;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 14px;
    }
    .logo-badge {
      background: linear-gradient(135deg, #00f0ff, #3b82f6);
      width: 40px;
      height: 40px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 800;
      color: #000;
      font-size: 1.2rem;
      box-shadow: 0 0 20px rgba(0, 240, 255, 0.4);
    }
    .brand-title {
      font-size: 1.25rem;
      font-weight: 800;
      letter-spacing: -0.02em;
    }
    .brand-title span { color: var(--cyan); }
    .brand-subtitle {
      font-size: 0.78rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }
    .header-actions {
      display: flex;
      align-items: center;
      gap: 16px;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 14px;
      border-radius: 9999px;
      font-size: 0.75rem;
      font-weight: 600;
      font-family: 'JetBrains Mono', monospace;
    }
    .badge-radar {
      background: rgba(0, 240, 255, 0.1);
      color: var(--cyan);
      border: 1px solid rgba(0, 240, 255, 0.3);
    }
    .badge-connected {
      background: rgba(16, 185, 129, 0.15);
      color: var(--emerald);
      border: 1px solid rgba(16, 185, 129, 0.4);
    }
    .pulse-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: currentColor;
      box-shadow: 0 0 8px currentColor;
      animation: pulse 2s infinite;
    }
    @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
    .btn {
      padding: 10px 20px;
      border-radius: 10px;
      font-weight: 700;
      font-size: 0.88rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      transition: all 0.2s ease;
      text-decoration: none;
      border: none;
    }
    .btn-primary {
      background: linear-gradient(135deg, #00f0ff, #0284c7);
      color: #000;
      box-shadow: 0 0 16px rgba(0, 240, 255, 0.3);
    }
    .btn-primary:hover {
      box-shadow: 0 0 24px rgba(0, 240, 255, 0.6);
      transform: translateY(-1px);
    }
    .btn-connect {
      background: linear-gradient(135deg, #ef4444, #dc2626);
      color: #fff;
      box-shadow: 0 0 16px rgba(239, 68, 68, 0.4);
      animation: pulse-border 2s infinite;
    }
    @keyframes pulse-border {
      0%, 100% { box-shadow: 0 0 10px rgba(239, 68, 68, 0.4); }
      50% { box-shadow: 0 0 25px rgba(239, 68, 68, 0.8); }
    }
    .btn-publish {
      background: linear-gradient(135deg, #10b981, #059669);
      color: #fff;
      font-size: 0.95rem;
      padding: 12px 24px;
      box-shadow: 0 0 20px rgba(16, 185, 129, 0.4);
    }
    .btn-publish:hover {
      box-shadow: 0 0 30px rgba(16, 185, 129, 0.7);
      transform: translateY(-2px);
    }
    .btn-secondary {
      background: #1e293b;
      color: var(--text);
      border: 1px solid var(--border);
    }
    .btn-secondary:hover { background: #334155; }
    .btn-danger {
      background: rgba(244, 63, 94, 0.1);
      color: var(--rose);
      border: 1px solid rgba(244, 63, 94, 0.3);
    }
    .btn-danger:hover { background: rgba(244, 63, 94, 0.25); }

    .banner-alert {
      padding: 14px 36px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.9rem;
    }
    .banner-warning {
      background: linear-gradient(90deg, #1e1b4b, #2e1065);
      border-bottom: 1px solid #6366f1;
      color: #e0e7ff;
    }
    .banner-success {
      background: rgba(16, 185, 129, 0.15);
      border-bottom: 1px solid var(--emerald);
      color: var(--emerald);
      font-weight: 700;
    }

    main {
      max-width: 1400px;
      width: 100%;
      margin: 0 auto;
      padding: 36px 24px;
      flex: 1;
    }
    .section-title {
      font-size: 1.4rem;
      font-weight: 800;
      margin-bottom: 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .video-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(420px, 1fr));
      gap: 32px;
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 20px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      transition: all 0.25s ease;
      position: relative;
    }
    .card:hover {
      border-color: rgba(0, 240, 255, 0.4);
      transform: translateY(-3px);
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.5);
    }
    .video-viewport {
      background: #080c14;
      position: relative;
      width: 100%;
      height: 540px;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      padding: 10px 0;
    }
    .video-viewport video {
      height: 100%;
      aspect-ratio: 9 / 16;
      border-radius: 12px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.7);
      object-fit: contain;
    }
    .status-ribbon {
      position: absolute;
      top: 14px;
      left: 14px;
      z-index: 10;
      padding: 6px 12px;
      border-radius: 8px;
      font-size: 0.72rem;
      font-weight: 700;
      font-family: 'JetBrains Mono', monospace;
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }
    .status-pending {
      background: rgba(250, 204, 21, 0.95);
      color: #000;
      box-shadow: 0 0 15px rgba(250, 204, 21, 0.4);
    }
    .status-approved {
      background: rgba(16, 185, 129, 0.95);
      color: #fff;
      box-shadow: 0 0 15px rgba(16, 185, 129, 0.4);
    }
    .status-published {
      background: rgba(0, 240, 255, 0.95);
      color: #000;
      box-shadow: 0 0 15px rgba(0, 240, 255, 0.4);
    }
    .card-body {
      padding: 24px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      flex: 1;
    }
    .item-title {
      font-size: 1.15rem;
      font-weight: 700;
      line-height: 1.4;
    }
    .item-sub {
      font-size: 0.8rem;
      color: var(--muted);
      display: flex;
      gap: 12px;
    }
    .title-alternatives {
      background: #0d131f;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .title-alt-label {
      font-size: 0.7rem;
      color: var(--cyan);
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    .alt-pill {
      font-size: 0.82rem;
      color: var(--muted);
      cursor: pointer;
      padding: 4px 8px;
      border-radius: 6px;
      transition: background 0.15s;
    }
    .alt-pill:hover {
      background: rgba(0, 240, 255, 0.1);
      color: var(--cyan);
    }
    .card-actions {
      margin-top: auto;
      display: flex;
      flex-direction: column;
      gap: 10px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
    }
    .btn-group {
      display: flex;
      gap: 10px;
    }
    .btn-group .btn { flex: 1; justify-content: center; }
    .empty-state {
      text-align: center;
      padding: 80px 20px;
      background: var(--card);
      border: 1px dashed var(--border);
      border-radius: 24px;
    }
    .empty-state h3 { font-size: 1.4rem; margin-bottom: 8px; }
    .empty-state p { color: var(--muted); margin-bottom: 24px; }
    
    /* Toast alerts */
    #toast {
      position: fixed;
      bottom: 24px;
      right: 24px;
      background: var(--card);
      border: 1px solid var(--cyan);
      box-shadow: 0 0 25px rgba(0, 240, 255, 0.3);
      padding: 16px 24px;
      border-radius: 12px;
      font-size: 0.9rem;
      font-weight: 600;
      display: none;
      z-index: 1000;
    }

    /* Progress & ETA Card Animations */
    @keyframes gradientShimmer {
      0% { background-position: 0% 50%; }
      50% { background-position: 100% 50%; }
      100% { background-position: 0% 50%; }
    }
    @keyframes barShimmer {
      0% { transform: translateX(-100%); }
      100% { transform: translateX(250%); }
    }
    @keyframes spinSlow {
      from { transform: rotate(0deg); }
      to { transform: rotate(360deg); }
    }
    .spin-icon {
      display: inline-block;
      animation: spinSlow 3s linear infinite;
    }
    .timer-badge-glow {
      box-shadow: 0 0 25px rgba(250, 204, 21, 0.25), inset 0 0 15px rgba(250, 204, 21, 0.08);
    }
    .clip-pill-enter {
      animation: pillFadeIn 0.4s ease-out;
    }
    @keyframes pillFadeIn {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }
  </style>
  <script>
    // Autonomous Immune Guard: Global Browser Error Interceptor
    window.onerror = function(msg, url, lineNo, columnNo, error) {
      console.warn('[Immune Guard caught error]:', msg);
      try {
        fetch('/api/health/report_client_error', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: String(msg),
            source: String(url),
            lineno: lineNo,
            colno: columnNo,
            stack: error ? error.stack : ''
          })
        }).catch(() => {});
      } catch(e) {}
      return false;
    };
    window.addEventListener('unhandledrejection', function(event) {
      console.warn('[Immune Guard caught unhandled promise]:', event.reason);
      try {
        fetch('/api/health/report_client_error', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: String(event.reason),
            source: 'Unhandled Promise Rejection'
          })
        }).catch(() => {});
      } catch(e) {}
    });
  </script>
</head>
<body>
  <header>
    <div class="brand">
      <div class="logo-badge">▲</div>
      <div>
        <div class="brand-title">HOOKLAB <span>STUDIO</span></div>
        <div class="brand-subtitle">{{ active_profile.label }} • {{ active_profile.edit_style }}</div>
      </div>
    </div>
    <div style="display: flex; gap: 8px; align-items: center; background: #0b1120; border: 1px solid #334155; border-radius: 12px; padding: 4px;">
      {% for cp in channel_profiles_list %}
        <a href="/?channel={{ cp.id }}" class="btn" style="padding: 7px 14px; font-size: 0.8rem; border-radius: 8px; text-decoration: none; font-weight: 800; {% if cp.id == active_channel %}background: linear-gradient(135deg, #00f0ff, #3b82f6); color: #000;{% else %}background: transparent; color: #94a3b8;{% endif %}">
          {{ cp.label }}
        </a>
      {% endfor %}
    </div>
    <div class="header-actions">
      <div class="badge badge-radar">
        <span class="pulse-dot"></span>
        RADAR ACTIVE • 9:16 ENGINE
      </div>

      {% if is_connected %}
        <div class="badge badge-connected">
          <span class="pulse-dot"></span>
          ● YOUTUBE CONNECTED ({{ active_profile.short_label|upper }})
        </div>
      {% else %}
        <a href="/connect_youtube?channel={{ active_channel }}" class="btn btn-connect">
          🔑 CONNECT {{ active_profile.short_label|upper }} YOUTUBE
        </a>
      {% endif %}

      {% if is_ig_connected %}
        <div class="badge" style="background: rgba(193, 53, 132, 0.2); color: #e1306c; border: 1px solid rgba(193, 53, 132, 0.5); cursor: pointer;" onclick="openInstagramModal()" title="Click to manage Instagram session">
          <span class="pulse-dot" style="background: #e1306c; box-shadow: 0 0 8px #e1306c;"></span>
          ● INSTAGRAM: @{{ ig_username }}
        </div>
      {% else %}
        <button class="btn" onclick="openInstagramModal()" style="background: linear-gradient(135deg, #833ab4, #fd1d1d, #fcb045); color: #fff; font-size: 0.82rem; padding: 8px 16px; border: none; cursor: pointer; box-shadow: 0 0 14px rgba(253, 29, 29, 0.4);">
          📷 CONNECT INSTAGRAM
        </button>
      {% endif %}

      <div class="badge" style="background: rgba(37, 211, 102, 0.15); color: #25D366; border: 1px solid rgba(37, 211, 102, 0.35);">
        <span>📲</span> WHATSAPP: +91 8317487020
      </div>

      <div class="badge" id="immuneBadge" style="background: rgba(16, 185, 129, 0.15); color: #10b981; border: 1px solid #10b981; font-weight: 700;">
        <span class="pulse-dot" style="background: #10b981; box-shadow: 0 0 8px #10b981;"></span>
        🛡️ IMMUNE GUARD: ACTIVE
      </div>

      <button class="btn btn-primary" onclick="triggerNewGeneration()">
        ⚡ GENERATE NEXT VIDEO
      </button>
    </div>
  </header>

  {% if request.args.get('connected') %}
    <div class="banner-alert banner-success">
      <span>🎉 <strong>SUCCESS!</strong> Your YouTube channel is officially authorized and linked. You can now click <strong>[🚀 1-CLICK UPLOAD TO YOUTUBE NOW]</strong> on any video below!</span>
    </div>
  {% elif not is_connected %}
    <div class="banner-alert banner-warning">
      <div>
        ⚡ <strong>Link Your Channel:</strong> Click the button to authorize your YouTube account so approved videos upload automatically.
      </div>
      <a href="/connect_youtube?channel={{ active_channel }}" class="btn" style="background: #6366f1; color: #fff; padding: 6px 18px; font-size: 0.82rem;">
        Click Here to Connect {{ active_profile.short_label }} Channel ▸
      </a>
    </div>
  {% endif %}

  <!-- Viral Clipping Control Station -->
  <div style="background: rgba(17, 24, 39, 0.95); border-bottom: 1px solid var(--border); padding: 18px 36px; display: flex; gap: 14px; align-items: center; flex-wrap: wrap;">
    <div style="font-weight: 800; color: var(--cyan); font-size: 0.95rem; white-space: nowrap; display: flex; align-items: center; gap: 8px;">
      <span>✂️</span> VIRAL CLIPPER:
    </div>
    <input type="text" id="clipUrl" placeholder="Paste any YouTube URL (Speed, Ronaldo, MrBeast, Kai Cenat...)" style="flex: 1; min-width: 320px; background: #090d16; border: 1px solid #334155; border-radius: 10px; padding: 12px 18px; color: #fff; font-size: 0.9rem; font-family: inherit;">
    <input type="text" id="clipStart" placeholder="Start (e.g. 00:01:15)" value="00:01:00" style="width: 150px; background: #090d16; border: 1px solid #334155; border-radius: 10px; padding: 12px 14px; color: #fff; font-size: 0.88rem; font-family: 'JetBrains Mono', monospace; text-align: center;">
    <button class="btn btn-primary" id="clipBtn" onclick="submitClip()" style="white-space: nowrap; padding: 12px 22px;">
      ⚡ SLICE 1 SHORT
    </button>
    <button class="btn" id="batchBtn" onclick="submitBatchClip()" style="background: linear-gradient(135deg, #f59e0b, #d97706); color: #000; font-weight: 800; white-space: nowrap; padding: 12px 24px; box-shadow: 0 0 16px rgba(245, 158, 11, 0.4);">
      🔥 BATCH-CLIP 10+ SHORTS (3/DAY SCHEDULE)
    </button>
  </div>

  <!-- High-Retention Viral Upgrades Control Bar -->
  <div style="background: rgba(15, 23, 42, 0.98); border-bottom: 1px solid #334155; padding: 14px 36px; display: flex; gap: 24px; align-items: center; flex-wrap: wrap; justify-content: space-between;">
    <div style="display: flex; gap: 18px; align-items: center; flex-wrap: wrap;">
      <span style="font-size: 0.85rem; font-weight: 800; color: #facc15; letter-spacing: 0.05em; display: flex; align-items: center; gap: 6px;">
        ⚡ VIRAL UPGRADES ENGINE:
      </span>

      <!-- Split Screen Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="splitScreenToggle" {% if config.get('enable_split_screen') %}checked{% endif %} onchange="toggleConfig('enable_split_screen', this.checked)">
        <span>🎮 50/50 Split-Screen</span>
      </label>

      <!-- B-Roll Selector -->
      <select id="brollSelect" onchange="toggleConfig('default_broll', this.value)" style="background: #1e293b; border: 1px solid #00f0ff; border-radius: 8px; padding: 8px 12px; color: #00f0ff; font-size: 0.82rem; font-weight: 700; cursor: pointer;">
        <option value="auto_rotate" {% if config.get('default_broll', 'auto_rotate') == 'auto_rotate' %}selected{% endif %}>🔄 B-Roll: Auto-Rotate (Subway + GTA Ramp)</option>
        <option value="subway" {% if config.get('default_broll') == 'subway' %}selected{% endif %}>🛹 B-Roll: Subway Surfers Only</option>
        <option value="gta" {% if config.get('default_broll') == 'gta' %}selected{% endif %}>🚗 B-Roll: GTA V Mega Ramp Only</option>
      </select>

      <!-- Subtitle Personality Style Selector -->
      <select id="subtitlePresetSelect" onchange="toggleConfig('subtitle_preset', this.value)" style="background: #1e293b; border: 1px solid #facc15; border-radius: 8px; padding: 8px 12px; color: #facc15; font-size: 0.82rem; font-weight: 700; cursor: pointer;">
        <option value="opus_hormozi" {% if config.get('subtitle_preset', 'opus_hormozi') == 'opus_hormozi' %}selected{% endif %}>🔥 Style: Opus Hormozi Pro (Green/Yellow Pop)</option>
        <option value="organic_handwritten" {% if config.get('subtitle_preset') == 'organic_handwritten' %}selected{% endif %}>✍️ Style: Organic Handwritten (Natural)</option>
        <option value="neon_kinetic" {% if config.get('subtitle_preset') == 'neon_kinetic' %}selected{% endif %}>⚡ Style: Neon Kinetic Pop (MrBeast)</option>
        <option value="streamer_chaos" {% if config.get('subtitle_preset') == 'streamer_chaos' %}selected{% endif %}>🎮 Style: Streamer / Discord Chaos</option>
        <option value="minimalist_glow" {% if config.get('subtitle_preset') == 'minimalist_glow' %}selected{% endif %}>📰 Style: Sleek Minimalist Glow</option>
      </select>

      <!-- Reaction SFX Subtitles Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600; color: #38bdf8;">
        <input type="checkbox" id="sfxSubtitlesToggle" {% if config.get('enable_sfx_subtitles', True) %}checked{% endif %} onchange="toggleConfig('enable_sfx_subtitles', this.checked)">
        <span>💬 Reaction SFX Tags ([💀 WHEEZING])</span>
      </label>

      <!-- Audio Energy Text Shake Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="textShakeToggle" {% if config.get('enable_text_shake', True) %}checked{% endif %} onchange="toggleConfig('enable_text_shake', this.checked)">
        <span>📳 Audio Peak Text Shake</span>
      </label>

      <!-- 3-Second Scroll-Stopper Hook Banner Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600; color: #facc15;">
        <input type="checkbox" id="hookBannerToggle" {% if config.get('enable_hook_banner', True) %}checked{% endif %} onchange="toggleConfig('enable_hook_banner', this.checked)">
        <span>🪝 3s Viral Hook Banners</span>
      </label>

      <!-- Brand Watermark Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="watermarkToggle" {% if config.get('enable_watermark', True) %}checked{% endif %} onchange="toggleConfig('enable_watermark', this.checked)">
        <span>🛡️ @prime.pulse.clips Watermark</span>
      </label>

      <!-- Audio Hype Peak Detector Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="hypeDetectorToggle" {% if config.get('enable_hype_detector', True) %}checked{% endif %} onchange="toggleConfig('enable_hype_detector', this.checked)">
        <span>⚡ Audio Energy Hype Detector</span>
      </label>

      <!-- Kinetic Captions Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="captionsToggle" {% if config.get('enable_kinetic_captions') %}checked{% endif %} onchange="toggleConfig('enable_kinetic_captions', this.checked)">
        <span>🔤 72pt Kinetic Captions</span>
      </label>

      <!-- Dynamic BGM & SFX Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="audioBoostToggle" {% if config.get('enable_audio_boost') %}checked{% endif %} onchange="toggleConfig('enable_audio_boost', this.checked)">
        <span>🎵 Ducked Phonk Beat & Hook SFX</span>
      </label>

      <!-- Instagram Reels Auto-Post Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #c13584; font-size: 0.82rem; font-weight: 600; color: #f472b6;">
        <input type="checkbox" id="igAutoToggle" {% if config.get('enable_instagram_autopost', True) %}checked{% endif %} onchange="toggleConfig('enable_instagram_autopost', this.checked)">
        <span>📸 Auto-Post to Instagram Reels</span>
      </label>

      <!-- 24/7 Watchdog Toggle & Status -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="watchdogToggle" {% if watchdog_status and watchdog_status.get('running') %}checked{% endif %} onchange="toggleWatchdog(this.checked)">
        <span>🛰️ 24/7 Watchdog (11 Creators)</span>
      </label>

      <!-- Continuous Auto-Generation Fallback Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #10b981; font-size: 0.82rem; font-weight: 700; color: #10b981;">
        <input type="checkbox" id="continuousToggle" {% if config.get('enable_continuous_generation', True) %}checked{% endif %} onchange="toggleConfig('enable_continuous_generation', this.checked)">
        <span>🔄 Continuous Engine (Auto-Replenish)</span>
      </label>

      <!-- 24/7 Auto-Comment Reply Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #38bdf8; font-size: 0.82rem; font-weight: 700; color: #38bdf8;">
        <input type="checkbox" id="autoReplyToggle" {% if config.get('enable_auto_comment_reply', True) %}checked{% endif %} onchange="toggleConfig('enable_auto_comment_reply', this.checked)">
        <span>💬 24/7 Auto-Comment Reply (YT & Reels)</span>
      </label>

      <!-- A/B Title Reviver Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #facc15; font-size: 0.82rem; font-weight: 700; color: #facc15;">
        <input type="checkbox" id="abReviverToggle" {% if config.get('enable_ab_title_reviver', True) %}checked{% endif %} onchange="toggleConfig('enable_ab_title_reviver', this.checked)">
        <span>🎯 A/B Title Reviver</span>
      </label>

      <!-- Monetization Profanity Censor Shield Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #10b981; font-size: 0.82rem; font-weight: 700; color: #10b981;">
        <input type="checkbox" id="censorToggle" {% if config.get('enable_profanity_censor', True) %}checked{% endif %} onchange="toggleConfig('enable_profanity_censor', this.checked)">
        <span>🛡️ 7s Monetization Beep Shield</span>
      </label>

      <!-- Narrative AI Voice Hook Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #a855f7; font-size: 0.82rem; font-weight: 700; color: #c084fc;">
        <input type="checkbox" id="voiceHookToggle" {% if config.get('enable_voice_hook', False) %}checked{% endif %} onchange="toggleConfig('enable_voice_hook', this.checked)">
        <span>🎙️ 2s AI Narrator Intro</span>
      </label>
    </div>

    <div style="display: flex; gap: 10px; align-items: center;">
      <span id="replyBadge" style="font-size: 0.76rem; font-weight: 700; padding: 4px 10px; border-radius: 6px; background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid #38bdf8;">
        💬 REPLIED: {{ reply_status.total_replies_all or 0 }} COMMENTS
      </span>
      <button class="btn btn-secondary" onclick="checkCommentsNow()" style="padding: 7px 14px; font-size: 0.78rem; border-color: #38bdf8; color: #38bdf8;">
        💬 Check & Reply Now
      </button>
      <span id="watchdogBadge" style="font-size: 0.76rem; font-weight: 700; padding: 4px 10px; border-radius: 6px; background: {% if watchdog_status and watchdog_status.get('running') %}rgba(16, 185, 129, 0.2){% else %}rgba(244, 63, 94, 0.2){% endif %}; color: {% if watchdog_status and watchdog_status.get('running') %}#10b981{% else %}#f43f5e{% endif %}; border: 1px solid currentColor;">
        ● WATCHDOG: {% if watchdog_status and watchdog_status.get('running') %}ACTIVE (15m interval){% else %}PAUSED{% endif %}
      </span>
      <button class="btn btn-secondary" onclick="checkCreatorsNow()" style="padding: 7px 14px; font-size: 0.78rem;">
        🔍 Scan Creators Now
      </button>
    </div>
  </div>

  <!-- Live Batch & Single Job Progress & Dynamic ETA Countdown HUD -->
  <div id="jobProgressCard" style="display: {% if current_job and current_job.is_running %}block{% else %}none{% endif %}; margin: 24px 36px 12px 36px; background: linear-gradient(135deg, rgba(15, 23, 42, 0.98), rgba(10, 15, 28, 0.98)); border: 1px solid #00f0ff; border-radius: 16px; box-shadow: 0 0 35px rgba(0, 240, 255, 0.22), inset 0 0 20px rgba(0, 240, 255, 0.05); padding: 24px 28px; position: relative; overflow: hidden;">
    <!-- Ambient Top Glowing Line -->
    <div style="position: absolute; top: 0; left: 0; right: 0; height: 3px; background: linear-gradient(90deg, #00f0ff, #facc15, #10b981, #00f0ff); background-size: 200% 100%; animation: gradientShimmer 3s linear infinite;"></div>

    <!-- Header Row: Title, Stage Badge, Clip Count -->
    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 14px; margin-bottom: 20px;">
      <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;">
        <span class="pulse-dot" style="background: #00f0ff; box-shadow: 0 0 12px #00f0ff; width: 10px; height: 10px;"></span>
        <span style="font-weight: 800; color: #00f0ff; font-size: 0.92rem; letter-spacing: 0.06em; text-transform: uppercase;">
          ⚡ STUDIO ACTIVE GENERATOR:
        </span>
        <span id="jobSourceTitle" style="font-weight: 700; color: #fff; font-size: 0.98rem; max-width: 500px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
          {{ current_job.source_title or 'Autonomous Viral Video Synthesizer' }}
        </span>
      </div>

      <div style="display: flex; gap: 10px; align-items: center;">
        <span id="jobClipBadge" style="background: rgba(250, 204, 21, 0.15); border: 1px solid #facc15; color: #facc15; font-size: 0.82rem; font-weight: 800; padding: 5px 14px; border-radius: 9999px; font-family: 'JetBrains Mono', monospace;">
          ⚡ CLIP <span id="currentClipNum">{{ current_job.current_clip or 1 }}</span> OF <span id="totalClipNum">{{ current_job.total_clips or 10 }}</span>
        </span>
        <span id="jobTypeBadge" style="background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; color: #10b981; font-size: 0.78rem; font-weight: 700; padding: 5px 12px; border-radius: 8px;">
          BATCH 3/DAY
        </span>
      </div>
    </div>

    <!-- Big Timer & ETA Metrics Grid (Elapsed, Remaining, Velocity) -->
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px; margin-bottom: 20px;">
      <!-- Box 1: Live Elapsed Time -->
      <div style="background: rgba(13, 19, 33, 0.85); border: 1px solid #1e293b; border-radius: 12px; padding: 14px 18px;">
        <div style="font-size: 0.72rem; font-weight: 700; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
          <span>⏱️</span> TIME ELAPSED (RUNNING)
        </div>
        <div id="elapsedClock" style="font-family: 'JetBrains Mono', monospace; font-size: 1.85rem; font-weight: 900; color: #38bdf8; text-shadow: 0 0 15px rgba(56, 189, 248, 0.4);">
          00:00
        </div>
        <div style="font-size: 0.74rem; color: #64748b; margin-top: 4px;">Live second-by-second tracker</div>
      </div>

      <!-- Box 2: Estimated Time Remaining (ETA Countdown) -->
      <div class="timer-badge-glow" style="background: rgba(13, 19, 33, 0.85); border: 1px solid rgba(250, 204, 21, 0.4); border-radius: 12px; padding: 14px 18px;">
        <div style="font-size: 0.72rem; font-weight: 700; color: #facc15; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
          <span>⏳</span> TIME REMAINING (ESTIMATED)
        </div>
        <div id="remainingClock" style="font-family: 'JetBrains Mono', monospace; font-size: 1.85rem; font-weight: 900; color: #facc15; text-shadow: 0 0 18px rgba(250, 204, 21, 0.4);">
          ~{{ current_job.eta_display or '--:--' }}
        </div>
        <div id="etaClockFinish" style="font-size: 0.74rem; color: #cbd5e1; margin-top: 4px; font-weight: 600;">
          Finishing at: ~{{ current_job.eta_clock or '--:--' }}
        </div>
      </div>

      <!-- Box 3: Rendering Velocity -->
      <div style="background: rgba(13, 19, 33, 0.85); border: 1px solid #1e293b; border-radius: 12px; padding: 14px 18px;">
        <div style="font-size: 0.72rem; font-weight: 700; color: #10b981; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
          <span>🚀</span> RENDERING VELOCITY
        </div>
        <div id="velocityClock" style="font-family: 'JetBrains Mono', monospace; font-size: 1.85rem; font-weight: 900; color: #10b981; text-shadow: 0 0 15px rgba(16, 185, 129, 0.4);">
          ~32s <span style="font-size: 0.95rem; font-weight: 600; color: #94a3b8;">/ short</span>
        </div>
        <div style="font-size: 0.74rem; color: #64748b; margin-top: 4px;">Faster-Whisper + FFmpeg Split Engine</div>
      </div>
    </div>

    <!-- Current Step Description -->
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; font-size: 0.88rem;">
      <div style="font-weight: 700; color: #f1f5f9; display: flex; align-items: center; gap: 8px;">
        <span class="spin-icon">⚙️</span>
        <span id="currentStageText">{{ current_job.stage_label or 'Synthesizing 9:16 Shorts...' }}</span>
      </div>
      <div id="progressPctText" style="font-family: 'JetBrains Mono', monospace; font-weight: 900; color: #00f0ff; font-size: 1.05rem;">
        {{ current_job.progress_pct or 2 }}%
      </div>
    </div>

    <!-- Glowing Progress Bar with Shimmer -->
    <div style="background: #090d16; border: 1px solid #334155; border-radius: 9999px; height: 18px; padding: 3px; position: relative; overflow: hidden; margin-bottom: 16px;">
      <div id="progressBarFill" style="background: linear-gradient(90deg, #00f0ff 0%, #38bdf8 40%, #facc15 80%, #10b981 100%); height: 100%; width: {{ current_job.progress_pct or 2 }}%; border-radius: 9999px; transition: width 0.5s ease-in-out; box-shadow: 0 0 14px rgba(0, 240, 255, 0.6); position: relative;">
        <div style="position: absolute; top: 0; left: 0; bottom: 0; right: 0; background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.4) 50%, rgba(255,255,255,0) 100%); animation: barShimmer 1.8s infinite;"></div>
      </div>
    </div>

    <!-- Sub-step detail -->
    <div style="display: flex; justify-content: space-between; align-items: center; font-size: 0.78rem; color: #94a3b8; border-bottom: 1px solid #1e293b; padding-bottom: 14px; margin-bottom: 14px;">
      <div>
        <span style="color: #64748b;">Sub-step:</span> <span id="currentSubStep" style="color: #cbd5e1; font-weight: 600;">{{ current_job.sub_step or 'Analyzing video stream' }}</span>
      </div>
      <div>
        <span style="color: #64748b;">Zero Black Bars • 72pt Kinetic Captions • Ducked Phonk Beat</span>
      </div>
    </div>

    <!-- Live Completed Shorts Pill Container -->
    <div>
      <div style="font-size: 0.75rem; font-weight: 700; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 8px;">
        ✅ COMPLETED SHORTS IN THIS BATCH (READY IN STAGING):
      </div>
      <div id="completedClipsList" style="display: flex; gap: 8px; flex-wrap: wrap;">
        {% if current_job.completed_clips %}
          {% for c in current_job.completed_clips %}
            <div class="clip-pill-enter" style="background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; border-radius: 8px; padding: 6px 12px; font-size: 0.78rem; color: #10b981; font-weight: 600;">
              ✓ Clip {{ c.clip_num }}: {{ c.title[:32] }}... <span style="color: #6ee7b7;">({{ c.slot }})</span>
            </div>
          {% endfor %}
        {% else %}
          <div id="noCompletedYet" style="font-size: 0.76rem; color: #64748b; font-style: italic;">
            First clip rendering... will appear here immediately upon completion.
          </div>
        {% endif %}
      </div>
    </div>
  </div>

  <!-- Live Channel Performance, A/B Reviver & B-Roll Leaderboard Card -->
  <div style="margin: 0 36px 20px 36px; background: rgba(15, 23, 42, 0.95); border: 1px solid #1e293b; border-radius: 16px; padding: 18px 24px;">
    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 14px;">
      <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
        <span style="font-size: 1.1rem;">📊</span>
        <span style="font-weight: 800; color: #fff; font-size: 0.92rem; letter-spacing: 0.04em; text-transform: uppercase;">
          STUDIO ANALYTICS & ALGORITHM ENGINE
        </span>
        <span style="font-size: 0.72rem; padding: 3px 10px; border-radius: 9999px; background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; color: #10b981; font-weight: 700;">
          🛡️ {{ analytics.monetization_safety or '100% AD-FRIENDLY' }}
        </span>
      </div>
      <div style="display: flex; gap: 10px; align-items: center;">
        <span style="font-size: 0.78rem; font-weight: 700; color: #facc15;">
          🎯 A/B TITLE ROTATIONS: {{ analytics.ab_rotations_count or 0 }}
        </span>
        <button class="btn btn-secondary" onclick="triggerABCheck()" style="padding: 5px 12px; font-size: 0.74rem; border-color: #facc15; color: #facc15;">
          🎯 Check & Rotate Titles Now
        </button>
      </div>
    </div>

    <!-- Metrics Grid -->
    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px;">
      <!-- Card 1: Live YouTube Channel -->
      <div style="background: rgba(13, 19, 33, 0.9); border: 1px solid rgba(239, 68, 68, 0.4); border-radius: 12px; padding: 14px 18px; box-shadow: 0 4px 20px rgba(239, 68, 68, 0.08);">
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <span style="font-size: 0.72rem; color: #f87171; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;">▶️ YOUTUBE CHANNEL</span>
          <span style="font-size: 0.65rem; padding: 2px 6px; border-radius: 9999px; background: rgba(16, 185, 129, 0.2); color: #34d399; font-weight: 700;">● LIVE</span>
        </div>
        <div style="font-size: 1.6rem; font-weight: 900; color: #ef4444; margin-top: 4px;">{{ analytics.youtube_subscribers or '1' }} Subs</div>
        <div style="font-size: 0.74rem; color: #cbd5e1; margin-top: 2px;">{{ analytics.youtube_views or 6 }} Views • {{ analytics.youtube_video_count or 2 }} Videos</div>
        <div style="font-size: 0.68rem; color: #94a3b8; margin-top: 4px;">{{ analytics.youtube_channel_name }} ({{ analytics.youtube_handle or '@primepulseclips01' }})</div>
      </div>

      <!-- Card 2: Live Instagram Reels & Reach -->
      <div style="background: rgba(13, 19, 33, 0.9); border: 1px solid rgba(193, 53, 132, 0.4); border-radius: 12px; padding: 14px 18px; box-shadow: 0 4px 20px rgba(193, 53, 132, 0.08);">
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <span style="font-size: 0.72rem; color: #f472b6; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;">📸 INSTAGRAM REELS</span>
          <span style="font-size: 0.65rem; padding: 2px 6px; border-radius: 9999px; background: rgba(193, 53, 132, 0.2); color: #f472b6; font-weight: 700;">● CONNECTED</span>
        </div>
        <div style="font-size: 1.6rem; font-weight: 900; color: #e1306c; margin-top: 4px;">{{ analytics.instagram_plays_total or 0 }} Plays</div>
        <div style="font-size: 0.74rem; color: #cbd5e1; margin-top: 2px;">{{ analytics.instagram_followers }} Followers • {{ analytics.instagram_media_count }} Posts</div>
        <div style="font-size: 0.68rem; color: #f472b6; margin-top: 4px;">@{{ analytics.instagram_username }} ({{ analytics.instagram_published_count or 0 }} Live • {{ analytics.instagram_scheduled_count or 0 }} Queued)</div>
      </div>

      <!-- Card 3: Active Review Queue -->
      <div style="background: rgba(13, 19, 33, 0.9); border: 1px solid rgba(0, 240, 255, 0.3); border-radius: 12px; padding: 14px 18px;">
        <div style="font-size: 0.72rem; color: #38bdf8; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;">⚡ ACTIVE QUEUE</div>
        <div style="font-size: 1.6rem; font-weight: 900; color: #00f0ff; margin-top: 4px;">{{ total_queue_count }} Staged</div>
        <div style="font-size: 0.74rem; color: #cbd5e1; margin-top: 2px;">Unreleased • Ready for review</div>
        <div style="font-size: 0.68rem; color: #94a3b8; margin-top: 4px;">{{ total_vault_count }} Archived in Vault below</div>
      </div>

      <!-- Card 4: Strict Calendar Pacing & Rebalance -->
      <div style="background: rgba(13, 19, 33, 0.9); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 12px; padding: 14px 18px;">
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <span style="font-size: 0.72rem; color: #34d399; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;">📅 CALENDAR PACING</span>
          <span style="font-size: 0.65rem; padding: 2px 6px; border-radius: 9999px; background: rgba(16, 185, 129, 0.2); color: #34d399; font-weight: 700;">MAX 3/DAY</span>
        </div>
        <div style="font-size: 1.05rem; font-weight: 800; color: #10b981; margin-top: 6px;">12:00 • 16:30 • 20:30 IST</div>
        <div style="font-size: 0.72rem; color: #94a3b8; margin-top: 4px;">Anti-Spam Algorithm Shield Active</div>
        <button onclick="rebalanceCalendarNow()" style="margin-top: 8px; width: 100%; padding: 4px 8px; font-size: 0.70rem; background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; color: #34d399; border-radius: 6px; cursor: pointer; font-weight: 700;">
          🔄 Rebalance Slots
        </button>
      </div>

      <!-- Card 5: AI Brain & Community Replies -->
      <div style="background: rgba(13, 19, 33, 0.9); border: 1px solid rgba(168, 85, 247, 0.3); border-radius: 12px; padding: 14px 18px;">
        <div style="font-size: 0.72rem; color: #c084fc; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;">🧬 ALGORITHM BRAIN</div>
        <div style="font-size: 1.6rem; font-weight: 900; color: #a855f7; margin-top: 4px;">Gen {{ algo_brain.generation or 6 }}</div>
        <div style="font-size: 0.74rem; color: #cbd5e1; margin-top: 2px;">{{ analytics.ab_rotations_count or 0 }} A/B Titles • {{ analytics.total_comments_replied or 0 }} Replies</div>
        <div style="font-size: 0.68rem; color: #e9d5ff; margin-top: 4px;">🛹 Subway: {{ analytics.broll_leaderboard.subway_surfers.count }} | 🚗 GTA: {{ analytics.broll_leaderboard.gta_ramp.count }}</div>
      </div>
    </div>

    <!-- AI Algorithm Brain & Post-Upload Reinforcement HUD -->
    <div style="margin-top: 18px; padding-top: 16px; border-top: 1px solid #1e293b;">
      <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 12px;">
        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
          <span style="font-size: 1.2rem;">🧠</span>
          <span style="font-weight: 800; color: #a855f7; font-size: 0.92rem; letter-spacing: 0.04em; text-transform: uppercase;">
            ALGORITHM BRAIN (POST-UPLOAD REINFORCEMENT & SELF-LEARNING)
          </span>
          <span style="font-size: 0.72rem; padding: 3px 10px; border-radius: 9999px; background: rgba(168, 85, 247, 0.15); border: 1px solid #a855f7; color: #c084fc; font-weight: 800;">
            🧬 GEN {{ algo_brain.generation or 2 }} EVOLVED
          </span>
          <span style="font-size: 0.72rem; padding: 3px 10px; border-radius: 9999px; background: rgba(56, 189, 248, 0.15); border: 1px solid #38bdf8; color: #38bdf8; font-weight: 700;">
            📊 {{ algo_brain.total_videos_analyzed or 18 }} CLIPS PROFILED
          </span>
        </div>
        <button class="btn btn-secondary" onclick="triggerLearningNow()" style="padding: 6px 14px; font-size: 0.76rem; border-color: #a855f7; color: #c084fc; background: rgba(168, 85, 247, 0.1);">
          🧠 Re-Analyze Performance Data Now
        </button>
      </div>

      <!-- Winning Weights & Recipe -->
      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-bottom: 14px;">
        <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid rgba(168, 85, 247, 0.3); border-radius: 10px; padding: 10px 14px;">
          <div style="font-size: 0.68rem; color: #a855f7; font-weight: 800; text-transform: uppercase;">WINNING HOOK FORMULA</div>
          <div style="font-size: 1.05rem; font-weight: 800; color: #fff; margin-top: 3px;">
            {{ algo_recipe.recommended_hook_type.replace('_', ' ').title() }}
          </div>
          <div style="font-size: 0.72rem; color: #c084fc; font-weight: 600;">Multiplier: x{{ algo_recipe.hook_multiplier }} traction</div>
        </div>

        <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid rgba(250, 204, 21, 0.3); border-radius: 10px; padding: 10px 14px;">
          <div style="font-size: 0.68rem; color: #facc15; font-weight: 800; text-transform: uppercase;">RETENTION SWEET SPOT</div>
          <div style="font-size: 1.05rem; font-weight: 800; color: #fff; margin-top: 3px;">
            {{ algo_recipe.ideal_clip_duration }}s Optimal
          </div>
          <div style="font-size: 0.72rem; color: #fde047;">Range: {{ algo_recipe.duration_range[0] }}s - {{ algo_recipe.duration_range[1] }}s completion</div>
        </div>

        <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid rgba(0, 240, 255, 0.3); border-radius: 10px; padding: 10px 14px;">
          <div style="font-size: 0.68rem; color: #00f0ff; font-weight: 800; text-transform: uppercase;">PEAK B-ROLL FORMAT</div>
          <div style="font-size: 1.05rem; font-weight: 800; color: #fff; margin-top: 3px;">
            {{ algo_recipe.recommended_broll.replace('_', ' ').upper() }}
          </div>
          <div style="font-size: 0.72rem; color: #38bdf8;">+24% watch time vs static</div>
        </div>

        <div style="background: rgba(15, 23, 42, 0.7); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 10px; padding: 10px 14px;">
          <div style="font-size: 0.68rem; color: #10b981; font-weight: 800; text-transform: uppercase;">SUBTITLE ALGORITHM FIT</div>
          <div style="font-size: 1.05rem; font-weight: 800; color: #fff; margin-top: 3px;">
            {{ algo_recipe.recommended_subtitle_style.replace('_', ' ').title() }}
          </div>
          <div style="font-size: 0.72rem; color: #6ee7b7;">Dynamic audio-synced highlight</div>
        </div>
      </div>

      <!-- Learned Rules & Insights -->
      <div style="background: rgba(10, 15, 28, 0.75); border: 1px solid #1e293b; border-radius: 10px; padding: 12px 16px;">
        <div style="font-size: 0.72rem; color: #94a3b8; font-weight: 800; text-transform: uppercase; margin-bottom: 6px;">
          💡 ALGORITHMIC LEARNINGS (FEEDBACK TO NEXT GENERATIONS):
        </div>
        <div style="display: flex; flex-direction: column; gap: 6px;">
          {% for insight in algo_brain.top_insights %}
            <div style="font-size: 0.80rem; color: #e2e8f0; display: flex; align-items: flex-start; gap: 8px;">
              <span style="color: #a855f7;">▸</span>
              <span>{{ insight }}</span>
            </div>
          {% endfor %}
        </div>
      </div>
    </div>

    <!-- Live Viral Trend Radar -->
    <div style="margin-top: 20px; padding-top: 18px; border-top: 1px solid #1e293b;">
      <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 14px;">
        <div style="display: flex; align-items: center; gap: 10px;">
          <span style="font-size: 1.2rem;">🔥</span>
          <span style="font-weight: 800; color: #f97316; font-size: 0.92rem; letter-spacing: 0.04em; text-transform: uppercase;">
            REAL-TIME VIRAL TREND RADAR (BREAKOUT SPIKES)
          </span>
          <span style="font-size: 0.72rem; padding: 3px 10px; border-radius: 9999px; background: rgba(249, 115, 22, 0.15); border: 1px solid #f97316; color: #fb923c; font-weight: 700;">
            LIVE RADAR
          </span>
        </div>
        <button class="btn btn-secondary" onclick="triggerRefreshTrends()" style="padding: 6px 14px; font-size: 0.76rem; border-color: #f97316; color: #fb923c; background: rgba(249, 115, 22, 0.1);">
          🔄 Scan Live Trends Now
        </button>
      </div>

      <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px;">
        {% for trend in live_trends %}
          <div style="background: rgba(15, 23, 42, 0.85); border: 1px solid #334155; border-radius: 12px; padding: 14px 16px; display: flex; flex-direction: column; justify-content: space-between; position: relative;">
            <div>
              <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                <span style="font-size: 0.72rem; font-weight: 800; color: #38bdf8; background: rgba(56, 189, 248, 0.15); padding: 3px 8px; border-radius: 6px;">
                  {{ trend.creator }}
                </span>
                <span style="font-size: 0.72rem; font-weight: 800; color: #f97316; background: rgba(249, 115, 22, 0.15); padding: 3px 8px; border-radius: 6px; border: 1px solid #f97316;">
                  🔥 {{ trend.virality_score }}/100 VTS
                </span>
              </div>
              <div style="font-weight: 700; color: #fff; font-size: 0.88rem; line-height: 1.35; margin-bottom: 8px;">
                {{ trend.title }}
              </div>
              <div style="font-size: 0.75rem; color: #94a3b8; margin-bottom: 10px; background: rgba(0,0,0,0.3); padding: 8px 10px; border-radius: 8px; border-left: 2px solid #a855f7;">
                <strong style="color: #c084fc;">🪝 Hook:</strong> "{{ trend.hook_text }}"
              </div>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 10px; padding-top: 10px; border-top: 1px solid #1e293b;">
              <span style="font-size: 0.72rem; color: #64748b; font-family: 'JetBrains Mono', monospace;">
                ⚡ {{ trend.views_per_hour|default(75000) }} v/hr
              </span>
              <button class="btn btn-primary" data-url="{{ trend.source_url }}" onclick="sliceTrendDirectly(this.getAttribute('data-url'))" style="padding: 6px 12px; font-size: 0.74rem; background: linear-gradient(135deg, #f97316, #ea580c); border: none; cursor: pointer;">
                ⚡ Slice Trend (10+ Batch)
              </button>
            </div>
          </div>
        {% endfor %}
      </div>
    </div>
  </div>

  <main>
    <div class="section-title">
      <div>
        <h2>Active Review Queue ({{ staged_items|length }} Unreleased)</h2>
        <p style="font-size: 0.85rem; color: var(--muted); margin-top: 4px;">
          Active Pipeline: Review pending clips & scheduled drops. Uploaded videos are automatically archived to the Vault below to eliminate clutter.
        </p>
      </div>
      <div style="display: flex; gap: 10px; flex-wrap: wrap;">
        <button class="btn btn-publish" onclick="uploadAllScheduled()" style="padding: 10px 20px; font-size: 0.84rem; background: linear-gradient(135deg, #10b981, #0284c7);">
          🚀 1-CLICK SCHEDULE ALL (YOUTUBE & REELS)
        </button>
        <button class="btn" onclick="scheduleAllInstagram()" style="padding: 10px 18px; font-size: 0.82rem; background: linear-gradient(135deg, #833ab4, #fd1d1d); color: #fff; font-weight: 700;">
          📸 SCHEDULE ALL REELS (3/DAY)
        </button>
        <button class="btn" onclick="rebalanceCalendarNow()" style="padding: 10px 18px; font-size: 0.82rem; background: rgba(56, 189, 248, 0.15); border: 1px solid #38bdf8; color: #38bdf8; font-weight: 700; cursor: pointer;">
          📅 Clean & Rebalance Calendar (Zero Overlaps)
        </button>
        <button class="btn btn-secondary" onclick="location.reload()">↻ Refresh Queue</button>
      </div>
    </div>

    <div class="video-grid" id="grid">
      {% if staged_items %}
        {% for item in staged_items %}
          <div class="card" id="card-{{ item.id }}">
            <div class="video-viewport">
              <span class="status-ribbon status-{{ item.status.split('_')[0] }}">
                ● {{ item.status.replace('_', ' ') }}
              </span>
              <video controls preload="none" poster="/thumbnail/{{ item.id }}?v={{ item.created_at }}">
                <source src="/video/{{ item.id }}?v={{ item.created_at }}" type="video/mp4">
                Your browser does not support HTML5 video.
              </video>
            </div>
            <div class="card-body">
              <div class="item-title" id="title-{{ item.id }}">{{ item.title }}</div>
              <div class="item-sub">
                <span>⏱ 9:16 Short</span>
                <span>📅 {{ item.created_at[:16].replace('T', ' ') }}</span>
                <span>🔒 {{ item.privacy_status.upper() }}</span>
              </div>

              {% if item.virality_score %}
                <div style="background: linear-gradient(135deg, rgba(16, 185, 129, 0.12), rgba(0, 240, 255, 0.08)); border: 1px solid rgba(16, 185, 129, 0.35); border-radius: 10px; padding: 10px 12px; margin-bottom: 10px;">
                  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span style="font-size: 0.75rem; font-weight: 800; color: #34d399; letter-spacing: 0.04em;">🔥 HOOKLAB VIRALITY SCORE</span>
                    <span style="font-size: 0.95rem; font-weight: 900; color: #fff; background: #10b981; padding: 2px 10px; border-radius: 9999px;">
                      {{ item.virality_score.overall_score }}/100 ({{ item.virality_score.grade }})
                    </span>
                  </div>
                  <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; font-size: 0.68rem; color: #cbd5e1; margin-bottom: 6px;">
                    <div>Hook <b>{{ item.virality_score.breakdown.hook }}/25</b></div>
                    <div>Flow <b>{{ item.virality_score.breakdown.flow }}/25</b></div>
                    <div>Hype <b>{{ item.virality_score.breakdown.engagement }}/25</b></div>
                    <div>Trend <b>{{ item.virality_score.breakdown.trend }}/25</b></div>
                  </div>
                  <div style="font-size: 0.72rem; color: #94a3b8;">💡 {{ item.virality_score.summary }}</div>
                </div>
              {% endif %}

              {% if item.scheduled_display %}
                <div style="background: rgba(250, 204, 21, 0.12); border: 1px solid rgba(250, 204, 21, 0.3); border-radius: 8px; padding: 6px 12px; font-size: 0.78rem; color: var(--yellow); font-weight: 700; display: flex; align-items: center; gap: 6px;">
                  <span>⏰</span> Scheduled Release: {{ item.scheduled_display }}
                </div>
              {% endif %}

              {% if item.title_alternatives %}
                <div class="title-alternatives">
                  <div class="title-alt-label">Click to select title variant:</div>
                  {% for alt in item.title_alternatives %}
                    <div class="alt-pill" onclick="selectTitle('{{ item.id }}', '{{ alt|replace("'", "\\'") }}')">
                      ▸ {{ alt }}
                    </div>
                  {% endfor %}
                </div>
              {% endif %}

              {% if item.pinned_comment or item.first_comment %}
                <div style="background: rgba(16, 185, 129, 0.08); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 8px; padding: 8px 12px; margin-top: 10px;">
                  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                    <span style="font-size: 0.72rem; font-weight: 800; color: #10b981; text-transform: uppercase;">💬 High-Converting Pinned Comment</span>
                    <button class="btn btn-secondary" onclick="navigator.clipboard.writeText('{{ (item.pinned_comment or item.first_comment)|replace("'", "\\'") }}'); showToast('📋 Pinned comment copied!')" style="padding: 2px 8px; font-size: 0.68rem;">📋 Copy</button>
                  </div>
                  <div style="font-size: 0.78rem; color: #cbd5e1; font-style: italic;">
                    "{{ item.pinned_comment or item.first_comment }}"
                  </div>
                </div>
              {% endif %}

              {% if item.instagram_caption %}
                <div style="background: rgba(193, 53, 132, 0.08); border: 1px solid rgba(193, 53, 132, 0.3); border-radius: 8px; padding: 8px 12px; margin-top: 8px;">
                  <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                    <span style="font-size: 0.72rem; font-weight: 800; color: #f472b6; text-transform: uppercase;">📸 Human-Written Reel Caption</span>
                    <button class="btn btn-secondary" onclick="copyCaptionText('{{ item.id }}')" style="padding: 2px 8px; font-size: 0.68rem;">📋 Copy Caption</button>
                  </div>
                  <div id="igcap-{{ item.id }}" style="font-size: 0.76rem; color: #cbd5e1; white-space: pre-line; max-height: 70px; overflow-y: auto;">{{ item.instagram_caption }}</div>
                </div>
              {% endif %}

              <div class="card-actions">
                <div style="display: flex; gap: 8px; flex-direction: column;">
                  {% if item.status == 'published' %}
                    <a href="{{ item.youtube_url }}" target="_blank" class="btn btn-primary" style="justify-content: center; background: #00f0ff; color: #000;">
                      ▶ VIEW LIVE ON YOUTUBE
                    </a>
                  {% else %}
                    <button class="btn btn-publish" onclick="approveVideo('{{ item.id }}')">
                      🚀 1-CLICK UPLOAD TO YOUTUBE NOW
                    </button>
                  {% endif %}

                  {% if item.instagram_status == 'published' %}
                    <a href="{{ item.instagram_reel_url }}" target="_blank" class="btn" style="justify-content: center; background: linear-gradient(135deg, #833ab4, #fd1d1d); color: #fff; font-size: 0.84rem;">
                      📸 VIEW LIVE ON INSTAGRAM REEL
                    </a>
                  {% elif item.instagram_status == 'scheduled' %}
                    <div style="background: rgba(193, 53, 132, 0.12); border: 1px solid #c13584; border-radius: 8px; padding: 8px 12px; display: flex; justify-content: space-between; align-items: center; gap: 8px;">
                      <div style="font-size: 0.78rem; color: #f472b6; font-weight: 700;">
                        <span>⏰</span> Reel Scheduled: {{ item.instagram_scheduled_display or item.scheduled_display or 'Peak Slot' }}
                      </div>
                      <div style="display: flex; gap: 6px;">
                        <button class="btn" onclick="publishInstagram('{{ item.id }}')" style="padding: 4px 8px; font-size: 0.72rem; background: linear-gradient(135deg, #833ab4, #fd1d1d); color: #fff;" title="Publish immediately">
                          ⚡ Post Now
                        </button>
                        <button class="btn btn-danger" onclick="cancelInstagramSchedule('{{ item.id }}')" style="padding: 4px 8px; font-size: 0.72rem;" title="Cancel schedule">
                          ✕ Cancel
                        </button>
                      </div>
                    </div>
                  {% else %}
                    <div style="display: flex; gap: 8px;">
                      <button class="btn" style="flex: 1; justify-content: center; background: rgba(193, 53, 132, 0.15); border: 1px solid #c13584; color: #f472b6; font-size: 0.78rem; font-weight: 700; padding: 8px 10px;" onclick="scheduleInstagram('{{ item.id }}')">
                        ⏰ Schedule Reel ({{ item.scheduled_display or 'Peak Slot' }})
                      </button>
                      <button class="btn" style="justify-content: center; background: linear-gradient(135deg, #833ab4, #fd1d1d); color: #fff; font-size: 0.78rem; border: none; cursor: pointer; padding: 8px 12px;" onclick="publishInstagram('{{ item.id }}')">
                        📸 Post Now
                      </button>
                    </div>
                  {% endif %}
                </div>

                <div class="btn-group">
                  <button class="btn btn-secondary" onclick="viewDetails('{{ item.id }}')">
                    📜 Inspect Metadata
                  </button>
                  <button class="btn btn-danger" onclick="deleteVideo('{{ item.id }}')">
                    🗑 Discard
                  </button>
                </div>
              </div>
            </div>
          </div>
        {% endfor %}
      {% else %}
        <div class="empty-state" style="grid-column: 1 / -1;">
          <h3>No videos currently staged for review</h3>
          <p>The autonomous pipeline will deposit new rendered Shorts here ready for your 1-click approval.</p>
          <button class="btn btn-primary" onclick="triggerNewGeneration()">
            ⚡ Synthesize New High-Retention Short Now
          </button>
        </div>
      {% endif %}
    </div>

    <!-- Dedicated Published Vault & Archive -->
    {% if vault_items %}
    <div style="margin-top: 50px; border-top: 2px dashed #1e293b; padding-top: 28px;">
      <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 14px; margin-bottom: 20px;">
        <div>
          <div style="display: flex; align-items: center; gap: 10px;">
            <span style="font-size: 1.4rem;">📁</span>
            <h2 style="font-size: 1.3rem; font-weight: 800; color: #cbd5e1; text-transform: uppercase; letter-spacing: 0.05em; margin: 0;">
              PUBLISHED VAULT & ARCHIVE ({{ total_vault_count }} Released)
            </h2>
            <span style="background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; color: #10b981; font-size: 0.72rem; font-weight: 700; padding: 2px 10px; border-radius: 9999px;">
              Auto-Archived
            </span>
          </div>
          <p style="font-size: 0.82rem; color: #64748b; margin-top: 4px; margin-bottom: 0;">
            Videos already uploaded to YouTube Shorts or Instagram Reels are safely kept here. Active review queue stays 100% clean.
          </p>
        </div>
        <div style="display: flex; gap: 10px;">
          <button class="btn btn-secondary" onclick="toggleVaultView()" id="toggleVaultBtn" style="padding: 8px 18px; font-size: 0.82rem; font-weight: 700; border-color: #38bdf8; color: #38bdf8;">
            👁️ Toggle Published Vault ({{ total_vault_count }})
          </button>
        </div>
      </div>

      <div id="vaultContainer" style="display: none; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 20px;">
        {% for item in vault_items %}
          <div style="background: #0d131f; border: 1px solid #1e293b; border-radius: 14px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 4px 20px rgba(0,0,0,0.5);">
            <div style="position: relative; background: #000; height: 190px; display: flex; align-items: center; justify-content: center; overflow: hidden;">
              <video style="width: 100%; height: 100%; object-fit: contain;" preload="none" controls poster="/thumbnail/{{ item.id }}?v={{ item.created_at }}">
                <source src="/video/{{ item.id }}?v={{ item.created_at }}" type="video/mp4">
              </video>
              <div style="position: absolute; top: 10px; left: 10px; background: rgba(0, 240, 255, 0.9); color: #000; font-size: 0.68rem; font-weight: 800; padding: 3px 8px; border-radius: 6px; text-transform: uppercase;">
                ARCHIVED
              </div>
            </div>
            <div style="padding: 16px; display: flex; flex-direction: column; gap: 12px; flex: 1;">
              <div style="font-size: 0.95rem; font-weight: 700; color: #f1f5f9; line-height: 1.35;">
                {{ item.title }}
              </div>
              <div style="font-size: 0.74rem; color: #64748b;">
                Duration: {{ (item.duration or 30.0)|round(1) }}s • Uploaded: {{ (item.created_at or '')[:10] }}
              </div>
              <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                {% if item.youtube_id %}
                  <a href="https://youtube.com/shorts/{{ item.youtube_id }}" target="_blank" class="btn" style="background: rgba(239, 68, 68, 0.15); border: 1px solid #ef4444; color: #f87171; font-size: 0.74rem; padding: 5px 10px; text-decoration: none; font-weight: 700;">
                    ▶ View on YouTube
                  </a>
                {% elif item.status == 'published' %}
                  <span style="background: rgba(239, 68, 68, 0.15); border: 1px solid #ef4444; color: #f87171; font-size: 0.72rem; padding: 4px 8px; border-radius: 6px; font-weight: 700;">
                    ▶ YouTube Published
                  </span>
                {% endif %}

                {% if item.instagram_status == 'published' %}
                  <span style="background: rgba(193, 53, 132, 0.15); border: 1px solid #c13584; color: #f472b6; font-size: 0.72rem; padding: 4px 8px; border-radius: 6px; font-weight: 700;">
                    📸 Reels Published
                  </span>
                {% endif %}
              </div>

              <!-- 0-View / Low-View Reviver & Re-Hook Button -->
              <div style="margin-top: auto; padding-top: 12px; border-top: 1px solid #1e293b; display: flex; justify-content: space-between; align-items: center; gap: 8px;">
                <button class="btn" onclick="openReviveModal('{{ item.id }}')" style="flex: 1; font-size: 0.75rem; padding: 6px 10px; background: rgba(250, 204, 21, 0.15); border: 1px solid #facc15; color: #fde047; font-weight: 700; cursor: pointer;" title="Diagnose why views were low, remaster with kinetic punch zoom & re-hook for second viral chance">
                  ⚡ Revive & Re-Hook
                </button>
                <button class="btn btn-danger" onclick="deleteVideo('{{ item.id }}')" style="font-size: 0.72rem; padding: 6px 10px;" title="Permanently clean video file from disk">
                  🗑 Clean File
                </button>
              </div>
            </div>
          </div>
        {% endfor %}
      </div>
    </div>
    {% endif %}
  </main>

  <!-- Instagram Connection Modal -->
  <div id="igModal" style="display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0, 0, 0, 0.82); backdrop-filter: blur(10px); z-index: 100; align-items: center; justify-content: center;">
    <div style="background: #111827; border: 1px solid #c13584; border-radius: 20px; max-width: 480px; width: 90%; padding: 32px; box-shadow: 0 0 50px rgba(193, 53, 132, 0.4); position: relative;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
        <h3 style="font-size: 1.25rem; font-weight: 800; color: #fff; display: flex; align-items: center; gap: 8px;">
          <span>📸</span> Connect Instagram
        </h3>
        <button onclick="closeInstagramModal()" style="background: transparent; border: none; color: #94a3b8; font-size: 1.4rem; cursor: pointer;">✕</button>
      </div>

      <p style="font-size: 0.85rem; color: #94a3b8; margin-bottom: 20px; line-height: 1.5;">
        Link your Instagram account for automated cross-posting. When you click approve (or via Telegram), your video is instantly scheduled to YouTube Shorts <strong>AND</strong> posted to Instagram Reels with viral hashtags!
      </p>

      {% if is_ig_connected %}
        <div style="background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; border-radius: 12px; padding: 14px; margin-bottom: 20px; color: #10b981; font-weight: 700; font-size: 0.88rem; display: flex; justify-content: space-between; align-items: center;">
          <span>● Logged in as: @{{ ig_username }}</span>
          <button class="btn btn-danger" onclick="logoutInstagram()" style="padding: 6px 12px; font-size: 0.78rem;">Disconnect</button>
        </div>
      {% endif %}

      <div style="display: flex; flex-direction: column; gap: 14px;">
        <div>
          <label style="font-size: 0.78rem; font-weight: 700; color: #94a3b8; text-transform: uppercase;">Instagram Username</label>
          <input type="text" id="igUser" placeholder="e.g. primepulseclips" value="{{ ig_username or '' }}" style="width: 100%; margin-top: 6px; background: #090d16; border: 1px solid #334155; border-radius: 8px; padding: 10px 14px; color: #fff; font-size: 0.9rem;">
        </div>

        <div>
          <label style="font-size: 0.78rem; font-weight: 700; color: #94a3b8; text-transform: uppercase;">Instagram Password</label>
          <input type="password" id="igPass" placeholder="••••••••••••" style="width: 100%; margin-top: 6px; background: #090d16; border: 1px solid #334155; border-radius: 8px; padding: 10px 14px; color: #fff; font-size: 0.9rem;">
        </div>

        <div id="ig2faContainer" style="display: none;">
          <label style="font-size: 0.78rem; font-weight: 700; color: #facc15; text-transform: uppercase;">2FA / Security Code (if prompted)</label>
          <input type="text" id="ig2fa" placeholder="6-digit verification code" style="width: 100%; margin-top: 6px; background: #090d16; border: 1px solid #facc15; border-radius: 8px; padding: 10px 14px; color: #fff; font-size: 0.9rem;">
        </div>

        <button class="btn" id="igSubmitBtn" onclick="submitInstagramLogin()" style="background: linear-gradient(135deg, #833ab4, #fd1d1d, #fcb045); color: #fff; font-weight: 800; padding: 12px; border-radius: 10px; margin-top: 8px; justify-content: center; cursor: pointer; border: none;">
          ⚡ Authenticate & Save Session
        </button>
      </div>
    </div>
  </div>

  <!-- 0-View / Low-View Revive & Re-Hook Modal -->
  <div id="reviveModal" style="display: none; position: fixed; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0, 0, 0, 0.85); backdrop-filter: blur(10px); z-index: 100; align-items: center; justify-content: center;">
    <div style="background: #111827; border: 1px solid #facc15; border-radius: 20px; max-width: 540px; width: 92%; padding: 28px; box-shadow: 0 0 50px rgba(250, 204, 21, 0.35); position: relative;">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px;">
        <h3 style="font-size: 1.25rem; font-weight: 800; color: #fde047; display: flex; align-items: center; gap: 8px;">
          <span>⚡</span> 0-View Reviver & Re-Hook Engine
        </h3>
        <button onclick="closeReviveModal()" style="background: transparent; border: none; color: #94a3b8; font-size: 1.4rem; cursor: pointer;">✕</button>
      </div>

      <div id="reviveModalLoading" style="text-align: center; padding: 30px; color: #94a3b8;">
        <span class="spin-icon" style="font-size: 2rem;">⚙️</span>
        <p style="margin-top: 12px; font-size: 0.85rem;">Diagnosing clip retention & generating high-CTR hook variations...</p>
      </div>

      <div id="reviveModalBody" style="display: none; flex-direction: column; gap: 14px;">
        <!-- Diagnosis pill -->
        <div style="background: rgba(239, 68, 68, 0.1); border: 1px solid #ef4444; border-radius: 10px; padding: 12px; font-size: 0.8rem; color: #fca5a5;">
          <strong>🚨 Algorithmic Diagnosis:</strong>
          <ul id="reviveCausesList" style="margin: 6px 0 0 18px; padding: 0; font-size: 0.76rem; color: #cbd5e1;"></ul>
        </div>

        <div>
          <label style="font-size: 0.78rem; font-weight: 700; color: #facc15; text-transform: uppercase;">
            🎯 Choose High-Tension Hook Overlay Banner:
          </label>
          <div id="reviveHookOptions" style="display: flex; flex-direction: column; gap: 8px; margin-top: 8px;"></div>
        </div>

        <div style="background: rgba(16, 185, 129, 0.1); border: 1px solid #10b981; border-radius: 10px; padding: 12px; font-size: 0.78rem; color: #a7f3d0;">
          <div><strong>✨ Auto-Enhancements Applied:</strong></div>
          <div style="margin-top: 4px; color: #cbd5e1; font-size: 0.74rem;">
            ✓ Kinetic Dynamic Punch-In Zoom (Smooth 1.08x camera push in first 2.5s)<br>
            ✓ Paced Release into Next Open Peak Slot (Zero duplicate slot spam)<br>
            ✓ Audio ducking & viral tags boost
          </div>
        </div>

        <div style="display: flex; gap: 10px; margin-top: 10px;">
          <button id="reviveSubmitBtn" class="btn" onclick="executeRemasterNow()" style="flex: 1; justify-content: center; background: linear-gradient(135deg, #f59e0b, #ef4444); color: #fff; font-weight: 800; font-size: 0.85rem; padding: 10px;">
            🚀 Remaster & Re-Stage Clip Now
          </button>
          <button class="btn btn-secondary" onclick="closeReviveModal()" style="padding: 10px 16px;">
            Cancel
          </button>
        </div>
      </div>
    </div>
  </div>

  <div id="toast"></div>

  <script>
    function showToast(msg) {
      const t = document.getElementById('toast');
      t.innerText = msg;
      t.style.display = 'block';
      setTimeout(() => { t.style.display = 'none'; }, 4000);
    }

    function copyCaptionText(stageId) {
      const el = document.getElementById(`igcap-${stageId}`);
      if (el) {
        navigator.clipboard.writeText(el.innerText);
        showToast('📸 Reel caption copied to clipboard!');
      }
    }

    async function approveVideo(stageId) {
      if (!confirm('Authorize publication of this video? It will be staged live to YouTube.')) return;
      showToast('Transmitting publication directive...');
      try {
        const res = await fetch(`/api/approve/${stageId}`, { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          showToast(data.message || 'Video approved successfully!');
          setTimeout(() => location.reload(), 1500);
        } else {
          showToast('Approval Error: ' + (data.error || 'Failed'));
        }
      } catch (e) {
        showToast('Network error during approval.');
      }
    }

    async function selectTitle(stageId, newTitle) {
      document.getElementById(`title-${stageId}`).innerText = newTitle;
      showToast(`Selected title: "${newTitle}"`);
      await fetch(`/api/update/${stageId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: newTitle })
      });
    }

    async function deleteVideo(stageId) {
      if (!confirm('Delete this staged video from the queue?')) return;
      try {
        const res = await fetch(`/api/delete/${stageId}`, { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          const card = document.getElementById(`card-${stageId}`);
          if (card) card.remove();
          showToast('Staged video discarded.');
        }
      } catch (e) {
        showToast('Failed to discard video.');
      }
    }

    async function triggerNewGeneration() {
      showToast('⚡ Dispatching Autonomous Radar & Video Factory in background...');
      try {
        const res = await fetch('/api/generate', { method: 'POST' });
        const data = await res.json();
        showToast(data.message || 'Generation started! It will appear here upon completion.');
      } catch (e) {
        showToast('Trigger failed.');
      }
    }

    // ==========================================
    // Real-Time Job Progress & Dynamic ETA Timer
    // ==========================================
    const ACTIVE_CHANNEL = "{{ active_channel }}";
    let isJobRunning = false;
    let localElapsedSec = 0;
    let localRemainingSec = 0;
    let pollTimer = null;
    let localSecondTimer = null;
    let lastRenderedClipsCount = 0;

    function formatDuration(sec) {
      sec = Math.max(0, Math.floor(sec || 0));
      const m = Math.floor(sec / 60);
      const s = sec % 60;
      if (m >= 60) {
        const h = Math.floor(m / 60);
        const remM = m % 60;
        return `${String(h).padStart(2, '0')}:${String(remM).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
      }
      return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }

    function calculateClockFromNow(sec) {
      const target = new Date(Date.now() + (sec * 1000));
      let hours = target.getHours();
      const minutes = String(target.getMinutes()).padStart(2, '0');
      const ampm = hours >= 12 ? 'PM' : 'AM';
      hours = hours % 12 || 12;
      return `${hours}:${minutes} ${ampm}`;
    }

    function updateHUDFromData(data) {
      const card = document.getElementById('jobProgressCard');
      if (!card) return;

      if (data.is_running) {
        card.style.display = 'block';
        isJobRunning = true;

        if (data.source_title) {
          const titleEl = document.getElementById('jobSourceTitle');
          if (titleEl) titleEl.innerText = data.source_title;
        }

        const currEl = document.getElementById('currentClipNum');
        const totEl = document.getElementById('totalClipNum');
        if (currEl) currEl.innerText = data.current_clip || 1;
        if (totEl) totEl.innerText = data.total_clips || 10;

        const stageText = document.getElementById('currentStageText');
        if (stageText) stageText.innerText = data.stage_label || 'Processing video stream...';

        const subStep = document.getElementById('currentSubStep');
        if (subStep) subStep.innerText = data.sub_step || 'AI 9:16 layout reframing';

        const pct = Math.max(2, Math.min(99, data.progress_pct || 2));
        const pctEl = document.getElementById('progressPctText');
        const fillEl = document.getElementById('progressBarFill');
        if (pctEl) pctEl.innerText = `${pct}%`;
        if (fillEl) fillEl.style.width = `${pct}%`;

        // Synchronize local elapsed and remaining seconds
        if (data.elapsed_seconds !== undefined) {
          localElapsedSec = data.elapsed_seconds;
        }
        if (data.estimated_remaining_seconds !== undefined) {
          localRemainingSec = data.estimated_remaining_seconds;
        }

        const elapClock = document.getElementById('elapsedClock');
        if (elapClock) elapClock.innerText = formatDuration(localElapsedSec);

        const remClock = document.getElementById('remainingClock');
        if (remClock) remClock.innerText = `~${formatDuration(localRemainingSec)}`;

        const etaFin = document.getElementById('etaClockFinish');
        if (etaFin) etaFin.innerText = `Finishing at: ~${data.eta_clock || calculateClockFromNow(localRemainingSec)}`;

        // Render completed clips chips
        if (data.completed_clips && data.completed_clips.length > 0) {
          const listContainer = document.getElementById('completedClipsList');
          if (listContainer && data.completed_clips.length !== lastRenderedClipsCount) {
            lastRenderedClipsCount = data.completed_clips.length;
            listContainer.innerHTML = '';
            data.completed_clips.forEach(c => {
              const pill = document.createElement('div');
              pill.className = 'clip-pill-enter';
              pill.style.cssText = 'background: rgba(16, 185, 129, 0.15); border: 1px solid #10b981; border-radius: 8px; padding: 6px 12px; font-size: 0.78rem; color: #10b981; font-weight: 600; display: flex; align-items: center; gap: 6px;';
              pill.innerHTML = `<span>✓</span> <strong>Clip ${c.clip_num}:</strong> ${c.title.substring(0, 32)}... <span style="color: #6ee7b7; font-size: 0.72rem;">(${c.slot})</span>`;
              listContainer.appendChild(pill);
            });
          }
        }
      } else {
        // Job not currently active
        if (isJobRunning) {
          // Job just finished!
          isJobRunning = false;
          const stageText = document.getElementById('currentStageText');
          if (stageText) stageText.innerHTML = `🎉 <strong>ALL SHORTS COMPLETED!</strong> Staged & scheduled with zero black bars & 72pt captions.`;

          const pctEl = document.getElementById('progressPctText');
          const fillEl = document.getElementById('progressBarFill');
          if (pctEl) pctEl.innerText = '100%';
          if (fillEl) {
            fillEl.style.width = '100%';
            fillEl.style.background = '#10b981';
            fillEl.style.boxShadow = '0 0 20px #10b981';
          }

          const remClock = document.getElementById('remainingClock');
          if (remClock) remClock.innerText = '00:00';

          const btnBatch = document.getElementById('batchBtn');
          if (btnBatch) {
            btnBatch.innerText = '🔥 BATCH-CLIP 10+ SHORTS (3/DAY SCHEDULE)';
            btnBatch.disabled = false;
            btnBatch.style.opacity = '1';
          }
          const btnClip = document.getElementById('clipBtn');
          if (btnClip) {
            btnClip.innerText = '⚡ SLICE 1 SHORT';
            btnClip.disabled = false;
            btnClip.style.opacity = '1';
          }

          showToast('🎉 All videos synthesized! Refreshing queue cards...');
          setTimeout(() => { location.reload(); }, 2500);
        }
      }
    }

    async function pollJobStatus() {
      try {
        const res = await fetch('/api/job_status');
        const data = await res.json();
        updateHUDFromData(data);
      } catch(e) {
        // Silently continue polling
      } finally {
        const nextDelay = isJobRunning ? 1500 : 6000;
        if (pollTimer) clearTimeout(pollTimer);
        pollTimer = setTimeout(pollJobStatus, nextDelay);
      }
    }

    function startLiveTracking() {
      if (pollTimer) clearTimeout(pollTimer);
      if (localSecondTimer) clearInterval(localSecondTimer);

      // Tick seconds locally every 1000ms for ultra-smooth UI counting
      localSecondTimer = setInterval(() => {
        if (isJobRunning) {
          localElapsedSec += 1;
          localRemainingSec = Math.max(0, localRemainingSec - 1);

          const elapClock = document.getElementById('elapsedClock');
          if (elapClock) elapClock.innerText = formatDuration(localElapsedSec);

          const remClock = document.getElementById('remainingClock');
          if (remClock) remClock.innerText = `~${formatDuration(localRemainingSec)}`;
        }
      }, 1000);
    }

    // Auto-check on initial page load
    window.addEventListener('DOMContentLoaded', () => {
      startLiveTracking();
      pollJobStatus();
    });

    async function submitClip() {
      const url = document.getElementById('clipUrl').value.trim();
      const start = document.getElementById('clipStart').value.trim() || '00:01:00';
      if (!url) {
        showToast('Please paste a YouTube or stream link first!');
        return;
      }

      // Immediately activate HUD card
      const card = document.getElementById('jobProgressCard');
      if (card) card.style.display = 'block';
      isJobRunning = true;
      localElapsedSec = 0;
      localRemainingSec = 32;

      document.getElementById('currentClipNum').innerText = '1';
      document.getElementById('totalClipNum').innerText = '1';
      document.getElementById('jobSourceTitle').innerText = url;
      document.getElementById('currentStageText').innerText = '⚡ Slicing 9:16 Short (Zero Black Bars + 72pt Captions)...';
      document.getElementById('currentSubStep').innerText = 'Downloading high-energy moment';
      document.getElementById('progressPctText').innerText = '5%';
      document.getElementById('progressBarFill').style.width = '5%';
      document.getElementById('elapsedClock').innerText = '00:00';
      document.getElementById('remainingClock').innerText = '~00:32';

      showToast('✂️ Slicing & reframing 9:16 Short in background...');
      
      const btn = document.getElementById('clipBtn');
      if (btn) {
        btn.innerText = '⏳ SLICING & RENDERING (PLEASE WAIT)...';
        btn.disabled = true;
        btn.style.opacity = '0.7';
      }

      try {
        const res = await fetch('/api/clip', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: url, start_time: start, duration: 30, channel_id: ACTIVE_CHANNEL })
        });
        const data = await res.json();
        pollJobStatus();
      } catch (e) {
        showToast('Failed to trigger clipping.');
        if (btn) {
          btn.innerText = '⚡ SLICE 1 SHORT';
          btn.disabled = false;
          btn.style.opacity = '1';
        }
      }
    }

    async function submitBatchClip() {
      const url = document.getElementById('clipUrl').value.trim();
      if (!url) {
        showToast('Please paste a YouTube or stream link first!');
        return;
      }

      // Immediately activate HUD card
      const card = document.getElementById('jobProgressCard');
      if (card) card.style.display = 'block';
      isJobRunning = true;
      localElapsedSec = 0;
      localRemainingSec = 320; // 10 clips * 32s

      document.getElementById('currentClipNum').innerText = '1';
      document.getElementById('totalClipNum').innerText = '10';
      document.getElementById('jobSourceTitle').innerText = url;
      document.getElementById('currentStageText').innerText = '🔥 Starting Batch Slicer: Generating 10 Shorts across timeline...';
      document.getElementById('currentSubStep').innerText = 'Analyzing stream duration & scheduling optimal slots';
      document.getElementById('progressPctText').innerText = '3%';
      document.getElementById('progressBarFill').style.width = '3%';
      document.getElementById('elapsedClock').innerText = '00:00';
      document.getElementById('remainingClock').innerText = '~05:20';
      document.getElementById('etaClockFinish').innerText = `Finishing at: ~${calculateClockFromNow(320)}`;

      showToast('🔥 Batch slicing 10+ Shorts across timeline & scheduling 3/day...');
      
      const btn = document.getElementById('batchBtn');
      if (btn) {
        btn.innerText = '⏳ SLICING 10+ SHORTS IN BACKGROUND...';
        btn.disabled = true;
        btn.style.opacity = '0.7';
      }

      try {
        const res = await fetch('/api/batch_clip', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: url, num_clips: 4, channel_id: ACTIVE_CHANNEL })
        });
        const data = await res.json();
        showToast(data.message || 'Batch slicing active! Shorts will appear continuously.');
        pollJobStatus();
      } catch (e) {
        showToast('Failed to start batch clipping.');
        if (btn) {
          btn.innerText = '🔥 BATCH-CLIP 10+ SHORTS (3/DAY SCHEDULE)';
          btn.disabled = false;
          btn.style.opacity = '1';
        }
      }
    }

    async function uploadAllScheduled() {
      if (!confirm('Authorize scheduling all pending Shorts to YouTube according to their optimal time slots?')) return;
      showToast('🚀 Transmitting batch schedule to YouTube Data API...');
      try {
        const res = await fetch('/api/publish_all', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ channel_id: ACTIVE_CHANNEL })
        });
        const data = await res.json();
        showToast(data.message || 'All Shorts scheduled successfully!');
        setTimeout(() => location.reload(), 2000);
      } catch(e) {
        showToast('Error transmitting schedule batch.');
      }
    }

    async function toggleConfig(key, val) {
      try {
        const res = await fetch('/api/config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ [key]: val })
        });
        showToast(`⚡ ${key} set to ${val ? 'ENABLED' : 'DISABLED'}`);
      } catch(e) {
        showToast('Failed to update config.');
      }
    }

    async function toggleWatchdog(enable) {
      try {
        const res = await fetch('/api/watchdog/toggle', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ enable: enable })
        });
        const data = await res.json();
        showToast(data.message || 'Watchdog state updated!');
        setTimeout(() => location.reload(), 1200);
      } catch(e) {
        showToast('Failed to toggle Watchdog.');
      }
    }

    async function checkCreatorsNow() {
      showToast('🔍 Scanning IShowSpeed, Ronaldo, MrBeast & Kai Cenat for latest uploads...');
      try {
        const res = await fetch('/api/watchdog/check_now', { method: 'POST' });
        const data = await res.json();
        showToast(data.message || 'Creator scan launched in background!');
      } catch(e) {
        showToast('Error during creator scan.');
      }
    }

    async function checkCommentsNow() {
      showToast('💬 Scanning YouTube & Reels comments to auto-reply...');
      try {
        const res = await fetch('/api/comment_reply/check_now', { method: 'POST' });
        const data = await res.json();
        showToast(data.message || 'Comment reply scan launched in background!');
      } catch(e) {
        showToast('Error during comment reply scan.');
      }
    }

    async function triggerLearningNow() {
      showToast('🧠 Analyzing post-upload performance & calculating algorithmic feedback...');
      try {
        const res = await fetch('/api/algorithm/learn_now', { method: 'POST' });
        const data = await res.json();
        showToast(data.message || 'Learning weights updated!');
        setTimeout(() => location.reload(), 1500);
      } catch(e) {
        showToast('Error running algorithm learning cycle.');
      }
    }

    async function triggerRefreshTrends() {
      showToast('🔥 Scanning live viral trends on YouTube...');
      try {
        const res = await fetch('/api/algorithm/refresh_trends', { method: 'POST' });
        const data = await res.json();
        showToast(`🔥 Found ${data.count || 4} breakout trends! Updating radar...`);
        setTimeout(() => location.reload(), 1200);
      } catch(e) {
        showToast('Error refreshing trends.');
      }
    }

    function useTrendInClipper(url, title) {
      const input = document.getElementById('clipUrl');
      if (input) {
        input.value = url;
        input.focus();
        showToast(`⚡ Loaded trend into clipper! Click "BATCH-CLIP 10+ SHORTS" to slice.`);
        input.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }

    async function sliceTrendDirectly(url) {
      if (!url) {
        showToast('No valid stream URL found for this trend.');
        return;
      }
      const input = document.getElementById('clipUrl');
      if (input) input.value = url;
      showToast('🔥 Trend selected! Launching 10+ batch slicing across timeline...');
      await submitBatchClip();
    }

    function viewDetails(stageId) {
      window.open(`/api/staged/${stageId}`, '_blank');
    }

    function openInstagramModal() {
      document.getElementById('igModal').style.display = 'flex';
    }

    function closeInstagramModal() {
      document.getElementById('igModal').style.display = 'none';
    }

    async function submitInstagramLogin() {
      const u = document.getElementById('igUser').value.trim();
      const p = document.getElementById('igPass').value.trim();
      const c = document.getElementById('ig2fa').value.trim();
      if (!u || !p) {
        showToast('Please enter both username and password.');
        return;
      }
      showToast('Authenticating with Instagram...');
      const btn = document.getElementById('igSubmitBtn');
      btn.innerText = 'Connecting...';
      btn.disabled = true;

      try {
        const res = await fetch('/api/instagram/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username: u, password: p, code: c, channel_id: ACTIVE_CHANNEL })
        });
        const data = await res.json();
        if (data.success) {
          showToast('🎉 ' + data.message);
          setTimeout(() => location.reload(), 1500);
        } else if (data.requires_2fa) {
          showToast('🔐 2FA Code Required! Please enter code and tap Authenticate again.');
          document.getElementById('ig2faContainer').style.display = 'block';
        } else {
          showToast('❌ ' + (data.message || 'Login failed'));
        }
      } catch (e) {
        showToast('Network error during login.');
      } finally {
        btn.innerText = '⚡ Authenticate & Save Session';
        btn.disabled = false;
      }
    }

    async function logoutInstagram() {
      if (!confirm('Disconnect Instagram account?')) return;
      await fetch('/api/instagram/logout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ channel_id: ACTIVE_CHANNEL })
      });
      showToast('Logged out of Instagram.');
      setTimeout(() => location.reload(), 1000);
    }

    async function publishInstagram(stageId) {
      if (!confirm('Publish this clip directly to Instagram Reels?')) return;
      showToast('📸 Uploading to Instagram Reels...');
      try {
        const res = await fetch(`/api/instagram/publish/${stageId}`, { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          showToast('🎉 Reel Published: ' + (data.reel_url || 'Success!'));
          setTimeout(() => location.reload(), 1500);
        } else {
          showToast('IG Error: ' + (data.error || 'Failed to publish'));
        }
      } catch (e) {
        showToast('Network error publishing to Instagram.');
      }
    }

    async function scheduleInstagram(stageId) {
      showToast('⏰ Scheduling Reel for peak audience release slot...');
      try {
        const res = await fetch(`/api/instagram/schedule/${stageId}`, { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          showToast('🎉 ' + data.message);
          setTimeout(() => location.reload(), 1200);
        } else {
          showToast('Error: ' + (data.error || 'Failed to schedule'));
        }
      } catch (e) {
        showToast('Network error scheduling Reel.');
      }
    }

    async function cancelInstagramSchedule(stageId) {
      if (!confirm('Cancel scheduled release for this Instagram Reel?')) return;
      showToast('Cancelling scheduled release...');
      try {
        const res = await fetch(`/api/instagram/cancel_schedule/${stageId}`, { method: 'POST' });
        const data = await res.json();
        if (data.success) {
          showToast(data.message);
          setTimeout(() => location.reload(), 1200);
        }
      } catch (e) {
        showToast('Failed to cancel schedule.');
      }
    }

    async function scheduleAllInstagram() {
      if (!confirm('Schedule all pending Reels to Instagram according to optimal 3/day slots?')) return;
      showToast('📸 Scheduling all pending Reels to Instagram...');
      try {
        const res = await fetch('/api/instagram/schedule_all', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ channel_id: ACTIVE_CHANNEL })
        });
        const data = await res.json();
        showToast(data.message || `Scheduled ${data.count} Reels to Instagram!`);
        setTimeout(() => location.reload(), 1500);
      } catch (e) {
        showToast('Error scheduling Reels.');
      }
    }

    async function triggerABCheck() {
      showToast('🎯 Scanning YouTube views for A/B title rotations...');
      try {
        const res = await fetch('/api/ab_reviver/check_now', { method: 'POST' });
        const data = await res.json();
        showToast(data.message || 'A/B Reviver scan triggered!');
        setTimeout(() => location.reload(), 2000);
      } catch (e) {
        showToast('Error running A/B check.');
      }
    }

    async function rebalanceCalendarNow() {
      if (!confirm('Rebalance all unreleased clips sequentially across the calendar (strictly 3/day at 12:00, 16:30, 20:30 IST) to eliminate duplicate timestamps?')) return;
      showToast('📅 Rebalancing calendar and eliminating duplicate timestamps...');
      try {
        const res = await fetch('/api/scheduler/rebalance', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ channel_id: ACTIVE_CHANNEL })
        });
        const data = await res.json();
        showToast(`🎉 Rebalanced ${data.rebalanced_count} clips cleanly across calendar!`);
        setTimeout(() => location.reload(), 1500);
      } catch(e) {
        showToast('Failed to rebalance calendar.');
      }
    }

    let currentReviveClipId = null;
    let selectedReviveHook = null;

    function toggleVaultView() {
      const container = document.getElementById('vaultContainer');
      const btn = document.getElementById('toggleVaultBtn');
      if (!container) return;
      if (container.style.display === 'none' || container.style.display === '') {
        container.style.display = 'grid';
        if (btn) btn.innerText = '📁 Hide Published Vault';
      } else {
        container.style.display = 'none';
        if (btn) btn.innerText = '👁️ Toggle Published Vault (' + (container.children.length) + ')';
      }
    }

    async function openReviveModal(clipId) {
      currentReviveClipId = clipId;
      const modal = document.getElementById('reviveModal');
      const loading = document.getElementById('reviveModalLoading');
      const body = document.getElementById('reviveModalBody');
      if (!modal) return;
      modal.style.display = 'flex';
      loading.style.display = 'block';
      body.style.display = 'none';

      try {
        const res = await fetch(`/api/revive/diagnose?id=${clipId}`);
        const data = await res.json();
        loading.style.display = 'none';
        body.style.display = 'flex';

        // Render causes
        const causesList = document.getElementById('reviveCausesList');
        causesList.innerHTML = '';
        (data.primary_causes || []).forEach(c => {
          const li = document.createElement('li');
          li.innerText = c;
          causesList.appendChild(li);
        });

        // Render hooks
        const hookOptions = document.getElementById('reviveHookOptions');
        hookOptions.innerHTML = '';
        selectedReviveHook = (data.hook_options && data.hook_options[0]) || 'WAIT TILL THE END 💀';
        (data.hook_options || []).forEach((h, idx) => {
          const label = document.createElement('label');
          label.style.cssText = 'display: flex; align-items: center; gap: 8px; background: #0d131f; border: 1px solid #334155; border-radius: 8px; padding: 10px 14px; font-size: 0.82rem; color: #fff; cursor: pointer;';
          label.innerHTML = `
            <input type="radio" name="reviveHook" value="${h.replace(/"/g, '&quot;')}" ${idx === 0 ? 'checked' : ''} onchange="selectedReviveHook = this.value;">
            <span>${h}</span>
          `;
          hookOptions.appendChild(label);
        });
      } catch (e) {
        showToast('Error diagnosing clip: ' + e);
        closeReviveModal();
      }
    }

    function closeReviveModal() {
      const modal = document.getElementById('reviveModal');
      if (modal) modal.style.display = 'none';
      currentReviveClipId = null;
    }

    async function executeRemasterNow() {
      if (!currentReviveClipId) return;
      const btn = document.getElementById('reviveSubmitBtn');
      if (btn) {
        btn.innerText = '⚙️ Remastering & Applying Kinetic Zoom...';
        btn.disabled = true;
      }
      showToast('⚡ Remastering clip with kinetic punch-in zoom & new hook banner...');
      try {
        const res = await fetch('/api/revive/remaster', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            clip_id: currentReviveClipId,
            chosen_hook: selectedReviveHook
          })
        });
        const data = await res.json();
        if (data.success) {
          showToast('🎉 Clip revived & scheduled into ' + (data.item.scheduled_display || 'next slot') + '!');
          closeReviveModal();
          setTimeout(() => location.reload(), 1500);
        } else {
          showToast('Error: ' + (data.error || 'Failed to remaster clip.'));
          if (btn) {
            btn.innerText = '🚀 Remaster & Re-Stage Clip Now';
            btn.disabled = false;
          }
        }
      } catch (e) {
        showToast('Remaster failed: ' + e);
        if (btn) {
          btn.innerText = '🚀 Remaster & Re-Stage Clip Now';
          btn.disabled = false;
        }
      }
    }
  </script>
</body>
</html>
"""

ACTIVE_FLOWS = {}

def get_dashboard_html():
    tmpl_path = BASE_DIR / "templates" / "dashboard.html"
    if tmpl_path.exists():
        try:
            with open(tmpl_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass
    return HTML_TEMPLATE

@app.route("/")
def index():
    requested_channel = (request.args.get("channel") or "").strip().lower()
    active_profile = channel_profiles.get_profile(requested_channel or "football")
    active_channel = requested_channel or "all"

    current_user = get_current_user()
    active_uid = current_user["id"] if current_user else None
    cfg = dict(load_config())
    if cfg.get("saas_mode", True) and active_uid is None:
        return render_template_string(
            get_dashboard_html(),
            staged_items=[],
            vault_items=[],
            total_queue_count=0,
            total_vault_count=0,
            is_connected=False,
            is_ig_connected=False,
            ig_username="",
            config=cfg,
            watchdog_status={},
            current_job={"is_running": False, "error": None},
            reply_status={},
            analytics={},
            algo_brain={},
            algo_recipe={},
            live_trends=[],
            active_channel=active_channel,
            active_profile=active_profile,
            channel_profiles_list=channel_profiles.list_profiles(),
            current_user=None,
            llm_configured=False,
            is_owner_ui=False,
        )

    token_pickle = uploader.get_token_pickle_path(channel_id=active_profile["id"], user_id=active_uid)
    is_connected = token_pickle.exists()
    import virality_scorer
    staged_items = uploader.list_staged_videos(channel_id=active_channel, user_id=active_uid)
    active_items = []
    vault_items = []
    for item in staged_items:
        item["virality_score"] = virality_scorer.score_staged_manifest(item)
        is_yt_pub = item.get("status") == "published"
        is_ig_pub = item.get("instagram_status") == "published"
        if is_yt_pub or is_ig_pub:
            vault_items.append(item)
        else:
            active_items.append(item)

    if (request.args.get("sort") or "").lower() == "virality":
        active_items.sort(key=lambda x: x.get("virality_score", {}).get("overall_score", 0), reverse=True)

    if active_uid is not None:
        cfg.update(saas_db.get_user_prefs(active_uid))
    user_byok = _get_user_byok(current_user)
    cfg.pop("llm_byok", None)
    is_owner_ui = (not cfg.get("saas_mode", True)) or bool(current_user and current_user.get("role") == "owner")
    llm_configured = False
    if is_owner_ui:
        import llm_router
        with llm_router.use_user_keys(user_byok):
            llm_configured = llm_router.has_available_provider()
    is_ig_connected = instagram_publisher.is_logged_in(channel_id=active_channel, user_id=active_uid)
    ig_user = cfg.get("instagram_username", "") if (is_ig_connected and active_uid is None) else ""
    return render_template_string(
        get_dashboard_html(),
        staged_items=active_items,
        vault_items=vault_items,
        total_queue_count=len(active_items),
        total_vault_count=len(vault_items),
        is_connected=is_connected,
        is_ig_connected=is_ig_connected,
        ig_username=ig_user,
        config=cfg,
        watchdog_status={},
        current_job=job_tracker.get_job_status(user_id=active_uid),
        reply_status={},
        analytics={},
        algo_brain={},
        algo_recipe={},
        live_trends=[],
        active_channel=active_channel,
        active_profile=active_profile,
        channel_profiles_list=channel_profiles.list_profiles(),
        current_user=current_user,
        llm_configured=llm_configured,
        is_owner_ui=is_owner_ui,
    )


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        user = saas_db.authenticate_user(email, password)
        if not user:
            return render_template("auth.html", mode="login", error="Invalid email or password."), 401
        session["user_id"] = user["id"]
        return redirect("/")
    return render_template("auth.html", mode="login", error=None)


@app.route("/signup", methods=["GET", "POST"])
def signup_page():
    if request.method == "POST":
        name = request.form.get("name", "")
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        try:
            user = saas_db.create_user(email=email, name=name, password=password)
            session["user_id"] = user["id"]
            return redirect("/pricing")
        except ValueError as e:
            return render_template("auth.html", mode="signup", error=str(e)), 400
    return render_template("auth.html", mode="signup", error=None)


@app.route("/logout")
def logout_page():
    session.pop("user_id", None)
    return redirect("/login")


@app.route("/pricing")
def pricing_page():
    return render_template(
        "pricing.html",
        plans=saas_db.PLANS,
        current_user=get_current_user(),
        billing_caps=saas_billing.get_billing_capabilities(),
    )


@app.route("/api/auth/me")
def auth_me_api():
    user = get_current_user()
    if not user:
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": user})


@app.route("/api/billing/checkout", methods=["POST"])
def billing_checkout_api():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Please sign up or log in first."}), 401
    data = request.json or {}
    plan_id = data.get("plan_id", "creator")
    provider = data.get("provider", "razorpay")
    currency = data.get("currency", "INR")
    base_url = request.host_url.rstrip("/")
    try:
        result = saas_billing.create_checkout(user, plan_id=plan_id, provider=provider, currency=currency, base_url=base_url)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/billing/razorpay/verify", methods=["POST"])
def billing_razorpay_verify_api():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Authentication required"}), 401
    data = request.json or {}
    try:
        updated = saas_billing.verify_razorpay_payment(
            user_id=user["id"],
            plan_id=data.get("plan_id", "creator"),
            order_id=data.get("razorpay_order_id", ""),
            payment_id=data.get("razorpay_payment_id", ""),
            signature=data.get("razorpay_signature", ""),
        )
        return jsonify({"success": True, "user": updated})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/webhooks/stripe", methods=["POST"])
def stripe_webhook_api():
    sig = request.headers.get("Stripe-Signature", "")
    try:
        res = saas_billing.verify_stripe_webhook(request.get_data(), sig)
        return jsonify(res)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/algorithm/brain")
def algorithm_brain_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    return jsonify({
        "brain": algorithm_brain.load_brain(),
        "recipe": algorithm_brain.get_optimal_recipe()
    })

@app.route("/api/algorithm/learn_now", methods=["POST"])
def algorithm_learn_now():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    def run_learning():
        algorithm_brain.analyze_and_update()
    threading.Thread(target=run_learning, daemon=True).start()
    return jsonify({"success": True, "message": "🧠 Post-upload reinforcement learning cycle initiated!"})

@app.route("/api/algorithm/trends")
def algorithm_trends_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    return jsonify(trend_radar.get_current_trends())

@app.route("/api/algorithm/refresh_trends", methods=["POST"])
def algorithm_refresh_trends():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    trends = trend_radar.fetch_live_youtube_trends()
    return jsonify({"success": True, "count": len(trends), "trends": trends})

@app.route("/api/health")
def system_health_api():
    if load_config().get("saas_mode", True):
        u = get_current_user()
        if not u or u.get("role") != "owner":
            return jsonify({"status": "ok"})
    return jsonify(system_immune_guard.get_system_health())


def _get_user_byok(user) -> dict:
    if not user:
        return {}
    prefs = saas_db.get_user_prefs(user["id"])
    raw = prefs.get("llm_byok")
    return dict(raw) if isinstance(raw, dict) else {}


def _masked_byok(byok: dict) -> dict:
    import llm_router
    return {
        k: llm_router.mask_secret_value(k, v)
        for k, v in (byok or {}).items()
        if str(v or "").strip()
    }


@app.route("/api/llm/status")
def llm_status_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    import llm_router
    user = get_current_user()
    byok = _get_user_byok(user)
    with llm_router.use_user_keys(byok):
        status = llm_router.get_router_status()
    status["byok_keys"] = _masked_byok(byok)
    return jsonify(status)


@app.route("/api/llm/sync", methods=["POST"])
def llm_sync_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    import llm_router
    user = get_current_user()
    byok = _get_user_byok(user)
    llm_router.sync_free_llm_catalog(force=True)
    with llm_router.use_user_keys(byok):
        status = llm_router.get_router_status()
    status["byok_keys"] = _masked_byok(byok)
    return jsonify({"success": True, **status})


@app.route("/api/llm/probe", methods=["POST"])
def llm_probe_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    import llm_router
    user = get_current_user()
    byok = _get_user_byok(user)
    with llm_router.use_user_keys(byok):
        status = llm_router.probe_providers()
    status["byok_keys"] = _masked_byok(byok)
    return jsonify({"success": True, **status})


@app.route("/api/llm/byok", methods=["POST"])
def llm_byok_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    import llm_router
    payload = request.json or {}
    updates = payload.get("keys") if isinstance(payload.get("keys"), dict) else payload
    changed = llm_router.save_local_env_keys(updates)
    if not changed:
        return jsonify({"success": False, "error": "No valid LLM key or http(s) URL fields provided."}), 400
    status = llm_router.get_router_status()
    status["byok_keys"] = {
        k: llm_router.mask_secret_value(k, os.environ.get(k, ""))
        for k in llm_router.BYOK_ALLOWED_KEYS
        if os.environ.get(k, "").strip()
    }
    return jsonify({"success": True, "storage": "server_pool", "updated": changed, **status})


@app.route("/api/llm/catalog")
def llm_catalog_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    import llm_router
    no_card = request.args.get("no_card", "1") != "0"
    try:
        limit = min(88, max(1, int(request.args.get("limit", 25))))
    except (TypeError, ValueError):
        limit = 25
    return jsonify({
        "success": True,
        "providers": llm_router.get_catalog_recommendations(no_card_only=no_card, limit=limit),
    })

@app.route("/api/health/report_client_error", methods=["POST"])
def report_client_error():
    payload = request.json or {}
    event = system_immune_guard.record_client_error(payload)
    return jsonify({"success": True, "event": event})

@app.route("/api/scheduler/rebalance", methods=["POST"])
def scheduler_rebalance_api():
    u, err = _require_saas_user()
    if err:
        return err
    import scheduler
    data = request.json or {}
    cid = data.get("channel_id")
    res = scheduler.rebalance_all_staged_schedules(channel_id=cid, user_id=u["id"] if u else None)
    return jsonify(res)


@app.route("/api/schedule/settings", methods=["GET", "POST"])
def schedule_settings_api():
    import scheduler
    import config_loader
    u = get_current_user()
    uid = u["id"] if u else None
    if request.method == "GET":
        s = scheduler.get_user_schedule_settings(uid)
        return jsonify({
            "schedule_slots": s["schedule_slots"],
            "shorts_per_day": s["shorts_per_day"],
            "timezone_offset_minutes": s["timezone_offset_minutes"],
            "timezone_label": s["timezone_label"],
        })

    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    data = request.json or {}
    slots = scheduler.normalize_slot_times(data.get("schedule_slots") or data.get("schedule_slots_ist"))
    try:
        shorts_per_day = max(1, min(10, int(data.get("shorts_per_day", len(slots)))))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid shorts_per_day value."}), 400
    try:
        tz_offset = max(-720, min(840, int(data.get("timezone_offset_minutes", 330))))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid timezone offset."}), 400
    tz_label = (data.get("timezone_label") or "").strip()[:16]

    updates = {
        "schedule_slots": slots,
        "schedule_slots_ist": slots,
        "shorts_per_day": shorts_per_day,
        "timezone_offset_minutes": tz_offset,
        "timezone_label": tz_label,
    }
    if u and u.get("role") != "owner":
        saas_db.update_user_prefs(u["id"], updates)
    else:
        cfg = load_config()
        cfg.update(updates)
        config_loader.save_config(cfg)

    rebalance_res = None
    if data.get("rebalance"):
        rebalance_res = scheduler.rebalance_all_staged_schedules(user_id=uid)

    eff = scheduler.get_user_schedule_settings(uid)
    return jsonify({
        "success": True,
        "settings": {
            "schedule_slots": eff["schedule_slots"],
            "shorts_per_day": eff["shorts_per_day"],
            "timezone_offset_minutes": eff["timezone_offset_minutes"],
            "timezone_label": eff["timezone_label"],
        },
        "rebalance": rebalance_res,
    })


@app.route("/api/staged/<stage_id>/schedule", methods=["POST"])
def schedule_single_clip_api(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    staged = uploader.get_staged_video(stage_id, user_id=uid)
    if not staged:
        return jsonify({"success": False, "error": "Clip not found."}), 404

    import scheduler
    data = request.json or {}
    if data.get("auto_next"):
        slots = scheduler.get_next_publishing_slots(1, exclude_stage_ids=[stage_id], channel_id=staged.get("channel_profile"), user_id=uid)
        if not slots:
            return jsonify({"success": False, "error": "No upcoming schedule slots found."}), 400
        target_utc = slots[0]["utc_rfc3339"]
    else:
        target_utc = (data.get("target_utc_iso") or "").strip()
        if not target_utc:
            return jsonify({"success": False, "error": "Please select a date & time."}), 400

    try:
        updated = scheduler.schedule_clip_custom(
            stage_id,
            target_utc,
            user_id=uid,
            channel_id=staged.get("channel_profile"),
            mark_ig_scheduled=bool(instagram_publisher.is_logged_in(user_id=uid)),
        )
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400

    yt_result = None
    if data.get("approve_yt"):
        yt_result = uploader.publish_to_youtube(stage_id, user_id=uid)
        if yt_result and not yt_result.get("success"):
            return jsonify({"success": False, "error": yt_result.get("error", "YouTube scheduling failed."), "item": updated}), 400

    return jsonify({
        "success": True,
        "item": updated,
        "youtube": yt_result,
        "scheduled_display": updated.get("scheduled_display"),
        "publish_at": updated.get("publish_at"),
        "message": f"Scheduled for {updated.get('scheduled_display')}",
    })

@app.route("/api/revive/diagnose")
def revive_diagnose_api():
    u, err = _require_saas_user()
    if err:
        return err
    clip_id = request.args.get("id")
    if not clip_id:
        return jsonify({"error": "Missing clip id"}), 400
    import rehook_reviver
    import llm_router
    with llm_router.use_user_keys(_get_user_byok(u)):
        diag = rehook_reviver.analyze_clip_retention(clip_id, user_id=u["id"] if u else None)
    return jsonify(diag)

@app.route("/api/revive/remaster", methods=["POST"])
def revive_remaster_api():
    u, err = _require_saas_user()
    if err:
        return err
    payload = request.json or {}
    clip_id = payload.get("clip_id")
    chosen_hook = payload.get("chosen_hook")
    if not clip_id:
        return jsonify({"success": False, "error": "Missing clip_id"}), 400
    try:
        import rehook_reviver
        import llm_router
        with llm_router.use_user_keys(_get_user_byok(u)):
            new_item = rehook_reviver.remaster_and_restage_clip(clip_id, chosen_hook=chosen_hook, user_id=u["id"] if u else None)
        return jsonify({"success": True, "item": new_item})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/analytics")
def analytics_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    return jsonify(analytics_engine.get_channel_analytics())

@app.route("/api/ab_reviver/status")
def ab_reviver_status_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    return jsonify(ab_title_reviver.ab_reviver.get_status())

@app.route("/api/ab_reviver/check_now", methods=["POST"])
def ab_reviver_check_now():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    def run_check():
        ab_title_reviver.ab_reviver.check_and_rotate_titles()
    threading.Thread(target=run_check, daemon=True).start()
    return jsonify({"success": True, "message": "🎯 A/B Title Reviver scan initiated in background!"})

@app.route("/api/comment_reply/status")
def comment_reply_status_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    return jsonify(comment_reply_daemon.reply_daemon.get_status())

@app.route("/api/comment_reply/check_now", methods=["POST"])
def comment_reply_check_now():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    def run_check():
        comment_reply_daemon.reply_daemon.process_replies_cycle()
    threading.Thread(target=run_check, daemon=True).start()
    return jsonify({"success": True, "message": "💬 Comment scan & auto-reply initiated in background!"})

@app.route("/api/job_status")
def job_status_api():
    u = get_current_user()
    return jsonify(job_tracker.get_job_status(user_id=u["id"] if u else None))

@app.route("/connect_youtube")
def connect_youtube():
    from google_auth_oauthlib.flow import InstalledAppFlow

    channel_id = (request.args.get("channel") or "football").strip().lower()
    u = get_current_user()
    if load_config().get("saas_mode", True) and not u:
        return redirect("/login")
    uid = u["id"] if u else None
    creds_path = BASE_DIR / "client_secret.json"
    if not creds_path.exists():
        return "Error: client_secret.json not found in workspace/youtube_factory!", 404

    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
    redirect_uri = request.host_url.rstrip("/") + "/oauth2callback"
    flow = InstalledAppFlow.from_client_secrets_file(
        str(creds_path),
        SCOPES,
        redirect_uri=redirect_uri
    )
    auth_url, state = flow.authorization_url(prompt="consent", access_type="offline")
    ACTIVE_FLOWS[state] = (flow, channel_id, uid, redirect_uri)
    return redirect(auth_url)

@app.route("/oauth2callback")
def oauth2callback():
    from google_auth_oauthlib.flow import InstalledAppFlow

    state = request.args.get("state")
    code = request.args.get("code")
    if not code:
        import html
        err = html.escape(str(request.args.get("error", "No code returned")))
        return f"<h3>Authentication Cancelled or Failed: {err}</h3><p><a href='/'>Return to Dashboard</a></p>", 400

    creds_path = BASE_DIR / "client_secret.json"
    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
    entry = ACTIVE_FLOWS.pop(state, None)
    if not isinstance(entry, tuple) or len(entry) != 4:
        return "<h3>Invalid or expired OAuth state.</h3><p><a href='/'>Return to Dashboard</a></p>", 400
    flow, channel_id, uid, redirect_uri = entry
    u = get_current_user()
    if load_config().get("saas_mode", True):
        if not u or u["id"] != uid:
            return "<h3>Session mismatch during OAuth callback.</h3><p><a href='/login'>Log in</a></p>", 403

    token_pickle = uploader.get_token_pickle_path(channel_id=channel_id, user_id=uid)

    try:
        auth_response_url = request.url.replace("http://", "https://") if str(redirect_uri).startswith("https://") else request.url
        flow.fetch_token(authorization_response=auth_response_url)
        creds = flow.credentials

        with open(token_pickle, "wb") as f:
            pickle.dump(creds, f)

        print(f"[AUTH SUCCESS:{channel_id}] Token saved successfully to {token_pickle}!")
        return redirect(f"/?channel={channel_id}&connected=1")
    except Exception as e:
        import html
        print(f"[AUTH ERROR] Failed during token exchange: {e}")
        return f"<h3>Token Exchange Error: {html.escape(str(e))}</h3><p><a href='/connect_youtube?channel={html.escape(channel_id)}'>Try Connecting Again</a></p>", 500

@app.route("/api/staged")
def get_all_staged():
    u, err = _require_saas_user()
    if err:
        return err
    import virality_scorer
    cid = request.args.get("channel") or "all"
    items = uploader.list_staged_videos(channel_id=cid, user_id=u["id"] if u else None)
    for item in items:
        item["virality_score"] = virality_scorer.score_staged_manifest(item)
    if (request.args.get("sort") or "").lower() == "virality":
        items.sort(key=lambda x: x.get("virality_score", {}).get("overall_score", 0), reverse=True)
    return jsonify(items)

@app.route("/api/staged/<stage_id>")
def get_single_staged(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    item = uploader.get_staged_video(stage_id, user_id=u["id"] if u else None)
    if item:
        return jsonify(item)
    return jsonify({"error": "Not found"}), 404

@app.route("/video/<stage_id>")
def serve_video(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    item = uploader.get_staged_video(stage_id, user_id=u["id"] if u else None)
    if item:
        vpath = _resolve_staged_file(item.get("dir_path", ""), item.get("video_file", "video.mp4"))
        if vpath and vpath.exists():
            as_dl = request.args.get("download") == "1"
            return send_file(
                str(vpath),
                mimetype="video/mp4",
                as_attachment=as_dl,
                download_name=f"hooklab_{stage_id}.mp4",
            )
    return "Video not found", 404

@app.route("/thumbnail/<stage_id>")
def serve_thumbnail(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    item = uploader.get_staged_video(stage_id, user_id=u["id"] if u else None)
    if item:
        tpath = _resolve_staged_file(item.get("dir_path", ""), item.get("thumbnail_file", "thumbnail.jpg"))
        if tpath and tpath.exists():
            return send_file(str(tpath), mimetype="image/jpeg")
    return "Thumbnail not found", 404

@app.route("/api/approve/<stage_id>", methods=["POST"])
@app.route("/api/staged/<stage_id>/approve", methods=["POST"])
def approve_stage(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    staged = uploader.get_staged_video(stage_id, user_id=uid)
    if not staged:
        return jsonify({"success": False, "error": f"Staged clip {stage_id} not found."}), 404

    # Ensure video has a future slot assigned (replace missing or stale past slots)
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    existing_pub_dt = instagram_scheduler.parse_utc_timestamp(staged.get("publish_at")) if staged.get("publish_at") else None
    if not existing_pub_dt or existing_pub_dt <= now_utc + datetime.timedelta(seconds=60):
        import scheduler
        slots = scheduler.get_next_publishing_slots(1, exclude_stage_ids=[stage_id], channel_id=staged.get("channel_profile"), user_id=uid)
        if slots:
            slot = slots[0]
            uploader.update_staged_video(stage_id, {
                "publish_at": slot["utc_rfc3339"],
                "scheduled_display": slot["ist_display"],
                "scheduled_slot_index": slot["slot_index"],
                "instagram_publish_at": slot["utc_rfc3339"],
                "instagram_scheduled_display": slot["ist_display"],
                "instagram_status": "scheduled"
            }, user_id=uid)
            staged["publish_at"] = slot["utc_rfc3339"]
            staged["scheduled_display"] = slot["ist_display"]

    pub_at = staged.get("publish_at")
    display_slot = staged.get("scheduled_display") or "Scheduled Slot"

    # Step 1: Schedule to YouTube as private scheduled release
    result = uploader.publish_to_youtube(stage_id, user_id=uid)

    # Step 2: Schedule to Instagram at the EXACT SAME TIME
    cfg = load_config()
    target_utc = instagram_scheduler.parse_utc_timestamp(pub_at) if pub_at else None
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    ig_active = bool(cfg.get("enable_instagram_autopost", True) and instagram_publisher.is_logged_in(user_id=uid))

    if ig_active:
        if target_utc and target_utc > now_utc:
            instagram_scheduler.schedule_reel(stage_id, target_utc_iso=pub_at, target_ist_display=display_slot, user_id=uid)
            print(f"[approval] ⏰ Clip {stage_id} synchronized & scheduled on YouTube + Instagram for: {display_slot}")
        else:
            threading.Thread(target=lambda: instagram_publisher.publish_staged_to_instagram(stage_id, user_id=uid), daemon=True).start()

    yt_ok = bool(result and result.get("success"))
    if not yt_ok and not ig_active:
        return jsonify({
            "success": False,
            "error": (result or {}).get("error") or "YouTube scheduling failed.",
            "youtube": result,
        }), 400

    return jsonify({
        "success": True,
        "slot": display_slot,
        "youtube": result,
        "message": f"Scheduled for {display_slot}!"
    })

@app.route("/api/staged/<stage_id>/publish_now", methods=["POST"])
@app.route("/api/publish_now/<stage_id>", methods=["POST"])
def publish_now_stage(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    staged = uploader.get_staged_video(stage_id, user_id=uid)
    if not staged:
        return jsonify({"success": False, "error": f"Staged clip {stage_id} not found."}), 404

    # 1. Publish immediately to YouTube as public
    yt_res = uploader.publish_to_youtube(stage_id, privacy_status="public", user_id=uid)

    # 2. Publish immediately to Instagram as a live Reel
    ig_res = None
    if instagram_publisher.is_logged_in(user_id=uid):
        try:
            ig_res = instagram_publisher.publish_staged_to_instagram(stage_id, user_id=uid)
        except Exception as e:
            ig_res = {"success": False, "error": str(e)}

    yt_published = bool(yt_res and yt_res.get("published"))
    ig_published = bool(ig_res and ig_res.get("success"))
    if not yt_published and not ig_published:
        err_msg = (yt_res or {}).get("error") or (ig_res or {}).get("error") or "Connect YouTube or Instagram in Channels before publishing."
        return jsonify({"success": False, "error": err_msg, "youtube": yt_res, "instagram": ig_res}), 400

    return jsonify({
        "success": True,
        "youtube": yt_res,
        "instagram": ig_res,
        "message": "Published! Clip updated."
    })

@app.route("/api/instagram/status")
def ig_status_api():
    u = get_current_user()
    uid = u["id"] if u else None
    cfg = load_config()
    logged = instagram_publisher.is_logged_in(user_id=uid)
    return jsonify({
        "logged_in": logged,
        "username": cfg.get("instagram_username", "") if uid is None else "",
        "auto_post": cfg.get("enable_instagram_autopost", True)
    })

@app.route("/api/instagram/login", methods=["POST"])
def ig_login_api():
    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    data = request.json or {}
    cid = data.get("channel_id")
    sessionid = data.get("sessionid", "").strip()
    if sessionid:
        res = instagram_publisher.login_with_sessionid(sessionid, channel_id=cid, user_id=uid)
        return jsonify(res)
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()
    code = data.get("code", "").strip() or None
    if not username or not password:
        return jsonify({"success": False, "message": "Username and password required"}), 400
    res = instagram_publisher.login_instagram(username, password, verification_code=code, channel_id=cid, user_id=uid)
    return jsonify(res)

@app.route("/api/instagram/logout", methods=["POST"])
def ig_logout_api():
    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    data = request.json or {}
    res = instagram_publisher.logout_instagram(channel_id=data.get("channel_id"), user_id=uid)
    return jsonify(res)

@app.route("/api/instagram/publish/<stage_id>", methods=["POST"])
def ig_publish_api(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    res = instagram_publisher.publish_staged_to_instagram(stage_id, user_id=uid)
    return jsonify(res)

@app.route("/api/instagram/schedule/<stage_id>", methods=["POST"])
def ig_schedule_api(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    data = request.json or {}
    target_utc = data.get("target_utc")
    res = instagram_scheduler.schedule_reel(stage_id, target_utc_iso=target_utc, user_id=u["id"] if u else None)
    return jsonify(res)

@app.route("/api/instagram/cancel_schedule/<stage_id>", methods=["POST"])
def ig_cancel_schedule_api(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    res = instagram_scheduler.cancel_schedule(stage_id, user_id=u["id"] if u else None)
    return jsonify(res)

@app.route("/api/instagram/schedule_all", methods=["POST"])
def ig_schedule_all_api():
    u, err = _require_saas_user()
    if err:
        return err
    data = request.json or {}
    res = instagram_scheduler.schedule_all_pending(channel_id=data.get("channel_id"), user_id=u["id"] if u else None)
    return jsonify(res)

@app.route("/api/instagram/scheduler_status")
def ig_scheduler_status_api():
    u, err = _require_saas_user()
    if err:
        return err
    return jsonify(instagram_scheduler.scheduler_daemon.get_status(user_id=u["id"] if u else None))

@app.route("/api/update/<stage_id>", methods=["POST"])
@app.route("/api/staged/<stage_id>/update_title", methods=["POST"])
def update_stage(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    data = request.json or {}
    allowed_fields = {
        "title", "description", "instagram_caption",
        "pinned_comment", "first_comment", "tags", "privacy_status",
    }
    updates = {k: v for k, v in data.items() if k in allowed_fields}
    if not updates:
        return jsonify({"success": False, "error": "No editable fields provided."}), 400
    updated = uploader.update_staged_video(stage_id, updates, user_id=u["id"] if u else None)
    if updated:
        return jsonify({"success": True, "item": updated})
    return jsonify({"success": False, "error": "Not found"}), 404

@app.route("/api/delete/<stage_id>", methods=["POST"])
@app.route("/api/staged/<stage_id>/delete", methods=["POST"])
def delete_stage(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    if uploader.delete_staged_video(stage_id, user_id=u["id"] if u else None):
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "Directory not found"}), 404


@app.route("/api/staged/<stage_id>/captions", methods=["GET", "POST"])
def staged_captions_api(stage_id):
    u, err = _require_saas_user()
    if err:
        return err
    uid = u["id"] if u else None
    item = uploader.get_staged_video(stage_id, user_id=uid)
    if not item:
        return jsonify({"success": False, "error": "Clip not found"}), 404

    item_dir = Path(item["dir_path"])
    words_file = item_dir / "words.json"
    clean_video = item_dir / "clean_no_subs.mp4"
    final_video = _resolve_staged_file(item.get("dir_path", ""), item.get("video_file", "video.mp4"))
    if not final_video:
        return jsonify({"success": False, "error": "Invalid clip video path"}), 400

    if request.method == "GET":
        words = []
        if words_file.exists():
            try:
                words = json.loads(words_file.read_text(encoding="utf-8"))
            except Exception:
                words = []
        return jsonify({
            "success": True,
            "transcript": item.get("transcript", ""),
            "words": words,
            "caption_preset": item.get("caption_preset", "opus_hormozi"),
            "highlight_color": item.get("highlight_color", "#00FF7F"),
            "watermark_text": item.get("watermark_text", "HOOKLAB"),
            "can_rerender": clean_video.exists(),
        })

    data = request.json or {}
    new_transcript = (data.get("transcript") or "").strip()
    preset_name = data.get("caption_preset") or item.get("caption_preset", "opus_hormozi")
    highlight_color = data.get("highlight_color") or item.get("highlight_color", "#00FF7F")
    watermark_text = data.get("watermark_text") if "watermark_text" in data else item.get("watermark_text", "HOOKLAB")

    words = data.get("words")
    if not isinstance(words, list) or not words:
        orig_words = []
        if words_file.exists():
            try:
                orig_words = json.loads(words_file.read_text(encoding="utf-8"))
            except Exception:
                orig_words = []

        edited_tokens = new_transcript.split()
        if orig_words and edited_tokens:
            # Map edited words onto existing timing slots cleanly
            words = []
            total_dur = max(float(orig_words[-1].get("end", 30.0)), 1.0)
            for idx, tok in enumerate(edited_tokens):
                if idx < len(orig_words):
                    words.append({"word": tok, "start": orig_words[idx]["start"], "end": orig_words[idx]["end"]})
                else:
                    last_end = words[-1]["end"] if words else 0.0
                    words.append({"word": tok, "start": round(last_end, 2), "end": round(min(total_dur + 2.0, last_end + 0.35), 2)})
        elif edited_tokens:
            dur = float(item.get("duration", 30.0) or 30.0)
            step = max(0.2, dur / max(1, len(edited_tokens)))
            words = [
                {"word": tok, "start": round(i * step, 2), "end": round((i + 1) * step, 2)}
                for i, tok in enumerate(edited_tokens)
            ]
        else:
            words = orig_words

    if not words:
        return jsonify({"success": False, "error": "No caption words available for this clip."}), 400

    if not clean_video.exists():
        return jsonify({"success": False, "error": "Clean base video not available for older clips. Generate a new clip to edit captions live."}), 400

    ass_path = item_dir / "edited_captions.ass"
    dur = float(item.get("duration", 35.0) or 35.0)
    subtitles_engine.generate_kinetic_ass(
        words,
        ass_path,
        position="lower_center",
        hook_text=None,
        watermark_text=watermark_text,
        total_duration=dur,
        preset_name=preset_name,
        highlight_hex=highlight_color,
    )

    import ffmpeg_utils
    tmp_out = item_dir / "rerendered_tmp.mp4"
    clean_ass = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
    res = ffmpeg_utils.run_ffmpeg_h264(
        lambda encode_args: [
            "ffmpeg", "-y",
            "-i", str(clean_video),
            "-vf", f"ass='{clean_ass}'",
            *encode_args,
            "-c:a", "copy",
            str(tmp_out),
        ],
        quality=22,
        label="caption_rerender",
    )
    ass_path.unlink(missing_ok=True)
    if res.returncode != 0 or not tmp_out.exists():
        tmp_out.unlink(missing_ok=True)
        return jsonify({"success": False, "error": "Caption re-render failed."}), 500

    os.replace(str(tmp_out), str(final_video))
    words_file.write_text(json.dumps(words, ensure_ascii=False, indent=2), encoding="utf-8")

    final_txt = " ".join(w["word"] for w in words)
    import virality_scorer
    new_score = virality_scorer.score_clip(
        transcript_text=final_txt,
        duration=dur,
        audio_energy=item.get("audio_energy", 800),
        title=item.get("title", ""),
        has_face=True,
    )
    uploader.update_staged_video(stage_id, {
        "transcript": final_txt,
        "caption_preset": preset_name,
        "highlight_color": highlight_color,
        "watermark_text": watermark_text,
        "virality_score": new_score,
    }, user_id=uid)
    return jsonify({"success": True, "transcript": final_txt, "virality_score": new_score})

@app.route("/api/generate", methods=["POST"])
def generate_async():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    def run_job():
        import subprocess
        python_exe = sys.executable
        script = str(BASE_DIR / "run_pipeline.py")
        subprocess.run([python_exe, script], cwd=str(BASE_DIR))
    
    thread = threading.Thread(target=run_job, daemon=True)
    thread.start()
    return jsonify({
        "success": True,
        "message": "Autonomous pipeline started in background. Refresh in ~30 seconds to view rendered Short."
    })

def _refund_batch_shortfall(user_id, needed_mins: float, requested_clips: int, actual_clips: int, source_url: str, job_label: str):
    """Refunds unused minutes if a batch produces 0 clips or fewer than requested."""
    if user_id is None or needed_mins <= 0:
        return
    if actual_clips <= 0:
        saas_db.refund_usage(user_id, needed_mins, reason=f"{job_label}_empty", source_url=source_url, clips_generated=0)
    elif requested_clips > 0 and actual_clips < requested_clips:
        unused = round(needed_mins * (requested_clips - actual_clips) / requested_clips, 2)
        if unused > 0:
            saas_db.refund_usage(user_id, unused, reason=f"{job_label}_partial", source_url=source_url, clips_generated=actual_clips)


@app.route("/api/clip", methods=["POST"])
@app.route("/api/clip_url", methods=["POST"])
def clip_async():
    user, err = _require_saas_user()
    if err:
        return err
    data = request.json or {}
    url = data.get("url")
    ok_url, url_err = _is_safe_public_url(url)
    if not ok_url:
        return jsonify({"success": False, "status": "error", "error": url_err}), 400

    active_uid = user["id"] if user else None
    start_time = data.get("start_time", "00:01:00")
    try:
        duration = max(5, min(90, int(data.get("duration", 30))))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid clip duration."}), 400
    channel_id = data.get("channel_id")
    layout = data.get("layout", "auto")
    caption_preset = data.get("caption_preset")
    language = data.get("language")
    caption_task = data.get("caption_task", "transcribe")
    aspect_ratio = data.get("aspect_ratio", "9:16")

    cfg_base = dict(load_config())
    if user:
        cfg_base.update(saas_db.get_user_prefs(user["id"]))
    brand_watermark = cfg_base.get("brand_watermark") or cfg_base.get("watermark_text", "HOOKLAB")
    brand_color = cfg_base.get("brand_color") or None
    if not caption_preset:
        caption_preset = cfg_base.get("subtitle_preset")

    started, _ = job_tracker.try_start_job(job_type="single_clipping", total_clips=1, source_title="Video URL", user_id=active_uid)
    if not started:
        return jsonify({"success": False, "error": "A clipping job is already running. Please wait."}), 409

    needed_mins = 0.0
    if user:
        needed_mins = max(0.5, round(duration / 60.0, 2))
        allowed, reason = saas_db.reserve_quota(user["id"], needed_mins, job_type="single_clip", source_url=url, clips_generated=1)
        if not allowed:
            job_tracker.finish_job(success=False, error=reason, user_id=active_uid)
            return jsonify({"success": False, "error": reason, "upgrade_url": "/pricing"}), 402

    user_byok = _get_user_byok(user)

    def run_clip():
        import clipper
        import llm_router
        job_tracker.set_thread_user(active_uid)
        try:
            with llm_router.use_user_keys(user_byok):
                staged = clipper.download_and_clip(
                    url,
                    start_time=start_time,
                    duration=duration,
                    layout=layout,
                    channel_id=channel_id,
                    caption_preset=caption_preset,
                    language=language,
                    caption_task=caption_task,
                    user_id=active_uid,
                    aspect_ratio=aspect_ratio,
                    brand_watermark=brand_watermark,
                    brand_color=brand_color,
                )
            if not staged and active_uid is not None:
                saas_db.refund_usage(active_uid, needed_mins, reason="single_clip_empty", source_url=url)
            job_tracker.finish_job(success=bool(staged), error=None if staged else "Clip failed to render.", user_id=active_uid)
        except Exception as e:
            print(f"[CLIP ERROR] {e}", flush=True)
            if active_uid is not None:
                saas_db.refund_usage(active_uid, needed_mins, reason="single_clip_error", source_url=url)
            job_tracker.finish_job(success=False, error=str(e), user_id=active_uid)

    thread = threading.Thread(target=run_clip, daemon=True)
    thread.start()
    return jsonify({
        "success": True,
        "status": "started",
        "message": "✂️ Clip downloaded & reframed to 9:16 Short! Refresh in ~15s to view."
    })

@app.route("/api/batch_clip", methods=["POST"])
def batch_clip_async():
    user, err = _require_saas_user()
    if err:
        return err
    data = request.json or {}
    url = data.get("url")
    ok_url, url_err = _is_safe_public_url(url)
    if not ok_url:
        return jsonify({"success": False, "status": "error", "error": url_err}), 400

    active_uid = user["id"] if user else None
    try:
        num_clips = max(1, min(15, int(data.get("num_clips", 4))))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid num_clips value."}), 400
    channel_id = data.get("channel_id")
    layout = data.get("layout", "auto")
    caption_preset = data.get("caption_preset")
    language = data.get("language")
    caption_task = data.get("caption_task", "transcribe")
    topic_prompt = (data.get("topic_prompt") or "").strip()
    aspect_ratio = data.get("aspect_ratio", "9:16")

    cfg_base = dict(load_config())
    if user:
        cfg_base.update(saas_db.get_user_prefs(user["id"]))
    brand_watermark = cfg_base.get("brand_watermark") or cfg_base.get("watermark_text", "HOOKLAB")
    brand_color = cfg_base.get("brand_color") or None
    if not caption_preset:
        caption_preset = cfg_base.get("subtitle_preset")

    if user:
        max_clips = user["plan"].get("max_clips_per_video", 3)
        if num_clips > max_clips and user["role"] != "owner":
            return jsonify({
                "success": False,
                "error": f"Your {user['plan']['name']} plan supports up to {max_clips} clips per video. Upgrade at /pricing.",
                "upgrade_url": "/pricing",
            }), 402

    started, _ = job_tracker.try_start_job(job_type="batch_clipping", total_clips=num_clips, source_title="Analyzing video URL...", user_id=active_uid)
    if not started:
        return jsonify({"success": False, "error": "A clipping job is already running. Please wait for it to finish."}), 409

    needed_mins = 0.0
    if user:
        needed_mins = max(1.0, round((num_clips * 35) / 60.0, 2))
        allowed, reason = saas_db.reserve_quota(user["id"], needed_mins, job_type="batch_clip", source_url=url, clips_generated=num_clips)
        if not allowed:
            job_tracker.finish_job(success=False, error=reason, user_id=active_uid)
            return jsonify({"success": False, "error": reason, "upgrade_url": "/pricing"}), 402

    user_byok = _get_user_byok(user)

    def run_batch():
        import batch_clipper
        import llm_router
        job_tracker.set_thread_user(active_uid)
        try:
            with llm_router.use_user_keys(user_byok):
                results = batch_clipper.run_batch_clipping(
                    url,
                    num_clips=num_clips,
                    channel_id=channel_id,
                    layout=layout,
                    caption_preset=caption_preset,
                    language=language,
                    caption_task=caption_task,
                    user_id=active_uid,
                    topic_prompt=topic_prompt,
                    aspect_ratio=aspect_ratio,
                    brand_watermark=brand_watermark,
                    brand_color=brand_color,
                ) or []
            _refund_batch_shortfall(active_uid, needed_mins, num_clips, len(results), url, "batch_clip")
        except Exception as e:
            print(f"[BATCH CLIP ERROR] {e}", flush=True)
            if active_uid is not None:
                saas_db.refund_usage(active_uid, needed_mins, reason="batch_clip_error", source_url=url)
            job_tracker.finish_job(success=False, error=str(e), user_id=active_uid)

    thread = threading.Thread(target=run_batch, daemon=True)
    thread.start()
    return jsonify({
        "success": True,
        "status": "started",
        "message": f"Batch Slicer started for {num_clips} Shorts!"
    })


@app.route("/api/upload_clip", methods=["POST"])
def upload_clip_async():
    user, err = _require_saas_user()
    if err:
        return err
    if "video" not in request.files:
        return jsonify({"success": False, "error": "No video file uploaded."}), 400
    f = request.files["video"]
    if not f or not f.filename:
        return jsonify({"success": False, "error": "Invalid video file."}), 400
    active_uid = user["id"] if user else None
    ext = Path(f.filename).suffix.lower()
    if ext not in {".mp4", ".mov", ".mkv", ".webm"}:
        return jsonify({"success": False, "error": "Supported formats: .mp4, .mov, .mkv, .webm"}), 400

    try:
        num_clips = max(1, min(15, int(request.form.get("num_clips", 4))))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid num_clips value."}), 400
    layout = request.form.get("layout", "auto")
    caption_preset = request.form.get("caption_preset")
    language = request.form.get("language")
    caption_task = request.form.get("caption_task", "transcribe")
    upload_start_time = request.form.get("start_time", "00:00:05")
    topic_prompt = (request.form.get("topic_prompt") or "").strip()
    aspect_ratio = request.form.get("aspect_ratio", "9:16")

    cfg_base = dict(load_config())
    if user:
        cfg_base.update(saas_db.get_user_prefs(user["id"]))
    brand_watermark = cfg_base.get("brand_watermark") or cfg_base.get("watermark_text", "HOOKLAB")
    brand_color = cfg_base.get("brand_color") or None
    if not caption_preset:
        caption_preset = cfg_base.get("subtitle_preset")

    if user:
        max_clips = user["plan"].get("max_clips_per_video", 3)
        if num_clips > max_clips and user["role"] != "owner":
            return jsonify({"success": False, "error": f"Your {user['plan']['name']} plan supports up to {max_clips} clips per video.", "upgrade_url": "/pricing"}), 402

    started, _ = job_tracker.try_start_job(
        job_type="single_clipping" if num_clips <= 1 else "batch_clipping",
        total_clips=num_clips,
        source_title=f.filename,
        user_id=active_uid,
    )
    if not started:
        return jsonify({"success": False, "error": "A clipping job is already running."}), 409

    needed_mins = 0.0
    if user:
        needed_mins = max(1.0, round((num_clips * 35) / 60.0, 2))
        allowed, reason = saas_db.reserve_quota(user["id"], needed_mins, job_type="upload_clip", source_url=f.filename, clips_generated=num_clips)
        if not allowed:
            job_tracker.finish_job(success=False, error=reason, user_id=active_uid)
            return jsonify({"success": False, "error": reason, "upgrade_url": "/pricing"}), 402

    upload_dir = BASE_DIR / "output" / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{secrets.token_hex(6)}{ext}"
    saved_path = upload_dir / safe_name
    try:
        f.save(str(saved_path))
    except Exception as save_err:
        if user:
            saas_db.refund_usage(user["id"], needed_mins, reason="upload_save_error", source_url=f.filename)
        job_tracker.finish_job(success=False, error=str(save_err), user_id=active_uid)
        return jsonify({"success": False, "error": "Failed to save uploaded video."}), 500

    user_byok = _get_user_byok(user)

    def run_upload_clip():
        import clipper
        import batch_clipper
        import llm_router
        job_tracker.set_thread_user(active_uid)
        try:
            with llm_router.use_user_keys(user_byok):
                if num_clips <= 1:
                    staged = clipper.download_and_clip(
                        str(saved_path),
                        start_time=upload_start_time,
                        duration=35,
                        layout=layout,
                        caption_preset=caption_preset,
                        language=language,
                        caption_task=caption_task,
                        user_id=active_uid,
                        aspect_ratio=aspect_ratio,
                        brand_watermark=brand_watermark,
                        brand_color=brand_color,
                    )
                    if not staged and active_uid is not None:
                        saas_db.refund_usage(active_uid, needed_mins, reason="upload_clip_empty", source_url=f.filename)
                    job_tracker.finish_job(success=bool(staged), error=None if staged else "Clip failed to render.", user_id=active_uid)
                else:
                    results = batch_clipper.run_batch_clipping(
                        str(saved_path),
                        num_clips=num_clips,
                        layout=layout,
                        caption_preset=caption_preset,
                        language=language,
                        caption_task=caption_task,
                        user_id=active_uid,
                        topic_prompt=topic_prompt,
                        aspect_ratio=aspect_ratio,
                        brand_watermark=brand_watermark,
                        brand_color=brand_color,
                    ) or []
                    _refund_batch_shortfall(active_uid, needed_mins, num_clips, len(results), f.filename, "upload_clip")
        except Exception as e:
            print(f"[UPLOAD CLIP ERROR] {e}", flush=True)
            if active_uid is not None:
                saas_db.refund_usage(active_uid, needed_mins, reason="upload_clip_error", source_url=f.filename)
            job_tracker.finish_job(success=False, error=str(e), user_id=active_uid)
        finally:
            try:
                saved_path.unlink(missing_ok=True)
            except Exception:
                pass

    threading.Thread(target=run_upload_clip, daemon=True).start()
    return jsonify({"success": True, "status": "started", "message": "Uploaded! Generating viral clips..."})

@app.route("/api/publish_all", methods=["POST"])
@app.route("/api/staged/upload_all_scheduled", methods=["POST"])
@app.route("/api/staged/approve_all", methods=["POST"])
def publish_all_staged():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    import scheduler
    data = request.json or {}
    cid = data.get("channel_id")
    # Rebalance all unreleased clips to guarantee 100% collision-free synchronized slots across 3/day calendar
    scheduler.rebalance_all_staged_schedules(channel_id=cid)

    items = uploader.list_staged_videos(channel_id=cid)
    approved_count = 0
    ig_scheduled_count = 0
    errors = []
    cfg = load_config()

    for item in items:
        if item.get("status") != "published" and item.get("instagram_status") != "published":
            pub_at = item.get("publish_at")
            display_slot = item.get("scheduled_display")
            item_cid = cid or item.get("channel_profile") or "football"

            # 1. Schedule on YouTube
            res = uploader.publish_to_youtube(item["id"], channel_id=item_cid)
            if res.get("success"):
                approved_count += 1
                # 2. Schedule on Instagram at the exact same slot
                if cfg.get("enable_instagram_autopost", True) and instagram_publisher.is_logged_in(channel_id=item_cid):
                    ig_res = instagram_scheduler.schedule_reel(item["id"], target_utc_iso=pub_at, target_ist_display=display_slot)
                    if ig_res.get("success"):
                        ig_scheduled_count += 1
            else:
                errors.append(res.get("error"))

    return jsonify({
        "success": True,
        "count": approved_count,
        "published_count": approved_count,
        "ig_scheduled_count": ig_scheduled_count,
        "errors": errors,
        "message": f"🚀 Successfully approved & synchronized {approved_count} videos across both YouTube and Instagram (3/day paced)!"
    })

@app.route("/api/config", methods=["GET", "POST"])
def config_api():
    import config_loader
    secret_keys = {"telegram_bot_token", "telegram_chat_id", "callmebot_api_key", "target_phone", "llm_byok"}
    u, err = _require_saas_user()
    if err:
        return err
    if request.method == "POST":
        data = request.json or {}
        if u and u.get("role") != "owner":
            prefs = saas_db.update_user_prefs(u["id"], data)
            safe_prefs = {k: v for k, v in prefs.items() if k not in secret_keys}
            return jsonify({"success": True, "config": safe_prefs})
        cfg = load_config()
        for k, v in data.items():
            if k not in secret_keys:
                cfg[k] = v
        config_loader.save_config(cfg)
        safe_cfg = {k: v for k, v in cfg.items() if k not in secret_keys}
        return jsonify({"success": True, "config": safe_cfg})
    cfg = dict(load_config())
    if u:
        cfg.update(saas_db.get_user_prefs(u["id"]))
    return jsonify({k: v for k, v in cfg.items() if k not in secret_keys})

@app.route("/api/watchdog/status")
def watchdog_status_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    return jsonify(channel_watchdog.watchdog_daemon.get_status())

@app.route("/api/watchdog/toggle", methods=["POST"])
def watchdog_toggle_api():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    import config_loader
    data = request.json or {}
    enable = data.get("enable", True)
    if enable:
        channel_watchdog.watchdog_daemon.start()
        msg = "Watchdog activated."
    else:
        channel_watchdog.watchdog_daemon.stop()
        msg = "Watchdog paused."
    cfg = load_config()
    cfg["enable_watchdog"] = enable
    config_loader.save_config(cfg)
    return jsonify({"success": True, "running": channel_watchdog.watchdog_daemon.is_running, "message": msg})

@app.route("/api/watchdog/check_now", methods=["POST"])
def watchdog_check_now():
    denied = _require_owner_in_saas()
    if denied:
        return denied
    def run_check():
        channel_watchdog.watchdog_daemon.check_once()
    threading.Thread(target=run_check, daemon=True).start()
    return jsonify({"success": True, "message": "Creator scan initiated."})

def run_dashboard(port=5050):
    print("\n=======================================================")
    print("HOOKLAB STUDIO - AI CLIPPING SAAS")
    print(f"   URL: http://localhost:{port}")
    print("=======================================================\n")
    cfg = load_config()
    if not cfg.get("saas_mode", True) and cfg.get("enable_watchdog", False):
        channel_watchdog.watchdog_daemon.start()
    try:
        import waitress
        print("[server] Serving with production Waitress WSGI server")
        waitress.serve(app, host="0.0.0.0", port=port, threads=8)
    except ImportError:
        app.run(host="0.0.0.0", port=port, debug=False, threaded=True)

if __name__ == "__main__":
    cfg = load_config()
    run_dashboard(cfg.get("approval_port", 5050))
