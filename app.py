"""
Hotel AI Management System
Production Flask application.
"""

import logging
import logging.handlers
import os
import signal
import time
import threading
from contextlib import closing
from datetime import datetime

from flask import Flask, Response, jsonify, render_template, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from apscheduler.schedulers.background import BackgroundScheduler

from config import Config
from database import (init_db, seed_db, get_db,
                      get_or_create_daily_pin, dispense_card,
                      return_card_by_uid, register_card)
from scheduler import dispatch_checkin_messages
from agent import answer as agent_answer
from whatsapp import send_text, mark_as_read
import cabinet


# ── Logging ──────────────────────────────────────────────────────────────────

os.makedirs(Config.LOG_DIR, exist_ok=True)

def _setup_logging() -> None:
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s — %(message)s")
    root = logging.getLogger()
    root.setLevel(Config.LOG_LEVEL)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.handlers.RotatingFileHandler(
        os.path.join(Config.LOG_DIR, "hotel.log"),
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
    )
    fh.setFormatter(fmt)
    root.addHandler(fh)

_setup_logging()
logger = logging.getLogger(__name__)

# Log any configuration warnings at startup
for _w in Config.validate():
    logger.warning("[Config] %s", _w)


# ── Flask app ─────────────────────────────────────────────────────────────────

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = Config.SECRET_KEY

CORS(app, origins=Config.CORS_ORIGINS)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per minute"],
    storage_uri="memory://",
)


# ── Scheduler ─────────────────────────────────────────────────────────────────

scheduler = BackgroundScheduler(timezone="Europe/Malta")
scheduler.add_job(
    dispatch_checkin_messages,
    "interval",
    seconds=Config.SCHEDULER_INTERVAL_SECONDS,
    id="checkin_msgs",
)
scheduler.start()
logger.info("[App] Scheduler started (%ds interval).", Config.SCHEDULER_INTERVAL_SECONDS)


# ── Frontend ──────────────────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    try:
        from agent import _load_kb
        kb    = _load_kb()
        hotel = kb.get("hotel", {})
        name    = hotel.get("name", "Hotel AI")
        address = hotel.get("address", "")
        parts   = [p.strip() for p in address.split(",") if p.strip()]
        location = ", ".join(parts[-2:]) if len(parts) >= 2 else address
        words    = [w for w in name.split() if len(w) > 2]
        initials = "".join(w[0].upper() for w in words[:2]) or "H"
    except Exception:
        name, location, initials = "Hotel AI", "", "H"
    return render_template(
        "dashboard.html",
        hotel_name=name,
        hotel_location=location,
        hotel_initials=initials,
    )


# ── Webhook ───────────────────────────────────────────────────────────────────

@app.route("/webhook/whatsapp", methods=["GET"])
def whatsapp_webhook_verify():
    mode      = request.args.get("hub.mode")
    token     = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == Config.META_WEBHOOK_VERIFY_TOKEN:
        logger.info("[Webhook] Verification successful.")
        return Response(challenge, status=200, mimetype="text/plain")

    logger.warning("[Webhook] Verification failed — token mismatch.")
    return jsonify({"error": "Forbidden"}), 403


@app.route("/webhook/whatsapp", methods=["POST"])
@limiter.limit("60 per minute")
def whatsapp_webhook_receive():
    """
    Return 200 to Meta immediately, then process each message in a background
    thread. This prevents Meta from retrying due to a timeout while Ollama
    generates a response, which would cause duplicate message sends.
    """
    data = request.get_json(silent=True) or {}
    try:
        messages = (
            data.get("entry", [{}])[0]
                .get("changes", [{}])[0]
                .get("value", {})
                .get("messages", [])
        )
        for msg in messages:
            # msg is a plain dict — safe to pass to another thread
            threading.Thread(
                target=_handle_inbound_whatsapp,
                args=(msg,),
                daemon=True,
            ).start()
    except Exception:
        logger.exception("[Webhook] Error processing payload.")
    return jsonify({"status": "ok"}), 200


