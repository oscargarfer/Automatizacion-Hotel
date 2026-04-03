#!/usr/bin/env bash
# ================================================================
# Hotel AI — System Launcher
# Starts: main agent + cabinet tester (demo mode)
# Opens both dashboards in the browser automatically.
# ================================================================

set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
AGENT_PORT=5000
CABINET_PORT=8765
PID_FILE="/tmp/hotel-ai.pid"
CABINET_PID_FILE="/tmp/hotel-cabinet-tester.pid"
NGROK_PID_FILE="/tmp/hotel-ngrok.pid"
ENV_FILE="$DIR/.env"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; BOLD='\033[1m'; NC='\033[0m'

ok()   { echo -e "  ${GREEN}✓${NC}  $*"; }
warn() { echo -e "  ${YELLOW}!${NC}  $*"; }
err()  { echo -e "  ${RED}✗${NC}  $*"; exit 1; }
step() { echo -e "\n  ${BOLD}$*${NC}"; }

# ── Resolve Python ──────────────────────────────────────────────
if [ -f "$DIR/.venv/bin/python" ]; then
    PYTHON="$DIR/.venv/bin/python"
    PIP="$DIR/.venv/bin/pip"
elif command -v python3 &>/dev/null; then
    PYTHON="python3"
    PIP=""
else
    err "Python 3 not found. Run install.sh first."
fi

# ── Stop previous instances ─────────────────────────────────────
for PF in "$PID_FILE" "$CABINET_PID_FILE" "$NGROK_PID_FILE"; do
    if [ -f "$PF" ] && kill -0 "$(cat "$PF")" 2>/dev/null; then
        kill "$(cat "$PF")" 2>/dev/null || true
    fi
    rm -f "$PF"
done
fuser -k "${AGENT_PORT}/tcp"   2>/dev/null || true
fuser -k "${CABINET_PORT}/tcp" 2>/dev/null || true

# ── Banner ──────────────────────────────────────────────────────
clear
echo -e "${BLUE}${BOLD}"
echo "  ╔══════════════════════════════════════════╗"
echo "  ║        Hotel AI  — Demo Mode             ║"
echo "  ║        AI Management System v1.0         ║"
echo "  ╚══════════════════════════════════════════╝"
echo -e "${NC}"

# ── 1. Packages ─────────────────────────────────────────────────
step "1/5  Checking environment…"
ok "Python: $($PYTHON --version 2>&1)"

MISSING=0
for pkg in flask apscheduler dotenv requests flask_limiter; do
    $PYTHON -c "import $pkg" 2>/dev/null || { MISSING=1; break; }
done
if [ "$MISSING" -eq 1 ]; then
    warn "Installing missing packages…"
    if [ -n "$PIP" ]; then
        "$PIP" install -q -r "$DIR/requirements.txt"
    else
        $PYTHON -m pip install -q -r "$DIR/requirements.txt" --user --break-system-packages 2>/dev/null || \
        $PYTHON -m pip install -q -r "$DIR/requirements.txt" --user
    fi
fi
ok "Packages ready."

# ── 2. Database ─────────────────────────────────────────────────
step "2/5  Initialising database…"
mkdir -p "$DIR/data" "$DIR/logs"
cd "$DIR"
$PYTHON database.py 2>/dev/null
ok "Database ready."

# ── 3. Ensure CABINET_URL in .env ───────────────────────────────
step "3/5  Configuring cabinet connection…"
if ! grep -q "^CABINET_URL=" "$ENV_FILE" 2>/dev/null; then
    echo "CABINET_URL=http://localhost:${CABINET_PORT}" >> "$ENV_FILE"
    ok "CABINET_URL added to .env"
else
    ok "CABINET_URL already configured."
fi

# ── 4. Start cabinet tester ─────────────────────────────────────
step "4/5  Starting cabinet simulator…"
CABINET_PORT=$CABINET_PORT AGENT_URL="http://localhost:${AGENT_PORT}" \
    $PYTHON "$DIR/hardware/cabinet_tester.py" >> "$DIR/logs/cabinet.log" 2>&1 &
echo $! > "$CABINET_PID_FILE"

for i in $(seq 1 20); do
    sleep 0.3
    curl -s "http://localhost:${CABINET_PORT}/status" &>/dev/null && break
    [ "$i" -eq 20 ] && warn "Cabinet tester slow to start — check logs/cabinet.log"
done
ok "Cabinet simulator running → http://localhost:${CABINET_PORT}"

# ── 5. Start main agent ─────────────────────────────────────────
step "5/5  Starting Hotel AI server…"
$PYTHON app.py >> "$DIR/logs/hotel.log" 2>&1 &
echo $! > "$PID_FILE"

for i in $(seq 1 20); do
    sleep 0.5
    curl -s "http://localhost:${AGENT_PORT}/health" &>/dev/null && break
    [ "$i" -eq 20 ] && err "Agent failed to start. Check logs/hotel.log"
done
ok "Agent running (PID $(cat "$PID_FILE")) → http://localhost:${AGENT_PORT}"

# ── ngrok (optional) ────────────────────────────────────────────
if command -v ngrok &>/dev/null; then
    ngrok http "$AGENT_PORT" --log=stdout > "$DIR/logs/ngrok.log" 2>&1 &
    echo $! > "$NGROK_PID_FILE"
    sleep 2.5
    NGROK_URL=$(curl -s http://localhost:4040/api/tunnels 2>/dev/null \
        | $PYTHON -c "import json,sys; d=json.load(sys.stdin); print(d['tunnels'][0]['public_url'])" 2>/dev/null || echo "")
    [ -n "$NGROK_URL" ] && ok "ngrok tunnel: ${NGROK_URL}/webhook/whatsapp"
fi

# ── Summary ─────────────────────────────────────────────────────
echo ""
echo -e "  ${GREEN}${BOLD}════════════════════════════════════════════${NC}"
echo -e "  ${GREEN}${BOLD}  Everything ready!${NC}"
echo -e "  ${GREEN}${BOLD}════════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}📊 Dashboard:${NC}       http://localhost:${AGENT_PORT}"
echo -e "  ${BOLD}🗄️  Cabinet tester:${NC}  http://localhost:${CABINET_PORT}"
echo -e "  ${BOLD}📋 Logs:${NC}            $DIR/logs/"
echo -e "  ${BOLD}🛑 Stop:${NC}            ./stop.sh"
echo ""

# ── Open both UIs in browser ────────────────────────────────────
if command -v xdg-open &>/dev/null; then
    sleep 0.5
    xdg-open "http://localhost:${AGENT_PORT}" &
    sleep 0.8
    xdg-open "http://localhost:${CABINET_PORT}" &
fi

echo -e "  ${BLUE}── Live agent logs (Ctrl+C to detach) ───────${NC}"
tail -f "$DIR/logs/hotel.log"
