# Hardware Setup Guide — Key Card Cabinet

Everything you need to go from zero to a fully automated card dispensing system.

---

## Overview

```
┌──────────────────────────────────────────────────────────┐
│                    CABINET (lobby)                        │
│                                                           │
│  ┌───┐ ┌───┐ ┌───┐ ┌───┐ ┌───┐   ← compartments        │
│  │101│ │102│ │103│ │104│ │105│      with solenoid locks  │
│  └───┘ └───┘ └───┘ └───┘ └───┘                           │
│                                                           │
│  ┌─────────────────┐   ┌──────────┐                      │
│  │  Raspberry Pi 4 │   │ 12V PSU  │                      │
│  │  + relay board  │   │  10A     │                      │
│  └─────────────────┘   └──────────┘                      │
│                                                           │
│  [QR scanner]  [Touch screen]  [Return slot + RFID]      │
└──────────────────────────────────────────────────────────┘
         │ WiFi / Ethernet
         ▼
┌──────────────────┐
│   Main agent     │  (hotel server or laptop)
│   Flask :5000    │
└──────────────────┘
```

---

## Shopping list

| # | Component | Model / search term | Where | Price est. |
|---|---|---|---|---|
| 1 | Raspberry Pi 4 (2GB) | Raspberry Pi 4 Model B 2GB | raspberrypi.com / Amazon | €45 |
| 2 | MicroSD 32GB class 10 | SanDisk 32GB microSD | Amazon | €8 |
| 3 | Touch screen 7" | Official Raspberry Pi 7" Touchscreen | Amazon | €55 |
| 4 | 16-channel relay board | "16 channel relay board 5V" | Amazon / AliExpress | €12 |
| 5 | 8-channel relay board | "8 channel relay board 5V" | Amazon / AliExpress | €8 |
| 6 | Solenoid locks 12V (×20) | "solenoid lock 12V 60x30mm" | Amazon / AliExpress | €5 × 20 = €100 |
| 7 | 12V 10A power supply | "12V 10A power supply DIN rail" | Amazon | €20 |
| 8 | 5V 3A power supply (RPi) | "Raspberry Pi 4 official power supply" | Amazon | €10 |
| 9 | RFID reader RC522 | "RFID RC522 SPI" | Amazon | €8 |
| 10 | USB QR code scanner | "NETUM NT-1228BL USB barcode scanner" | Amazon | €25 |
| 11 | Jumper wires F-F 40cm | "dupont jumper wire female female" | Amazon | €5 |
| 12 | Cabinet enclosure | Carpintero local — madera DM 18mm | Local | €100–150 |
| | **Total** | | | **~€396–446** |

---

## Wiring diagram

### Power circuit (12V)
```
12V PSU (+) ──────────────────────────────────────────┐
                                                       │
             ┌─────────────────────────────────────────┤
             │         │         │         │           │
           Relay1    Relay2    Relay3  ... Relay20      │
           NO pin    NO pin    NO pin      NO pin       │
             │         │         │                     │
          Solenoid  Solenoid  Solenoid    ...           │
          Lock 101  Lock 102  Lock 103                  │
             │         │         │                     │
12V PSU (-) ──────────────────────────────────────────┘
```
Each relay acts as a switch: when the RPi activates a relay,
the 12V circuit closes → solenoid pulls the latch → door opens.

### RPi GPIO → Relay board
```
RPi GPIO (BCM)   →   Relay IN pin
─────────────────────────────────
GPIO17           →   IN1  (room 101)
GPIO18           →   IN2  (room 102)
GPIO27           →   IN3  (room 103)
GPIO22           →   IN4  (room 104)
GPIO23           →   IN5  (room 105)
GPIO24           →   IN6  (room 106)
GPIO25           →   IN7  (room 107)
GPIO4            →   IN8  (room 108)
GPIO5            →   IN9  (room 109)
GPIO6            →   IN10 (room 110)
GPIO13           →   IN11 (room 201)
GPIO19           →   IN12 (room 202)
GPIO26           →   IN13 (room 203)
GPIO16           →   IN14 (room 204)
GPIO20           →   IN15 (room 205)
GPIO21           →   IN16 (room 206)
GPIO12           →   IN17 (room 207)
GPIO7            →   IN18 (room 208)
GPIO8            →   IN19 (room 209)
GPIO11           →   IN20 (room 210)

RPi GND          →   GND (relay board)
RPi 5V           →   VCC (relay board)
```

### RFID RC522 → RPi SPI
```
RC522 pin   →   RPi pin (BCM)
──────────────────────────────
SDA         →   GPIO8  (CE0)
SCK         →   GPIO11 (SCLK)
MOSI        →   GPIO10
MISO        →   GPIO9
GND         →   GND
RST         →   GPIO25   ← share with relay IN25 not used, or use GPIO25
3.3V        →   3.3V
```
> Note: RC522 runs on 3.3V — do NOT connect to 5V.