def _handle_inbound_whatsapp(msg: dict) -> None:
    if msg.get("type") != "text":
        return

    wa_message_id = msg.get("id")
    from_phone    = msg.get("from", "")
    text          = msg.get("text", {}).get("body", "").strip()

    if not text or not from_phone:
        return

    logger.info("[Webhook] Inbound from +%s: %.80s", from_phone, text)
    mark_as_read(wa_message_id)

    with closing(get_db()) as conn:
        try:
            # Match guest by last 9 digits of phone (handles country code variants)
            res = conn.execute(
                """
                SELECT r.id AS res_id, r.customer_id
                FROM   reservations r
                JOIN   customers    c ON c.id = r.customer_id
                WHERE  replace(replace(c.phone, ' ', ''), '+', '')
                       LIKE '%' || ?
                  AND  r.status IN ('confirmed', 'checked_in')
                ORDER  BY r.checkin_at
                LIMIT  1
                """,
                (from_phone[-9:],),
            ).fetchone()

            reservation_id = res["res_id"]     if res else None
            customer_id    = res["customer_id"] if res else None

            conn.execute(
                "INSERT INTO conversations (reservation_id, customer_id, sender, message) VALUES (?,?,?,?)",
                (reservation_id, customer_id, "guest", text),
            )

            result      = agent_answer(text)
            reply       = result["message"]
            needs_human = result["needs_human"]

            conn.execute(
                "INSERT INTO conversations (reservation_id, customer_id, sender, message) VALUES (?,?,?,?)",
                (reservation_id, customer_id, "ai", reply),
            )

            if needs_human:
                conn.execute(
                    "INSERT INTO alerts (reservation_id, customer_id, alert_type, guest_message) VALUES (?,?,?,?)",
                    (reservation_id, customer_id, "human_takeover", text),
                )
                logger.warning("[Webhook] Human takeover triggered for +%s", from_phone)

            conn.commit()
            send_text("+" + from_phone, reply)

        except Exception:
            logger.exception("[Webhook] Error handling message from +%s.", from_phone)
            conn.rollback()


# ── API ───────────────────────────────────────────────────────────────────────

@app.route("/api/overview")
@limiter.limit("120 per minute")
def api_overview():
    now = datetime.now()
    today_start = now.strftime("%Y-%m-%d 00:00:00")
    today_end   = now.strftime("%Y-%m-%d 23:59:59")

    with closing(get_db()) as conn:
        data = {
            "checkins_today":        conn.execute(
                "SELECT COUNT(*) FROM reservations WHERE checkin_at BETWEEN ? AND ?",
                (today_start, today_end)).fetchone()[0],
            "messages_sent":         conn.execute(
                "SELECT COUNT(*) FROM message_logs WHERE status='sent'").fetchone()[0],
            "messages_pending":      conn.execute(
                "SELECT COUNT(*) FROM message_logs WHERE status='pending'").fetchone()[0],
            "open_alerts":           conn.execute(
                "SELECT COUNT(*) FROM alerts WHERE resolved=0").fetchone()[0],
            "active_conversations":  conn.execute(
                "SELECT COUNT(DISTINCT reservation_id) FROM conversations").fetchone()[0],
            "simulation_mode":       Config.is_simulation_mode(),
        }
    return jsonify(data)


@app.route("/api/reservations")
@limiter.limit("60 per minute")
def api_reservations():
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT r.id, r.room_number, r.checkin_at, r.checkout_at, r.status,
                   c.name  AS customer_name,
                   c.phone, c.email,
                   (SELECT status FROM message_logs
                    WHERE  reservation_id = r.id
                    ORDER  BY id DESC LIMIT 1) AS msg_status
            FROM   reservations r
            JOIN   customers c ON c.id = r.customer_id
            ORDER  BY r.checkin_at
            """
        ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/conversations")
@limiter.limit("60 per minute")
def api_conversations():
    """Return conversation threads. Uses a single query to avoid N+1."""
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT cv.reservation_id,
                   cv.sender,
                   cv.message,
                   cv.created_at,
                   r.room_number,
                   r.checkin_at,
                   c.name AS customer_name
            FROM   conversations cv
            JOIN   reservations  r ON r.id = cv.reservation_id
            JOIN   customers     c ON c.id = r.customer_id
            ORDER  BY cv.reservation_id, cv.created_at
            """
        ).fetchall()

    # Group in Python (one pass, no extra queries)
    threads: dict = {}
    for row in rows:
        rid = row["reservation_id"]
        if rid not in threads:
            threads[rid] = {
                "reservation_id": rid,
                "room_number":    row["room_number"],
                "checkin_at":     row["checkin_at"],
                "customer_name":  row["customer_name"],
                "messages":       [],
            }
        threads[rid]["messages"].append({
            "sender":     row["sender"],
            "message":    row["message"],
            "created_at": row["created_at"],
        })

    return jsonify(list(threads.values()))


