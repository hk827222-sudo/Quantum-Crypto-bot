#!/bin/bash
# ==============================================================================
# Quantum Algo - 1-Click Automated AWS EC2 Deployment Script
# Operating System: Ubuntu 22.04 / 24.04 LTS (AWS EC2 Mumbai ap-south-1)
# ==============================================================================

set -e

echo "================================================================="
echo "  🚀 Starting Quantum Algo Bot Deployment on AWS EC2..."
echo "================================================================="

# 1. Update system packages
echo "📦 Updating system packages..."
sudo apt-get update -y
sudo apt-get install -y python3 python3-pip python3-venv git curl ufw tmux build-essential

# 2. Get current directory path and user
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_USER="$(whoami)"

echo "📂 Application directory: $APP_DIR"
echo "👤 User: $APP_USER"

# 3. Setup Python Virtual Environment
echo "🐍 Setting up Python Virtual Environment..."
cd "$APP_DIR"
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi

# Activate venv & install dependencies
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 4. Configure Firewall (Allow Port 5000 for Web Dashboard & Port 22 for SSH)
echo "🛡️ Configuring Firewall..."
sudo ufw allow 22/tcp || true
sudo ufw allow 5000/tcp || true
sudo ufw --force enable || true

# 5. Create Systemd Service for 24x7 Permanent Background Operation
echo "⚙️ Creating 24x7 systemd daemon service..."
SERVICE_FILE="/etc/systemd/system/cryptobot.service"

sudo bash -c "cat <<EOF > $SERVICE_FILE
[Unit]
Description=Quantum Algo CoinDCX Futures Trading Bot (24x7 Live Daemon)
After=network.target

[Service]
Type=simple
User=$APP_USER
WorkingDirectory=$APP_DIR
Environment=\"PATH=$APP_DIR/venv/bin:/usr/local/bin:/usr/bin:/bin\"
ExecStart=$APP_DIR/venv/bin/python main.py
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF"

# 6. Enable and Start the Service
echo "🔄 Reloading systemd and enabling cryptobot service..."
sudo systemctl daemon-reload
sudo systemctl enable cryptobot.service
sudo systemctl restart cryptobot.service

# 7. Check Service Status
sleep 2
if sudo systemctl is-active --quiet cryptobot.service; then
    echo "================================================================="
    echo "  ✅ SUCCESS! Quantum Algo Bot is now running 24x7 on AWS EC2!"
    echo "================================================================="
    echo "🌐 Access your Live Web Dashboard at:"
    PUBLIC_IP=$(curl -s http://checkip.amazonaws.com || curl -s https://api.ipify.org || echo "<YOUR_AWS_PUBLIC_IP>")
    echo "   👉 http://$PUBLIC_IP:5000"
    echo ""
    echo "📋 Useful Service Commands:"
    echo "   - View Live Logs  : sudo journalctl -u cryptobot.service -f"
    echo "   - Restart Bot     : sudo systemctl restart cryptobot.service"
    echo "   - Stop Bot        : sudo systemctl stop cryptobot.service"
    echo "   - Service Status  : sudo systemctl status cryptobot.service"
    echo "================================================================="
else
    echo "❌ Service failed to start. Check logs with: sudo journalctl -u cryptobot.service -n 50"
    exit 1
fi
