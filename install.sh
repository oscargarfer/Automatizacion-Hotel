#!/usr/bin/env bash
# ================================================================
# Hotel AI — Server Installer  (Step 1 of 2)
# Compatible with Ubuntu 22.04 / 24.04
#
# Supports multiple hotel instances on the same server.
# Each instance gets its own systemd service, nginx block and port.
#
# Usage:
#   sudo ./install.sh [client-id]
#
# Examples:
#   sudo ./install.sh              → service: hotel-ai-default, port: 5000
#   sudo ./install.sh sliema       → service: hotel-ai-sliema,  port: 5000 (or next free)
#   sudo ./install.sh malta-bay    → service: hotel-ai-malta-bay
#
# After this script finishes, run:  ./new_hotel.sh
# ================================================================

set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; BOLD='\033[1m'; NC='\033[0m'

ok()      { echo -e "  ${GREEN}✓${NC}  $*"; }
warn()    { echo -e "  ${YELLOW}!${NC}  $*"; }
err()     { echo -e "  ${RED}✗${NC}  $*"; exit 1; }
section() { echo -e "\n${BLUE}${BOLD}━━━ $* ━━━${NC}"; }
info()    { echo -e "  ${BLUE}→${NC}  $*"; }

# ── Must run as root ──
if [ "$EUID" -ne 0 ]; then
    err "Please run as root:  sudo ./install.sh [client-id]"
fi

