"""Thin clients for the Blynk HTTP API and the ThingSpeak read API."""
import os

import requests

BLYNK_HOST = os.getenv("BLYNK_HOST", "blynk.cloud")
# V0..V7 = sensors/outputs, V8 = heartbeat counter, V9 = ThingSpeak channel ID (reported by the Pico W)
PINS = [f"v{i}" for i in range(10)]
TIMEOUT = 8


class CloudError(Exception):
    pass


def _blynk(endpoint, token, extra=""):
    url = f"https://{BLYNK_HOST}/external/api/{endpoint}?token={token}"
    if extra:
        url += "&" + extra
    return requests.get(url, timeout=TIMEOUT)


def _parse(resp):
    try:
        return resp.json()
    except ValueError:
        return resp.text.strip()


def blynk_check(token):
    """Returns True when Blynk accepts the token."""
    try:
        r = _blynk("isHardwareConnected", token)
    except requests.RequestException as exc:
        raise CloudError(f"Cannot reach Blynk ({exc.__class__.__name__}). Check your internet connection.")
    if r.status_code == 200:
        return True
    raise CloudError("Blynk rejected this token. Copy it again from the device's page in Blynk.Console.")


def blynk_read(token):
    try:
        r = _blynk("get", token, "&".join(PINS))
    except requests.RequestException as exc:
        raise CloudError(f"Cannot reach Blynk ({exc.__class__.__name__}).")
    if r.ok:
        data = _parse(r)
        return data if isinstance(data, dict) else {}
    if r.status_code != 400:
        raise CloudError(f"Blynk returned HTTP {r.status_code}.")
    # A datastream with no value yet can cause a 400: read the pins one at a time.
    out = {}
    for pin in PINS:
        try:
            x = _blynk("get", token, pin)
            if x.ok:
                out[pin] = _parse(x)
        except requests.RequestException:
            pass
    if not out:
        raise CloudError("Blynk rejected the token, or no datastream has received data yet.")
    return out


RANGES = {
    "1h": {"minutes": 60},
    "6h": {"minutes": 360},
    "24h": {"minutes": 1440},
    "7d": {"days": 7, "max": 30},  # maximum per 30 minutes, so short alarms stay visible
}


def _ts(channel, path, read_key, params=None):
    p = dict(params or {})
    if read_key:
        p["api_key"] = read_key
    try:
        r = requests.get(f"https://api.thingspeak.com/channels/{channel}/{path}", params=p, timeout=20)
    except requests.RequestException as exc:
        raise CloudError(f"Cannot reach ThingSpeak ({exc.__class__.__name__}).")
    if not r.ok:
        raise CloudError(
            "ThingSpeak did not return this channel. If it is private, make it public "
            "(Channel Settings, Sharing) or set THINGSPEAK_READ_KEY in the .env file."
        )
    return r.json()


def ts_last(channel, read_key=None):
    data = _ts(channel, "feeds/last.json", read_key)
    return data if isinstance(data, dict) else None  # -1 means: channel has no entries yet


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def ts_history(channel, range_key, read_key=None):
    params = dict(RANGES[range_key], results=8000)
    data = _ts(channel, "feeds.json", read_key, params)
    out = []
    for f in data.get("feeds", []):
        out.append({
            "t": f["created_at"], "lm35": _num(f.get("field1")), "dht": _num(f.get("field2")),
            "humidity": _num(f.get("field3")), "gas": _num(f.get("field4")),
            "flame": _num(f.get("field5")), "status": _num(f.get("field6")),
            "buzzer": _num(f.get("field7")), "led": _num(f.get("field8")),
        })
    return out
