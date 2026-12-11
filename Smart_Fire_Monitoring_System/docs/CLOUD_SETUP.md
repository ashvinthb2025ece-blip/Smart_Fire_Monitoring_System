# Cloud setup

## Blynk IoT
1. In Blynk.Console create a template (hardware: Raspberry Pi Pico W, connection: WiFi).
2. Add these datastreams (virtual pins):

| Pin | Meaning | Type |
|---|---|---|
| V0 | LM35 temperature (°C) | Double |
| V1 | DHT22 temperature (°C) | Double |
| V2 | Humidity (% RH) | Double |
| V3 | MQ-2 gas value | Integer |
| V4 | Flame (1 = detected) | Integer |
| V5 | System status | String |
| V6 | Buzzer (1 = on) | Integer |
| V7 | LED (1 = on) | Integer |
| V8 | Heartbeat counter (set max to 1000000) | Integer |
| V9 | ThingSpeak channel ID (set max to 99999999) | Integer |

3. Add a device from the template and copy its **Authentication Token**.

Datastream limits on Blynk's free plan depend on how old your account is (reports range from 5 to 20 per
template). This project needs 10. Check your limit in Blynk.Console before building the template.
V8 lets the website tell when the Pico W goes offline. V9 carries the channel ID.
The Pico uses Blynk's HTTP API, so the device may appear "offline" inside Blynk's own dashboard even while
it is sending data. This website uses the heartbeat instead.

## ThingSpeak
1. Create a channel with 8 fields, in this order: LM35 Temperature, DHT22 Temperature, Humidity,
   MQ-2 Gas Value, Flame Detection, System Status, Buzzer Status, LED Status.
2. Copy the **Channel ID** and the **Write API Key** (API Keys tab).
3. History graphs: make the channel public (Channel Settings, Sharing) or use the optional `THINGSPEAK_READ_KEY`
   in `.env`.
4. System Status is stored as a number: 0 Normal, 1 Gas leak, 2 Overheating, 3 High fire risk.
