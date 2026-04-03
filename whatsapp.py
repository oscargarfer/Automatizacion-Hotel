"""
Meta WhatsApp Cloud API client for the Hotel AI system.
Docs: https://developers.facebook.com/docs/whatsapp/cloud-api/messages
"""

import logging
from typing import Optional

import requests

from config import Config

logger = logging.getLogger(__name__)

GRAPH_API_BASE = f"https://graph.facebook.com/{Config.META_API_VERSION}"
MAX_MESSAGE_LENGTH = 4096


def send_text(to_phone: str, message: str) -> dict:
    """
    Send a plain-text WhatsApp message.

    Args:
        to_phone: Recipient in international format, e.g. "+35679499000"
        message:  Text body (truncated server-side at 4096 chars)

    Returns:
        {"success": bool, "message_id": str | None, "error": str | None}
    """
    if Config.is_simulation_mode():
        logger.info("[WhatsApp SIM] → %s | %.80s…", to_phone, message)
        return {"success": True, "message_id": f"sim_{to_phone[-6:]}", "error": None}

    normalized = _normalize_phone(to_phone)
    if not normalized:
        return {"success": False, "message_id": None, "error": f"Invalid phone number: {to_phone}"}

    if len(message) > MAX_MESSAGE_LENGTH:
        logger.warning("[WhatsApp] Message truncated (%d → %d chars)", len(message), MAX_MESSAGE_LENGTH)
        message = message[:MAX_MESSAGE_LENGTH]

    url = f"{GRAPH_API_BASE}/{Config.META_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {Config.META_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": normalized,
        "type": "text",
        "text": {"preview_url": False, "body": message},
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=Config.META_API_TIMEOUT)
        data = resp.json()

        if resp.status_code == 200 and data.get("messages"):
            msg_id = data["messages"][0]["id"]
            logger.info("[WhatsApp] ✓ Sent to %s | id=%s", normalized, msg_id)
            return {"success": True, "message_id": msg_id, "error": None}

        error_msg = data.get("error", {}).get("message", f"HTTP {resp.status_code}")
        logger.error("[WhatsApp] ✗ Send failed to %s: %s", normalized, error_msg)
        return {"success": False, "message_id": None, "error": error_msg}

    except requests.Timeout:
        logger.error("[WhatsApp] Timeout sending to %s", normalized)
        return {"success": False, "message_id": None, "error": "Request timeout"}
    except requests.RequestException as exc:
        logger.error("[WhatsApp] Request error to %s: %s", normalized, exc)
        return {"success": False, "message_id": None, "error": str(exc)}


def mark_as_read(message_id: Optional[str]) -> None:
    """Mark an incoming WhatsApp message as read (shows double blue tick)."""
    if Config.is_simulation_mode() or not message_id:
        return

    url = f"{GRAPH_API_BASE}/{Config.META_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {Config.META_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {"messaging_product": "whatsapp", "status": "read", "message_id": message_id}
    try:
        requests.post(url, json=payload, headers=headers, timeout=5)
    except requests.RequestException as exc:
        logger.debug("[WhatsApp] mark_as_read failed (non-critical): %s", exc)


def _normalize_phone(phone: str) -> Optional[str]:
    """
    Normalize phone to E.164 format (e.g. '+34650722332').
    Returns None if the result doesn't look like a valid number.
    """
    digits_only = "".join(c for c in phone if c.isdigit())
    if not digits_only:
        return None

    normalized = "+" + digits_only if not phone.strip().startswith("+") else "+" + digits_only

    # E.164 allows 7–15 digits after the country code prefix
    if not (8 <= len(digits_only) <= 15):
        logger.warning("[WhatsApp] Phone number outside E.164 length: %s", phone)
        return None

    return normalized
