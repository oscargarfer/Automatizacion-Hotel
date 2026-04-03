"""
Database initialization and helpers for the Hotel AI system.
"""

import json
import logging
import os
import random
import sqlite3
from contextlib import closing
from datetime import date
from config import Config

logger = logging.getLogger(__name__)
DB_PATH = Config.DB_PATH


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Enable WAL for concurrent reads, enforce FK integrity
    conn.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        PRAGMA synchronous=NORMAL;
        PRAGMA wal_autocheckpoint=1000;
    """)
    return conn


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS customers (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT    NOT NULL,
            email      TEXT,
            phone      TEXT    NOT NULL,
            language   TEXT    NOT NULL DEFAULT 'en',
            created_at TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS reservations (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
            room_number TEXT    NOT NULL,
            checkin_at  TEXT    NOT NULL,
            checkout_at TEXT    NOT NULL,
            entry_code  TEXT    NOT NULL,
            room_code   TEXT    NOT NULL,
            status      TEXT    NOT NULL DEFAULT 'confirmed'
                        CHECK (status IN ('confirmed','checked_in','checked_out','cancelled')),
            created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
            CHECK (checkout_at > checkin_at)
        );

        CREATE TABLE IF NOT EXISTS message_logs (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            reservation_id INTEGER NOT NULL REFERENCES reservations(id) ON DELETE CASCADE,
            channel        TEXT    NOT NULL DEFAULT 'whatsapp',
            message_text   TEXT    NOT NULL,
            sent_at        TEXT,
            status         TEXT    NOT NULL DEFAULT 'pending'
                           CHECK (status IN ('pending','sent','failed')),
            created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
            UNIQUE (reservation_id, channel)
        );

        CREATE TABLE IF NOT EXISTS conversations (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            reservation_id INTEGER REFERENCES reservations(id) ON DELETE SET NULL,
            customer_id    INTEGER REFERENCES customers(id) ON DELETE SET NULL,
            sender         TEXT    NOT NULL CHECK (sender IN ('guest','ai','staff')),
            message        TEXT    NOT NULL,
            created_at     TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS alerts (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            reservation_id INTEGER REFERENCES reservations(id) ON DELETE SET NULL,
            customer_id    INTEGER REFERENCES customers(id) ON DELETE SET NULL,
            alert_type     TEXT    NOT NULL DEFAULT 'human_takeover',
            guest_message  TEXT,
            resolved       INTEGER NOT NULL DEFAULT 0 CHECK (resolved IN (0,1)),
            resolved_by    TEXT,
            resolved_at    TEXT,
            created_at     TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        -- Daily rotating building entry PIN
        CREATE TABLE IF NOT EXISTS building_pins (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            pin        TEXT    NOT NULL,
            valid_date TEXT    NOT NULL UNIQUE,   -- YYYY-MM-DD
            created_at TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        -- Physical RFID key cards managed by the cabinet
        CREATE TABLE IF NOT EXISTS cabinet_cards (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            card_uid       TEXT    NOT NULL UNIQUE,  -- RFID UID from the card
            room_number    TEXT    NOT NULL,
            reservation_id INTEGER REFERENCES reservations(id) ON DELETE SET NULL,
            status         TEXT    NOT NULL DEFAULT 'in_cabinet'
                           CHECK (status IN ('in_cabinet','with_guest','lost')),
            assigned_at    TEXT,
            returned_at    TEXT,
            created_at     TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        -- Indexes for hot query paths
        CREATE INDEX IF NOT EXISTS idx_res_checkin   ON reservations(checkin_at);
        CREATE INDEX IF NOT EXISTS idx_res_status    ON reservations(status);
        CREATE INDEX IF NOT EXISTS idx_msg_res       ON message_logs(reservation_id);
        CREATE INDEX IF NOT EXISTS idx_conv_res      ON conversations(reservation_id);
        CREATE INDEX IF NOT EXISTS idx_conv_created  ON conversations(created_at);
        CREATE INDEX IF NOT EXISTS idx_alerts_open   ON alerts(resolved, created_at);
        CREATE INDEX IF NOT EXISTS idx_pin_date      ON building_pins(valid_date);
        CREATE INDEX IF NOT EXISTS idx_card_uid      ON cabinet_cards(card_uid);
        CREATE INDEX IF NOT EXISTS idx_card_room     ON cabinet_cards(room_number);
    """)
    conn.commit()
    conn.close()
    logger.info("[DB] Schema ready.")


def seed_db() -> None:
    """Insert minimal default data (runs only on empty DB)."""
    conn = get_db()
    if conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] > 0:
        conn.close()
        return
    conn.close()
    logger.info("[DB] Empty database — run demo_seed.py for demo data.")


# ── Building PIN helpers ──────────────────────────────────────────────────────

def get_or_create_daily_pin(today: str | None = None) -> str:
    """
    Return today's building entry PIN, creating one if it doesn't exist yet.
    PIN is a 6-digit string. `today` defaults to the current date (YYYY-MM-DD).
    """
    today = today or date.today().isoformat()
    with closing(get_db()) as conn:
        row = conn.execute(
            "SELECT pin FROM building_pins WHERE valid_date = ?", (today,)
        ).fetchone()
        if row:
            return row["pin"]
        pin = f"{random.randint(0, 999999):06d}"
        conn.execute(
            "INSERT OR IGNORE INTO building_pins (pin, valid_date) VALUES (?, ?)",
            (pin, today),
        )
        conn.commit()
        logger.info("[DB] New building PIN generated for %s", today)
        return pin


# ── Cabinet card helpers ──────────────────────────────────────────────────────

