"""Background poller: reads the Pico W's data from Blynk, tracks online/offline, keeps the alert log."""
import os
import threading
import time
import uuid
from datetime import datetime, timezone

import clouds

TEMP_LIMIT_C = 45.0
OFFLINE_AFTER_S = 45
BLYNK_POLL_S = 5
TS_POLL_S = 30
ALERT_STATUSES = ("GAS LEAK", "OVERHEATING", "HIGH FIRE RISK")


def _now():
    return datetime.now(timezone.utc).isoformat()


def _num(x):
    if isinstance(x, list):
        x = x[0] if x else None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v == -999 else v


class Monitor:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.alerts = store.load_alerts()
        self.reset()
        self.ts = {"reachable": None, "error": None, "last_upload": None}
        threading.Thread(target=self._loop, daemon=True).start()

    # ----- configuration helpers -----
    def token(self):
        return self.store.load().get("blynk_token")

    def channel_id(self):
        return os.getenv("THINGSPEAK_CHANNEL_ID") or self.store.load().get("thingspeak_channel_id")

    def read_key(self):
        return os.getenv("THINGSPEAK_READ_KEY") or None

    def reset(self):
        with self.lock:
            self.live = {"api_ok": None, "error": None, "fetched_at": None, "values": None, "hb": None,
                         "last_seen": None, "first_poll": None, "device": "unknown", "status": "UNKNOWN"}

    # ----- alerts -----
    def _add_alert(self, kind, sensor, reading):
        self.alerts.insert(0, {"id": str(uuid.uuid4()), "type": kind, "sensor": sensor,
                               "reading": reading, "time": _now(), "status": "ACTIVE"})
        self.store.save_alerts(self.alerts)

    def _resolve(self, predicate):
        changed = False
        for a in self.alerts:
            if a["status"] == "ACTIVE" and predicate(a):
                a["status"], a["resolvedAt"], changed = "RESOLVED", _now(), True
        if changed:
            self.store.save_alerts(self.alerts)

    def clear_alerts(self):
        with self.lock:
            self.alerts = []
            self.store.save_alerts(self.alerts)

    def _handle_status(self, v):
        if v["status"] == self.live["status"]:
            return
        self.live["status"] = v["status"]
        self._resolve(lambda a: a["type"] != "DEVICE OFFLINE" and a["type"] != v["status"])
        if v["status"] not in ALERT_STATUSES:
            return
        t = f"{v['lm35']:.1f} °C" if v["lm35"] is not None else "-- °C"
        if v["status"] == "GAS LEAK":
            self._add_alert("GAS LEAK", "MQ-2 gas sensor", f"{v['gas']:.0f} ADC" if v["gas"] is not None else "--")
        elif v["status"] == "OVERHEATING":
            self._add_alert("OVERHEATING", "LM35", t)
        else:
            sensor = "Flame sensor" if v["flame"] else "LM35 + MQ-2"
            reading = ("Flame detected, " if v["flame"] else "") + f"{t}, gas {v['gas'] if v['gas'] is not None else '--'}"
            self._add_alert("HIGH FIRE RISK", sensor, reading)

    def _update_online(self, now):
        lv = self.live
        if lv["last_seen"]:
            state = "online" if now - lv["last_seen"] < OFFLINE_AFTER_S else "offline"
        else:
            state = "offline" if now - (lv["first_poll"] or now) > 30 else "unknown"
        if lv["device"] == "online" and state == "offline":
            self._add_alert("DEVICE OFFLINE", "Pico W", f"No heartbeat for {OFFLINE_AFTER_S} s")
        if state == "online":
            self._resolve(lambda a: a["type"] == "DEVICE OFFLINE")
        lv["device"] = state

    # ----- polling -----
    def poll_blynk(self):
        token = self.token()
        if not token:
            with self.lock:
                self.live.update(api_ok=None, values=None)
            return
        try:
            j = clouds.blynk_read(token)
        except clouds.CloudError as exc:
            with self.lock:
                self.live.update(api_ok=False, error=str(exc))
            return
        now = time.time()
        raw_status = j.get("v5")
        if isinstance(raw_status, list):
            raw_status = raw_status[0] if raw_status else ""
        v = {"lm35": _num(j.get("v0")), "dht": _num(j.get("v1")), "humidity": _num(j.get("v2")),
             "gas": _num(j.get("v3")), "flame": _num(j.get("v4")) == 1,
             "status": str(raw_status or "UNKNOWN").upper(),
             "buzzer": _num(j.get("v6")) == 1, "led": _num(j.get("v7")) == 1}
        hb = _num(j.get("v8"))
        channel = _num(j.get("v9"))
        with self.lock:
            lv = self.live
            lv["first_poll"] = lv["first_poll"] or now
            if lv["hb"] is not None and hb is not None and hb != lv["hb"]:
                lv["last_seen"] = now
            lv["hb"] = hb
            lv.update(values=v, api_ok=True, error=None, fetched_at=now)
            self._update_online(now)
            self._handle_status(v)
        # Channel ID reported by the Pico W firmware: remember it internally.
        if channel and channel > 0:
            cfg = self.store.load()
            if cfg.get("thingspeak_channel_id") != str(int(channel)):
                cfg["thingspeak_channel_id"] = str(int(channel))
                self.store.save(cfg)

    def poll_ts(self):
        channel = self.channel_id()
        if not channel:
            self.ts.update(reachable=None, error=None, last_upload=None)
            return
        try:
            last = clouds.ts_last(channel, self.read_key())
            self.ts.update(reachable=True, error=None, last_upload=last["created_at"] if last else None)
        except clouds.CloudError as exc:
            self.ts.update(reachable=False, error=str(exc))

    def _loop(self):
        n = 0
        while True:
            try:
                self.poll_blynk()
                if n % (TS_POLL_S // BLYNK_POLL_S) == 0:
                    self.poll_ts()
            except Exception as exc:  # never let the thread die
                print("Monitor error:", exc)
            n += 1
            time.sleep(BLYNK_POLL_S)

    # ----- snapshot for the website -----
    def snapshot(self):
        cfg = self.store.load()
        with self.lock:
            lv = dict(self.live)
            active = sum(1 for a in self.alerts if a["status"] == "ACTIVE")
        return {
            "blynk": {"configured": bool(cfg.get("blynk_token")), "apiOk": lv["api_ok"], "error": lv["error"],
                      "device": lv["device"], "lastSeen": lv["last_seen"], "fetchedAt": lv["fetched_at"]},
            "thingspeak": {"configured": bool(cfg.get("thingspeak_write_key")),
                           "channelKnown": bool(self.channel_id()), "reachable": self.ts["reachable"],
                           "error": self.ts["error"], "lastUpload": self.ts["last_upload"]},
            "values": lv["values"], "status": lv["status"], "activeAlerts": active,
            "tempLimit": TEMP_LIMIT_C, "now": time.time(),
        }
