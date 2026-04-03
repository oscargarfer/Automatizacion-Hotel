"""
cabinet_tester.py — Photorealistic cabinet simulator with spring physics & full demo sequence.
Design: Dark HUD/FUI · Navy/Cyan/Gold · Inter + JetBrains Mono · Spring-based animations
"""

import os, threading, time
import requests
from flask import Flask, jsonify, render_template_string

AGENT_URL = os.getenv("AGENT_URL", "http://localhost:5000")
PORT      = int(os.getenv("CABINET_PORT", "8765"))

app   = Flask(__name__)
_state: dict[str, dict] = {}

def _slot(room):
    if room not in _state:
        _state[room] = {"status": "closed", "card_uid": f"DEMO-{room}-UID"}
    return _state[room]

@app.route("/agent-health")
def agent_health():
    try:
        r = requests.get(f"{AGENT_URL}/health", timeout=3)
        return jsonify({"ok": r.status_code == 200})
    except:
        return jsonify({"ok": False})

@app.route("/agent-reservations")
def agent_reservations():
    try:
        r = requests.get(f"{AGENT_URL}/api/reservations", timeout=3)
        return jsonify(r.json())
    except:
        return jsonify([])

@app.route("/agent-pin")
def agent_pin():
    try:
        r = requests.get(f"{AGENT_URL}/api/building-pin", timeout=3)
        return jsonify(r.json())
    except:
        return jsonify({"pin": "------"})

@app.route("/add-room/<room>", methods=["POST"])
def add_room(room):
    slot = _slot(room)
    try:
        requests.post(f"{AGENT_URL}/api/cabinet/register-card",
                      json={"card_uid": slot["card_uid"], "room_number": room}, timeout=3)
    except: pass
    return jsonify({"ok": True, "room": room, "card_uid": slot["card_uid"]})

@app.route("/demo-open/<room>", methods=["POST"])
def demo_open(room):
    slot = _slot(room)
    agent_ok = False
    try:
        r = requests.post(f"{AGENT_URL}/api/cabinet/open/{room}", timeout=3)
        agent_ok = r.status_code == 200
    except: pass
    slot["status"] = "open"
    def _close():
        time.sleep(14)
        if _state.get(room, {}).get("status") == "open":
            _state[room]["status"] = "closed"
    threading.Thread(target=_close, daemon=True).start()
    return jsonify({"ok": True, "room": room, "agent_dispensed": agent_ok})

@app.route("/simulate-return/<room>", methods=["POST"])
def simulate_return(room):
    slot     = _slot(room)
    card_uid = slot["card_uid"]
    slot["status"] = "closed"
    try:
        r = requests.post(f"{AGENT_URL}/api/cabinet/return",
                          json={"card_uid": card_uid}, timeout=5)
        d = r.json()
        return jsonify({"ok": r.status_code == 200 and d.get("ok", False), "card_uid": card_uid, "agent": d})
    except Exception as e:
        return jsonify({"ok": False, "card_uid": card_uid, "error": str(e)})

@app.route("/status")
def status():
    return jsonify({"hardware": False, "simulation": True,
                    "compartments": {r: s["status"] for r, s in _state.items()}})

@app.route("/open/<room>", methods=["POST"])
def open_compartment(room):
    slot = _slot(room)
    slot["status"] = "open"
    def _close():
        time.sleep(14)
        if _state.get(room, {}).get("status") == "open":
            _state[room]["status"] = "closed"
    threading.Thread(target=_close, daemon=True).start()
    return jsonify({"ok": True, "room": room})

# ─────────────────────────────────────────────────────────────────────────────
_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Hotel AI — Cabinet</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
/* ══ Tokens ══════════════════════════════════════════════════════════════════ */
:root{
  --bg:#04080f; --s0:#070c18; --s1:#0a1020; --s2:#0d1528;
  --cab:#080e1c; --cab2:#0c1426;
  --bd:#162238; --bd2:#1e3050; --bd3:#2a4070;
  --cyan:#00c8ff; --cyang:#00c8ff18; --cyanglo:#00c8ff44;
  --gold:#c9a84c; --goldg:#c9a84c18;
  --grn:#00e676;  --grng:#00e67618;
  --red:#ff4455;  --redg:#ff445518;
  --org:#f97316;
  --t1:#dde8f5; --t2:#6a8caa; --t3:#2a4060;
  --r:12px; --tr:200ms ease;
}
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
html{font-size:14px}
body{background:var(--bg);color:var(--t1);font-family:'Inter',system-ui,sans-serif;min-height:100vh;overflow-x:hidden}

/* grid bg */
body::before{content:'';position:fixed;inset:0;
  background-image:linear-gradient(rgba(0,200,255,.018) 1px,transparent 1px),
                   linear-gradient(90deg,rgba(0,200,255,.018) 1px,transparent 1px);
  background-size:48px 48px;pointer-events:none;z-index:0}

/* ══ Scrollbar ══ */
::-webkit-scrollbar{width:3px}::-webkit-scrollbar-track{background:var(--s0)}
::-webkit-scrollbar-thumb{background:var(--bd3);border-radius:2px}

/* ══ Layout ══ */
.layout{display:grid;grid-template-rows:52px 1fr;min-height:100vh;position:relative;z-index:1}
.body{display:grid;grid-template-columns:460px 1fr;gap:18px;padding:18px;align-items:start}

/* ══ Topbar ══ */
.topbar{display:flex;align-items:center;justify-content:space-between;padding:0 22px;
  border-bottom:1px solid var(--bd);background:rgba(4,8,15,.92);backdrop-filter:blur(24px);
  position:sticky;top:0;z-index:200}
