#!/usr/bin/env bash
# =============================================================================
# Hotel AI — Automated Production Setup Script
# Run once on a fresh Ubuntu 22.04 / 24.04 server:
#   chmod +x setup.sh && sudo ./setup.sh
# =============================================================================

set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_USER="${SUDO_USER:-oscar}"
PYTHON="python3"
PIP="$($PYTHON -m pip --version 2>/dev/null && echo "$PYTHON -m pip" || echo "")"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()    { echo -e "${GREEN}[✓]${NC} $*"; }
warn()    { echo -e "${YELLOW}[!]${NC} $*"; }
error()   { echo -e "${RED}[✗]${NC} $*"; exit 1; }
section() { echo -e "\n${YELLOW}━━━ $* ━━━${NC}"; }

# ---------------------------------------------------------------------------
section "1 / 7  System packages"
# ---------------------------------------------------------------------------
apt-get update -qq
apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv \
    nginx certbot python3-certbot-nginx \
    curl wget git ufw > /dev/null

info "System packages installed."

# ---------------------------------------------------------------------------
section "2 / 7  Python virtual environment"
# ---------------------------------------------------------------------------
VENV="$APP_DIR/.venv"
if [ ! -d "$VENV" ]; then
    $PYTHON -m venv "$VENV"
    info "Virtual environment created at $VENV"
fi

source "$VENV/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet -r "$APP_DIR/requirements.txt"
info "Python dependencies installed."

# Update gunicorn path in service file to use venv
sed -i "s|/home/oscar/.local/bin/gunicorn|$VENV/bin/gunicorn|g" "$APP_DIR/hotel-ai.service"

# ---------------------------------------------------------------------------
section "3 / 7  Directories and permissions"
# ---------------------------------------------------------------------------
mkdir -p "$APP_DIR/data" "$APP_DIR/logs"
chown -R "$APP_USER":"$APP_USER" "$APP_DIR"
info "Directories ready."

# ---------------------------------------------------------------------------
section "4 / 7  Database initialisation"
# ---------------------------------------------------------------------------
sudo -u "$APP_USER" "$VENV/bin/python" "$APP_DIR/database.py"
info "Database initialised."

# ---------------------------------------------------------------------------
section "5 / 7  .env configuration"
# ---------------------------------------------------------------------------
if [ ! -f "$APP_DIR/.env" ]; then
    cp "$APP_DIR/.env.example" "$APP_DIR/.env"
    warn ".env created from template. Edit it now:"
    warn "  nano $APP_DIR/.env"
    warn "  Set META_PHONE_NUMBER_ID, META_ACCESS_TOKEN, META_WEBHOOK_VERIFY_TOKEN, FLASK_SECRET_KEY"
else
    info ".env already exists — skipping."
fi

# ---------------------------------------------------------------------------
section "6 / 7  systemd service"
# ---------------------------------------------------------------------------
# Patch service file with actual paths
sed -i "s|/home/oscar/Desktop/Agente super rapido|$APP_DIR|g" "$APP_DIR/hotel-ai.service"
sed -i "s|User=oscar|User=$APP_USER|g" "$APP_DIR/hotel-ai.service"

cp "$APP_DIR/hotel-ai.service" /etc/systemd/system/hotel-ai.service
systemctl daemon-reload
systemctl enable hotel-ai
systemctl start hotel-ai
info "systemd service enabled and started."

# ---------------------------------------------------------------------------
section "7 / 7  Nginx + Firewall"
# ---------------------------------------------------------------------------
# Patch nginx config with app directory
sed -i "s|yourdomain.com|_|g" "$APP_DIR/nginx.conf"   # catch-all until domain is set

cp "$APP_DIR/nginx.conf" /etc/nginx/sites-available/hotel-ai
ln -sf /etc/nginx/sites-available/hotel-ai /etc/nginx/sites-enabled/hotel-ai
rm -f /etc/nginx/sites-enabled/default

nginx -t && systemctl reload nginx
info "Nginx configured."

ufw allow 'Nginx Full' > /dev/null
ufw allow OpenSSH    > /dev/null
ufw --force enable   > /dev/null
info "Firewall rules applied."

# ---------------------------------------------------------------------------
echo ""
echo -e "${GREEN}════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  Hotel AI — Setup complete!     ${NC}"
echo -e "${GREEN}════════════════════════════════════════════════════${NC}"
echo ""
echo "  Dashboard:    http://$(hostname -I | awk '{print $1}')"
echo "  Health check: http://$(hostname -I | awk '{print $1}')/health"
echo "  Logs:         sudo journalctl -u hotel-ai -f"
echo ""
echo -e "${YELLOW}Next steps:${NC}"
echo "  1. Edit .env with your Meta WhatsApp credentials:"
echo "     nano $APP_DIR/.env"
echo "  2. Point your domain DNS to this server's IP."
echo "  3. Get a free SSL certificate:"
echo "     sudo certbot --nginx -d yourdomain.com"
echo "  4. Update nginx.conf with your real domain, then:"
echo "     sudo systemctl reload nginx"
echo "  5. In Meta Developer Console, set your webhook URL to:"
echo "     https://yourdomain.com/webhook/whatsapp"
echo "  6. Restart the service after editing .env:"
echo "     sudo systemctl restart hotel-ai"
echo ""
