# Smart Fire, Gas & Temperature Monitor - Raspberry Pi Pico W (MicroPython)
import network, time, socket, gc, dht
from machine import Pin, ADC
try:
    import ssl
except ImportError:
    import ussl as ssl
import config

SENSOR_EVERY_MS = 500
DHT_EVERY_MS = 2500
WIFI_RETRY_MS = 15000
HTTP_TIMEOUT_S = 3

# ===================== HARDWARE (pins unchanged) =====================
dht_sensor = dht.DHT22(Pin(1))      # GP1
lm35 = ADC(27)                      # ADC1 / GP27
mq2 = ADC(28)                       # ADC2 / GP28
flame = Pin(3, Pin.IN)              # GP3, active LOW
buzzer = Pin(6, Pin.OUT)            # GP6
led = Pin(2, Pin.OUT)               # GP2


class LCD:  # 16x2, 4-bit mode: RS=GP8 EN=GP9 D4..D7=GP10..GP13
    def __init__(self, rs, e, d4, d5, d6, d7):
        self.rs = Pin(rs, Pin.OUT)
        self.e = Pin(e, Pin.OUT)
        self.d = [Pin(p, Pin.OUT) for p in (d4, d5, d6, d7)]
        self.rs.value(0)
        time.sleep_ms(50)
        self._nib(3); time.sleep_ms(5)
        self._nib(3); time.sleep_us(150)
        self._nib(3); self._nib(2)
        for c in (0x28, 0x0C, 0x06, 0x01):
            self.cmd(c)
        time.sleep_ms(2)

    def _nib(self, n):
        for i in range(4):
            self.d[i].value((n >> i) & 1)
        self.e.value(1); time.sleep_us(40)
        self.e.value(0); time.sleep_us(40)

    def _byte(self, b, rs):
        self.rs.value(rs)
        self._nib(b >> 4)
        self._nib(b & 0x0F)

    def cmd(self, c):
        self._byte(c, 0)
        if c < 4:
            time.sleep_ms(2)

    def put(self, row, text):
        self.cmd(0x80 | (0x00 if row == 0 else 0x40))
        for ch in (text + " " * 16)[:16]:
            self._byte(ord(ch), 1)


lcd = LCD(8, 9, 10, 11, 12, 13)

# ===================== SENSOR + ALERT LOGIC =====================
# >>> To keep your own logic, replace this block with it, but keep these names:
# >>> temp, gas, flame_on, status (0-3), STATUS_NAMES, read_lm35(), read_gas(), flame_raw(), evaluate().
TEMP_LIMIT = 45.0            # LM35 overheating threshold (deg C)
FLAME_ACTIVE_LOW = True
FLAME_CONFIRM = 3            # consecutive reads needed to confirm a flame
GAS_WARN_FACTOR = 1.30       # warning threshold = clean-air baseline x factor
STATUS_NAMES = ("NORMAL", "GAS LEAK", "OVERHEATING", "HIGH FIRE RISK")


def read_lm35():
    total = 0
    for _ in range(16):
        total += lm35.read_u16()
    return (total / 16) * 3.3 / 65535 * 100.0       # 10 mV per deg C


def read_gas():
    total = 0
    for _ in range(8):
        total += mq2.read_u16()
    return int(total / 8)


def calibrate_gas(samples=50):
    lcd.put(0, "Calibrating MQ-2")
    lcd.put(1, "Keep in clean air")
    total = 0
    for _ in range(samples):
        total += read_gas()
        time.sleep_ms(100)
    return total / samples


def flame_raw():
    v = flame.value()
    return (v == 0) if FLAME_ACTIVE_LOW else (v == 1)


def evaluate(temp, gas, flame_on):
    hot = temp is not None and temp > TEMP_LIMIT
    gas_high = gas > GAS_WARN
    if flame_on or (hot and gas_high):
        return 3
    if hot:
        return 2
    if gas_high:
        return 1
    return 0


gas_baseline = calibrate_gas()
GAS_WARN = gas_baseline * GAS_WARN_FACTOR
print("MQ-2 baseline %.0f, warning at %.0f" % (gas_baseline, GAS_WARN))
# <<< end of sensor logic block

# ===================== NETWORK =====================
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wifi_try_at = time.ticks_add(time.ticks_ms(), -WIFI_RETRY_MS)


def wifi_maintain():
    global wifi_try_at
    if wlan.isconnected():
        return True
    if time.ticks_diff(time.ticks_ms(), wifi_try_at) >= WIFI_RETRY_MS:
        wifi_try_at = time.ticks_ms()
        try:
            wlan.disconnect()
            wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)   # returns immediately
        except Exception as e:
            print("Wi-Fi error:", e)
    return False


