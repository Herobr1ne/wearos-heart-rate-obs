# ♥ HR Bridge – Wear OS heart rate for OBS

**English** · [Deutsch](README.de.md)

Stream the live heart rate (BPM) of your **Wear OS smartwatch** (e.g. Galaxy Watch 4/5/6/7) to your **PC (Linux or Windows)** and show it in **OBS** as an overlay: for Twitch/YouTube streams, workouts, gaming or just for fun.
No cloud, no account, no third-party app and no phone app needed. Everything stays in your local network.

```
                     "Wi-Fi" mode: UDP 5555
┌──────────────────┐ ─────────────────────────────────────────▶ ┌──────────────────────┐   localhost   ┌───────────┐
│ Wear OS watch    │                                            │ HR Bridge (PC)       │ ────────────▶ │ OBS       │
│ app "HR Bridge"  │ ── Bluetooth ──▶ phone ── Wi-Fi, TCP 5555 ▶ │ live BPM + history   │  browser/text │ overlay   │
└──────────────────┘        "phone" mode (saves battery)        └──────────────────────┘               └───────────┘
```

You choose the transport on the watch. **"Phone" mode saves a lot of battery**, because the watch's Wi-Fi can stay off. On a Galaxy Watch 6 Classic, battery stats showed about 25 mAh per hour for Wi-Fi alone in "Wi-Fi" mode, roughly doubling the drain. In "phone" mode the data travels over the Bluetooth link the watch keeps to the phone anyway. This needs **no extra phone app**: the Wear OS / Galaxy Wearable companion forwards the connection.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Download](#download)
- [Install and set up the watch app](#install-and-set-up-the-watch-app)
- [Set up the PC app](#set-up-the-pc-app)
- [Add it to OBS](#add-it-to-obs)
- [Build it yourself](#build-it-yourself)
- [Troubleshooting](#troubleshooting)
- [Technical details](#technical-details)
- [Project structure](#project-structure)
- [License](#license)

> **Note:** the user interface of the watch app and the PC app is currently in German. This README gives the English meaning next to every label you need.

## Features

**Watch app (Wear OS)**
- Reads the watch's heart rate sensor and sends the current value to the PC once per second
- **Two transports, switchable:**
  - **Wi-Fi** (*WLAN direkt*): the watch requests Wi-Fi and sends UDP straight to the PC. Works without a phone.
  - **Phone** (*über Handy*): watch Wi-Fi off, data goes over TCP through the Bluetooth connection to the phone. Saves battery; the phone has to be nearby and in your home network.
- Keeps running as a foreground service with the display off or the app closed
- Target IP and port can be set on the watch (or over adb)

**PC app (Linux AppImage or Windows .exe)**
- Big BPM display with a heart beating in time, plus a 2-minute history (min/max)
- Receives both transports at once (UDP and TCP on the same port) and shows which one is in use
- Status: connected / no skin contact / no data for X seconds
- **Listen IP and port configurable**; shows the address to enter on the watch
- OBS browser source at `http://localhost:8765/` (can be switched off)
- Text file for OBS text sources (`~/.local/share/hr-bridge/heartrate.txt`, Windows: `%APPDATA%\hr-bridge\heartrate.txt`)
- JSON endpoint `http://localhost:8765/hr` for your own tools
- **Tray icon** with the current BPM; click to show/hide the window, right-click → quit
- "Always on top"; settings are saved
- Headless CLI variant (Python standard library only)

## Requirements

| | |
|---|---|
| **Watch** | Wear OS 3 or newer with a heart rate sensor, e.g. Galaxy Watch 4 or newer. Tested: **Galaxy Watch 6 Classic (SM-R960), Wear OS 6 / Android 16**. Older Tizen models (Watch 3, Active 2) do **not** work. |
| **PC** | Linux x86_64 (tested on KDE Plasma 6) or Windows 10/11 x64 |
| **Network** | Watch (or phone) and PC in the **same Wi-Fi/LAN** (no guest network with client isolation) |
| **Phone mode** | An Android phone paired with the watch through its companion app (Galaxy Wearable / Wear OS app). Not tied to a Samsung phone. |
| **Once** | `adb` (Android platform tools) to install the app on the watch |

## Download

Prebuilt files are on the **[Releases](https://github.com/Herobr1ne/wearos-heart-rate-obs/releases)** page:

- `HR_Bridge-watch.apk`: app for the watch
- `HR_Bridge-x86_64.AppImage`: PC app for Linux
- `HR_Bridge-windows-x64.exe`: PC app for Windows (single .exe, no installer)

## Install and set up the watch app

The app is not on the Play Store. You install it once with `adb` over **wireless debugging**.

### 1. Install adb on the PC

With your package manager:

```bash
sudo pacman -S android-tools        # Arch-based
sudo apt install adb                 # Debian / Ubuntu
```

or unpack the official [platform tools](https://developer.android.com/tools/releases/platform-tools).

**Windows:** `winget install Google.PlatformTools`, or unpack the [platform tools](https://developer.android.com/tools/releases/platform-tools) ZIP and run `adb.exe` from that folder in PowerShell (`.\adb.exe pair …`). All `adb` commands below work the same on Windows.

### 2. Connect the watch to Wi-Fi

On the watch: **Settings → Connections → Wi-Fi** → choose the same network as the PC.

### 3. Enable developer options

1. **Settings → About watch → Software information**
2. **Tap "Software version" 7 times** until "Developer mode turned on" appears
3. **Settings → Developer options**:
   - **ADB debugging** → on
   - **Wireless debugging** → on

### 4. Pair the watch with the PC

On the watch: **Developer options → Wireless debugging → Pair new device**.
The watch shows an **IP:port** and a **6-digit code**. On the PC:

```bash
adb pair 192.168.1.20:41263      # IP:port from the pairing dialog
# "Enter pairing code:" -> type the code shown on the watch
```

adb usually connects automatically afterwards. If not, use the IP:port from the **main screen** of "Wireless debugging" (a different port than for pairing):

```bash
adb connect 192.168.1.20:35195
adb devices                       # the watch must be listed as "device"
```

> Tip: `error: protocol fault` means the adb server had only just started. Reopen the pairing dialog on the watch and run `adb pair` again with the new port.

### 5. Install the app

```bash
adb install -r HR_Bridge-watch.apk
```

### 6. Enter the PC's address

The app has **no default target**. Enter your PC's IP once (the PC app shows it under *Auf der Uhr* = "on the watch"):

- **On the watch:** open the app → scroll down → field **"PC (IP:Port)"**, e.g. `192.168.1.10:5555` (only editable while stopped). The port is optional and defaults to 5555.
- **Or over adb:**
  ```bash
  adb shell am start -n de.hrbridge.watch/.MainActivity --es target 192.168.1.10:5555
  ```

### 7. Choose the transport: Wi-Fi or phone

At the bottom of the app: button **"Weg: WLAN direkt"** (Wi-Fi) / **"Weg: über Handy"** (phone). It can only be switched while stopped.

| | Wi-Fi (*WLAN direkt*) | Phone (*über Handy*, recommended) |
|---|---|---|
| Watch battery | Wi-Fi stays on, ~25 mAh/h extra | Wi-Fi off, uses the Bluetooth link |
| Needs | Watch in your home Wi-Fi | Phone connected via Bluetooth **and** in your home Wi-Fi |
| Protocol | UDP | TCP |
| Status line on the watch | `WLAN · UDP · 123` | `Bluetooth (Handy) · TCP · 123` |

For phone mode **turn the watch's Wi-Fi off** (Settings → Connections → Wi-Fi), otherwise Wear OS still prefers Wi-Fi. The PC then sees the data coming from the **phone's** IP.

Over adb: `adb shell am start -n de.hrbridge.watch/.MainActivity --es via phone` (or `--es via wifi`).

### 8. Start and grant permissions

Tap **Start** in the app and allow:
- **Heart rate / body sensors** (required)
- **Notifications** (for the ongoing notification while measuring)

The watch now shows your BPM and below it the network, protocol and number of values sent, e.g. `Bluetooth (Handy) · TCP · 42`. While measuring, an ongoing notification "Sendet Puls an …" ("sending heart rate to …") is shown.

### 9. Disable battery optimization (recommended)

So that One UI does not stop the measurement during long streams:

```bash
adb shell dumpsys deviceidle whitelist +de.hrbridge.watch
adb shell cmd appops set de.hrbridge.watch RUN_ANY_IN_BACKGROUND allow
```

Undo: `adb shell dumpsys deviceidle whitelist -de.hrbridge.watch`
(or on the watch: **Settings → Apps → HR Bridge → Battery**).

### 10. Clean up

You can turn **wireless debugging** off again afterwards (saves battery). The app stays installed. For updates, repeat steps 4–5.

### Everyday use

- Tap **Start** → measures and sends, also with the display off
- Tap **Stopp** → ends measurement, connection and wake lock
- After rebooting the watch, tap **Start** once

> **Battery:** while measuring, the heart rate sensor and CPU stay active, in Wi-Fi mode the Wi-Fi radio too. Fine for streams of a few hours, not meant for all-day use. Phone mode lasts considerably longer.

## Set up the PC app

### 1. Open the firewall

The PC app listens on **port 5555, UDP (Wi-Fi mode) and TCP (phone mode)**. Allow both.

**Windows:** on first start Windows Firewall asks. **Allow "Private networks"** and you are done (the rule covers the app, so UDP and TCP). If you dismissed the prompt, run in an admin PowerShell:

```powershell
New-NetFirewallRule -DisplayName "HR Bridge UDP" -Direction Inbound -Protocol UDP -LocalPort 5555 -Profile Private -Action Allow
New-NetFirewallRule -DisplayName "HR Bridge TCP" -Direction Inbound -Protocol TCP -LocalPort 5555 -Profile Private -Action Allow
```

Your home network has to be set as a **private** network in Windows (Settings → Network & internet → Wi-Fi/Ethernet → network profile type).

**Linux:** if a firewall is active (several distributions enable `ufw` or `firewalld` by default), allow your home network only. Replace `192.168.1.0/24` with your own subnet:

```bash
sudo ufw allow from 192.168.1.0/24 to any port 5555 proto udp comment 'HR Bridge UDP'
sudo ufw allow from 192.168.1.0/24 to any port 5555 proto tcp comment 'HR Bridge TCP'
```

`firewalld`:

```bash
sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=192.168.1.0/24 port port=5555 protocol=udp accept'
sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=192.168.1.0/24 port port=5555 protocol=tcp accept'
sudo firewall-cmd --reload
```

### 2. Start the app

**Linux:**

```bash
chmod +x HR_Bridge-x86_64.AppImage
./HR_Bridge-x86_64.AppImage
```

Tip: put it in `~/Applications/` so desktop environments like KDE can add it to the menu.

**Windows:** double-click `HR_Bridge-windows-x64.exe`. The .exe is not signed, so SmartScreen shows "Windows protected your PC" the first time → **More info → Run anyway**. The first start takes a few seconds because the app unpacks itself.

### 3. Settings in the window

| Label | Meaning |
|---|---|
| **Empfangs-IP** (listen IP) | IP the PC listens on. `0.0.0.0` = all networks (default). The list shows all IPv4 addresses of the PC; you can type your own. ↻ refreshes the list. |
| **Port** | Must match the port on the watch (default 5555). Used for UDP and TCP. |
| **Übernehmen** (apply) | Applies IP/port immediately and saves them |
| **Auf der Uhr** (on the watch) | Enter this address in the watch app |
| **OBS-Browser** | Overlay server on/off, URL for OBS |
| **OBS-Textdatei** (text file) | Path of the text file for OBS |

Settings file: `~/.config/hr-bridge/config.json` (Windows: `%APPDATA%\hr-bridge\config.json`)

### Headless

For autostart or a machine without a desktop there is a command-line variant (Python standard library only):

```bash
python3 desktop/hr_bridge_cli.py --port 5555 --http-port 8765 --csv heartrate.csv
```

## Add it to OBS

**Option A: overlay (recommended)**
Add source → **Browser** → URL `http://localhost:8765/`, width **400**, height **120**.
Shows a heart beating with your pulse on a transparent background. Without data it turns grey and shows `--`.

**Option B: your own text style**
Add source → **Text (FreeType 2)** (Windows: **Text (GDI+)**) → **Read from file** → `~/.local/share/hr-bridge/heartrate.txt` (Windows: `%APPDATA%\hr-bridge\heartrate.txt`).

**Option C: your own tools**
`curl http://localhost:8765/hr` →
```json
{"bpm": 78, "live": true, "age": 0.6, "acc": 3, "source": "192.168.1.20", "transport": "TCP", "via": "phone"}
```

> The PC app has to be running for OBS to get values. Overlay and JSON are only reachable locally (`127.0.0.1`).

## Build it yourself

### Watch app

Needs JDK 17+ and the Android SDK (platform 36, build tools).

```bash
cd watch-app
echo "sdk.dir=$HOME/Android/Sdk" > local.properties
./gradlew assembleDebug
# -> app/build/outputs/apk/debug/app-debug.apk
```

Optionally bake a default target into the build (still changeable on the watch):

```bash
./gradlew assembleDebug -PpcHost=192.168.1.10 -PpcPort=5555
```

Install straight onto the connected watch: `./gradlew installDebug`

| | Version |
|---|---|
| Android Gradle Plugin | 9.5.3 (built-in Kotlin) |
| Gradle | 9.9.3 (wrapper) |
| compileSdk / targetSdk / minSdk | 36 / 35 / 30 |

### PC app (Linux AppImage)

Needs PySide6, PyInstaller and appimagetool:

```bash
mkdir -p ~/.local/opt/hr-bridge-build && cd ~/.local/opt/hr-bridge-build
uv venv venv && uv pip install --python venv/bin/python pyside6 pyinstaller
curl -L -o appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x appimagetool

cd -   # back to the repository
./desktop/build-appimage.sh
# -> desktop/dist/HR_Bridge-x86_64.AppImage
```

Run straight from source (PySide6 must be installed):

```bash
python3 desktop/hr_bridge_app.py
```

### PC app (Windows)

[`desktop/build-windows.ps1`](desktop/build-windows.ps1) needs nothing preinstalled: it fetches `uv`, then Python 3.13, PySide6 and PyInstaller, builds a single `.exe` and runs a smoke test (sends test values like the watch over UDP and TCP and checks the answer). On a Windows PC:

```powershell
powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
# -> desktop\dist\HR_Bridge-windows-x64.exe
```

[`.gitlab-ci.yml`](.gitlab-ci.yml) runs the same script on a GitLab Windows runner (shell executor, tag `windows`) and uploads the `.exe` to the package registry for tagged versions.

## Troubleshooting

| Problem | Solution |
|---|---|
| Watch: "Erst die IP des PCs eintragen" | No target set yet. Enter the PC's IP (step 6). |
| Watch: "Warte auf WLAN …" (waiting for Wi-Fi) | Wi-Fi mode, but the watch is not on Wi-Fi. Check Settings → Connections → Wi-Fi, or switch to phone mode. |
| Watch: "…: verbinde TCP …" (connecting) or "Fehler: TCP: …" | Phone mode: allow TCP 5555 in the **firewall**. Is the phone in your home Wi-Fi? Is the PC's IP correct on the watch? |
| Phone mode, but the watch still shows `WLAN · …` | The watch's Wi-Fi is still on and Wear OS uses it as the default network. Turn Wi-Fi off on the watch. |
| Watch shows `… · 123` (counting up), PC shows "Warte auf die Uhr" (waiting for the watch) | **Firewall** (see above), wrong IP on the watch, or watch/phone in another network / guest Wi-Fi. Test: `sudo tcpdump -ni any port 5555` |
| PC: "Port … konnte nicht geöffnet werden" (could not open port) | Is the app/CLI already running? Pick another port (and change it on the watch). |
| PC: OBS browser "Address already in use" | Port 8765 is taken, usually by a second instance. |
| "Kein Hautkontakt" (no skin contact) | Wear the watch tighter, clean the sensor. The first seconds after starting are normal. |
| Measurement stops after a long time | Disable battery optimization (step 9). |
| `adb pair`: `protocol fault` | Reopen the pairing dialog, new port, try again. |
| `adb devices` shows `offline` | `adb disconnect`, pair the watch again. |
| Windows: tray icon not visible | Windows 11 puts new icons into the overflow (**^** next to the clock). To always show it: Settings → Personalization → Taskbar → Other system tray icons → **HR Bridge** on. |
| Windows: watch is sending, app shows nothing | Windows Firewall: add rules for UDP and TCP 5555 and set the network to **Private** (see above). |
| `Failed to register with host portal` on start | Harmless; the AppImage is not registered as a system app. |

Watch logs: `adb logcat --pid=$(adb shell pidof de.hrbridge.watch)`

## Technical details

**Protocol:** the watch sends one JSON value per second to `PC-IP:5555`:

- **Wi-Fi mode:** one UDP datagram per value
- **Phone mode:** one persistent TCP connection, one JSON line (terminated by `\n`) per value; after a disconnect the watch reconnects every 5 s

```json
{"bpm": 78, "acc": 3, "seq": 1234, "age": 0.4, "via": "phone"}
```

| Field | Meaning |
|---|---|
| `bpm` | Heart rate, `0` = no skin contact / no value yet |
| `acc` | Sensor accuracy (`SensorManager.SENSOR_STATUS_*`, 3 = high, -1 = no contact) |
| `seq` | Sequence number |
| `age` | Seconds since the last sensor value, `-1` = none yet |
| `via` | `wifi` or `phone`, the transport selected on the watch |

**Why TCP through the phone and UDP over Wi-Fi?** The Wear OS / Samsung Bluetooth proxy forwards TCP connections into the home network reliably (tested); for UDP that is not guaranteed. On Wi-Fi, UDP is simpler: no connection setup, and a lost datagram goes unnoticed at one value per second.

The PC treats a value as "live" when `bpm > 0` and the last message is less than 5 s old.

**Watch app:**
- Heart rate sensor via `SensorManager` (`TYPE_HEART_RATE`), permission `BODY_SENSORS` (Wear OS 6 maps it to `health.READ_HEART_RATE`)
- Foreground service of type `health` + `PARTIAL_WAKE_LOCK`
- Wi-Fi mode: `ConnectivityManager.requestNetwork(TRANSPORT_WIFI)`, the UDP socket is bound to that network
- Phone mode: `registerDefaultNetworkCallback`, TCP socket over the default network (the phone's Bluetooth proxy)
- No libraries besides the Android framework (APK about 2.5 MB)

**PC app:** Python 3 + PySide6 (Qt 6); UDP via `QUdpSocket` and TCP via `QTcpServer` on the same port; overlay served by a small HTTP server on `127.0.0.1`. Linux: AppImage built with PyInstaller + appimagetool. Windows: single .exe built with PyInstaller (`--onefile`).

## Project structure

```
.
├── watch-app/                  Wear OS app (Kotlin, Gradle)
│   └── app/src/main/
│       ├── AndroidManifest.xml
│       └── java/de/hrbridge/watch/
│           ├── MainActivity.kt      UI, permissions, target IP
│           ├── HeartRateService.kt  reads the sensor, sends via UDP (Wi-Fi) or TCP (phone)
│           └── Prefs.kt             saved target IP/port and transport
├── desktop/                    PC side
│   ├── hr_bridge_app.py        desktop app (Qt)
│   ├── hr_bridge_cli.py        headless variant
│   ├── overlay.html            OBS browser source
│   ├── hr-bridge.png / .ico    icons
│   ├── build-appimage.sh       builds the AppImage (Linux)
│   └── build-windows.ps1       builds the .exe (Windows)
└── .gitlab-ci.yml              Windows build on a GitLab runner
```

## License

[MIT](LICENSE)
