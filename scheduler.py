"""
Pre check-in message scheduler for the Hotel AI system.
Dispatches automated WhatsApp messages to guests arriving within the send window.
Runs every SCHEDULER_INTERVAL_SECONDS inside the Flask app via APScheduler.
"""

import logging
from datetime import datetime, timedelta

from config import Config
from database import get_db, _build_checkin_message, get_or_create_daily_pin
from whatsapp import send_text

logger = logging.getLogger(__name__)


def dispatch_checkin_messages() -> None:
    """
    Find confirmed reservations arriving within the configured window
    that have not yet received an automated message, and dispatch them.

    Uses INSERT OR IGNORE on message_logs (enforced by UNIQUE constraint)
    to prevent duplicate sends even under concurrent execution.
    """
    now = datetime.now()
    window_start = now.strftime("%Y-%m-%d %H:%M:%S")
    window_end   = (now + timedelta(hours=Config.CHECKIN_SEND_WINDOW_HOURS)).strftime("%Y-%m-%d %H:%M:%S")

    # Get (or auto-generate) today's rotating building PIN
    building_pin = get_or_create_daily_pin()

    conn = get_db()
    try:
        rows = conn.execute(
            """
            SELECT r.id          AS res_id,
                   r.room_number,
                   r.entry_code,
                   r.room_code,
                   r.checkin_at,
                   c.name        AS customer_name,
                   c.phone       AS customer_phone
            FROM   reservations r
            JOIN   customers    c ON c.id = r.customer_id
            WHERE  r.status    = 'confirmed'
              AND  r.checkin_at BETWEEN ? AND ?
              AND  r.id NOT IN (
                       SELECT reservation_id
                       FROM   message_logs
                       WHERE  status IN ('sent', 'pending')
                   )
            """,
            (window_start, window_end),
        ).fetchall()

        sent = failed = 0
        for row in rows:
            message_text = _build_checkin_message(
                row["customer_name"],
                row["room_number"],
                row["entry_code"],
                row["room_code"],
                building_pin=building_pin,
            )

            result = send_text(row["customer_phone"], message_text)
            status = "sent" if result["success"] else "failed"

            # INSERT OR IGNORE respects the UNIQUE(reservation_id, channel) constraint
            conn.execute(
                """
                INSERT OR IGNORE INTO message_logs
                    (reservation_id, channel, message_text, sent_at, status)
                VALUES (?, 'whatsapp', ?, datetime('now'), ?)
                """,
                (row["res_id"], message_text, status),
            )

            if result["success"]:
                sent += 1
                logger.info(
                    "[Scheduler] ✓ %s | Room %s | Check-in %s",
                    row["customer_name"], row["room_number"], row["checkin_at"],
                )
            else:
                failed += 1
                logger.error(
                    "[Scheduler] ✗ %s | %s", row["customer_name"], result["error"],
                )

        conn.commit()

        if rows:
            logger.info(
                "[Scheduler] Done — %d sent, %d failed (window: %s → %s)",
                sent, failed, window_start, window_end,
            )

    except Exception as exc:
        logger.exception("[Scheduler] Unexpected error: %s", exc)
        try:
            conn.rollback()
        except Exception:
            pass
    finally:
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    dispatch_checkin_messages()