---

## Raspberry Pi setup

### 1. Install Raspberry Pi OS Lite (64-bit)
Use Raspberry Pi Imager. Configure:
- Hostname: `hotel-cabinet`
- SSH: enabled
- WiFi: your hotel network
- User: `pi` / your password

### 2. Enable SPI (for RFID)
```bash
sudo raspi-config
# Interface Options → SPI → Yes
sudo reboot
```

### 3. Install Python dependencies
```bash
sudo apt update && sudo apt install -y python3-pip python3-venv git
python3 -m venv ~/cabinet-env
source ~/cabinet-env/bin/activate
pip install flask mfrc522 RPi.GPIO requests
```

### 4. Copy cabinet_server.py to the RPi
```bash
# From your main machine:
scp hardware/cabinet_server.py pi@hotel-cabinet.local:~/
```

### 5. Edit ROOM_TO_RELAY mapping
Open `cabinet_server.py` and edit the `ROOM_TO_RELAY` dict to match
your actual room numbers and which relay they connect to.

### 6. Set environment variables
```bash
# On the RPi, create ~/cabinet.env:
echo "AGENT_URL=http://192.168.1.100:5000" > ~/cabinet.env
echo "CABINET_PORT=8765" >> ~/cabinet.env
```

### 7. Run as a systemd service
```bash
sudo tee /etc/systemd/system/hotel-cabinet.service <<EOF
[Unit]
Description=Hotel AI Cabinet Server
After=network.target

[Service]
User=pi
WorkingDirectory=/home/pi
EnvironmentFile=/home/pi/cabinet.env
ExecStart=/home/pi/cabinet-env/bin/python3 /home/pi/cabinet_server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable hotel-cabinet
sudo systemctl start hotel-cabinet
```

### 8. Register cards in the system
For each physical RFID card, you need to tell the system which room it belongs to.
Do this once during setup:

```bash
# Find each card's UID (tap card to reader and read the log):
sudo journalctl -u hotel-cabinet -f

# Then register via the agent API:
curl -X POST http://localhost:5000/api/cabinet/register-card \
  -H "Content-Type: application/json" \
  -d '{"card_uid": "123456789", "room_number": "101"}'
```

Repeat for each card (one card per room).

### 9. Add CABINET_URL to main agent .env
```bash
# On the main agent server, add to .env:
CABINET_URL=http://192.168.1.XXX:8765
```
Replace XXX with the RPi's IP address on your local network.
Find it with: `hostname -I` on the RPi.

---

## Testing without hardware (demo mode)

Use the tester instead of the real RPi:

```bash
# Terminal 1 — start the main agent (if not already running)
python3 app.py

# Terminal 2 — start the cabinet tester
python3 hardware/cabinet_tester.py

# Open browser: http://localhost:8765
```

Add room slots, click "Open" to simulate dispensing, click "Return card"
to simulate checkout. Watch the main agent dashboard update in real time.

---

## Full flow test checklist

- [ ] Tester or RPi reachable at `CABINET_URL`
- [ ] `GET /api/cabinet/status` returns `{"online": true, ...}`
- [ ] `POST /api/cabinet/open/101` opens compartment
- [ ] Card registered in DB (`/api/cabinet/register-card`)
- [ ] Simulated card return triggers checkout in reservations table
- [ ] Cleaning WhatsApp sent (if `cleaning_phone` set in reglamento.json)
- [ ] Daily PIN appears in pre-checkin message
- [ ] PIN changes automatically at midnight

---

## Production network topology

```
Internet
   │
   ▼
Router (hotel WiFi)
   │
   ├── Main server (NUC / VPS)  192.168.1.100
   │   └── Agent Flask :5000
   │   └── Nginx :443
   │
   └── Cabinet RPi              192.168.1.50
       └── cabinet_server.py :8765
```

The cabinet communicates only on the **local network** — it never
exposes the RFID reader or relay control to the internet.
Only the main agent is publicly accessible (via Nginx + SSL).

---

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Relay activates but solenoid doesn't open | 12V not reaching solenoid | Check wiring continuity with multimeter |
| RFID reader not detecting cards | SPI not enabled | Run `sudo raspi-config` → enable SPI |
| Cabinet server not reachable from agent | Different subnet or firewall | `ping cabinet-ip` from agent server |
| Card UID not recognized | Card not registered | Run `/api/cabinet/register-card` |
| Agent sends duplicate cleaning messages | RFID reader reads same card twice | `last_uid` debounce in cabinet_server.py handles this |