.brand{display:flex;align-items:center;gap:10px}
.brand-mark{width:30px;height:30px;border-radius:8px;
  background:linear-gradient(135deg,#002fa0,#00c8ff);
  display:flex;align-items:center;justify-content:center;flex-shrink:0}
.brand-name{font-size:13px;font-weight:700;letter-spacing:-.2px}
.brand-sub{font-size:10px;color:var(--t2);margin-top:1px}
.topbar-right{display:flex;align-items:center;gap:8px}

/* ══ Pill ══ */
.pill{display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:20px;
  font-size:11px;font-weight:600;border:1px solid var(--bd);background:var(--s1);color:var(--t2);transition:all .3s}
.pill .dot{width:6px;height:6px;border-radius:50%;background:currentColor}
.pill.on{border-color:#00e67640;background:var(--grng);color:var(--grn)}
.pill.on .dot{box-shadow:0 0 6px var(--grn);animation:blink 2s infinite}
.pill.off{border-color:var(--redg);background:var(--redg);color:var(--red)}
@keyframes blink{0%,100%{opacity:1}50%{opacity:.3}}

/* ══ Buttons ══ */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;
  padding:9px 18px;border-radius:9px;font-size:12px;font-weight:600;
  border:none;cursor:pointer;transition:all var(--tr);font-family:'Inter',sans-serif;outline:none}
.btn:focus-visible{outline:2px solid var(--cyan);outline-offset:2px}
.btn:disabled{opacity:.3;cursor:not-allowed;transform:none!important;box-shadow:none!important}
.btn svg{width:13px;height:13px;flex-shrink:0}
.btn-pri{background:linear-gradient(135deg,#00309a,#0050cc);border:1px solid #0050cc30;color:#fff;box-shadow:0 4px 14px #0050cc25}
.btn-pri:not(:disabled):hover{background:linear-gradient(135deg,#0050cc,#1a6aff);transform:translateY(-1px);box-shadow:0 6px 20px #0050cc45}
.btn-ret{background:linear-gradient(135deg,#a03000,#cc4800);border:1px solid #cc480030;color:#fff;box-shadow:0 4px 14px #cc480025}
.btn-ret:not(:disabled):hover{background:linear-gradient(135deg,#cc4800,#f97316);transform:translateY(-1px);box-shadow:0 6px 20px #cc480045}
.btn-demo{background:linear-gradient(135deg,#006040,#00a060);border:1px solid #00a06030;color:#fff;box-shadow:0 4px 14px #00a06025;width:100%;padding:12px}
.btn-demo:not(:disabled):hover{background:linear-gradient(135deg,#00a060,#00c878);transform:translateY(-1px);box-shadow:0 6px 20px #00a06045}
.btn-sm{padding:7px 14px;font-size:11px;border-radius:8px}
.btn-ghost{background:transparent;border:1px solid var(--bd);color:var(--t2)}
.btn-ghost:not(:disabled):hover{border-color:var(--bd3);color:var(--t1)}
.btn-dash{background:linear-gradient(135deg,#00309a,#0050cc);border:1px solid #0050cc30;color:#fff;padding:6px 14px;border-radius:8px;font-size:11px;font-weight:600;text-decoration:none;display:inline-flex;align-items:center;gap:5px;transition:all var(--tr)}
.btn-dash:hover{background:linear-gradient(135deg,#0050cc,#1a6aff);transform:translateY(-1px)}

/* ══ Glass ══ */
.glass{background:rgba(10,16,32,.65);backdrop-filter:blur(20px);
  border:1px solid var(--bd);border-radius:var(--r);padding:18px}
.glass-hi{border-color:var(--bd2)}

/* ══════════════════════════════════════════════════════════════════════════════
   CABINET
══════════════════════════════════════════════════════════════════════════════ */
.cab-wrap{position:sticky;top:70px}

.cabinet{
  background:linear-gradient(160deg,#0b1428 0%,#070d1a 60%,#050a14 100%);
  border:1px solid var(--bd2);border-radius:20px;padding:20px;
  box-shadow:
    0 0 0 1px rgba(255,255,255,.03),
    0 40px 80px rgba(0,0,0,.85),
    inset 0 1px 0 rgba(255,255,255,.05),
    0 0 80px rgba(0,200,255,.03);
  position:relative;
}
/* Corner screws */
.screw{position:absolute;width:10px;height:10px;border-radius:50%;
  background:radial-gradient(circle at 35% 35%,#1e3050,#080f1e);
  border:1px solid #1e3050;box-shadow:inset 0 1px 0 rgba(255,255,255,.04)}
.screw-tl{top:10px;left:10px}.screw-tr{top:10px;right:10px}
.screw-bl{bottom:10px;left:10px}.screw-br{bottom:10px;right:10px}

/* ── Display panel ── */
.cab-display{
  background:linear-gradient(135deg,#04080f,#07101e);
  border:1px solid var(--bd);border-radius:12px;padding:14px 18px;
  margin-bottom:16px;position:relative;overflow:hidden;
}
/* Scan lines */
.cab-display::before{content:'';position:absolute;inset:0;pointer-events:none;
  background:repeating-linear-gradient(0deg,transparent,transparent 2px,rgba(0,0,0,.08) 2px,rgba(0,0,0,.08) 4px);
  z-index:1}
.cab-display::after{content:'';position:absolute;top:-50%;left:0;right:0;height:30%;pointer-events:none;
  background:linear-gradient(to bottom,transparent,rgba(255,255,255,.015),transparent);
  animation:scan 4s linear infinite;z-index:2}
@keyframes scan{0%{top:-50%}100%{top:150%}}

.disp-top{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;position:relative;z-index:3}
.disp-brand{font-size:10px;font-weight:700;letter-spacing:3px;text-transform:uppercase;color:var(--t3)}
.disp-status{display:flex;align-items:center;gap:6px}
.disp-led{width:7px;height:7px;border-radius:50%}
.disp-led.g{background:var(--grn);box-shadow:0 0 8px var(--grn);animation:blink 2s infinite}
.disp-led.y{background:var(--gold);box-shadow:0 0 8px var(--gold);animation:blink 3s infinite}
.disp-led.r{background:var(--red);box-shadow:0 0 6px var(--red)}

.disp-msg{font-family:'JetBrains Mono',monospace;font-size:11px;color:var(--grn);
  min-height:16px;position:relative;z-index:3;letter-spacing:.3px}
.disp-msg .cursor{display:inline-block;width:6px;height:12px;background:var(--grn);
  vertical-align:middle;margin-left:2px;animation:cur .8s step-end infinite}
@keyframes cur{0%,100%{opacity:1}50%{opacity:0}}

.disp-bottom{display:flex;align-items:center;justify-content:space-between;margin-top:10px;position:relative;z-index:3}
.pin-block{}
.pin-lbl{font-size:8px;letter-spacing:2px;text-transform:uppercase;color:var(--t3);margin-bottom:2px}
.pin-val{font-family:'JetBrains Mono',monospace;font-size:22px;font-weight:700;
  color:var(--gold);letter-spacing:7px;text-shadow:0 0 14px var(--gold),0 0 28px #c9a84c33}
.disp-time{font-family:'JetBrains Mono',monospace;font-size:10px;color:var(--t3)}

/* ── LED bar ── */
.led-bar{display:flex;align-items:center;gap:14px;margin-bottom:14px;padding:0 2px}
.led-item{display:flex;align-items:center;gap:5px;font-size:9px;letter-spacing:1px;text-transform:uppercase;color:var(--t3)}
.led-dot{width:7px;height:7px;border-radius:50%;transition:all .4s}
.led-sys{background:var(--grn);box-shadow:0 0 7px var(--grn);animation:blink 2.5s infinite}
.led-rfid{background:var(--gold);box-shadow:0 0 7px var(--gold);animation:blink 4s infinite}
.led-slot-on{background:var(--cyan);box-shadow:0 0 10px var(--cyan),0 0 20px var(--cyanglo)}
.led-off{background:var(--bd)}
.led-bar-right{margin-left:auto;font-family:'JetBrains Mono',monospace;font-size:9px;color:var(--t3)}

/* ══ Slot grid ══ */
.slot-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px}
.no-slots{grid-column:span 3;text-align:center;padding:36px 0;color:var(--t3);font-size:12px;line-height:1.8}

/* ══ Slot ══ */
.slot{position:relative;height:100px;border-radius:10px;cursor:pointer;
  transition:outline .15s}
.slot:focus-visible{outline:2px solid var(--cyan);outline-offset:3px}

/* Interior */
.slot-in{position:absolute;inset:0;border-radius:10px;
  background:linear-gradient(145deg,#04080f,#060b16);
  border:1px solid #0a1525;
  display:flex;align-items:center;justify-content:center;
  overflow:hidden;transition:box-shadow .5s}
.slot-in.lit{
  box-shadow:inset 0 0 30px rgba(0,200,255,.12),0 0 20px rgba(0,200,255,.06);
  animation:breath 2.5s ease infinite}
@keyframes breath{0%,100%{box-shadow:inset 0 0 20px rgba(0,200,255,.08),0 0 14px rgba(0,200,255,.04)}
  50%{box-shadow:inset 0 0 40px rgba(0,200,255,.18),0 0 24px rgba(0,200,255,.1)}}
.slot-in.empty-g{opacity:.15}

/* Key card */
.key-card{
  width:72px;height:46px;
  background:linear-gradient(130deg,#002fa0 0%,#1a56db 40%,#5b21b6 75%,#7c3aed 100%);
  border-radius:6px;position:relative;overflow:hidden;
  box-shadow:0 6px 20px rgba(0,0,0,.7),0 0 0 1px rgba(255,255,255,.09);
  display:flex;align-items:center;padding:9px;
  transform:translateY(0);
  transition:transform .3s ease;
}
.key-card::before{content:'';position:absolute;top:0;left:0;right:0;height:48%;
  background:linear-gradient(to bottom,rgba(255,255,255,.13),transparent);border-radius:6px 6px 0 0}
.key-card::after{content:'';position:absolute;bottom:0;left:0;right:0;height:1px;
  background:rgba(255,255,255,.06)}
.card-chip{width:17px;height:13px;border-radius:3px;flex-shrink:0;
  background:linear-gradient(135deg,#7a4a08,#f0b020,#8a5510,#f0c030,#7a4a08);
  box-shadow:inset 0 0 0 1px rgba(0,0,0,.25)}
.card-data{position:absolute;right:7px;top:50%;transform:translateY(-50%)}
.card-line{width:24px;height:2px;border-radius:1px;background:rgba(255,255,255,.1);margin-bottom:3px}
.card-line:last-child{width:16px;margin-bottom:0}
.card-room-num{position:absolute;bottom:4px;right:7px;
  font-family:'JetBrains Mono',monospace;font-size:7px;font-weight:600;
  color:rgba(255,255,255,.5);letter-spacing:1px}
/* Holographic sheen */
.card-holo{position:absolute;top:0;left:-100%;width:60%;height:100%;
  background:linear-gradient(90deg,transparent,rgba(255,255,255,.07),transparent);
  animation:holo 4s ease-in-out infinite}
@keyframes holo{0%,70%{left:-100%}100%{left:200%}}

/* Card eject state */
.card-ejected{transform:translateY(-10px)!important;
  box-shadow:0 14px 30px rgba(0,0,0,.8),0 0 20px rgba(0,200,255,.2),0 0 0 1px rgba(0,200,255,.15)!important}

/* Door */
.slot-door{
  position:absolute;inset:0;border-radius:10px;
  background:linear-gradient(155deg,#1e2e48 0%,#162038 55%,#0f1628 100%);
  border:1px solid #243550;
  transform-origin:left center;
  will-change:transform;
  z-index:2;
  display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;
  overflow:hidden;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.06),inset 0 -1px 0 rgba(0,0,0,.4),2px 0 10px rgba(0,0,0,.5);
}
.slot-door::before{content:'';position:absolute;inset:0;border-radius:10px;
  background:linear-gradient(135deg,rgba(255,255,255,.05) 0%,transparent 50%);pointer-events:none}
/* Handle */
.slot-door::after{content:'';position:absolute;right:8px;top:50%;transform:translateY(-50%);
  width:3px;height:24px;
  background:linear-gradient(to right,#080f1e,#243550,#080f1e);border-radius:2px;
  box-shadow:inset 0 0 4px rgba(0,0,0,.5)}
/* LED */
.door-led{position:absolute;top:7px;left:8px;width:7px;height:7px;border-radius:50%;
  background:var(--red);box-shadow:0 0 5px var(--red);transition:all .5s}
.door-led.open{background:var(--cyan);box-shadow:0 0 8px var(--cyan),0 0 16px var(--cyanglo)}
.door-num{font-family:'JetBrains Mono',monospace;font-size:15px;font-weight:700;color:#5a7a9a;letter-spacing:1px}
.door-lbl{font-size:8px;font-weight:500;letter-spacing:2px;text-transform:uppercase;color:var(--t3)}

/* Selected */
.slot.sel .slot-door{border-color:var(--cyan);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.06),0 0 0 2px var(--cyanglo),0 0 20px var(--cyang)}

/* ══ Return slot ══ */
.return-slot{
  background:linear-gradient(135deg,#04080f,#070c18);
  border:1px dashed var(--bd2);border-radius:12px;
  height:62px;display:flex;align-items:center;justify-content:center;gap:14px;
  cursor:pointer;position:relative;overflow:hidden;transition:all .25s;
}
.return-slot:hover{border-color:var(--org);border-style:solid;background:#100a04}
.return-slot.rfid-active{border-color:var(--grn);border-style:solid;background:#040f09}
.return-slot:hover .rs-label{color:var(--org)}
.return-slot.rfid-active .rs-label{color:var(--grn)}
.rs-label{font-size:11px;font-weight:600;letter-spacing:2px;text-transform:uppercase;color:var(--t3);transition:color .25s}
.rs-sub{font-size:9px;color:var(--t3);letter-spacing:1px}

/* RFID SVG */
.rfid-svg{width:48px;height:48px;transition:opacity .3s}
.rfid-svg circle{fill:none;stroke:var(--bd3);stroke-width:1.5}
.rfid-svg .rfid-center{fill:var(--bd3)}
.rfid-svg.active circle{stroke:var(--grn)}
.rfid-svg.active .rfid-center{fill:var(--grn);filter:drop-shadow(0 0 4px var(--grn))}
.rfid-svg.hover-a circle{stroke:var(--org)}
.rfid-svg.hover-a .rfid-center{fill:var(--org)}
.return-slot:hover .rfid-svg circle{stroke:var(--org)}
.return-slot:hover .rfid-svg .rfid-center{fill:var(--org)}

/* Falling card animation */
.fall-card{
  position:absolute;width:44px;height:28px;
  background:linear-gradient(135deg,#002fa0,#5b21b6);border-radius:4px;
  top:-40px;left:50%;transform:translateX(-50%);
  opacity:0;transition:none;pointer-events:none;z-index:10;
  box-shadow:0 4px 12px rgba(0,0,0,.5)}
.fall-card.falling{animation:fall .55s cubic-bezier(.55,0,1,1) forwards}
.fall-card.landed{animation:land .3s ease forwards}
@keyframes fall{0%{top:-40px;opacity:1}100%{top:calc(50% - 14px);opacity:1}}
@keyframes land{0%{opacity:1;transform:translateX(-50%) scaleX(1)}50%{transform:translateX(-50%) scaleX(.9)}100%{opacity:0;transform:translateX(-50%) scaleX(1)}}

/* Cabinet footer */
.cab-foot{text-align:center;margin-top:14px;
  font-family:'JetBrains Mono',monospace;font-size:8px;
  color:var(--t3);letter-spacing:3px}

/* ══ Selection panel ══ */
.sel-panel{margin-top:12px;background:rgba(10,16,32,.7);backdrop-filter:blur(20px);
  border:1px solid var(--bd2);border-radius:var(--r);padding:16px;display:none}
.sel-panel.show{display:block}
.sel-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}
.sel-room-label{font-size:10px;color:var(--t2);letter-spacing:1px;text-transform:uppercase;margin-bottom:3px}
.sel-room-num{font-size:24px;font-weight:800;letter-spacing:-1px}
.sel-badge{font-size:10px;font-weight:700;letter-spacing:1px;text-transform:uppercase;
  padding:5px 12px;border-radius:7px;background:var(--s2);color:var(--t2);border:1px solid var(--bd);transition:all .3s}
.sel-badge.open{background:var(--cyang);color:var(--cyan);border-color:#00c8ff30}
.btn-row{display:grid;grid-template-columns:1fr 1fr;gap:8px}

/* ══ Right panel ══ */
.right{display:flex;flex-direction:column;gap:14px}

/* Steps */
.steps{display:flex;flex-direction:column;gap:10px}
.step{display:flex;gap:10px;align-items:flex-start}
.step-n{width:22px;height:22px;border-radius:7px;background:linear-gradient(135deg,#00309a,#0050cc);
  color:#fff;font-size:11px;font-weight:800;display:flex;align-items:center;justify-content:center;flex-shrink:0;margin-top:1px}
.step-t{font-size:12px;color:var(--t2);line-height:1.6}
.step-t strong{color:var(--t1);font-weight:600}

/* Input */
.input-row{display:flex;gap:8px}
.inp{flex:1;background:var(--s2);border:1px solid var(--bd);border-radius:9px;
  padding:9px 14px;font-size:12px;font-family:'Inter',sans-serif;color:var(--t1);outline:none;transition:border-color var(--tr)}
.inp:focus{border-color:var(--cyan);box-shadow:0 0 0 3px var(--cyang)}
.inp::placeholder{color:var(--t3)}
.btn-auto{width:100%;margin-top:8px;background:transparent;border:1px solid var(--bd);
  border-radius:9px;padding:8px;font-size:11px;font-weight:500;color:var(--t2);
  cursor:pointer;transition:all var(--tr);display:flex;align-items:center;justify-content:center;gap:5px;font-family:'Inter',sans-serif}
.btn-auto:hover{border-color:var(--bd3);color:var(--t1)}

/* Timeline */
.tl{display:flex;flex-direction:column;gap:0}
.tl-item{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--bd);position:relative}
.tl-item:last-child{border-bottom:none}
.tl-icon{width:28px;height:28px;border-radius:8px;display:flex;align-items:center;justify-content:center;flex-shrink:0;transition:all .4s}
.tl-icon svg{width:14px;height:14px}
.tl-icon.pending{background:var(--s2);color:var(--t3);border:1px solid var(--bd)}
.tl-icon.done{background:var(--grng);color:var(--grn);border:1px solid #00e67630}
.tl-icon.active{background:var(--cyang);color:var(--cyan);border:1px solid #00c8ff30;box-shadow:0 0 12px var(--cyang)}
.tl-content{flex:1;min-width:0}
.tl-title{font-size:12px;font-weight:600;color:var(--t1);margin-bottom:2px;transition:color .3s}
.tl-sub{font-size:10px;color:var(--t3)}
.tl-time{font-family:'JetBrains Mono',monospace;font-size:9px;color:var(--t3);flex-shrink:0;margin-top:2px}
.tl-item.pending .tl-title{color:var(--t3)}

/* Checkout card */
.checkout-ok{background:linear-gradient(135deg,rgba(0,230,118,.06),rgba(0,230,118,.02));
  border:1px solid rgba(0,230,118,.2);border-radius:var(--r);padding:16px;display:none}
.checkout-ok.show{display:block}
.co-title{font-size:13px;font-weight:700;color:var(--grn);margin-bottom:6px;display:flex;align-items:center;gap:7px}
.co-msg{font-size:11px;color:#00e67680;line-height:1.6;margin-bottom:10px}

/* Log */
.log-wrap{max-height:220px;overflow-y:auto;display:flex;flex-direction:column;gap:0}
.log-e{font-family:'JetBrains Mono',monospace;font-size:10px;padding:4px 0;
  border-bottom:1px solid var(--bd);line-height:1.5;display:flex;gap:8px}
.log-ts{color:var(--t3);flex-shrink:0}
.c-ok{color:var(--grn)}.c-err{color:var(--red)}.c-info{color:var(--cyan)}.c-warn{color:var(--org)}.c-dim{color:var(--t2)}

/* Section label */
.slbl{font-size:9px;font-weight:700;letter-spacing:2.5px;text-transform:uppercase;color:var(--t2);margin-bottom:12px}
</style>
</head>
<body>
<div class="layout">

<!-- ══ Topbar ══ -->
<header class="topbar">
  <div class="brand">
    <div class="brand-mark">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.5">
        <rect x="2" y="3" width="20" height="18" rx="3"/>
        <path d="M8 9h8M8 13h5M8 17h3"/>
      </svg>
    </div>
    <div><div class="brand-name">Hotel AI · Cabinet Control</div>
         <div class="brand-sub">Physical hardware simulator</div></div>
  </div>
  <div class="topbar-right">
    <div class="pill" id="agent-pill">
      <span class="dot"></span><span id="agent-txt">Connecting…</span>
    </div>
    <a href="{{ agent_url }}" target="_blank" class="btn-dash">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
        <rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>
        <rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>
      </svg>
      Dashboard
    </a>
  </div>
</header>

<!-- ══ Body ══ -->
<div class="body">

  <!-- ══ LEFT: Cabinet ══ -->
  <div class="cab-wrap">
    <div class="cabinet">
      <div class="screw screw-tl"></div><div class="screw screw-tr"></div>
      <div class="screw screw-bl"></div><div class="screw screw-br"></div>

      <!-- Display -->
      <div class="cab-display">
        <div class="disp-top">
          <div class="disp-brand">Hotel AI · Cabinet v1.0</div>
          <div class="disp-status">
            <div class="disp-led g"></div>
            <div class="disp-led y"></div>
            <div class="disp-led r" id="disp-led-r"></div>
          </div>
        </div>
        <div class="disp-msg" id="disp-msg">System ready<span class="cursor"></span></div>
        <div class="disp-bottom">
          <div class="pin-block">
            <div class="pin-lbl">Building PIN · Today</div>
            <div class="pin-val" id="pin-val">------</div>
          </div>
          <div class="disp-time" id="disp-time">--:--:--</div>
        </div>
      </div>

      <!-- LED bar -->
      <div class="led-bar">
        <div class="led-item"><span class="led-dot led-sys"></span>System</div>
        <div class="led-item"><span class="led-dot led-rfid"></span>RFID</div>
        <div class="led-item"><span class="led-dot led-off" id="led-open"></span><span id="led-open-lbl" style="color:var(--t3)">Open</span></div>
        <span class="led-bar-right" id="slot-count">0 slots</span>
      </div>

      <!-- Slot grid -->
      <div class="slot-grid" id="slot-grid">
        <div class="no-slots">No rooms configured<br><span style="font-size:10px;opacity:.5">Add rooms from the right panel</span></div>
      </div>

      <!-- Return slot -->
      <div class="return-slot" id="return-slot" onclick="insertCard()" tabindex="0" role="button" aria-label="Return key card">
        <div class="fall-card" id="fall-card"></div>
        <!-- RFID animation SVG -->
        <svg class="rfid-svg" id="rfid-svg" viewBox="0 0 60 60">
          <circle cx="30" cy="30" r="6">
            <animate attributeName="r" values="6;28" dur="2s" begin="0s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values=".9;0" dur="2s" begin="0s" repeatCount="indefinite"/>
          </circle>
          <circle cx="30" cy="30" r="6">
            <animate attributeName="r" values="6;28" dur="2s" begin=".65s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values=".9;0" dur="2s" begin=".65s" repeatCount="indefinite"/>
          </circle>
          <circle cx="30" cy="30" r="6">
            <animate attributeName="r" values="6;28" dur="2s" begin="1.3s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values=".9;0" dur="2s" begin="1.3s" repeatCount="indefinite"/>
          </circle>
          <circle class="rfid-center" cx="30" cy="30" r="4"/>
        </svg>
        <div style="text-align:center">
          <div class="rs-label">Insert card here</div>
          <div class="rs-sub">RFID reader · auto checkout</div>
        </div>
        <svg class="rfid-svg" style="transform:scaleX(-1)" viewBox="0 0 60 60">
          <circle cx="30" cy="30" r="6">
            <animate attributeName="r" values="6;28" dur="2s" begin=".3s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values=".9;0" dur="2s" begin=".3s" repeatCount="indefinite"/>
          </circle>
          <circle cx="30" cy="30" r="6">
            <animate attributeName="r" values="6;28" dur="2s" begin=".95s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values=".9;0" dur="2s" begin=".95s" repeatCount="indefinite"/>
          </circle>
          <circle class="rfid-center" cx="30" cy="30" r="4"/>
        </svg>
      </div>

      <div class="cab-foot">HOTEL-AI-CAB · RPI4 · GPIO-20CH · MFRC522-RFID · SN:DEMO-001</div>
    </div>

    <!-- Selection panel -->
    <div class="sel-panel" id="sel-panel">
      <div class="sel-head">
        <div>
          <div class="sel-room-label">Selected compartment</div>
          <div class="sel-room-num" id="sel-num">—</div>
        </div>
        <div class="sel-badge" id="sel-badge">LOCKED</div>
      </div>
      <div class="btn-row">
        <button class="btn btn-pri" id="btn-open" onclick="openSelected()" disabled>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <rect x="3" y="11" width="18" height="11" rx="2"/>
            <path d="M7 11V7a5 5 0 0 1 9.9-1"/>
          </svg>
          Open door
        </button>
        <button class="btn btn-ret" id="btn-ret" onclick="returnSelected()" disabled>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
            <polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-4.5"/>
          </svg>
          Return card
        </button>
      </div>
    </div>
  </div>

  <!-- ══ RIGHT: Controls ══ -->
  <div class="right">

    <!-- Auto demo -->
    <div class="glass glass-hi" style="text-align:center;padding:20px">
      <div class="slbl" style="margin-bottom:8px">Full automated demo</div>
      <p style="font-size:11px;color:var(--t2);margin-bottom:14px;line-height:1.6">
        Watch the complete check-in → stay → checkout sequence with realistic physics and step-by-step narration
      </p>
      <button class="btn btn-demo" id="btn-demo" onclick="runFullDemo()">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <polygon points="5 3 19 12 5 21 5 3"/>
        </svg>
        Run Full Demo Sequence
      </button>
      <div id="demo-progress" style="margin-top:10px;font-size:10px;color:var(--t2);display:none"></div>
    </div>

    <!-- Guest journey timeline -->
    <div class="glass">
      <div class="slbl">Guest journey</div>
      <div class="tl" id="timeline">
        <div class="tl-item pending" id="tl-0">
          <div class="tl-icon pending">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
          </div>
          <div class="tl-content">
            <div class="tl-title">Guest arriving</div>
            <div class="tl-sub">WhatsApp QR code sent</div>
          </div>
          <div class="tl-time" id="tl-0-t">—</div>
        </div>
        <div class="tl-item pending" id="tl-1">
          <div class="tl-icon pending">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/></svg>
          </div>
          <div class="tl-content">
            <div class="tl-title">Compartment opened</div>
            <div class="tl-sub">Door unlocked for guest</div>
          </div>
          <div class="tl-time" id="tl-1-t">—</div>
        </div>
        <div class="tl-item pending" id="tl-2">
          <div class="tl-icon pending">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
          </div>
          <div class="tl-content">
            <div class="tl-title">Card collected</div>
            <div class="tl-sub">Guest in room</div>
          </div>
          <div class="tl-time" id="tl-2-t">—</div>
        </div>
        <div class="tl-item pending" id="tl-3">
          <div class="tl-icon pending">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-4.5"/></svg>
          </div>
          <div class="tl-content">
            <div class="tl-title">Card returned</div>
            <div class="tl-sub">Auto checkout triggered</div>
          </div>
          <div class="tl-time" id="tl-3-t">—</div>
        </div>
        <div class="tl-item pending" id="tl-4">
          <div class="tl-icon pending">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
          </div>
          <div class="tl-content">
            <div class="tl-title">Checkout complete</div>
            <div class="tl-sub">Cleaning team notified</div>
          </div>
          <div class="tl-time" id="tl-4-t">—</div>
        </div>
      </div>
    </div>

    <!-- Manual controls -->
    <div class="glass">
      <div class="slbl">Manual controls</div>
      <div class="steps" style="margin-bottom:14px">
        <div class="step"><span class="step-n">1</span><span class="step-t"><strong>Auto-load</strong> rooms from active reservations or type a room number</span></div>
        <div class="step"><span class="step-n">2</span><span class="step-t">Click a <strong>compartment door</strong> on the cabinet to select it</span></div>
        <div class="step"><span class="step-n">3</span><span class="step-t"><strong>Open door</strong> → door swings open, card ejects. <strong>Return card</strong> → checkout</span></div>
      </div>
      <div class="input-row">
        <input class="inp" id="room-in" placeholder="Room number (e.g. 101)" onkeydown="if(event.key==='Enter') addRoom()"/>
        <button class="btn btn-pri btn-sm" onclick="addRoom()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          Add
        </button>
      </div>
      <button class="btn-auto" onclick="autoLoad()">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <polyline points="8 17 12 21 16 17"/><line x1="12" y1="12" x2="12" y2="21"/>
          <path d="M20.88 18.09A5 5 0 0 0 18 9h-1.26A8 8 0 1 0 3 16.29"/>
        </svg>
        Auto-load from active reservations
      </button>
    </div>

    <!-- Checkout result -->
    <div class="checkout-ok" id="checkout-ok">
      <div class="co-title">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="width:15px;height:15px">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
        </svg>
        Checkout complete
      </div>
      <div class="co-msg" id="co-msg"></div>
      <a href="{{ agent_url }}" target="_blank" class="btn-dash" style="font-size:11px">
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <polyline points="15 3 21 3 21 9"/><path d="M10 14 21 3"/>
          <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>
        </svg>
        View in Dashboard
      </a>
    </div>

    <!-- Log -->
    <div class="glass">
      <div class="slbl">System log</div>
      <div class="log-wrap" id="log"></div>
    </div>

  </div>
</div>
</div>

<script>
/* ══ Spring physics ══════════════════════════════════════════════════════════ */
class Spring {
  constructor({ k = 260, d = 22, m = 1 } = {}) {
    this.k = k; this.d = d; this.m = m;
    this.pos = 0; this.vel = 0; this._raf = null;
  }
  stop() { if (this._raf) { cancelAnimationFrame(this._raf); this._raf = null; } }
  to(target, onChange, onDone) {
    this.stop();
    let last = performance.now();
    const tick = (now) => {
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      const f = -this.k * (this.pos - target) - this.d * this.vel;
      this.vel += (f / this.m) * dt;
      this.pos += this.vel * dt;
      onChange(this.pos);
      if (Math.abs(this.pos - target) < 0.08 && Math.abs(this.vel) < 0.08) {
        this.pos = target; onChange(target); onDone?.();
      } else { this._raf = requestAnimationFrame(tick); }
    };
    this._raf = requestAnimationFrame(tick);
  }
}

/* ══ State ══════════════════════════════════════════════════════════════════ */
let rooms    = {};   // room → { status, cardUid, spring, ejected }
let selected = null;
let demoRunning = false;

/* ══ Helpers ════════════════════════════════════════════════════════════════ */
function ts() {
  const n = new Date();
  return `${n.getHours().toString().padStart(2,'0')}:${n.getMinutes().toString().padStart(2,'0')}:${n.getSeconds().toString().padStart(2,'0')}`;
}
function log(msg, type='dim') {
  const el  = document.getElementById('log');
  const cls = { ok:'c-ok', err:'c-err', info:'c-info', warn:'c-warn', dim:'c-dim' }[type] || 'c-dim';
  const row = document.createElement('div');
  row.className = 'log-e';
  row.innerHTML = `<span class="log-ts">${ts()}</span><span class="${cls}">${msg}</span>`;
  el.prepend(row);
}
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

function typeMsg(txt) {
  const el = document.getElementById('disp-msg');
  el.innerHTML = '<span class="cursor"></span>';
  let i = 0;
  const iv = setInterval(() => {
    if (i >= txt.length) { clearInterval(iv); el.innerHTML = txt + '<span class="cursor"></span>'; return; }
    el.innerHTML = txt.slice(0, ++i) + '<span class="cursor"></span>';
  }, 28);
}

function updateClock() {
  document.getElementById('disp-time').textContent = ts();
}
setInterval(updateClock, 1000);
updateClock();

/* ══ Agent health ══════════════════════════════════════════════════════════ */
async function checkAgent() {
  try {
    const r = await fetch('/agent-health');
    const d = await r.json();
    const p = document.getElementById('agent-pill');
    const t = document.getElementById('agent-txt');
    p.className = d.ok ? 'pill on' : 'pill off';
    t.textContent = d.ok ? 'Agent online' : 'Agent offline';
  } catch {}
}

async function loadPin() {
  try {
    const r = await fetch('/agent-pin');
    const d = await r.json();
    document.getElementById('pin-val').textContent = d.pin || '------';
  } catch {}
}

/* ══ Room management ══════════════════════════════════════════════════════ */
async function autoLoad() {
  typeMsg('Loading reservations…');
  log('Fetching active reservations from agent…', 'info');
  const r    = await fetch('/agent-reservations');
  const rows = await r.json();
  const active = rows.filter(x => x.status === 'confirmed' || x.status === 'checked_in');
  if (!active.length) { log('No active reservations found.', 'warn'); typeMsg('No active reservations'); return; }
  for (const res of active) {
    if (!rooms[res.room_number]) await _doAdd(res.room_number);
  }
  log(`Loaded ${active.length} room(s).`, 'ok');
  typeMsg(`${active.length} room(s) loaded`);
  render();
}

async function addRoom() {
  const room = document.getElementById('room-in').value.trim();
  if (!room) return;
  if (rooms[room]) { log(`Room ${room} already configured.`, 'warn'); return; }
  await _doAdd(room);
  document.getElementById('room-in').value = '';
  render();
}

async function _doAdd(room) {
  rooms[room] = { status: 'closed', cardUid: `DEMO-${room}-UID`, spring: new Spring(), ejected: false };
  const r = await fetch(`/add-room/${room}`, { method: 'POST' });
  const d = await r.json();
  log(`Room ${room} configured · card ${d.card_uid}`, 'info');
}

/* ══ Select ═════════════════════════════════════════════════════════════════ */
function selectRoom(room) {
  selected = room;
  document.querySelectorAll('.slot').forEach(el => el.classList.remove('sel'));
  document.getElementById(`slot-${room}`)?.classList.add('sel');
  updateSelPanel();
}
function updateSelPanel() {
  const panel = document.getElementById('sel-panel');
  if (!selected) { panel.classList.remove('show'); return; }
  panel.classList.add('show');
  document.getElementById('sel-num').textContent = `Room ${selected}`;
  const isOpen = rooms[selected]?.status === 'open';
  const badge  = document.getElementById('sel-badge');
  badge.textContent = isOpen ? 'OPEN' : 'LOCKED';
  badge.className   = 'sel-badge' + (isOpen ? ' open' : '');
  document.getElementById('btn-open').disabled = isOpen;
  document.getElementById('btn-ret').disabled  = false;
  const led = document.getElementById('led-open');
  const lbl = document.getElementById('led-open-lbl');
  if (isOpen) {
    led.className = 'led-dot led-slot-on';
    lbl.style.color = 'var(--cyan)';
  } else {
    led.className = 'led-dot led-off';
    lbl.style.color = 'var(--t3)';
  }
}

/* ══ Spring door animation ══════════════════════════════════════════════════ */
function _setDoorAngle(room, angle) {
  const door = document.querySelector(`#slot-${room} .slot-door`);
  if (!door) return;
  door.style.transform = `perspective(800px) rotateY(${angle}deg)`;
}

async function _springOpen(room) {
  const r = rooms[room];
  if (!r) return;
  r.status = 'open';
  r.spring.pos = 0;
  r.spring.vel = 0;
  // Update door LED immediately
  const door = document.querySelector(`#slot-${room} .slot-door`);
  if (door) door.querySelector('.door-led')?.classList.add('open');
  // Update interior
  const interior = document.querySelector(`#slot-${room} .slot-in`);
  if (interior) { interior.classList.add('lit'); interior.innerHTML = _cardHTML(room); }

  return new Promise(resolve => {
    r.spring.to(-108, angle => _setDoorAngle(room, angle), () => {
      // Eject card with a slight spring out
      setTimeout(() => _ejectCard(room), 300);
      resolve();
    });
  });
}

async function _springClose(room) {
  const r = rooms[room];
  if (!r) return;
  r.status = 'closed';
  r.ejected = false;
  // Retract card first
  const card = document.querySelector(`#slot-${room} .key-card`);
  if (card) { card.classList.remove('card-ejected'); }
  const door = document.querySelector(`#slot-${room} .slot-door`);
  if (door) door.querySelector('.door-led')?.classList.remove('open');

  return new Promise(resolve => {
    r.spring.to(0, angle => _setDoorAngle(room, angle), () => {
      const interior = document.querySelector(`#slot-${room} .slot-in`);
      if (interior) { interior.classList.remove('lit'); interior.innerHTML = ''; }
      resolve();
    });
  });
}

function _ejectCard(room) {
  const card = document.querySelector(`#slot-${room} .key-card`);
  if (card) { card.classList.add('card-ejected'); rooms[room].ejected = true; }
}

function _cardHTML(room) {
  return `<div class="key-card">
    <div class="card-chip"></div>
    <div class="card-data"><div class="card-line"></div><div class="card-line"></div></div>
    <div class="card-room-num">${room}</div>
    <div class="card-holo"></div>
  </div>`;
}

/* ══ Open / Return ══════════════════════════════════════════════════════════ */
async function openSelected() {
  if (!selected || rooms[selected]?.status === 'open') return;
  typeMsg(`Opening room ${selected}…`);
  log(`Opening compartment ${selected}…`, 'dim');
  const r = await fetch(`/demo-open/${selected}`, { method: 'POST' });
  const d = await r.json();
  if (d.ok) {
    await _springOpen(selected);
    render(); updateSelPanel();
    const note = d.agent_dispensed ? ' · linked to reservation' : '';
    log(`Door open · room ${selected}${note}`, 'ok');
    typeMsg(`Room ${selected} · Card ready for collection`);
    setTimeout(() => {
      if (rooms[selected]?.status === 'open') {
        _springClose(selected).then(() => { render(); updateSelPanel(); });
        log(`Door ${selected} auto-closed`, 'dim');
      }
    }, 14000);
  }
}

async function returnSelected() {
  if (!selected) return;
  await _doReturn(selected);
}

async function insertCard() {
  const fc   = document.getElementById('fall-card');
  const slot = document.getElementById('return-slot');
  // Animate card falling
  fc.style.cssText = 'top:-44px;opacity:1;transition:none';
  void fc.offsetWidth;
  fc.classList.remove('falling','landed');
  void fc.offsetWidth;
  fc.classList.add('falling');
  slot.classList.add('rfid-active');
  await sleep(600);

  const target = selected ||
    Object.entries(rooms).find(([,v]) => v.status === 'open')?.[0] ||
    Object.keys(rooms)[0];
  if (!target) { log('No room selected.', 'warn'); slot.classList.remove('rfid-active'); fc.classList.remove('falling'); return; }

  fc.classList.remove('falling'); fc.classList.add('landed');
  await sleep(400);
  fc.classList.remove('landed');
  fc.style.opacity = '0';

  await _doReturn(target);
  await sleep(1500);
  slot.classList.remove('rfid-active');
}

async function _doReturn(room) {
  typeMsg(`Card return · Room ${room}…`);
  log(`Card return initiated · room ${room}`, 'dim');
  if (rooms[room]?.status === 'open') await _springClose(room);
  const r = await fetch(`/simulate-return/${room}`, { method: 'POST' });
  const d = await r.json();
  if (d.ok) {
    rooms[room].status = 'closed';
    render(); updateSelPanel();
    log(`Checkout complete · room ${room}`, 'ok');
    typeMsg(`Room ${room} · Checkout complete`);
    document.getElementById('co-msg').textContent =
      `Room ${room} status updated to checked_out. Cleaning team has been notified via WhatsApp.`;
    const co = document.getElementById('checkout-ok');
    co.classList.add('show');
    setTimeout(() => co.classList.remove('show'), 14000);
  } else {
    log(`Return failed: ${d.error || JSON.stringify(d.agent)}`, 'err');
    typeMsg('Error · See system log');
  }
}

/* ══ Timeline helpers ═══════════════════════════════════════════════════════ */
function tlSet(i, state) {  // state: 'pending' | 'active' | 'done'
  const item = document.getElementById(`tl-${i}`);
  const icon = item.querySelector('.tl-icon');
  icon.className = `tl-icon ${state}`;
  const title = item.querySelector('.tl-title');
  title.style.color = state === 'done' ? 'var(--t1)' : state === 'active' ? 'var(--cyan)' : 'var(--t3)';
  const timeEl = document.getElementById(`tl-${i}-t`);
  if (state !== 'pending') timeEl.textContent = ts();
}
function tlReset() { for(let i=0;i<5;i++) { tlSet(i,'pending'); document.getElementById(`tl-${i}-t`).textContent='—'; } }

/* ══ Full demo sequence ═══════════════════════════════════════════════════ */
async function runFullDemo() {
  if (demoRunning) return;

  // Need at least one room
  const roomList = Object.keys(rooms);
  let demoRoom = roomList[0];
  if (!demoRoom) {
    await _doAdd('101'); demoRoom = '101'; render();
  }
  if (rooms[demoRoom].status === 'open') {
    await _springClose(demoRoom); render();
  }

  demoRunning = true;
  tlReset();
  document.getElementById('btn-demo').disabled = true;
  const prog = document.getElementById('demo-progress');
  prog.style.display = 'block';

  const steps = [
    { msg: 'Guest arriving — verifying identity', prog: '1 / 5 · Identity verification', tl: 0, dur: 2000 },
    { msg: `Opening compartment ${demoRoom}…`,   prog: '2 / 5 · Unlocking compartment',  tl: 1, dur: 1800 },
    { msg: `Room ${demoRoom} · Card ready`,       prog: '3 / 5 · Card dispensed',         tl: 2, dur: 3500 },
    { msg: `Checkout initiated · Room ${demoRoom}`, prog: '4 / 5 · Processing checkout',  tl: 3, dur: 2200 },
    { msg: 'Checkout complete · Cleaning notified', prog: '5 / 5 · Done',                 tl: 4, dur: 2000 },
  ];

  // Step 0 — guest arriving
  tlSet(0, 'active');
  typeMsg(steps[0].msg); prog.textContent = steps[0].prog;
  log('Demo: Guest arriving — QR code verified', 'info');
  await sleep(steps[0].dur);
  tlSet(0, 'done');

  // Step 1 — open door
  tlSet(1, 'active');
  typeMsg(steps[1].msg); prog.textContent = steps[1].prog;
  selectRoom(demoRoom);
  const openR = await fetch(`/demo-open/${demoRoom}`, { method: 'POST' });
  if (openR.ok) {
    await _springOpen(demoRoom);
    render(); updateSelPanel();
    log(`Demo: Compartment ${demoRoom} opened`, 'ok');
  }
  tlSet(1, 'done');

  // Step 2 — card collected (wait + close)
  tlSet(2, 'active');
  typeMsg(steps[2].msg); prog.textContent = steps[2].prog;
  log(`Demo: Card collected by guest`, 'ok');
  await sleep(steps[2].dur);
  await _springClose(demoRoom);
  render(); updateSelPanel();
  tlSet(2, 'done');

  // Step 3 — checkout: card return animation
  tlSet(3, 'active');
  typeMsg(steps[3].msg); prog.textContent = steps[3].prog;
  log('Demo: Guest returning card…', 'dim');
  // Trigger fall card animation
  const fc   = document.getElementById('fall-card');
  const rs   = document.getElementById('return-slot');
  fc.style.cssText = 'top:-44px;opacity:1;transition:none';
  void fc.offsetWidth;
  fc.classList.remove('falling','landed');
  void fc.offsetWidth;
  fc.classList.add('falling');
  rs.classList.add('rfid-active');
  await sleep(600);
  fc.classList.remove('falling'); fc.classList.add('landed');
  await sleep(400);
  fc.classList.remove('landed'); fc.style.opacity = '0';

  const retR = await fetch(`/simulate-return/${demoRoom}`, { method: 'POST' });
  const retD = await retR.json();
  if (retD.ok) {
    log(`Demo: Checkout confirmed · Room ${demoRoom}`, 'ok');
  }
  await sleep(steps[3].dur);
  rs.classList.remove('rfid-active');
  tlSet(3, 'done');

  // Step 4 — done
  tlSet(4, 'active');
  typeMsg(steps[4].msg); prog.textContent = steps[4].prog;
  log('Demo: Cleaning team notified via WhatsApp', 'ok');
  document.getElementById('co-msg').textContent =
    `Room ${demoRoom} fully processed. Reservation status → checked_out. Dashboard updated.`;
  document.getElementById('checkout-ok').classList.add('show');
  await sleep(steps[4].dur);
  tlSet(4, 'done');

  prog.textContent = 'Demo complete ✓';
  typeMsg('System ready');
  demoRunning = false;
  document.getElementById('btn-demo').disabled = false;
  setTimeout(() => document.getElementById('checkout-ok').classList.remove('show'), 12000);
}

/* ══ Render ═════════════════════════════════════════════════════════════════ */
function render() {
  const grid = document.getElementById('slot-grid');
  const keys = Object.keys(rooms);
  const open = keys.filter(r => rooms[r].status === 'open').length;
  document.getElementById('slot-count').textContent = `${open} open · ${keys.length} slots`;
  if (!keys.length) {
    grid.innerHTML = '<div class="no-slots">No rooms configured<br><span style="font-size:10px;opacity:.5">Add rooms from the right panel</span></div>';
    return;
  }
  grid.innerHTML = keys.map(room => {
    const isOpen = rooms[room].status === 'open';
    const isSel  = room === selected;
    return `
    <div class="slot${isSel?' sel':''}" id="slot-${room}"
         onclick="selectRoom('${room}')" tabindex="0" role="button"
         aria-label="Room ${room}, ${isOpen?'open':'locked'}"
         onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();selectRoom('${room}')}">
      <div class="slot-in${isOpen?' lit':''}">
        ${isOpen ? _cardHTML(room) : ''}
      </div>
      <div class="slot-door" style="transform:perspective(800px) rotateY(${isOpen?-108:0}deg)">
        <div class="door-led${isOpen?' open':''}"></div>
        <div class="door-num">${room}</div>
        <div class="door-lbl">Room</div>
      </div>
    </div>`;
  }).join('');
  // Re-attach springs to existing elements (they keep their pos/vel)
  if (selected) updateSelPanel();
}

/* ══ Sync ════════════════════════════════════════════════════════════════════ */
async function sync() {
  try {
    const r = await fetch('/status');
    const d = await r.json();
    let changed = false;
    Object.entries(d.compartments || {}).forEach(([room, st]) => {
      if (room in rooms && rooms[room].status !== st && !demoRunning) { rooms[room].status = st; changed = true; }
    });
    if (changed) render();
  } catch {}
}

/* ══ Init ════════════════════════════════════════════════════════════════════ */
render();
checkAgent();
loadPin();
setInterval(checkAgent, 8000);
setInterval(sync, 2000);
setInterval(loadPin, 60000);

// Keyboard: return slot
document.getElementById('return-slot').addEventListener('keydown', e => {
  if (e.key==='Enter'||e.key===' ') { e.preventDefault(); insertCard(); }
});
</script>
</body>
</html>"""


@app.route("/")
def ui():
    return render_template_string(_HTML, agent_url=AGENT_URL)

if __name__ == "__main__":
    print(f"\n  Hotel AI · Cabinet Control\n  → http://localhost:{PORT}\n")
    app.run(host="0.0.0.0", port=PORT, debug=False)
