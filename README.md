# Hotel AI — Guest Management System

White-label AI system for hotels. Automates pre-check-in WhatsApp messages, handles guest queries 24/7 via AI, and gives staff a real-time monitoring dashboard. Runs on the hotel's own server — zero recurring AI costs.

---

## How it works

```
Guest WhatsApp ──► Meta Cloud API ──► /webhook/whatsapp ──► agent.py ──► reply
                                                               │
Scheduler (60s) ──► reservations within 6h ──► whatsapp.py ──►
                                                               │
                               Dashboard (browser) ◄── Flask API ◄── SQLite
```

**Stack:** Python 3 · Flask · Gunicorn · SQLite · Nginx · APScheduler · Meta WhatsApp Cloud API · Ollama (local LLM, optional)

---

## Setup — two steps

### Step 1 · Server installation (once per server)

```bash
git clone <your-repo> /opt/hotel-ai
cd /opt/hotel-ai
sudo ./install.sh
```

Installs: Python venv + dependencies · systemd service · Nginx · firewall · Ollama + Mistral.
Does **not** start the service — configuration comes first.

### Step 2 · Hotel configuration (once per client)

```bash
./new_hotel.sh
```

Interactive wizard (~5 min) that asks for:
- Hotel name, address, phone, WiFi password
- Check-in / check-out times, building entry codes
- Meta WhatsApp credentials (Phone Number ID + Access Token)
- Server domain / port

Writes `.env` and `data/reglamento.json`, then offers to load demo data and start the agent.

**After Step 2:** the dashboard is live at `http://localhost:5000` with demo guests.

---

## Production go-live (after demo is approved)

```bash
# SSL certificate (required by Meta for webhooks)
sudo certbot --nginx -d yourdomain.com

# Register webhook in Meta Developer Console:
#   URL:   https://yourdomain.com/webhook/whatsapp
#   Token: value of META_WEBHOOK_VERIFY_TOKEN in .env

# Load real reservations via the dashboard
# Restart service
sudo systemctl restart hotel-ai
```

Full guide: **DEPLOY.md**

---

## Local / dev run (no server)

```bash
python3 -m pip install -r requirements.txt
python3 demo_seed.py    # load demo guests
./start.sh              # starts Flask + ngrok tunnel
```

Without Meta credentials the system runs in **simulation mode** — messages are logged instead of sent.

---

## Deploying for a new hotel

Each hotel client is an independent instance. No code changes needed:

```bash
./new_hotel.sh    # reconfigure .env + reglamento.json for the new property
```

See `data/reglamento.example.json` for the full configurable structure.

---

## How the AI agent works

Three-tier pipeline:

| Tier | Method | Cost | Latency |
|---|---|---|---|
| 1 | Keyword matching against `reglamento.json` | Zero | <10ms |
| 2 | Ollama local LLM (Mistral) | Zero | 5–30s |
| 3 | Human fallback + dashboard alert | Zero | instant |

~90% of guest questions are handled by Tier 1 (check-out time, WiFi, parking, etc.).

---

## Operations

| Task | Command |
|---|---|
| View live logs | `sudo journalctl -u hotel-ai -f` |
| Restart service | `sudo systemctl restart hotel-ai` |
| Health check | `curl http://localhost:5000/health` |
| Reload KB without restart | Edit `data/reglamento.json` — reloads on next request |
| Backup database | `cp data/hotel.db data/hotel_$(date +%Y%m%d).db` |

---

## File structure

```
install.sh              — Step 1: server setup (apt, venv, nginx, systemd, ollama)
new_hotel.sh            — Step 2: hotel config wizard (writes .env + reglamento.json)
start.sh / stop.sh      — Local dev launcher
app.py                  — Flask server, API, webhook handler
agent.py                — AI pipeline (rules → Ollama → fallback)
scheduler.py            — Pre check-in message dispatcher
database.py             — SQLite schema and helpers
whatsapp.py             — Meta WhatsApp Cloud API client
config.py               — Centralised settings (reads from .env)
demo_seed.py            — Loads 12 demo guests for sales presentations
gunicorn.conf.py        — Production server config (1 worker, 4 threads)
DEPLOY.md               — Full production deployment guide
data/
  reglamento.json       — Hotel config + AI knowledge base (gitignored)
  reglamento.example.json — Blank template for new deployments
templates/
  dashboard.html        — Staff dashboard SPA
```

---

## Gitignored files (never commit)

| File | Why |
|---|---|
| `.env` | Meta credentials, secret key |
| `data/reglamento.json` | Hotel-specific guest config |
| `data/hotel.db` | Guest data |
| `logs/` | Runtime logs |
