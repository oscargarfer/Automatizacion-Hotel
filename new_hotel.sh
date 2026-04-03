#!/usr/bin/env bash
# ================================================================
# new_hotel.sh — Hotel Configurator  (Step 2 of 2)
#
# Personalises this Hotel AI instance for a specific property.
# Supports interactive mode (default) and automated mode (--config).
#
# Usage:
#   ./new_hotel.sh                           interactive wizard
#   ./new_hotel.sh --config hotel.json       fully automated (CI/scripts)
#
# Config file format: see hotel_config.example.json
# ================================================================

set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$DIR/.env"
REGLAMENTO="$DIR/data/reglamento.json"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; BOLD='\033[1m'; CYAN='\033[0;36m'; NC='\033[0m'

# ── Flags ─────────────────────────────────────────────────────────
QUIET=false
CONFIG_FILE=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --config|-c) CONFIG_FILE="$2"; shift 2 ;;
        --quiet|-q)  QUIET=true; shift ;;
        *) shift ;;
    esac
done

# ── Load config file (sets all vars, enables quiet mode) ──────────
if [[ -n "$CONFIG_FILE" ]]; then
    [[ -f "$CONFIG_FILE" ]] || { echo "Config file not found: $CONFIG_FILE"; exit 1; }
    QUIET=true
    # Export all keys from JSON as shell variables
    eval "$(python3 - "$CONFIG_FILE" <<'PYEOF'
import json, sys, shlex
with open(sys.argv[1]) as f:
    cfg = json.load(f)
for k, v in cfg.items():
    print(f"export {k}={shlex.quote(str(v))}")
PYEOF
)"
    echo -e "${BLUE}[Config]${NC} Loaded: $CONFIG_FILE"
fi

# ── Helpers ───────────────────────────────────────────────────────
ok()      { echo -e "  ${GREEN}✓${NC}  $*"; }
warn()    { echo -e "  ${YELLOW}!${NC}  $*"; }
err()     { echo -e "  ${RED}✗${NC}  $*"; exit 1; }

# In quiet mode these become no-ops to keep output clean
ask()     { [ "$QUIET" = false ] && echo -e "\n  ${CYAN}${BOLD}$*${NC}"; }
section() {
    if [ "$QUIET" = false ]; then
        echo -e "\n${BLUE}${BOLD}━━━ $* ━━━${NC}"
    else
        echo -e "  ${BLUE}→${NC}  $*"
    fi
}

read_input() {
    local prompt="$1"
    local default="${2:-}"
    local value
    if [ -n "$default" ]; then
        read -rp "  → $prompt [$default]: " value
        echo "${value:-$default}"
    else
        read -rp "  → $prompt: " value
        while [ -z "$value" ]; do
            echo -e "  ${RED}Required.${NC}"
            read -rp "  → $prompt: " value
        done
        echo "$value"
    fi
}

generate_secret() {
    python3 -c "import secrets; print(secrets.token_hex(32))" 2>/dev/null || \
    cat /dev/urandom | tr -dc 'a-f0-9' | head -c 64
}

# ── Read client ID set by install.sh ─────────────────────────────
CLIENT_ID=$(cat "$DIR/.client-id" 2>/dev/null || echo "default")
SERVICE_NAME="hotel-ai-${CLIENT_ID}"

# ── Banner (interactive only) ─────────────────────────────────────
if [ "$QUIET" = false ]; then
    clear
    echo -e "${BLUE}${BOLD}"
    echo "  ╔══════════════════════════════════════════════════╗"
    echo "  ║   Hotel AI — Hotel Configurator  (Step 2 / 2)   ║"
    echo "  ║   Personalises this instance for your property   ║"
    echo "  ╚══════════════════════════════════════════════════╝"
    echo -e "${NC}"
    echo -e "  Takes ~5 minutes. You will need:"
    echo -e "  • Hotel name, address, phone, and WiFi password"
    echo -e "  • Check-in / check-out times and building access codes"
    echo -e "  • Meta WhatsApp credentials (Phone Number ID + Token)"
    echo ""
    read -rp "  Press ENTER to start or Ctrl+C to cancel..." _