# ── Client ID (used to namespace service, nginx, port) ──
RAW_ID="${1:-default}"
# Sanitize: lowercase, alphanumeric + hyphens only, no leading/trailing hyphen
CLIENT_ID=$(echo "$RAW_ID" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9-' '-' | sed 's/^-//;s/-$//')
[ -z "$CLIENT_ID" ] && CLIENT_ID="default"

SERVICE_NAME="hotel-ai-${CLIENT_ID}"
NGINX_BLOCK="hotel-ai-${CLIENT_ID}"

# ── Detect project dir & user ──
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_USER="${SUDO_USER:-$(logname 2>/dev/null || echo ubuntu)}"
PYTHON="python3"

# ── Auto-detect next available port ──
BASE_PORT=5000
PORT=$BASE_PORT
while ss -tlnp 2>/dev/null | grep -q ":${PORT} "; do
    PORT=$((PORT + 1))
done

# ── Banner ──
clear
echo -e "${BLUE}${BOLD}"
echo "  ╔══════════════════════════════════════════════════╗"
echo "  ║   Hotel AI — Server Installer  (Step 1 / 2)     ║"
echo "  ║   Ubuntu 22.04 / 24.04                           ║"
echo "  ╚══════════════════════════════════════════════════╝"
echo -e "${NC}"
echo -e "  Project:    ${BOLD}$SCRIPT_DIR${NC}"
echo -e "  User:       ${BOLD}$APP_USER${NC}"
echo -e "  Client ID:  ${BOLD}$CLIENT_ID${NC}"
echo -e "  Service:    ${BOLD}$SERVICE_NAME${NC}"
echo -e "  Port:       ${BOLD}$PORT${NC}"
echo -e "  System:     ${BOLD}$(lsb_release -ds 2>/dev/null || uname -sr)${NC}"
echo ""
echo -e "  This script installs all server dependencies."
echo -e "  ${YELLOW}After it finishes, run:${NC}  ${BOLD}./new_hotel.sh${NC}"
echo ""
read -rp "  Continue? [y/N]: " CONFIRM
[[ "$CONFIRM" =~ ^[Yy]$ ]] || { echo "Aborted."; exit 0; }

# ================================================================
section "1 / 7  System packages"
# ================================================================

apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv python3-dev \
    curl wget git nginx certbot python3-certbot-nginx \
    ufw lsof net-tools \
    > /dev/null 2>&1

ok "System packages installed"

# ================================================================
section "2 / 7  Python virtual environment"
# ================================================================

VENV="$SCRIPT_DIR/.venv"

if [ ! -d "$VENV" ]; then
    sudo -u "$APP_USER" $PYTHON -m venv "$VENV"
    ok "Virtual environment created at .venv/"
else
    ok "Virtual environment already exists"
fi

sudo -u "$APP_USER" "$VENV/bin/pip" install --quiet --upgrade pip

sudo -u "$APP_USER" "$VENV/bin/pip" install --quiet \
    flask==3.1.3 \
    flask-cors==6.0.2 \
    flask-limiter==3.9.4 \
    apscheduler==3.11.2 \
    gunicorn==23.0.0 \
    requests==2.32.3 \
    python-dotenv==1.1.0

"$VENV/bin/pip" freeze > "$SCRIPT_DIR/requirements.lock" 2>/dev/null || true
ok "Python dependencies installed"

# ================================================================
section "3 / 7  Project directories"
# ================================================================

mkdir -p "$SCRIPT_DIR/data" "$SCRIPT_DIR/logs"
chown -R "$APP_USER":"$APP_USER" "$SCRIPT_DIR"
chmod +x "$SCRIPT_DIR/start.sh" "$SCRIPT_DIR/stop.sh" \
         "$SCRIPT_DIR/install.sh" "$SCRIPT_DIR/new_hotel.sh"

# Store client ID so new_hotel.sh and the service can read it
echo "$CLIENT_ID" > "$SCRIPT_DIR/.client-id"
chown "$APP_USER":"$APP_USER" "$SCRIPT_DIR/.client-id"

# Initialise database schema (empty tables — hotel config comes in Step 2)
sudo -u "$APP_USER" "$VENV/bin/python" "$SCRIPT_DIR/database.py"
ok "Directories ready, client-id saved, database schema initialised"

# ================================================================
section "4 / 7  Systemd service  ($SERVICE_NAME)"
# ================================================================

SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

cat > "$SERVICE_FILE" << SVCEOF
[Unit]
Description=Hotel AI Management System (${CLIENT_ID})
After=network.target

[Service]
Type=simple
User=$APP_USER
WorkingDirectory=$SCRIPT_DIR
EnvironmentFile=$SCRIPT_DIR/.env
ExecStartPre=$VENV/bin/python $SCRIPT_DIR/database.py
ExecStart=$VENV/bin/gunicorn --config $SCRIPT_DIR/gunicorn.conf.py app:app
ExecReload=/bin/kill -s HUP \$MAINPID
Restart=on-failure
RestartSec=5
PrivateTmp=true
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=$SCRIPT_DIR/data $SCRIPT_DIR/logs /tmp
StandardOutput=journal
StandardError=journal
SyslogIdentifier=${SERVICE_NAME}

[Install]
WantedBy=multi-user.target
SVCEOF

systemctl daemon-reload
# Enable but do NOT start — hotel must be configured first (./new_hotel.sh)
systemctl enable "$SERVICE_NAME" > /dev/null 2>&1
ok "Service ${SERVICE_NAME} installed and enabled (not yet started)"

# ================================================================
section "5 / 7  Nginx reverse proxy  ($NGINX_BLOCK)"
# ================================================================

PUBLIC_IP=$(curl -s --max-time 5 ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')
NGINX_CONF="/etc/nginx/sites-available/${NGINX_BLOCK}"

cat > "$NGINX_CONF" << NGINXEOF
server {
    listen 80;
    server_name $PUBLIC_IP _;

    location / {
        proxy_pass         http://127.0.0.1:${PORT};
        proxy_http_version 1.1;
        proxy_set_header   Host              \$host;
        proxy_set_header   X-Real-IP         \$remote_addr;
        proxy_set_header   X-Forwarded-For   \$proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto \$scheme;
        proxy_read_timeout 60s;
    }

    location /webhook/whatsapp {
        proxy_pass         http://127.0.0.1:${PORT};
        proxy_http_version 1.1;
        proxy_set_header   Host              \$host;
        proxy_set_header   X-Real-IP         \$remote_addr;
        proxy_set_header   X-Forwarded-For   \$proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto \$scheme;
        proxy_read_timeout 15s;
    }

    location /static/ {
        proxy_pass http://127.0.0.1:${PORT};
        expires 7d;
        add_header Cache-Control "public, immutable";
    }

    location ~ /\. { deny all; }
    location ~* \.(env|db|log|pyc)\$ { deny all; }

    gzip on;
    gzip_types text/plain application/json text/css application/javascript;
}
NGINXEOF

ln -sf "$NGINX_CONF" "/etc/nginx/sites-enabled/${NGINX_BLOCK}"
# Remove default site only if no other hotel-ai blocks exist
OTHER_BLOCKS=$(ls /etc/nginx/sites-enabled/hotel-ai-* 2>/dev/null | grep -v "$NGINX_BLOCK" | wc -l)
[ "$OTHER_BLOCKS" -eq 0 ] && rm -f /etc/nginx/sites-enabled/default 2>/dev/null || true
nginx -t > /dev/null 2>&1 && systemctl reload nginx
ok "Nginx block ${NGINX_BLOCK} configured on port ${PORT}"

# ================================================================
section "6 / 7  Firewall"
# ================================================================

ufw allow 'Nginx Full' > /dev/null 2>&1
ufw allow OpenSSH     > /dev/null 2>&1
ufw --force enable    > /dev/null 2>&1
ok "Firewall: ports 22, 80, 443 open"

# ================================================================
section "7 / 7  Ollama (local AI engine)"
# ================================================================

if command -v ollama &>/dev/null; then
    ok "Ollama already installed"
else
    info "Installing Ollama…"
    curl -fsSL https://ollama.com/install.sh | sh > /dev/null 2>&1 && \
        ok "Ollama installed" || \
        warn "Ollama install failed — rule-based AI will be used (still works fine)"
fi

if command -v ollama &>/dev/null; then
    info "Downloading Mistral model in background (~4 GB)…"
    nohup ollama pull mistral > /dev/null 2>&1 &
    ok "Mistral download started in background"
fi

# ================================================================
# Done
# ================================================================

echo ""
echo -e "${GREEN}${BOLD}══════════════════════════════════════════════════${NC}"
echo -e "${GREEN}${BOLD}  Server ready!                                   ${NC}"
echo -e "${GREEN}${BOLD}══════════════════════════════════════════════════${NC}"
echo ""
echo -e "  Client ID:  ${BOLD}${CLIENT_ID}${NC}"
echo -e "  Service:    ${BOLD}${SERVICE_NAME}${NC}"
echo -e "  Port:       ${BOLD}${PORT}${NC}"
echo ""
echo -e "  The agent is ${YELLOW}not running yet${NC} — configure the hotel first."
echo ""
echo -e "${YELLOW}${BOLD}  ─── NEXT STEP ────────────────────────────────────${NC}"
echo ""
echo -e "  Run as normal user (no sudo):"
echo ""
echo -e "  ${BOLD}  ./new_hotel.sh${NC}                    (interactive)"
echo -e "  ${BOLD}  ./new_hotel.sh --config hotel.json${NC}  (automated)"
echo ""
echo -e "  See ${BOLD}hotel_config.example.json${NC} for the config file format."
echo -e "  Full deployment guide: ${BOLD}DEPLOY.md${NC}"
echo ""
