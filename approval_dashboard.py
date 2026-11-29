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
import threading
from pathlib import Path
from flask import Flask, request, jsonify, send_file, render_template_string, redirect

BASE_DIR = Path(__file__).resolve().parent
STAGED_DIR = BASE_DIR / "staged"

app = Flask(__name__)

# Import sibling modules
sys.path.insert(0, str(BASE_DIR))
import uploader
import radar
import channel_watchdog
import broll_manager
import subtitles_engine

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube"
]

def load_config():
    config_path = BASE_DIR / "config.json"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"approval_port": 5050, "channel_name": "Apex Visual Studio"}

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Apex Studio - YouTube Autonomous Control Center</title>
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
      background: #000;
      position: relative;
      width: 100%;
      height: 480px;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
    }
    .video-viewport video {
      height: 100%;
      max-width: 100%;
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
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="logo-badge">▲</div>
      <div>
        <div class="brand-title">APEX <span>STUDIO</span></div>
        <div class="brand-subtitle">Autonomous YouTube Factory</div>
      </div>
    </div>
    <div class="header-actions">
      <div class="badge badge-radar">
        <span class="pulse-dot"></span>
        RADAR ACTIVE • 9:16 ENGINE
      </div>

      {% if is_connected %}
        <div class="badge badge-connected">
          <span class="pulse-dot"></span>
          ● YOUTUBE CHANNEL CONNECTED
        </div>
      {% else %}
        <a href="/connect_youtube" class="btn btn-connect">
          🔑 CONNECT YOUTUBE CHANNEL
        </a>
      {% endif %}

      <div class="badge" style="background: rgba(37, 211, 102, 0.15); color: #25D366; border: 1px solid rgba(37, 211, 102, 0.35);">
        <span>📲</span> WHATSAPP: +91 8317487020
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
      <a href="/connect_youtube" class="btn" style="background: #6366f1; color: #fff; padding: 6px 18px; font-size: 0.82rem;">
        Click Here to Connect Channel ▸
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
        <span>🎮 50/50 Split-Screen (Subway Surfers)</span>
      </label>

      <!-- Kinetic Captions Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="captionsToggle" {% if config.get('enable_kinetic_captions') %}checked{% endif %} onchange="toggleConfig('enable_kinetic_captions', this.checked)">
        <span>🔤 Kinetic Captions (Whisper Gold Karaoke)</span>
      </label>

      <!-- Dynamic BGM & SFX Toggle -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="audioBoostToggle" {% if config.get('enable_audio_boost') %}checked{% endif %} onchange="toggleConfig('enable_audio_boost', this.checked)">
        <span>🎵 Ducked Phonk Beat & Hook SFX</span>
      </label>

      <!-- 24/7 Watchdog Toggle & Status -->
      <label style="display: flex; align-items: center; gap: 8px; cursor: pointer; background: #1e293b; padding: 8px 14px; border-radius: 8px; border: 1px solid #475569; font-size: 0.82rem; font-weight: 600;">
        <input type="checkbox" id="watchdogToggle" {% if watchdog_status and watchdog_status.get('running') %}checked{% endif %} onchange="toggleWatchdog(this.checked)">
        <span>🛰️ 24/7 Watchdog (Speed, Ronaldo, MrBeast, Kai)</span>
      </label>
    </div>

    <div style="display: flex; gap: 10px; align-items: center;">
      <span id="watchdogBadge" style="font-size: 0.76rem; font-weight: 700; padding: 4px 10px; border-radius: 6px; background: {% if watchdog_status and watchdog_status.get('running') %}rgba(16, 185, 129, 0.2){% else %}rgba(244, 63, 94, 0.2){% endif %}; color: {% if watchdog_status and watchdog_status.get('running') %}#10b981{% else %}#f43f5e{% endif %}; border: 1px solid currentColor;">
        ● WATCHDOG: {% if watchdog_status and watchdog_status.get('running') %}ACTIVE (15m interval){% else %}PAUSED{% endif %}
      </span>
      <button class="btn btn-secondary" onclick="checkCreatorsNow()" style="padding: 7px 14px; font-size: 0.78rem;">
        🔍 Scan Creators Now
      </button>
    </div>
  </div>

  <main>
    <div class="section-title">
      <div>
        <h2>Pending Review Queue</h2>
        <p style="font-size: 0.85rem; color: var(--muted); margin-top: 4px;">
          Human-in-the-Loop Gateway: Inspect generated visuals, choose title variant, and approve upload with 1 click.
        </p>
      </div>
      <div style="display: flex; gap: 12px;">
        <button class="btn btn-publish" onclick="uploadAllScheduled()" style="padding: 10px 22px; font-size: 0.86rem;">
          🚀 1-CLICK SCHEDULE ALL TO YOUTUBE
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
              <video controls preload="metadata" poster="/thumbnail/{{ item.id }}">
                <source src="/video/{{ item.id }}" type="video/mp4">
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

              <div class="card-actions">
                {% if item.status == 'published' %}
                  <a href="{{ item.youtube_url }}" target="_blank" class="btn btn-primary" style="justify-content: center; background: #00f0ff; color: #000;">
                    ▶ VIEW LIVE ON YOUTUBE
                  </a>
                {% else %}
                  <button class="btn btn-publish" onclick="approveVideo('{{ item.id }}')">
                    🚀 1-CLICK UPLOAD TO YOUTUBE NOW
                  </button>
                {% endif %}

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
  </main>

  <div id="toast"></div>

  <script>
    function showToast(msg) {
      const t = document.getElementById('toast');
      t.innerText = msg;
      t.style.display = 'block';
      setTimeout(() => { t.style.display = 'none'; }, 4000);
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

    async function submitClip() {
      const url = document.getElementById('clipUrl').value.trim();
      const start = document.getElementById('clipStart').value.trim() || '00:01:00';
      if (!url) {
        showToast('Please paste a YouTube or stream link first!');
        return;
      }
      showToast('✂️ Slicing & reframing 9:16 Short in background (takes ~20s)...');
      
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
          body: JSON.stringify({ url: url, start_time: start, duration: 40 })
        });
        const data = await res.json();
        
        // Poll for new video every 3 seconds
        const initialCount = document.querySelectorAll('.card').length;
        const interval = setInterval(async () => {
          try {
            const listRes = await fetch('/api/staged');
            const items = await listRes.json();
            if (items.length > initialCount) {
              clearInterval(interval);
              showToast('🎉 New 9:16 Short ready!');
              setTimeout(() => location.reload(), 1000);
            }
          } catch(e) {}
        }, 3000);

        // Safety fallback reload after 35s
        setTimeout(() => {
          clearInterval(interval);
          location.reload();
        }, 35000);

      } catch (e) {
        showToast('Failed to trigger clipping.');
        if (btn) {
          btn.innerText = '⚡ SLICE & REFRAME 9:16 SHORT';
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
          body: JSON.stringify({ url: url, num_clips: 10 })
        });
        const data = await res.json();
        showToast(data.message || 'Batch slicing active! Shorts will appear continuously.');
        
        setInterval(async () => {
          location.reload();
        }, 18000);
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
        const res = await fetch('/api/publish_all', { method: 'POST' });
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

    function viewDetails(stageId) {
      window.open(`/api/staged/${stageId}`, '_blank');
    }
  </script>
