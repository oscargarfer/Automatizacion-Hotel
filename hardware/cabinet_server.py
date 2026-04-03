"""
cabinet_server.py — Runs ON the Raspberry Pi inside the key card cabinet.

Responsibilities:
  1. Exposes HTTP API so the main agent can open compartments
  2. Continuously polls the RFID reader for card returns
  3. Calls back to the main agent when a card is detected in the return slot

Wiring (see HARDWARE_SETUP.md for full diagram):
  - Relay board IN1–IN20  → RPi GPIO pins (list in RELAY_PINS below)
  - RFID RC522            → RPi SPI (MOSI/MISO/SCK/SDA/RST)
  - All solenoid locks    → 12V via relay NO contacts

Install dependencies on the RPi:
    pip3 install flask mfrc522 RPi.GPIO requests
"""

import logging
import os
import threading
import time

import requests
from flask import Flask, jsonify

# ── GPIO / RFID — only imported on real hardware ─────────────────────────────
try:
    import RPi.GPIO as GPIO
    import mfrc522
    HARDWARE_AVAILABLE = True
except ImportError:
    HARDWARE_AVAILABLE = False
    print("WARNING: RPi.GPIO / mfrc522 not available — hardware calls will be skipped.")

# ── Configuration ─────────────────────────────────────────────────────────────

# GPIO BCM pin numbers for relay channels (index 0 = room index 0)
# Edit this list to match your wiring. 20 relays = 20 rooms.
RELAY_PINS = [
    17, 18, 27, 22, 23, 24, 25, 4,   # relays 1–8  (board 1)
    5,  6,  13, 19, 26, 16, 20, 21,  # relays 9–16 (board 1 continued)
    12, 7,  8,  11,                  # relays 17–20 (board 2)
]

# Map room numbers to relay index (edit to match your room numbering)
ROOM_TO_RELAY: dict[str, int] = {
    "101": 0,  "102": 1,  "103": 2,  "104": 3,  "105": 4,
    "106": 5,  "107": 6,  "108": 7,  "109": 8,  "110": 9,
    "201": 10, "202": 11, "203": 12, "204": 13, "205": 14,
    "206": 15, "207": 16, "208": 17, "209": 18, "210": 19,
}

SOLENOID_OPEN_SECONDS = 5       # how long to keep the latch open
RFID_POLL_INTERVAL   = 0.3     # seconds between RFID scans
AGENT_URL = os.getenv("AGENT_URL", "http://localhost:5000")
PORT      = int(os.getenv("CABINET_PORT", "8765"))

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── GPIO setup ────────────────────────────────────────────────────────────────

if HARDWARE_AVAILABLE:
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    for pin in RELAY_PINS:
        GPIO.setup(pin, GPIO.OUT)
        GPIO.output(pin, GPIO.HIGH)   # HIGH = relay OFF (active-low board)

# ── Flask API ─────────────────────────────────────────────────────────────────

app = Flask(__name__)
_compartment_state: dict[str, str] = {r: "closed" for r in ROOM_TO_RELAY}


@app.route("/status")
def status():
    return jsonify({
        "hardware": HARDWARE_AVAILABLE,
        "compartments": _compartment_state,
    })


@app.route("/open/<room_number>", methods=["POST"])
def open_compartment(room_number: str):
    relay_index = ROOM_TO_RELAY.get(room_number)
    if relay_index is None:
        return jsonify({"error": f"Unknown room: {room_number}"}), 404

    logger.info("[Cabinet] Opening compartment for room %s", room_number)
    _compartment_state[room_number] = "open"

    if HARDWARE_AVAILABLE:
        pin = RELAY_PINS[relay_index]
        GPIO.output(pin, GPIO.LOW)   # activate relay (LOW = ON for active-low)

    def _close_after_delay():
        time.sleep(SOLENOID_OPEN_SECONDS)
        if HARDWARE_AVAILABLE:
            GPIO.output(RELAY_PINS[relay_index], GPIO.HIGH)
        _compartment_state[room_number] = "closed"
        logger.info("[Cabinet] Compartment %s closed.", room_number)

    threading.Thread(target=_close_after_delay, daemon=True).start()
    return jsonify({"ok": True, "room": room_number})


# ── RFID return-slot reader ───────────────────────────────────────────────────

def _rfid_loop():
    """
    Background thread: continuously scans the return-slot RFID reader.
    When a card is detected, notifies the main agent via HTTP.
    """
    if not HARDWARE_AVAILABLE:
        logger.info("[RFID] Hardware not available — RFID loop disabled.")
        return

    reader = mfrc522.SimpleMFRC522()
    logger.info("[RFID] Reader active — waiting for cards in return slot.")
    last_uid = None

    while True:
        try:
            uid, _ = reader.read_no_block()
            if uid and uid != last_uid:
                card_uid = str(uid)
                logger.info("[RFID] Card detected: %s", card_uid)
                last_uid = uid
                _notify_agent_card_returned(card_uid)
            elif not uid:
                last_uid = None   # card removed from reader
        except Exception as exc:
            logger.error("[RFID] Read error: %s", exc)
        time.sleep(RFID_POLL_INTERVAL)


def _notify_agent_card_returned(card_uid: str):
    """POST to main agent when a card is placed in the return slot."""
    try:
        r = requests.post(
            f"{AGENT_URL}/api/cabinet/return",
            json={"card_uid": card_uid},
            timeout=5,
        )
        logger.info("[RFID] Agent notified — response: %s", r.status_code)
    except requests.RequestException as exc:
        logger.error("[RFID] Could not notify agent: %s", exc)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    rfid_thread = threading.Thread(target=_rfid_loop, daemon=True)
    rfid_thread.start()

    logger.info("[Cabinet] Server starting on port %d", PORT)
    app.run(host="0.0.0.0", port=PORT)