def get_card_for_room(room_number: str) -> dict | None:
    """Return the cabinet_cards row for a room, or None if not found."""
    with closing(get_db()) as conn:
        row = conn.execute(
            "SELECT * FROM cabinet_cards WHERE room_number = ?", (room_number,)
        ).fetchone()
        return dict(row) if row else None


def dispense_card(room_number: str, reservation_id: int) -> bool:
    """
    Mark the card for `room_number` as dispensed to a guest.
    Returns True on success, False if card not found or already out.
    """
    with closing(get_db()) as conn:
        row = conn.execute(
            "SELECT id, status FROM cabinet_cards WHERE room_number = ?",
            (room_number,),
        ).fetchone()
        if not row or row["status"] != "in_cabinet":
            return False
        conn.execute(
            """
            UPDATE cabinet_cards
               SET status = 'with_guest',
                   reservation_id = ?,
                   assigned_at = datetime('now'),
                   returned_at = NULL
             WHERE room_number = ?
            """,
            (reservation_id, room_number),
        )
        conn.commit()
        logger.info("[Cabinet] Card for room %s dispensed (res %s)", room_number, reservation_id)
        return True


def return_card_by_uid(card_uid: str) -> dict | None:
    """
    Mark a card as returned by its RFID UID.
    Returns {'room_number': ..., 'reservation_id': ...} so the caller can
    trigger checkout, or None if the UID is unknown.
    """
    with closing(get_db()) as conn:
        row = conn.execute(
            "SELECT id, room_number, reservation_id FROM cabinet_cards WHERE card_uid = ?",
            (card_uid,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            """
            UPDATE cabinet_cards
               SET status = 'in_cabinet',
                   reservation_id = NULL,
                   returned_at = datetime('now')
             WHERE card_uid = ?
            """,
            (card_uid,),
        )
        # Auto-checkout the linked reservation
        if row["reservation_id"]:
            conn.execute(
                "UPDATE reservations SET status = 'checked_out' WHERE id = ? AND status IN ('confirmed','checked_in')",
                (row["reservation_id"],),
            )
        conn.commit()
        logger.info("[Cabinet] Card UID %s returned — room %s checked out", card_uid, row["room_number"])
        return {"room_number": row["room_number"], "reservation_id": row["reservation_id"]}


def register_card(card_uid: str, room_number: str) -> None:
    """Register a new physical card in the system (run once per card during setup)."""
    with closing(get_db()) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO cabinet_cards (card_uid, room_number) VALUES (?, ?)",
            (card_uid, room_number),
        )
        conn.commit()
        logger.info("[Cabinet] Card UID %s registered for room %s", card_uid, room_number)


def _load_hotel_config() -> dict:
    """
    Load hotel configuration from reglamento.json.
    Used by _build_checkin_message to avoid hardcoding hotel details in code.
    Returns an empty dict if the file is not found (graceful degradation).
    """
    path = os.path.join(os.path.dirname(DB_PATH), "reglamento.json")
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("[DB] Could not read reglamento.json: %s", exc)
    return {}


def _build_checkin_message(name: str, room: str, entry_code: str, room_code: str,
                           building_pin: str | None = None) -> str:
    """
    Build the pre-check-in WhatsApp message for a guest.

    Hotel-specific values (name, address, phone, wifi, etc.) are read from
    data/reglamento.json so the message stays up to date without touching code.
    Edit reglamento.json (or re-run new_hotel.sh) to change any hotel detail.
    """
    cfg = _load_hotel_config()
    hotel  = cfg.get("hotel", {})
    checkin = cfg.get("checkin", {})

    hotel_name    = hotel.get("name",         "Hotel")
    hotel_address = hotel.get("address",      "")
    hotel_phone   = hotel.get("phone",        "")
    wifi_password = hotel.get("wifi_password","")

    checkin_time   = checkin.get("checkin_time",  "2:00 PM")
    maps_url       = checkin.get("maps_url",      "https://maps.app.goo.gl/VrNUEpNSPSSQVQcR9")
    elevator_info  = checkin.get("elevator_info", "use the elevator to your floor")
    key_card_info  = checkin.get("key_card_info",
                                 "The key card is prepared inside your room "
                                 "(already placed in the card box to access electricity).")
    eco_tax        = checkin.get("eco_tax",       "0.50")

    # Daily rotating PIN takes priority over the static entry_code
    entrance_pin = building_pin or entry_code

    return (
        f"Dear {name},\n\n"
        f"We have set up a self-check-in for you. The room will be ready by {checkin_time}. "
        "Please find the information below. The address of the guesthouse is as follows:\n\n"
        f"{hotel_name}\n"
        f"{hotel_address}\n\n"
        f"{maps_url}\n\n"
        f"Step 1: Upon arrival, you'll find an electronic keypad at the building entrance. "
        f"Press the # key once or twice to activate the panel, then enter today's entrance code: *{entrance_pin}#*\n"
        "⚠️ This code is valid for today only and changes every day.\n\n"
        f"Step 2: Your room number is {room}. Please {elevator_info}.\n\n"
        f"Step 3: For tonight only, use the following code to enter your room: {room_code}#\n\n"
        f"{key_card_info} "
        "You will also find an information sheet with details to be filled in from your end and instructions "
        f"to settle the eco-tax payment of Euro {eco_tax} per person per night.\n\n"
        f"WiFi password: {wifi_password}\n\n"
        f"Contact number: {hotel_phone} - Please call anytime if you encounter any issues.\n\n"
        "Important:\n"
        f"• Building entrance: use code *{entrance_pin}#* on the keypad (valid today only).\n"
        "• Room access tonight: use the room code above.\n"
        "• Room access from tomorrow: collect your key card from the cabinet in the lobby "
        "and use it to open your room door.\n"
        "Always hold the card vertically and flat against the room door reader.\n\n"
        "If anything is unclear, please let me know.\n\n"
        f"{hotel_name}"
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
