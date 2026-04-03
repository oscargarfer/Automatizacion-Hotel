#!/usr/bin/env bash
# Stop all Hotel AI processes (agent + cabinet tester + ngrok)

PID_FILE="/tmp/hotel-ai.pid"
CABINET_PID_FILE="/tmp/hotel-cabinet-tester.pid"
NGROK_PID_FILE="/tmp/hotel-ngrok.pid"
AGENT_PORT=5000
CABINET_PORT=8765

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'

echo -e "${YELLOW}Stopping Hotel AI…${NC}"

for PF in "$PID_FILE" "$CABINET_PID_FILE" "$NGROK_PID_FILE"; do
    if [ -f "$PF" ]; then
        kill "$(cat "$PF")" 2>/dev/null && echo -e "${GREEN}✓${NC} Stopped PID $(cat "$PF")"
        rm -f "$PF"
    fi
done

fuser -k "${AGENT_PORT}/tcp"   2>/dev/null || true
fuser -k "${CABINET_PORT}/tcp" 2>/dev/null || true

echo "Done."
