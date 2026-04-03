"""
Demo seed — generates realistic guest data for sales demos.
Run once after new_hotel.sh to populate the database with demo data.
Reads hotel name, phone, and wifi from data/reglamento.json automatically.
"""
import json
import os
from datetime import datetime, timedelta
from database import get_db, _build_checkin_message, init_db


def _hotel_info() -> dict:
    """Load hotel contact details from reglamento.json for demo responses."""
    path = os.path.join(os.path.dirname(__file__), "data", "reglamento.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            kb = json.load(f)
        return kb.get("hotel", {})
    return {}


def seed_demo():
    init_db()
    conn = get_db()
    c = conn.cursor()

    now   = datetime.now()
    hotel = _hotel_info()

    hotel_name    = hotel.get("name",         "the hotel")
    hotel_phone   = hotel.get("phone",        "reception")
    wifi_password = hotel.get("wifi_password","see your info sheet")

    # ------------------------------------------------------------------ #
    # CUSTOMERS — diverse international guests
    # ------------------------------------------------------------------ #
    guests = [
        # (name, email, phone, language)
        ("Emma Johnson",        "emma.j@gmail.com",         "+447700123456",  "en"),
        ("Luca Bianchi",        "luca.b@libero.it",         "+393201234567",  "en"),
        ("Sophie Müller",       "sophie.m@gmail.de",        "+491512345678",  "en"),
        ("James O'Sullivan",    "james.os@gmail.com",       "+353871234567",  "en"),
        ("Isabelle Dupont",     "isabelle.d@gmail.fr",      "+33612345678",   "en"),
        ("Carlos Rodríguez",    "carlos.r@hotmail.com",     "+34612345678",   "en"),
        ("Maja Kowalska",       "maja.k@wp.pl",             "+48501234567",   "en"),
        ("David Chen",          "david.c@gmail.com",        "+61412345678",   "en"),
        ("Anna Petrova",        "anna.p@mail.ru",           "+79161234567",   "en"),
        ("Tom van der Berg",    "tom.vb@gmail.com",         "+31612345678",   "en"),
        ("Alex Martin",         "alex.m@demo.hotel",        "+34650722332",   "en"),
        ("Fatima Al-Hassan",    "fatima.ah@gmail.com",      "+97150123456",   "en"),
    ]

    guest_ids = []
    for g in guests:
        c.execute("INSERT INTO customers (name, email, phone, language) VALUES (?,?,?,?)", g)
        guest_ids.append(c.lastrowid)

    # ------------------------------------------------------------------ #
    # RESERVATIONS
    # ------------------------------------------------------------------ #
    # (customer_idx, room, checkin_offset_h, stay_days, entry_code, room_code)
    reservations = [
        (10, "503", 1,   3, "1247", "4432"),   # Alex   — arriving in 1h
        (0,  "501", 3,   4, "1247", "7821"),   # Emma   — arriving in 3h
        (1,  "502", 4,   2, "1247", "3367"),   # Luca   — arriving in 4h
        (2,  "504", 5,   3, "1247", "9914"),   # Sophie — arriving in 5h
        (3,  "505", 7,   5, "1247", "6653"),   # James  — arriving in 7h
        (4,  "501", 24,  3, "1247", "2281"),   # Isabelle — tomorrow
        (5,  "502", 26,  4, "1247", "5590"),   # Carlos — tomorrow
        (6,  "503", 28,  2, "1247", "1173"),   # Maja   — tomorrow
        (7,  "504", 48,  6, "1247", "8847"),   # David  — in 2 days
        (8,  "505", 72,  3, "1247", "3362"),   # Anna   — in 3 days
        (9,  "501", -20, 2, "1247", "7729"),   # Tom    — already checked in
        (11, "502", -18, 3, "1247", "4418"),   # Fatima — already checked in
    ]

    res_ids = []
    for (ci, room, h_offset, stay_days, entry, rcode) in reservations:
        checkin  = (now + timedelta(hours=h_offset)).strftime("%Y-%m-%d %H:%M:%S")
        checkout = (now + timedelta(hours=h_offset, days=stay_days)).strftime("%Y-%m-%d %H:%M:%S")
        status   = "checked_in" if h_offset <= 0 else "confirmed"
        c.execute(
            "INSERT INTO reservations (customer_id, room_number, checkin_at, checkout_at, entry_code, room_code, status) VALUES (?,?,?,?,?,?,?)",
            (guest_ids[ci], room, checkin, checkout, entry, rcode, status)
        )
        res_ids.append(c.lastrowid)

    # ------------------------------------------------------------------ #
    # MESSAGE LOGS — pre-checkin messages already sent
    # ------------------------------------------------------------------ #
    sent_indices = [0, 1, 2, 3, 10, 11]
    for idx in sent_indices:
        ci   = reservations[idx][0]
        msg  = _build_checkin_message(
            guests[ci][0],
            reservations[idx][1],
            reservations[idx][4],
            reservations[idx][5],
        )
        sent_at = (now - timedelta(minutes=30 - idx * 4)).strftime("%Y-%m-%d %H:%M:%S")
        c.execute(
            "INSERT INTO message_logs (reservation_id, channel, message_text, sent_at, status) VALUES (?,?,?,?,?)",
            (res_ids[idx], "whatsapp", msg, sent_at, "sent")
        )

    # ------------------------------------------------------------------ #
    # CONVERSATIONS — realistic AI chat exchanges
    # ------------------------------------------------------------------ #
    def add_msg(res_idx, sender, text, minutes_ago):
        ts = (now - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M:%S")
        ci = reservations[res_idx][0]
        c.execute(
            "INSERT INTO conversations (reservation_id, customer_id, sender, message, created_at) VALUES (?,?,?,?,?)",
            (res_ids[res_idx], guest_ids[ci], sender, text, ts)
        )

    # Emma — checkout time
    add_msg(1, "guest", "Hi! What time is check-out?", 55)
    add_msg(1, "ai",    f"Check-out is at 11:00 AM. Late check-out may be available upon request — please contact us at {hotel_phone}.", 54)
    add_msg(1, "guest", "Perfect, thank you!", 53)
    add_msg(1, "ai",    f"You're welcome! Enjoy your stay at {hotel_name}.", 52)

    # Luca — WiFi
    add_msg(2, "guest", "Ciao! What is the WiFi password?", 45)
    add_msg(2, "ai",    f"The WiFi password is: {wifi_password}. It works throughout the building.", 44)
    add_msg(2, "guest", "Grazie mille!", 43)

    # Sophie — parking
    add_msg(3, "guest", "Is there parking nearby?", 38)
    add_msg(3, "ai",    "There is street parking available nearby. It is pay-and-display during daytime hours. There is no private parking on the premises.", 37)
    add_msg(3, "guest", "Ok thanks. And how far is it from the seafront?", 36)
    add_msg(3, "ai",    "I'm going to transfer your query to our human team. They will get in touch with you shortly. / Voy a transferir tu consulta a nuestro equipo humano. Se pondrán en contacto contigo enseguida.", 35)

    # James — smoking
    add_msg(4, "guest", "Can I smoke on the balcony?", 30)
    add_msg(4, "ai",    f"{hotel_name} is a strictly non-smoking property. Smoking is not permitted inside the building or in rooms. Designated outdoor areas are available.", 29)

    # Tom (checked in) — extra blanket
    add_msg(10, "guest", "Good evening! Could I get an extra blanket?", 20)
    add_msg(10, "ai",    f"Of course! Extra pillows and blankets are available on request. Please call {hotel_phone} and we will bring one to your room right away.", 19)
    add_msg(10, "guest", "Amazing service, thank you!", 18)

    # Fatima — extension (triggers alert)
    add_msg(11, "guest", "Hello, my flight was delayed and I need to extend my stay by one night. Is that possible?", 12)
    add_msg(11, "ai",    "I'm going to transfer your query to our human team. They will get in touch with you shortly. / Voy a transferir tu consulta a nuestro equipo humano. Se pondrán en contacto contigo enseguida.", 11)

    # Alex
    add_msg(0, "guest", "What time is checkout?", 8)
    add_msg(0, "ai",    f"Check-out is at 11:00 AM. Late check-out may be available upon request — please contact us at {hotel_phone}.", 7)
    add_msg(0, "guest", "Hello", 6)
    add_msg(0, "ai",    "I'm going to transfer your query to our human team. They will get in touch with you shortly. / Voy a transferir tu consulta a nuestro equipo humano. Se pondrán en contacto contigo enseguida.", 5)

    # ------------------------------------------------------------------ #
    # ALERTS
    # ------------------------------------------------------------------ #
    c.execute(
        "INSERT INTO alerts (reservation_id, customer_id, alert_type, guest_message, created_at) VALUES (?,?,?,?,?)",
        (res_ids[3], guest_ids[2], "human_takeover",
         "How far is it from the seafront?",
         (now - timedelta(minutes=35)).strftime("%Y-%m-%d %H:%M:%S"))
    )
    c.execute(
        "INSERT INTO alerts (reservation_id, customer_id, alert_type, guest_message, created_at) VALUES (?,?,?,?,?)",
        (res_ids[11], guest_ids[11], "human_takeover",
         "My flight was delayed and I need to extend my stay by one night. Is that possible?",
         (now - timedelta(minutes=11)).strftime("%Y-%m-%d %H:%M:%S"))
    )

    conn.commit()
    conn.close()
    print(f"[Demo] Seed complete — 12 guests, 12 reservations, 6 messages sent, 2 alerts.")
    print(f"[Demo] Hotel: {hotel_name}")


if __name__ == "__main__":
    seed_demo()
