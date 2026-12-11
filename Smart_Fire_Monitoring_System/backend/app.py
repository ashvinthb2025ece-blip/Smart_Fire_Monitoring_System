"""Smart Fire Monitoring System: Flask backend.
Run from the project root:  python backend/app.py
"""
import io
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

import os  # noqa: E402

from flask import Flask, jsonify, request, send_file  # noqa: E402

import clouds  # noqa: E402
from monitor import Monitor  # noqa: E402
from storage import ConfigStore  # noqa: E402

app = Flask(__name__, static_folder=str(ROOT / "frontend"), static_url_path="")
store = ConfigStore(ROOT / "backend" / "data")
monitor = Monitor(store)

BLYNK_RE = re.compile(r"^[\w-]{32}$")
TS_KEY_RE = re.compile(r"^[A-Za-z0-9]{16}$")


def mask(value):
    return "•" * max(0, len(value) - 4) + value[-4:] if value else ""


def err(message, code=400):
    return jsonify({"ok": False, "error": message}), code


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/config")
def get_config():
    cfg = store.load()
    channel = monitor.channel_id()
    return jsonify({
        "blynkConfigured": bool(cfg.get("blynk_token")),
        "blynkToken": mask(cfg.get("blynk_token", "")),
        "thingspeakConfigured": bool(cfg.get("thingspeak_write_key")),
        "thingspeakKey": mask(cfg.get("thingspeak_write_key", "")),
        "channelKnown": bool(channel),
    })


@app.post("/api/config")
def save_config():
    body = request.get_json(silent=True) or {}
    cfg = store.load()
    blynk = (body.get("blynkToken") or "").strip() or cfg.get("blynk_token", "")
    ts_key = (body.get("thingspeakWriteKey") or "").strip() or cfg.get("thingspeak_write_key", "")
    if not BLYNK_RE.match(blynk):
        return err("The Blynk token must be 32 characters long (letters, digits, - or _).")
    if not TS_KEY_RE.match(ts_key):
        return err("The ThingSpeak Write API Key must be 16 letters or digits.")
    token_changed = blynk != cfg.get("blynk_token")
    cfg["blynk_token"], cfg["thingspeak_write_key"] = blynk, ts_key
    store.save(cfg)
    if token_changed:
        monitor.reset()
    monitor.poll_blynk()
    return jsonify({"ok": True})


@app.post("/api/test/blynk")
def test_blynk():
    token = store.load().get("blynk_token")
    if not token:
        return err("Save your Blynk token first.")
    try:
        clouds.blynk_check(token)
    except clouds.CloudError as exc:
        return err(str(exc))
    snap = monitor.snapshot()
    state = snap["blynk"]["device"]
    note = {"online": "The Pico W is sending data.",
            "offline": "The Pico W has not sent data recently.",
            "unknown": "Waiting to see data from the Pico W."}[state]
    return jsonify({"ok": True, "message": "Blynk token is valid. " + note})


@app.post("/api/test/thingspeak")
def test_thingspeak():
    key = store.load().get("thingspeak_write_key")
    if not key:
        return err("Save your ThingSpeak Write API Key first.")
    channel = monitor.channel_id()
    if not channel:
        return jsonify({"ok": True, "message": (
            "The key format is valid. ThingSpeak can only confirm a Write key when data is uploaded, "
            "so this is confirmed after the Pico W's first upload (it also reports its channel ID then).")})
    try:
        last = clouds.ts_last(channel, monitor.read_key())
    except clouds.CloudError as exc:
        return err(str(exc))
    if not last:
        return jsonify({"ok": True, "message": f"Channel {channel} is reachable but has no data yet."})
    ts = datetime.fromisoformat(last["created_at"].replace("Z", "+00:00"))
    age = int((datetime.now(timezone.utc) - ts).total_seconds())
    ago = f"{age} s" if age < 120 else f"{age // 60} min" if age < 7200 else f"{age // 3600} h"
    return jsonify({"ok": True, "message": f"Channel {channel} is receiving data. Last upload {ago} ago."})


@app.get("/api/live")
def live():
    return jsonify(monitor.snapshot())


@app.get("/api/history")
def history():
    range_key = request.args.get("range", "1h")
    if range_key not in clouds.RANGES:
        return err("Unknown time range.")
    channel = monitor.channel_id()
    if not channel:
        return err("Waiting for the Pico W to report its ThingSpeak channel ID. "
                   "Set THINGSPEAK_CHANNEL_ID in raspberry_pi_pico/config.py and let it run for a minute.", 404)
    try:
        return jsonify({"feeds": clouds.ts_history(channel, range_key, monitor.read_key())})
    except clouds.CloudError as exc:
        return err(str(exc), 502)


@app.get("/api/alerts")
def alerts():
    return jsonify(monitor.alerts)


@app.delete("/api/alerts")
def clear_alerts():
    monitor.clear_alerts()
    return jsonify({"ok": True})


@app.get("/api/firmware")
def firmware():
    cfg = store.load()
    if not cfg.get("blynk_token") or not cfg.get("thingspeak_write_key"):
        return err("Save both credentials before downloading the Pico W code.")
    pico = ROOT / "raspberry_pi_pico"
    config_py = (pico / "config.py").read_text(encoding="utf-8")
    config_py = config_py.replace("PASTE_BLYNK_TOKEN_HERE", cfg["blynk_token"])
    config_py = config_py.replace("PASTE_THINGSPEAK_WRITE_KEY_HERE", cfg["thingspeak_write_key"])
    channel = os.getenv("THINGSPEAK_CHANNEL_ID") or cfg.get("thingspeak_channel_id")
    if channel and str(channel).isdigit():
        config_py = config_py.replace("THINGSPEAK_CHANNEL_ID = 0", f"THINGSPEAK_CHANNEL_ID = {channel}")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("main.py", (pico / "main.py").read_text(encoding="utf-8"))
        z.writestr("config.py", config_py)
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="pico_w_code.zip")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    print(f"Smart Fire Monitoring System running at http://localhost:{port}")
    app.run(host="127.0.0.1", port=port, debug=False)