</body>
</html>
"""

ACTIVE_FLOWS = {}

@app.route("/")
def index():
    token_pickle = BASE_DIR / "token.pickle"
    is_connected = token_pickle.exists()
    staged_items = uploader.list_staged_videos()
    cfg = load_config()
    watchdog_status = channel_watchdog.watchdog_daemon.get_status()
    return render_template_string(
        HTML_TEMPLATE,
        staged_items=staged_items,
        is_connected=is_connected,
        config=cfg,
        watchdog_status=watchdog_status
    )

@app.route("/connect_youtube")
def connect_youtube():
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds_path = BASE_DIR / "client_secret.json"
    if not creds_path.exists():
        return "Error: client_secret.json not found in workspace/youtube_factory!", 404

    # Allow OAuth over http on localhost
    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
    flow = InstalledAppFlow.from_client_secrets_file(
        str(creds_path),
        SCOPES,
        redirect_uri="http://localhost:5050/oauth2callback"
    )
    auth_url, state = flow.authorization_url(prompt="consent", access_type="offline")
    ACTIVE_FLOWS[state] = flow
    return redirect(auth_url)

@app.route("/oauth2callback")
def oauth2callback():
    from google_auth_oauthlib.flow import InstalledAppFlow

    state = request.args.get("state")
    code = request.args.get("code")
    if not code:
        err = request.args.get("error", "No code returned")
        return f"<h3>Authentication Cancelled or Failed: {err}</h3><p><a href='/'>Return to Dashboard</a></p>", 400

    creds_path = BASE_DIR / "client_secret.json"
    token_pickle = BASE_DIR / "token.pickle"

    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
    flow = ACTIVE_FLOWS.pop(state, None)
    if not flow:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(creds_path),
            SCOPES,
            redirect_uri="http://localhost:5050/oauth2callback"
        )

    try:
        # Full authorization_response URL preserves code and verifier
        auth_response_url = request.url.replace("http://", "https://")
        flow.fetch_token(authorization_response=auth_response_url)
        creds = flow.credentials

        with open(token_pickle, "wb") as f:
            pickle.dump(creds, f)

        print(f"[AUTH SUCCESS] Token saved successfully to {token_pickle}!")
        return redirect("/?connected=1")
    except Exception as e:
        print(f"[AUTH ERROR] Failed during token exchange: {e}")
        return f"<h3>Token Exchange Error: {e}</h3><p><a href='/connect_youtube'>Try Connecting Again</a></p>", 500

@app.route("/api/staged")
def get_all_staged():
    return jsonify(uploader.list_staged_videos())

@app.route("/api/staged/<stage_id>")
def get_single_staged(stage_id):
    item = uploader.get_staged_video(stage_id)
    if item:
        return jsonify(item)
    return jsonify({"error": "Not found"}), 404

@app.route("/video/<stage_id>")
def serve_video(stage_id):
    item = uploader.get_staged_video(stage_id)
    if item:
        vpath = Path(item["dir_path"]) / item["video_file"]
        if vpath.exists():
            return send_file(str(vpath), mimetype="video/mp4")
    return "Video not found", 404

@app.route("/thumbnail/<stage_id>")
def serve_thumbnail(stage_id):
    item = uploader.get_staged_video(stage_id)
    if item:
        tpath = Path(item["dir_path"]) / item["thumbnail_file"]
        if tpath.exists():
            return send_file(str(tpath), mimetype="image/jpeg")
    return "Thumbnail not found", 404

@app.route("/api/approve/<stage_id>", methods=["POST"])
def approve_stage(stage_id):
    result = uploader.publish_to_youtube(stage_id)
    return jsonify(result)

@app.route("/api/update/<stage_id>", methods=["POST"])
def update_stage(stage_id):
    data = request.json or {}
    updated = uploader.update_staged_video(stage_id, data)
    if updated:
        return jsonify({"success": True, "item": updated})
    return jsonify({"success": False, "error": "Not found"}), 404

@app.route("/api/delete/<stage_id>", methods=["POST"])
def delete_stage(stage_id):
    target_dir = STAGED_DIR / stage_id
    if target_dir.exists() and target_dir.is_dir():
        shutil.rmtree(target_dir)
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "Directory not found"}), 404

@app.route("/api/generate", methods=["POST"])
def generate_async():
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

@app.route("/api/clip", methods=["POST"])
def clip_async():
    data = request.json or {}
    url = data.get("url")
    if not url:
        return jsonify({"success": False, "error": "No URL provided"}), 400
    
    start_time = data.get("start_time", "00:01:00")
    duration = int(data.get("duration", 45))

    def run_clip():
        import importlib
        import clipper
        importlib.reload(clipper)
        try:
            clipper.download_and_clip(url, start_time=start_time, duration=duration)
        except Exception as e:
            print(f"[CLIP ERROR] {e}", flush=True)

    thread = threading.Thread(target=run_clip, daemon=True)
    thread.start()
    return jsonify({
        "success": True,
        "message": "✂️ Clip downloaded & reframed to 9:16 Short! Refresh in ~15s to view."
    })

@app.route("/api/batch_clip", methods=["POST"])
def batch_clip_async():
    data = request.json or {}
    url = data.get("url")
    if not url:
        return jsonify({"success": False, "error": "No URL provided"}), 400
    
    num_clips = int(data.get("num_clips", 10))

    def run_batch():
        import importlib
        import batch_clipper
        importlib.reload(batch_clipper)
        try:
            batch_clipper.run_batch_clipping(url, num_clips=num_clips)
        except Exception as e:
            print(f"[BATCH CLIP ERROR] {e}", flush=True)

    thread = threading.Thread(target=run_batch, daemon=True)
    thread.start()
    return jsonify({
        "success": True,
        "message": f"🔥 Batch Slicer started for {num_clips} Shorts! Slicing & assigning 3 slots/day..."
    })

@app.route("/api/publish_all", methods=["POST"])
def publish_all_staged():
    items = uploader.list_staged_videos()
    published_count = 0
    errors = []
    for item in items:
        if item.get("status") != "published":
            res = uploader.publish_to_youtube(item["id"])
            if res.get("success"):
                published_count += 1
            else:
                errors.append(res.get("error"))
    return jsonify({
        "success": True,
        "published_count": published_count,
        "errors": errors,
        "message": f"🚀 Successfully scheduled {published_count} Shorts to YouTube!"
    })

@app.route("/api/config", methods=["GET", "POST"])
def config_api():
    if request.method == "POST":
        data = request.json or {}
        cfg = load_config()
        cfg.update(data)
        config_path = BASE_DIR / "config.json"
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        return jsonify({"success": True, "config": cfg})
    return jsonify(load_config())

@app.route("/api/watchdog/status")
def watchdog_status_api():
    return jsonify(channel_watchdog.watchdog_daemon.get_status())

@app.route("/api/watchdog/toggle", methods=["POST"])
def watchdog_toggle_api():
    data = request.json or {}
    enable = data.get("enable", True)
    if enable:
        channel_watchdog.watchdog_daemon.start()
        msg = "🛰️ 24/7 Channel Watchdog activated! Auto-monitoring Speed, Ronaldo, MrBeast & Kai Cenat."
    else:
        channel_watchdog.watchdog_daemon.stop()
        msg = "Watchdog paused."
    cfg = load_config()
    cfg["enable_watchdog"] = enable
    with open(BASE_DIR / "config.json", "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return jsonify({"success": True, "running": channel_watchdog.watchdog_daemon.is_running, "message": msg})

@app.route("/api/watchdog/check_now", methods=["POST"])
def watchdog_check_now():
    def run_check():
        channel_watchdog.watchdog_daemon.check_once()
    threading.Thread(target=run_check, daemon=True).start()
    return jsonify({"success": True, "message": "🔍 Creator scan initiated in background!"})

def run_dashboard(port=5050):
    print(f"\n=======================================================")
    print(f"🚀 PRIME PULSE CLIPS - 1-CLICK APPROVAL DASHBOARD")
    print(f"   URL: http://localhost:{port}")
    print(f"=======================================================\n")
    cfg = load_config()
    if cfg.get("enable_watchdog", True):
        channel_watchdog.watchdog_daemon.start()
    app.run(host="0.0.0.0", port=port, debug=False)

if __name__ == "__main__":
    cfg = load_config()
    run_dashboard(cfg.get("approval_port", 5050))