def http_get(host, path, timeout=HTTP_TIMEOUT_S):
    s = None
    try:
        addr = socket.getaddrinfo(host, 443)[0][-1]
        s = socket.socket()
        s.settimeout(timeout)
        s.connect(addr)
        try:
            s = ssl.wrap_socket(s, server_hostname=host)
        except AttributeError:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.verify_mode = ssl.CERT_NONE
            s = ctx.wrap_socket(s, server_hostname=host)
        s.write(("GET %s HTTP/1.0\r\nHost: %s\r\nConnection: close\r\n\r\n" % (path, host)).encode())
        buf = b""
        while len(buf) < 1024:
            chunk = s.read(256)
            if not chunk:
                break
            buf += chunk
        head, _, body = buf.partition(b"\r\n\r\n")
        return int(head.split(b" ", 2)[1]), body.decode().strip()
    except Exception as e:
        print("HTTP error:", e)
        return -1, ""
    finally:
        try:
            s.close()
        except Exception:
            pass
        gc.collect()


hb = 0


def send_blynk(temp, dht_t, dht_h, gas, flame_on, status):
    global hb
    hb = (hb + 1) % 1000000
    f = lambda x: "-999" if x is None else ("%.1f" % x)       # -999 = sensor unavailable
    q = ("v0=%s&v1=%s&v2=%s&v3=%d&v4=%d&v5=%s&v6=%d&v7=%d&v8=%d&v9=%d" % (
        f(temp), f(dht_t), f(dht_h), gas, 1 if flame_on else 0,
        STATUS_NAMES[status].replace(" ", "%20"), buzzer.value(), led.value(),
        hb, config.THINGSPEAK_CHANNEL_ID))
    code, _ = http_get(config.BLYNK_HOST, "/external/api/batch/update?token=%s&%s" % (config.BLYNK_TOKEN, q))
    return code == 200


def send_thingspeak(temp, dht_t, dht_h, gas, flame_on, status):
    vals = [temp, dht_t, dht_h, gas, 1 if flame_on else 0, status, buzzer.value(), led.value()]
    parts = []
    for i, v in enumerate(vals):
        if v is None:
            continue
        parts.append("field%d=%s" % (i + 1, ("%.2f" % v) if isinstance(v, float) else str(v)))
    code, body = http_get("api.thingspeak.com", "/update?api_key=%s&%s" % (config.THINGSPEAK_WRITE_KEY, "&".join(parts)))
    return code == 200 and body not in ("", "0")


# ===================== MAIN LOOP =====================
temp = None
dht_t = None
dht_h = None
gas = 0
flame_count = 0
flame_on = False
status = 0
now = time.ticks_ms()
t_sensor = t_dht = t_blynk = t_ts = t_print = now
blynk_ok = ts_ok = False

while True:
    try:
        now = time.ticks_ms()

        # Sensors, outputs and LCD: keep running even if Wi-Fi or the clouds are down
        if time.ticks_diff(now, t_sensor) >= SENSOR_EVERY_MS:
            t_sensor = now
            try:
                temp = read_lm35()
            except Exception:
                temp = None
            gas = read_gas()
            flame_count = flame_count + 1 if flame_raw() else 0
            flame_on = flame_count >= FLAME_CONFIRM
            status = evaluate(temp, gas, flame_on)
            buzzer.value(1 if status in (1, 3) else 0)
            led.value(1 if status in (2, 3) else 0)
            flags = ("W" if wlan.isconnected() else "-") + ("C" if (blynk_ok or ts_ok) else "-")
            lcd.put(0, (STATUS_NAMES[status] + " " * 14)[:14] + flags)
            lcd.put(1, "%sC G:%d" % ("--.-" if temp is None else "%4.1f" % temp, gas))

        if time.ticks_diff(now, t_dht) >= DHT_EVERY_MS:
            t_dht = now
            try:
                dht_sensor.measure()
                dht_t, dht_h = dht_sensor.temperature(), dht_sensor.humidity()
            except Exception:
                dht_t = dht_h = None

        # Cloud uploads: independent timers, short network timeouts
        if wifi_maintain():
            if time.ticks_diff(now, t_blynk) >= config.BLYNK_EVERY_MS:
                t_blynk = now
                blynk_ok = send_blynk(temp, dht_t, dht_h, gas, flame_on, status)
            if time.ticks_diff(now, t_ts) >= config.THINGSPEAK_EVERY_MS:
                t_ts = now
                ts_ok = send_thingspeak(temp, dht_t, dht_h, gas, flame_on, status)

        if time.ticks_diff(now, t_print) >= 5000:
            t_print = now
            print("T=%s DHT=%s/%s gas=%d flame=%s status=%s wifi=%s blynk=%s ts=%s" % (
                temp, dht_t, dht_h, gas, flame_on, STATUS_NAMES[status], wlan.isconnected(), blynk_ok, ts_ok))
    except Exception as e:
        print("Loop error:", e)
    time.sleep_ms(20)