fi

# ================================================================
section "1 / 5  Hotel information"
# ================================================================

ask "Hotel name (e.g. 'East Sliema Suites')"
HOTEL_NAME="${HOTEL_NAME:-$(read_input "Hotel name")}"

ask "Hotel address — line 1 (e.g. '32, Triq Zimmermann Barbaro')"
HOTEL_ADDR1="${HOTEL_ADDR1:-$(read_input "Address line 1")}"

ask "City (e.g. 'Sliema')"
HOTEL_CITY="${HOTEL_CITY:-$(read_input "City")}"

ask "Country (e.g. 'Malta')"
HOTEL_COUNTRY="${HOTEL_COUNTRY:-$(read_input "Country" "Malta")}"

ask "Hotel phone number in international format (e.g. '+356 7949 9000')"
HOTEL_PHONE="${HOTEL_PHONE:-$(read_input "Phone number")}"

ask "WiFi password"
WIFI_PASSWORD="${WIFI_PASSWORD:-$(read_input "WiFi password")}"

ask "Check-out time (e.g. '11:00 AM')"
CHECKOUT_TIME="${CHECKOUT_TIME:-$(read_input "Check-out time" "11:00 AM")}"

ask "Check-in time (room ready from, e.g. '2:00 PM')"
CHECKIN_TIME="${CHECKIN_TIME:-$(read_input "Check-in time" "2:00 PM")}"

ask "Google Maps URL for the hotel (paste the short link)"
MAPS_URL="${MAPS_URL:-$(read_input "Maps URL" "https://maps.google.com")}"

ask "Eco-tax per person per night in EUR (0 if none)"
ECO_TAX="${ECO_TAX:-$(read_input "Eco-tax €" "0.50")}"

# ================================================================
section "2 / 5  Building access"
# ================================================================

ask "Building entrance code format (e.g. '1247' — guests will enter CODE#)"
ENTRY_CODE_EXAMPLE="${ENTRY_CODE_EXAMPLE:-$(read_input "Example entry code" "1247")}"

ask "Number of floors / elevator instructions (e.g. 'press level 5')"
ELEVATOR_INFO="${ELEVATOR_INFO:-$(read_input "Elevator info" "use the elevator to your floor")}"

ask "Key card instructions (or leave blank if not applicable)"
KEY_CARD_INFO="${KEY_CARD_INFO:-$(read_input "Key card info" "The key card is prepared inside your room.")}"

# ================================================================
section "3 / 5  Meta WhatsApp credentials"
# ================================================================

if [ "$QUIET" = false ]; then
    echo ""
    echo -e "  Get these from: ${BOLD}developers.facebook.com → Your App → WhatsApp → API Setup${NC}"
    echo ""
fi

ask "Meta Phone Number ID"
META_PHONE_ID="${META_PHONE_ID:-$(read_input "Phone Number ID")}"

ask "Meta Access Token (permanent system user token)"
META_TOKEN="${META_TOKEN:-$(read_input "Access Token")}"

ask "Webhook Verify Token (invent any private string)"
META_WEBHOOK="${META_WEBHOOK:-$(read_input "Webhook Verify Token" "$(echo "$HOTEL_NAME" | tr '[:upper:]' '[:lower:]' | tr ' ' '_')_webhook_$(date +%Y)")}"

# ================================================================
section "4 / 5  Server / domain"
# ================================================================

ask "Your domain name (e.g. 'ai.hotelname.com') — leave blank if not set up yet"
DOMAIN="${DOMAIN:-$(read_input "Domain" "localhost")}"

ask "Server port"
PORT="${PORT:-$(read_input "Port" "5000")}"

# ================================================================
section "5 / 5  Writing configuration files"
# ================================================================

# ── .env ──────────────────────────────────────────────────────────
SECRET_KEY=$(generate_secret)

cat > "$ENV_FILE" << ENVEOF
# ================================================================
# ${HOTEL_NAME} — Hotel AI Configuration
# Generated by new_hotel.sh on $(date '+%Y-%m-%d')
# ================================================================