@app.route("/api/chat", methods=["POST"])
@limiter.limit("30 per minute")
def api_chat():
    data           = request.get_json(silent=True) or {}
    reservation_id = data.get("reservation_id")
    user_message   = str(data.get("message") or "").strip()

    if not user_message:
        return jsonify({"error": "Empty message"}), 400
    if len(user_message) > 1000:
        return jsonify({"error": "Message too long (max 1000 chars)"}), 400

    with closing(get_db()) as conn:
        res = conn.execute(
            "SELECT customer_id FROM reservations WHERE id=?", (reservation_id,)
        ).fetchone()
        customer_id = res["customer_id"] if res else None

        conn.execute(
            "INSERT INTO conversations (reservation_id, customer_id, sender, message) VALUES (?,?,?,?)",
            (reservation_id, customer_id, "guest", user_message),
        )

        result      = agent_answer(user_message)
        reply       = result["message"]
        needs_human = result["needs_human"]

        conn.execute(
            "INSERT INTO conversations (reservation_id, customer_id, sender, message) VALUES (?,?,?,?)",
            (reservation_id, customer_id, "ai", reply),
        )

        if needs_human:
            conn.execute(
                "INSERT INTO alerts (reservation_id, customer_id, alert_type, guest_message) VALUES (?,?,?,?)",
                (reservation_id, customer_id, "human_takeover", user_message),
            )

        conn.commit()

    return jsonify({"reply": reply, "needs_human": needs_human, "source": result["source"]})


