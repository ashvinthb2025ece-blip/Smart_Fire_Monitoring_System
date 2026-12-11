# Architecture

```
Pico W ──HTTPS every 10 s──▶ Blynk (V0..V9)  ◀──poll every 5 s── Flask backend ──▶ Website
   └────HTTPS every 20 s──▶ ThingSpeak (fields 1..8) ◀──history── Flask backend ──▶ Website
```

* The Pico W reads sensors every 0.5 s and drives the buzzer, LED and LCD on its own. Wi-Fi or cloud outages
  never stop alarms. Blynk and ThingSpeak uploads run on separate timers with 3-second network timeouts.
* The Flask backend holds the credentials (encrypted with Fernet, key in `backend/data/.secret`), reads Blynk,
  tracks online/offline from the V8 heartbeat (offline after 45 s without change), keeps the alert log, and
  proxies ThingSpeak history so the browser never sees a key.
* Status codes: 0 NORMAL, 1 GAS LEAK, 2 OVERHEATING, 3 HIGH FIRE RISK.
* Server binds to 127.0.0.1 only. If you expose it to a network, put authentication in front of it.
