# ---------------------------------------------------------------
#  Pico W settings.  Edit the Wi-Fi lines and the channel ID below.
#  If you used the website's "Download Pico W Code" button, the
#  Blynk token and ThingSpeak Write key are already filled in.
# ---------------------------------------------------------------
WIFI_SSID = "YOUR_WIFI_NAME"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"

BLYNK_TOKEN = "PASTE_BLYNK_TOKEN_HERE"
BLYNK_HOST = "blynk.cloud"          # change only for a regional Blynk server

THINGSPEAK_WRITE_KEY = "PASTE_THINGSPEAK_WRITE_KEY_HERE"
# Your ThingSpeak channel ID (the number shown on your channel page).
# The Pico W reports it to the website automatically, so you never type it on the website.
THINGSPEAK_CHANNEL_ID = 0

# Independent upload timers (milliseconds)
BLYNK_EVERY_MS = 10000
THINGSPEAK_EVERY_MS = 20000         # ThingSpeak free plan allows one update every 15 s