# Flask
FLASK_SECRET_KEY=${SECRET_KEY}
FLASK_ENV=production

# Server
HOST=0.0.0.0
PORT=${PORT}
HOTEL_CLIENT_ID=${CLIENT_ID}

# Meta WhatsApp Cloud API
META_PHONE_NUMBER_ID=${META_PHONE_ID}
META_ACCESS_TOKEN=${META_TOKEN}
META_WEBHOOK_VERIFY_TOKEN=${META_WEBHOOK}
META_API_VERSION=v19.0
META_API_TIMEOUT=15

# AI Agent
OLLAMA_URL=http://localhost:11434/api/generate
OLLAMA_MODEL=mistral
OLLAMA_TIMEOUT=30
AGENT_RULE_THRESHOLD=0.15

# Scheduler
CHECKIN_SEND_WINDOW_HOURS=6
SCHEDULER_INTERVAL_SECONDS=60

# Logging
LOG_LEVEL=INFO
ENVEOF

chmod 600 "$ENV_FILE"
ok ".env written and secured (chmod 600)"

# ── reglamento.json ───────────────────────────────────────────────
python3 - << PYEOF
import json, os

reglamento = {
    "hotel": {
        "name": "${HOTEL_NAME}",
        "address": "${HOTEL_ADDR1}, ${HOTEL_CITY}, ${HOTEL_COUNTRY}",
        "phone": "${HOTEL_PHONE}",
        "wifi_password": "${WIFI_PASSWORD}"
    },
    "checkin": {
        "checkin_time": "${CHECKIN_TIME}",
        "maps_url": "${MAPS_URL}",
        "elevator_info": "${ELEVATOR_INFO}",
        "key_card_info": "${KEY_CARD_INFO}",
        "eco_tax": "${ECO_TAX}"
    },
    "policies": [
        {
            "id": "checkout_time",
            "topic": "check-out time",
            "keywords": ["check-out", "checkout", "check out", "leave", "departure", "leaving time", "late checkout"],
            "answer": "Check-out is at ${CHECKOUT_TIME}. Late check-out may be available upon request — please contact us at ${HOTEL_PHONE}."
        },
        {
            "id": "checkin_time",
            "topic": "check-in time",
            "keywords": ["check-in", "checkin", "check in", "arrival", "arrive", "ready", "room ready", "early checkin"],
            "answer": "The room will be ready from ${CHECKIN_TIME}. If you arrive earlier, we can store your luggage. Early check-in is subject to availability — call us at ${HOTEL_PHONE}."
        },
        {
            "id": "wifi",
            "topic": "wifi / internet",
            "keywords": ["wifi", "wi-fi", "internet", "password", "network", "wireless", "connect"],
            "answer": "The WiFi password is: ${WIFI_PASSWORD}. It works throughout the building."
        },
        {
            "id": "noise",
            "topic": "noise policy",
            "keywords": ["noise", "quiet", "loud", "music", "party", "silence", "night time", "neighbours", "noisy"],
            "answer": "Quiet hours are from 10:00 PM to 8:00 AM. Please be mindful of other guests. Loud music or parties are not permitted at any time."
        },
        {
            "id": "smoking",
            "topic": "smoking policy",
            "keywords": ["smoke", "smoking", "cigarette", "vape", "vaping", "balcony smoke"],
            "answer": "${HOTEL_NAME} is a strictly non-smoking property. Smoking is not permitted inside the building or in rooms. Please ask reception about designated outdoor areas."
        },
        {
            "id": "eco_tax",
            "topic": "eco-tax / tourist tax",
            "keywords": ["eco", "tax", "eco-tax", "tourism tax", "tourist tax", "fee", "extra charge"],
            "answer": "The local eco-tax is €${ECO_TAX} per person per night. An information sheet in your room explains how to complete the payment."
        },
        {
            "id": "parking",
            "topic": "parking",
            "keywords": ["park", "parking", "car", "vehicle", "garage", "where to park"],
            "answer": "Please ask reception about the nearest parking options. There is no private parking on the premises."
        },
        {
            "id": "luggage",
            "topic": "luggage storage",
            "keywords": ["luggage", "bags", "suitcase", "storage", "store", "baggage", "leave bags", "drop bags"],
            "answer": "We offer luggage storage on check-out day. Please call ${HOTEL_PHONE} to arrange this."
        },
        {
            "id": "key_card",
            "topic": "key card / room access",
            "keywords": ["key", "card", "key card", "access", "door", "lock", "room code", "entrance code", "unlock", "keypad"],
            "answer": "${KEY_CARD_INFO} From the second day onwards, use the key card to access your room. Hold the card vertically and flat against the reader."
        },
        {
            "id": "housekeeping",
            "topic": "housekeeping / cleaning",
            "keywords": ["clean", "cleaning", "housekeeping", "maid", "service", "tidy", "towels", "linen", "sheets"],
            "answer": "Towels and bed linen are changed every three days for stays of four nights or more, or on request. Please contact reception at ${HOTEL_PHONE}."
        },
        {
            "id": "garbage",
            "topic": "waste / garbage disposal",
            "keywords": ["garbage", "trash", "waste", "rubbish", "bin", "recycling", "recycle", "where bins"],
            "answer": "Please use the bins located in the corridor on each floor. Do not leave waste outside your room door."
        },
        {
            "id": "extra_items",
            "topic": "extra items (pillow, blanket)",
            "keywords": ["extra", "blanket", "pillow", "cot", "baby", "additional", "mattress", "towel extra"],
            "answer": "Extra pillows, blankets and towels are available on request. Please call ${HOTEL_PHONE} and we will bring them to your room."
        },
        {
            "id": "pets",
            "topic": "pets policy",
            "keywords": ["pet", "pets", "dog", "cat", "animal", "bring dog", "bring cat"],
            "answer": "We are sorry, but pets are not permitted at ${HOTEL_NAME}."
        },
        {
            "id": "breakfast",
            "topic": "breakfast / meals",
            "keywords": ["breakfast", "food", "meal", "eat", "restaurant", "dining", "coffee", "lunch", "dinner"],
            "answer": "Breakfast is not included. There are several cafés and restaurants within walking distance."
        },
        {
            "id": "contact",
            "topic": "contact / reception",
            "keywords": ["contact", "phone", "call", "reception", "help", "emergency", "staff", "number", "reach you"],
            "answer": "You can reach us at any time on ${HOTEL_PHONE}. Please do not hesitate to call if you encounter any problems."
        },
        {
            "id": "cancellation",
            "topic": "cancellation / booking changes",
            "keywords": ["cancel", "cancellation", "refund", "booking", "reservation", "penalty", "change booking", "modify"],
            "answer": "Cancellation and modification policies depend on your booking type. Please check your confirmation email or call us at ${HOTEL_PHONE}."
        },
        {
            "id": "transport",
            "topic": "transport / taxi",
            "keywords": ["taxi", "transfer", "airport", "transport", "bus", "uber", "bolt", "cab", "how to get"],
            "answer": "Taxis are available via the Bolt or local taxi apps. Please ask reception for the nearest bus stops and routes. For airport transfers, a taxi typically costs €20–40 depending on distance."
        }
    ]
}

