@echo off
title Prime Pulse Clips Studio - Starting Engines
echo =======================================================
echo 🚀 STARTING PRIME PULSE CLIPS AUTONOMOUS STUDIO
echo =======================================================

cd /d "%~dp0"

echo [1/3] Starting Approval Dashboard & 24/7 Creator Watchdog...
start "Prime Pulse Dashboard" /min python approval_dashboard.py

echo [2/3] Starting 2-Way Interactive Telegram Bot Daemon...
start "Prime Pulse Telegram Bot" /min python telegram_bot_daemon.py

echo [3/3] Launching Public Cloudflare Tunnel...
start "Cloudflare Tunnel" /min cloudflared.exe tunnel --url http://localhost:5050

echo.
echo =======================================================
echo ✅ ALL STUDIO ENGINES ARE ONLINE!
echo    - Dashboard: http://localhost:5050
echo    - Telegram:  @PrimePulseClipsbot
echo =======================================================
timeout /t 5
