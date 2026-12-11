# Smart Fire Monitoring System

Raspberry Pi Pico W + Blynk IoT (live values) + ThingSpeak (history graphs), shown on one local website.
The website asks for **only two credentials**: the Blynk authentication token and the ThingSpeak Write API Key.

```
Smart_Fire_Monitoring_System/
├── frontend/             website (HTML, CSS, JS, Chart.js)
├── backend/              Flask server (app.py, monitor.py, clouds.py, storage.py)
├── raspberry_pi_pico/    MicroPython program (main.py + config.py)
├── docs/                 CLOUD_SETUP.md, ARCHITECTURE.md
├── requirements.txt
├── .env.example
└── .gitignore
```

## 1. Set up the two cloud accounts (one time)
Follow `docs/CLOUD_SETUP.md` (about 10 minutes). You will end up with a Blynk token, a ThingSpeak Write API Key
and your ThingSpeak channel ID (the channel ID goes into the Pico's `config.py`, never into the website).

## 2. Run the website on Windows 11 (VS Code)
1. Install Python 3.10 or newer from python.org (tick "Add python.exe to PATH") and VS Code.
2. VS Code: File, Open Folder, choose `Smart_Fire_Monitoring_System`.
3. Terminal, New Terminal, then:
   ```
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
   If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again
   (or use `.venv\Scripts\activate.bat` in a Command Prompt terminal).
4. `pip install -r requirements.txt`
5. `python backend\app.py`
6. Open http://localhost:5000, go to **Configuration**, paste your two credentials, click **Save configuration**,
   then **Test Blynk connection** and **Test ThingSpeak connection**.

Credentials are encrypted on your PC (`backend/data/`). They are never sent to the browser after saving.

## 3. Put the program on the Pico W (MicroPico)
1. Install MicroPython on the Pico W once: hold BOOTSEL, plug in USB, copy the `.uf2` from
   micropython.org/download/RPI_PICO_W/ onto the drive that appears.
2. In VS Code install the **MicroPico** extension (publisher: paulober).
3. On the website click **Download Pico W code** and unzip it. It contains `main.py` and `config.py` with your
   two keys already filled in. Replace the two files in `raspberry_pi_pico/` with them.
4. Open `raspberry_pi_pico/config.py` and set `WIFI_SSID`, `WIFI_PASSWORD` and `THINGSPEAK_CHANNEL_ID`.
5. Use File, Open Folder to open the `raspberry_pi_pico` folder itself, then press Ctrl+Shift+P and run
   **MicroPico: Initialize workspace**, then **MicroPico: Upload project to Pico**.
6. Press Ctrl+Shift+P, **MicroPico: Connect**, then open the REPL to watch the log. Wait for the LCD to finish
   calibrating the MQ-2 (about 5 seconds, keep it in clean air).

Within about 30 seconds the dashboard shows live values. History graphs fill in after the first ThingSpeak
upload (every 20 seconds) once the Pico has reported its channel ID.

## How the ThingSpeak channel ID is handled
ThingSpeak has no way to look up a channel from a Write key, and history needs the channel ID. So the ID lives in
the Pico's `config.py` (or `THINGSPEAK_CHANNEL_ID` in `.env`). The Pico sends it to Blynk on pin V9, the server
picks it up and stores it internally. The website never asks for it.

## History for private channels
Public channels need nothing. For a private channel, either make it public (Channel Settings, Sharing) or put
`THINGSPEAK_READ_KEY=...` in `.env`. It stays on the server and is not a field on the website.

## Troubleshooting
| Symptom | Check |
|---|---|
| "Waiting for Pico W" for more than a minute | Wi-Fi name/password in `config.py`; 2.4 GHz network; REPL log |
| Blynk values never appear | Datastreams V0 to V9 exist in the template; token belongs to this device |
| Graphs say "Waiting for channel ID" | Set `THINGSPEAK_CHANNEL_ID` in `config.py`; make sure datastream V9 exists |
| Graphs say channel not returned | Channel is private: make it public or set `THINGSPEAK_READ_KEY` in `.env` |
| ThingSpeak stays empty | Write key correct; at most one update per 15 s on the free plan |