path = "${REGLAMENTO}"
os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w", encoding="utf-8") as f:
    json.dump(reglamento, f, indent=2, ensure_ascii=False)
print("  reglamento.json written")
PYEOF
ok "reglamento.json written with ${HOTEL_NAME} policies"

# ── Update nginx server_name if domain provided ───────────────────
if [ "$DOMAIN" != "localhost" ]; then
    NGINX_SITE="/etc/nginx/sites-available/${SERVICE_NAME}"
    if [ -f "$NGINX_SITE" ]; then
        sed -i "s|server_name .*;|server_name ${DOMAIN};|g" "$NGINX_SITE"
        nginx -t > /dev/null 2>&1 && systemctl reload nginx 2>/dev/null || true
        ok "Nginx updated with domain: ${DOMAIN}"
    fi
fi

# ── Detect Python ─────────────────────────────────────────────────
if [ -f "$DIR/.venv/bin/python" ]; then
    PYTHON="$DIR/.venv/bin/python"
else
    PYTHON="python3"
fi

# ── Initialise database ───────────────────────────────────────────
"$PYTHON" "$DIR/database.py"
ok "Database schema ready"

# ── Demo data ─────────────────────────────────────────────────────
if [ "$QUIET" = false ]; then
    echo ""
    echo -e "  ${CYAN}${BOLD}Load demo guest data for the sales presentation?${NC}"
    echo -e "  (12 realistic guests with conversations and alerts)"
    read -rp "  → Load demo data? [Y/n]: " DEMO_CHOICE
