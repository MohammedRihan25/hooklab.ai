#!/usr/bin/env bash
# ==============================================================================
# Prime Pulse Clips - Autonomous 24/7 Oracle Cloud VPS Installer
# Designed for Ubuntu 22.04 / 24.04 LTS (AMD64 & ARM64 Ampere)
# ==============================================================================

set -e

echo "🚀 [1/6] Updating system packages and installing FFmpeg + Python..."
sudo apt-get update -y
sudo apt-get install -y ffmpeg python3 python3-pip python3-venv git curl ufw

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "📂 App directory: $APP_DIR"
cd "$APP_DIR"

echo "🐍 [2/6] Creating Python virtual environment..."
python3 -m venv venv
source venv/bin/activate

echo "📦 [3/6] Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# Ensure latest yt-dlp binary is installed
pip install --upgrade yt-dlp

echo "🔥 [4/6] Configuring Oracle Linux Firewall (Opening Port 5050)..."
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 5050 -j ACCEPT || true
sudo netfilter-persistent save || true
if command -v ufw &> /dev/null; then
    sudo ufw allow 5050/tcp || true
fi

echo "⚙️ [5/6] Creating 24/7 background systemd service..."
SERVICE_FILE="/etc/systemd/system/primepulse.service"
sudo bash -c "cat > $SERVICE_FILE" <<EOL
[Unit]
Description=Prime Pulse Clips Autonomous YouTube Factory & Watchdog
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/venv/bin/python $APP_DIR/approval_dashboard.py
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOL

echo "🔄 [6/6] Reloading systemd and starting Prime Pulse..."
sudo systemctl daemon-reload
sudo systemctl enable primepulse
sudo systemctl restart primepulse

PUBLIC_IP=$(curl -s ifconfig.me || echo "YOUR_SERVER_IP")

echo ""
echo "======================================================================"
echo "🎉 PRIME PULSE CLIPS IS NOW RUNNING 24/7 IN ORACLE CLOUD!"
echo "======================================================================"
echo "🌐 Dashboard Web URL : http://$PUBLIC_IP:5050"
echo "🤖 Telegram Bot      : Active & Monitoring Target Creators"
echo "📊 Service Status    : sudo systemctl status primepulse"
echo "📜 View Live Logs    : journalctl -u primepulse -f"
echo "======================================================================"
echo ""
