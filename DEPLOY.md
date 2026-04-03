# Production Deployment Guide

> **Audience:** Technical operator deploying the Hotel AI system for a new hotel client.
> The setup is two steps: `sudo ./install.sh` (server deps, once) then `./new_hotel.sh` (hotel config, once per client).
> This guide covers the manual steps that require human action: Meta verification, DNS, and SSL.

---

## Table of Contents

1. [Prerequisites checklist](#1-prerequisites-checklist)
2. [Meta WhatsApp Business setup](#2-meta-whatsapp-business-setup)
3. [Server provisioning](#3-server-provisioning)
4. [Application deployment](#4-application-deployment)
5. [SSL certificate](#5-ssl-certificate)
6. [Webhook registration](#6-webhook-registration)
7. [Adding real reservations](#7-adding-real-reservations)
8. [Go-live checklist](#8-go-live-checklist)
9. [Operations runbook](#9-operations-runbook)
10. [Reusing for a new hotel](#10-reusing-for-a-new-hotel)

---

## 1. Prerequisites checklist

Before starting, confirm you have:

- [ ] A Meta Business account (business.facebook.com)
- [ ] A phone number for the hotel WhatsApp line **not currently registered on WhatsApp**
- [ ] A domain name pointing to your server (e.g. `ai.hotelname.com`)
- [ ] SSH access to a Linux server (Ubuntu 22.04 or 24.04)
- [ ] The hotel's entry codes, room codes, and address

---

## 2. Meta WhatsApp Business setup

This is the most time-sensitive step — Meta verification can take 1–3 business days.

### 2a. Create the Meta app

1. Go to [developers.facebook.com](https://developers.facebook.com) → **My Apps → Create App**
2. Select use case: **"Connect with customers via WhatsApp"**
3. Link your Meta Business account

### 2b. Get your credentials

In your app → **WhatsApp → API Setup**:

| Credential | Where to find it | Goes in `.env` |
|---|---|---|
| Phone Number ID | Under the "From" dropdown | `META_PHONE_NUMBER_ID` |
| Access Token (temp) | "Generate access token" button | `META_ACCESS_TOKEN` (temporary) |

### 2c. Generate a permanent access token ⚠️

The temporary token expires in 24 hours. **Always use a permanent token in production.**

1. Go to [business.facebook.com](https://business.facebook.com) → **Settings → Users → System Users**
2. Create a System User with **Admin** role
3. Click **"Generate new token"**:
   - Select your app
   - Permissions: `whatsapp_business_messaging` + `whatsapp_business_management`
   - Expiry: **Never**
4. Copy the token immediately — it is shown only once
5. Put it in `.env` as `META_ACCESS_TOKEN`

### 2d. Verify your business (required for production sending)

Without verification, you can only message pre-registered test numbers.

1. **Meta Business Manager → Security Center → Start Verification**
2. Documents accepted (one of):
   - Bank statement with company name and address
   - Utility bill (electricity, phone)
   - Business registration certificate
3. Meta reviews in 1–3 business days

### 2e. Add the hotel's phone number

1. **WhatsApp → API Setup → Step 5: Add phone number**
2. The number must **not** be registered on any WhatsApp account
   - If it has personal WhatsApp: delete that account first (Settings → Account → Delete account)
   - If it has WhatsApp Business app: unlink it from the app before adding here
3. Meta verifies via SMS or phone call

### 2f. Choose a Webhook Verify Token

Invent any private string (e.g. `myhotel_webhook_2024`) and set it as `META_WEBHOOK_VERIFY_TOKEN` in `.env`. You will enter the same string in the Meta console in step 6.

---

## 3. Server provisioning

### Option A — Hotel's own server (recommended for cost)

Requirements:
- Ubuntu 22.04 or 24.04, running 24/7
- **Static public IP** — request from the ISP (~€5/month)
- A domain name pointed to that IP (~€10/year at Namecheap, GoDaddy, Cloudflare)

DNS setup (at your registrar):
```
Type  Name                    Value
A     ai.hotelname.com        <server public IP>
```
Wait 5–30 minutes for DNS propagation before proceeding.

### Option B — VPS (recommended for reliability)

Providers with good value:

| Provider | Plan | Price | Notes |
|---|---|---|---|
| [Hetzner](https://hetzner.com) | CX22 | ~€4/mo | Best price/performance in Europe |
| [DigitalOcean](https://digitalocean.com) | Basic Droplet | ~€6/mo | Easy UI, good docs |
| [Vultr](https://vultr.com) | Cloud Compute | ~€5/mo | Many EU locations |

After creating the VPS:
1. Point your domain's A record to the VPS IP
2. SSH in: `ssh root@<ip>`
3. Create a non-root user:
   ```bash
   adduser hotelai
   usermod -aG sudo hotelai
   su - hotelai
   ```

---

## 4. Application deployment

### Step 1 — Server installation (run once per server)

```bash
# Clone the project
git clone <your-repo-url> /opt/hotel-ai
cd /opt/hotel-ai

# Install all server dependencies (requires sudo)
sudo ./install.sh
```

This installs: Python venv + packages · systemd service (enabled, not yet started) · Nginx · firewall · Ollama + Mistral.

At the end of `install.sh` you will see:
```
  ✅  Server ready.  Next step:  ./new_hotel.sh
```

### Step 2 — Hotel configuration (run once per client)

```bash
# No sudo needed
./new_hotel.sh
```

The wizard asks for hotel details and Meta credentials, then:
- Writes `.env` with all settings and an auto-generated `FLASK_SECRET_KEY`
- Writes `data/reglamento.json` with hotel info + 17 AI policy entries
- Offers to load demo data (12 guests, conversations, alerts)
- Offers to start the agent immediately

After Step 2, the dashboard is live:
```bash
sudo systemctl status hotel-ai
curl http://localhost:5000/health
# → {"status": "ok", "simulation": false, "scheduler": true}
```

---

## 5. SSL certificate

Meta **requires HTTPS** for the webhook URL. Get a free certificate with Let's Encrypt:

```bash
# Replace with your actual domain
sudo certbot --nginx -d ai.hotelname.com
```

Certbot auto-renews every 90 days via a systemd timer that is installed automatically. Verify renewal works:

```bash
sudo certbot renew --dry-run
```

After running certbot, test HTTPS:
```bash
curl https://ai.hotelname.com/health
# Expected: {"scheduler": true, "simulation": false, "status": "ok"}
```

---

## 6. Webhook registration

Now that the server is live with HTTPS, register the webhook in Meta.

1. **Meta Developer Console → Your App → WhatsApp → Configuration**
2. Under **Webhook**, click **Edit**:
   - **Callback URL:** `https://ai.hotelname.com/webhook/whatsapp`
   - **Verify Token:** same value as `META_WEBHOOK_VERIFY_TOKEN` in `.env`
3. Click **"Verify and Save"** — Meta calls your server and you should see in logs:
   ```
   [Webhook] Verification successful.
   ```
4. Under **Webhook fields**, enable: **`messages`**

Verify the webhook is working end-to-end by sending a WhatsApp message to the hotel number and checking the dashboard Live Chat tab.

---

## 7. Adding real reservations

The system reads reservations from the local SQLite database (`data/hotel.db`). Three options:

### Option A — Manual entry via dashboard (built-in, ready to use)

Use the Reservations section of the dashboard. Suitable for small properties with low volume.

### Option B — CSV import script

Export a CSV from any PMS and import it:

```bash
# Format: name, email, phone, room_number, checkin_at, checkout_at, entry_code, room_code
# Example row: "Maria Schmidt,maria@example.com,+49151234,501,2024-06-15 14:00:00,2024-06-18 11:00:00,1247,8832"

python3 import_csv.py reservations.csv
```

> `import_csv.py` is not included — request it if needed.

### Option C — PMS API integration (most professional)

If the hotel uses a PMS with an API (Cloudbeds, Little Hotelier, Opera, Mews, etc.), a sync script can pull new/updated reservations automatically every hour. This requires knowing the PMS name and API credentials.

Common PMS APIs:
| PMS | API docs |
|---|---|
| Cloudbeds | developers.cloudbeds.com |
| Little Hotelier | help.littlehotelier.com/api |
| Mews | mews.com/developers |
| Opera Cloud | docs.oracle.com/hospitality |

---

## 8. Go-live checklist

Run through this before the first real guest receives a message:

**Meta / WhatsApp**
- [ ] Business verification approved
- [ ] Real hotel phone number added and verified
- [ ] Permanent access token in `.env` (not the 24h temporary one)
- [ ] Webhook verified and `messages` field subscribed
- [ ] Sent a test message to your own number and received an AI reply

**Server**
- [ ] `curl https://yourdomain.com/health` returns `"status": "ok"`
- [ ] `simulation: false` in health response (confirms credentials are loaded)
- [ ] SSL certificate active (`https://` works)
- [ ] systemd service enabled: `sudo systemctl is-enabled hotel-ai`
- [ ] Log rotation configured (installed automatically by `install.sh`)

**Content**
- [ ] `data/reglamento.json` updated with this hotel's actual policies
- [ ] Check-in message template reviewed (in `database.py → _build_checkin_message`)
- [ ] Demo seed data cleared: `python3 -c "from database import get_db; conn=get_db(); conn.execute('DELETE FROM customers WHERE email LIKE \"%demo%\"'); conn.commit()"`
- [ ] Real reservations loaded

**Staff**
- [ ] Reception staff shown how to use the dashboard
- [ ] Staff know to check **Alerts** tab for human takeover notifications
- [ ] Emergency contact number in `reglamento.json` is correct

---

## 9. Operations runbook

### Daily operations

| Task | How |
|---|---|
| View live logs | `sudo journalctl -u hotel-ai -f` |
| Check system status | `curl https://yourdomain.com/health` |
| Resolve alert | Dashboard → Alerts tab → "Resolve" button |
| Manually trigger scheduler | Dashboard → "Run Scheduler" button |

### Restart / update

```bash
# Restart after .env changes
sudo systemctl restart hotel-ai

# Update code and restart
cd /opt/hotel-ai
git pull
sudo systemctl restart hotel-ai
```

### Backup the database

```bash
# Manual backup
cp data/hotel.db data/hotel_$(date +%Y%m%d).db

# Automated daily backup (add to crontab)
0 3 * * * cp /opt/hotel-ai/data/hotel.db /opt/hotel-ai/data/backups/hotel_$(date +\%Y\%m\%d).db
```

### Update the hotel knowledge base

Edit `data/reglamento.json` — add, edit or remove policies. No restart required; the agent reloads the file on the next server restart (cached in memory per process).

To force a reload without restarting:
```bash
sudo systemctl reload hotel-ai   # sends SIGHUP, Gunicorn reloads workers
```

### Monitoring (optional)

For production peace of mind, set up a simple uptime monitor:
- [UptimeRobot](https://uptimerobot.com) — free, monitors `https://yourdomain.com/health` every 5 minutes and emails on downtime

---

## 10. Deploying for a new hotel

The codebase is 100% hotel-agnostic. All hotel-specific data lives in `data/reglamento.json` and `.env` — no code changes needed between clients.

**On a fresh server (new VPS):**
```bash
git clone <your-repo> /opt/hotel-ai
cd /opt/hotel-ai
sudo ./install.sh     # Step 1 — server deps (once)
./new_hotel.sh        # Step 2 — hotel config (~5 min)
```

**On an existing server (reconfigure for a different hotel):**
```bash
./new_hotel.sh        # overwrites .env + reglamento.json
sudo systemctl restart hotel-ai
```

`new_hotel.sh` asks for and configures:

| What | Where it goes |
|---|---|
| Hotel name, address, phone, WiFi | `data/reglamento.json` → `hotel` section |
| Check-in time, maps URL, elevator info, eco-tax | `data/reglamento.json` → `checkin` section |
| 17 AI policy answers | `data/reglamento.json` → `policies` array |
| Meta credentials, secret key, port | `.env` |
| Domain (if provided) | Nginx `server_name` |

**What stays the same across all clients:**
Flask app · agent pipeline · scheduler · dashboard UI · systemd config · install script · all Python code.

Template for the knowledge base: `data/reglamento.example.json`

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `simulation: true` in `/health` | `META_PHONE_NUMBER_ID` not set or wrong | Check `.env`, restart service |
| Webhook verification fails | Token mismatch or server not reachable | Confirm `META_WEBHOOK_VERIFY_TOKEN` matches Meta console |
| No messages sent by scheduler | Reservations not in DB, or `checkin_at` format wrong | Check DB: `sqlite3 data/hotel.db "SELECT * FROM reservations"` |
| AI always falls back to human | `reglamento.json` not found or keywords don't match | Check file path, test with `python3 agent.py` |
| 502 Bad Gateway from Nginx | Gunicorn not running | `sudo systemctl status hotel-ai` → `sudo systemctl start hotel-ai` |
| SSL certificate expired | Auto-renewal failed | `sudo certbot renew` → `sudo systemctl reload nginx` |