else
    DEMO_CHOICE="${LOAD_DEMO:-y}"
fi

if [[ ! "${DEMO_CHOICE:-y}" =~ ^[Nn]$ ]]; then
    "$PYTHON" "$DIR/demo_seed.py"
    ok "Demo data loaded (12 guests, conversations, alerts)"
else
    ok "Skipped demo data — load real reservations via the dashboard"
fi

# ── Start agent ───────────────────────────────────────────────────
if [ "$QUIET" = false ]; then
    echo ""
    echo -e "  ${CYAN}${BOLD}Start the Hotel AI agent now?${NC}"
    USE_SYSTEMD=false
    if systemctl is-enabled "$SERVICE_NAME" &>/dev/null 2>&1; then
        USE_SYSTEMD=true
        echo -e "  (will use ${BOLD}sudo systemctl start ${SERVICE_NAME}${NC})"
    else
        echo -e "  (will use ${BOLD}./start.sh${NC} for local/demo mode)"
    fi
    read -rp "  → Start agent? [Y/n]: " START_CHOICE
else
    START_CHOICE="${START_AGENT:-y}"
    USE_SYSTEMD=false
    systemctl is-enabled "$SERVICE_NAME" &>/dev/null 2>&1 && USE_SYSTEMD=true || true
fi

if [[ ! "${START_CHOICE:-y}" =~ ^[Nn]$ ]]; then
    if [ "$USE_SYSTEMD" = true ]; then
        sudo systemctl restart "$SERVICE_NAME"
        sleep 2
        if systemctl is-active --quiet "$SERVICE_NAME"; then
            ok "Agent running via systemd ($SERVICE_NAME)"
        else
            warn "Start failed — check: sudo journalctl -u $SERVICE_NAME -n 30"
        fi
    else
        bash "$DIR/start.sh" &
        sleep 2
        ok "Agent started in background"
    fi
fi

# ── Final summary ─────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}══════════════════════════════════════════════════${NC}"
echo -e "${GREEN}${BOLD}  ${HOTEL_NAME} is ready!${NC}"
echo -e "${GREEN}${BOLD}══════════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}Hotel:${NC}      ${HOTEL_NAME}"
echo -e "  ${BOLD}Phone:${NC}      ${HOTEL_PHONE}"
echo -e "  ${BOLD}Service:${NC}    ${SERVICE_NAME}"
echo -e "  ${BOLD}Dashboard:${NC}  http://${DOMAIN}:${PORT}"
echo ""

if [ "$DOMAIN" = "localhost" ]; then
    echo -e "${GREEN}${BOLD}  ✅  Demo ready — open http://localhost:${PORT}${NC}"
    echo ""
    echo -e "${YELLOW}${BOLD}  When ready for production:${NC}"
else
    echo -e "${YELLOW}${BOLD}  Remaining production steps:${NC}"
fi

echo ""
echo -e "  1. SSL certificate:"
echo -e "     ${BOLD}sudo certbot --nginx -d ${DOMAIN}${NC}"
echo ""
echo -e "  2. Register webhook in Meta Developer Console:"
echo -e "     URL:   ${BOLD}https://${DOMAIN}/webhook/whatsapp${NC}"
echo -e "     Token: ${BOLD}${META_WEBHOOK}${NC}"
echo ""
echo -e "  3. Load real guest reservations via the dashboard"
echo ""
echo -e "  Full guide: ${BOLD}DEPLOY.md${NC}"
echo ""
