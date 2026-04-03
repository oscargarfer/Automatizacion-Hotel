"""
cabinet.py — Agent-side client for the key card cabinet.

The cabinet (real RPi or tester) exposes a small HTTP server on the local
network. This module is the only place in the agent that knows the cabinet's
URL; everything else calls the functions here.

Configuration (in .env):
    CABINET_URL=http://192.168.1.50:8765   # RPi on LAN
    CABINET_URL=http://localhost:8765       # tester running locally

If CABINET_URL is not set, all operations are simulated (logged only).
"""

import logging
import os

import requests

logger = logging.getLogger(__name__)

CABINET_URL = os.getenv("CABINET_URL", "").rstrip("/")
_TIMEOUT = 5  # seconds


def _simulation_mode() -> bool:
    return not bool(CABINET_URL)


def is_online() -> bool:
    """Return True if the cabinet hardware/tester is reachable."""
    if _simulation_mode():
        return False
    try:
        r = requests.get(f"{CABINET_URL}/status", timeout=_TIMEOUT)
        return r.status_code == 200
    except requests.RequestException:
        return False


def open_compartment(room_number: str) -> bool:
    """
    Tell the cabinet to open the compartment for `room_number`.
    Returns True on success, False on failure.
    The agent calls this after verifying the guest's check-in QR code.
    """
    if _simulation_mode():
        logger.info("[Cabinet] SIMULATION — open compartment for room %s", room_number)
        return True
    try:
        r = requests.post(
            f"{CABINET_URL}/open/{room_number}",
            timeout=_TIMEOUT,
        )
        if r.status_code == 200:
            logger.info("[Cabinet] Compartment %s opened.", room_number)
            return True
        logger.error("[Cabinet] Open failed for room %s: %s %s", room_number, r.status_code, r.text)
        return False
    except requests.RequestException as exc:
        logger.error("[Cabinet] Unreachable when opening room %s: %s", room_number, exc)
        return False


def get_status() -> dict:
    """
    Return the full status of all compartments.
    Returns {'online': False} if unreachable or in simulation mode.
    """
    if _simulation_mode():
        return {"online": False, "simulation": True}
    try:
        r = requests.get(f"{CABINET_URL}/status", timeout=_TIMEOUT)
        if r.status_code == 200:
            data = r.json()
            data["online"] = True
            return data
        return {"online": False}
    except requests.RequestException:
        return {"online": False}