@app.route("/api/alerts")
@limiter.limit("60 per minute")
def api_alerts():
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT a.id, a.alert_type, a.guest_message, a.resolved,
                   a.resolved_by, a.resolved_at, a.created_at,
                   c.name  AS customer_name,
                   r.room_number
            FROM   alerts       a
            LEFT JOIN customers     c ON c.id = a.customer_id
            LEFT JOIN reservations  r ON r.id = a.reservation_id
            ORDER  BY a.resolved, a.created_at DESC
            """
        ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/alerts/<int:alert_id>/resolve", methods=["POST"])
@limiter.limit("30 per minute")
def api_resolve_alert(alert_id: int):
    data        = request.get_json(silent=True) or {}
    resolved_by = str(data.get("resolved_by") or "Staff")[:50]

    with closing(get_db()) as conn:
        conn.execute(
            "UPDATE alerts SET resolved=1, resolved_by=?, resolved_at=datetime('now') WHERE id=?",
            (resolved_by, alert_id),
        )
        conn.commit()
    return jsonify({"ok": True})


@app.route("/api/messages")
@limiter.limit("60 per minute")
def api_messages():
    with closing(get_db()) as conn:
        rows = conn.execute(
            """
            SELECT ml.id, ml.channel, ml.status, ml.sent_at, ml.created_at,
                   ml.message_text,
                   c.name  AS customer_name,
                   r.room_number, r.checkin_at
            FROM   message_logs ml
            JOIN   reservations r ON r.id = ml.reservation_id
            JOIN   customers    c ON c.id = r.customer_id
            ORDER  BY ml.created_at DESC
            """
        ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/trigger-scheduler", methods=["POST"])
@limiter.limit("10 per minute")
def api_trigger_scheduler():
    dispatch_checkin_messages()
    return jsonify({"ok": True})


# ── Cabinet ───────────────────────────────────────────────────────────────────

@app.route("/api/cabinet/status")
def api_cabinet_status():
    """Return cabinet online status and compartment states."""
    return jsonify(cabinet.get_status())


@app.route("/api/cabinet/open/<room_number>", methods=["POST"])
@limiter.limit("30 per minute")
def api_cabinet_open(room_number: str):
    """
    Open a compartment manually from the dashboard (e.g. guest lost QR).
    Also marks the card as dispensed in the DB if a current reservation exists.
    """
    with closing(get_db()) as conn:
        res = conn.execute(
            "SELECT id FROM reservations WHERE room_number=? AND status IN ('confirmed','checked_in') "
            "ORDER BY checkin_at LIMIT 1",
            (room_number,),
        ).fetchone()
    reservation_id = res["id"] if res else None

    ok = cabinet.open_compartment(room_number)
    if ok and reservation_id:
        dispense_card(room_number, reservation_id)

    return jsonify({"ok": ok, "room": room_number})


@app.route("/api/cabinet/return", methods=["POST"])
@limiter.limit("60 per minute")
def api_cabinet_return():
    """
    Called by the cabinet hardware/tester when a card is inserted into the
    return slot. Triggers automatic checkout and sends cleaning notification.
    """
    data     = request.get_json(silent=True) or {}
    card_uid = str(data.get("card_uid", "")).strip()
    if not card_uid:
        return jsonify({"error": "card_uid required"}), 400

    result = return_card_by_uid(card_uid)
    if not result:
        logger.warning("[Cabinet] Unknown card UID returned: %s", card_uid)
        return jsonify({"ok": False, "error": "unknown card"}), 404

    room           = result["room_number"]
    reservation_id = result["reservation_id"]
    logger.info("[Cabinet] Card returned — room %s auto-checked-out.", room)

    # Notify cleaning staff via WhatsApp if phone is configured
    try:
        from agent import _load_kb
        kb            = _load_kb()
        cleaning_phone = kb.get("hotel", {}).get("cleaning_phone", "")
        if cleaning_phone:
            send_text(cleaning_phone,
                      f"🧹 Room {room} has just been vacated — card returned.\n"
                      "Please prepare the room when ready.")
    except Exception:
        logger.exception("[Cabinet] Could not send cleaning notification.")

    return jsonify({"ok": True, "room": room, "reservation_id": reservation_id})


@app.route("/api/cabinet/register-card", methods=["POST"])
@limiter.limit("10 per minute")
def api_cabinet_register_card():
    """Register a new physical card (run once per card during initial setup)."""
    data        = request.get_json(silent=True) or {}
    card_uid    = str(data.get("card_uid", "")).strip()
    room_number = str(data.get("room_number", "")).strip()
    if not card_uid or not room_number:
        return jsonify({"error": "card_uid and room_number required"}), 400
    register_card(card_uid, room_number)
    return jsonify({"ok": True, "card_uid": card_uid, "room_number": room_number})


@app.route("/api/building-pin")
def api_building_pin():
    """Return today's building entry PIN (for dashboard display)."""
    pin = get_or_create_daily_pin()
    return jsonify({"pin": pin, "date": __import__("datetime").date.today().isoformat()})


# ── Hotel info ───────────────────────────────────────────────────────────────

@app.route("/api/hotel-info")
def api_hotel_info():
    """Return hotel name and address from reglamento.json for the dashboard."""
    try:
        from agent import _load_kb
        kb    = _load_kb()
        hotel = kb.get("hotel", {})
        return jsonify({
            "name":    hotel.get("name",    "Hotel AI"),
            "address": hotel.get("address", ""),
            "phone":   hotel.get("phone",   ""),
        })
    except Exception:
        return jsonify({"name": "Hotel AI", "address": "", "phone": ""})


# ── Health ────────────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({
        "status":     "ok",
        "simulation": Config.is_simulation_mode(),
        "scheduler":  scheduler.running,
    })


# ── Shutdown ──────────────────────────────────────────────────────────────────

@app.route("/api/shutdown", methods=["POST"])
@limiter.limit("3 per minute")
def api_shutdown():
    logger.info("[App] Shutdown requested from dashboard.")

    def _shutdown():
        time.sleep(0.5)
        scheduler.shutdown(wait=False)
        os.kill(os.getpid(), signal.SIGTERM)

    threading.Thread(target=_shutdown, daemon=True).start()
    return jsonify({"ok": True})


# ── Error handlers ────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(_e):
    return jsonify({"error": "Not found"}), 404

@app.errorhandler(429)
def rate_limited(_e):
    return jsonify({"error": "Too many requests — slow down."}), 429

@app.errorhandler(500)
def server_error(e):
    logger.error("[App] 500 error: %s", e)
    return jsonify({"error": "Internal server error"}), 500


# ── Bootstrap ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    seed_db()
    logger.info("[App] Starting on http://%s:%d", Config.HOST, Config.PORT)
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG)
