# ♥ HR Bridge – Wear-OS-Puls für OBS

[English](README.md) · **Deutsch**

Zeigt den Puls einer **Wear-OS-Uhr** (z. B. Galaxy Watch 4/5/6/7) live auf dem **PC (Linux oder Windows)** an und stellt ihn für **OBS** als Overlay bereit. Keine Cloud, kein Konto, keine Fremd-App, keine Handy-App nötig. Alles bleibt im Heimnetz.

```
                     „WLAN direkt“: UDP 5555
┌──────────────────┐ ─────────────────────────────────────────▶ ┌──────────────────────┐   localhost   ┌───────────┐
│ Wear-OS-Uhr      │                                            │ HR Bridge (PC)       │ ────────────▶ │ OBS       │
│ App "HR Bridge"  │ ── Bluetooth ──▶ Handy ── WLAN, TCP 5555 ─▶ │ Anzeige + Verlauf    │  Browser/Text │ Overlay   │
└──────────────────┘          „über Handy“ (spart Akku)         └──────────────────────┘               └───────────┘
```

Den Weg stellst du auf der Uhr um. **„Über Handy“ spart deutlich Akku**, weil das WLAN der Uhr aus bleiben kann. Laut Akku-Statistik einer Galaxy Watch 6 Classic kostet „WLAN direkt“ rund 25 mAh pro Stunde allein fürs WLAN, grob eine Verdopplung des Verbrauchs. Über das Handy läuft es über die Bluetooth-Verbindung, die ohnehin besteht. Dafür braucht es **keine eigene Handy-App**: die Weiterleitung von Wear OS bzw. Galaxy Wearable reicht die Verbindung durch.

## Inhalt

- [Funktionen](#funktionen)
- [Voraussetzungen](#voraussetzungen)
- [Download](#download)
- [Uhr-App installieren und einrichten](#uhr-app-installieren-und-einrichten)
- [PC-App einrichten](#pc-app-einrichten)
- [In OBS einbinden](#in-obs-einbinden)
- [Selbst bauen](#selbst-bauen)
- [Fehlersuche](#fehlersuche)
- [Technische Details](#technische-details)
- [Projektstruktur](#projektstruktur)
- [Lizenz](#lizenz)

> **Hinweis:** Die Oberfläche der Apps ist auf Englisch. Die Bezeichnungen unten sind deshalb englisch, z. B. **„Via: Wi-Fi“** (= WLAN direkt) und **„Via: Phone“** (= über Handy).

## Funktionen

**Uhr-App (Wear OS)**
- Liest den Pulssensor der Uhr und sendet jede Sekunde den aktuellen Wert an den PC
- **Zwei Wege, umschaltbar:**
  - **WLAN direkt**: Uhr fordert WLAN an, sendet per UDP direkt an den PC. Geht auch ohne Handy.
  - **Über Handy**: kein WLAN auf der Uhr, Senden per TCP über die Bluetooth-Verbindung zum Handy. Spart Akku; das Handy muss in der Nähe und im Heimnetz sein.
- Läuft als Vordergrunddienst weiter, auch wenn das Display aus ist oder die App verlassen wurde
- Ziel-IP und Port direkt auf der Uhr einstellbar (oder per adb)

**PC-App (Linux-AppImage oder Windows-.exe)**
- Großer Puls mit Herz, das im Takt schlägt, plus Verlauf der letzten 2 Minuten (min/max)
- Empfängt beide Wege gleichzeitig (UDP und TCP auf demselben Port) und zeigt an, worüber die Daten kommen
- Status: verbunden / kein Hautkontakt / keine Daten seit X Sekunden
- **Empfangs-IP und Port einstellbar**, zeigt an, was auf der Uhr eingetragen werden muss
- OBS-Browserquelle unter `http://localhost:8765/` (ein-/ausschaltbar)
- Textdatei für OBS-Textquellen (`~/.local/share/hr-bridge/heartrate.txt`, Windows: `%APPDATA%\hr-bridge\heartrate.txt`)
- JSON-Schnittstelle `http://localhost:8765/hr` für eigene Tools
- **Symbol im Infobereich** (Tray) mit dem aktuellen Puls; Klick blendet das Fenster ein/aus, Rechtsklick → Beenden
- „Always on top“ (immer im Vordergrund), Einstellungen werden gespeichert
- Kommandozeilen-Variante ohne Oberfläche (nur Python-Standardbibliothek)

## Voraussetzungen

| | |
|---|---|
| **Uhr** | Wear OS 3 oder neuer mit Pulssensor, z. B. Galaxy Watch 4 oder neuer. Getestet: **Galaxy Watch 6 Classic (SM-R960), Wear OS 6 / Android 16**. Ältere Tizen-Modelle (Watch 3, Active 2) gehen **nicht**. |
| **PC** | Linux x86_64 (getestet mit KDE Plasma 6) oder Windows 10/11 x64 |
| **Netz** | Uhr (bzw. Handy) und PC im **selben WLAN/LAN** (kein Gast-WLAN mit Client-Isolation) |
| **Modus „über Handy“** | Ein Android-Handy, das über die Begleit-App (Galaxy Wearable / Wear OS) mit der Uhr gekoppelt ist. Muss kein Samsung-Handy sein. |
| **Einmalig** | `adb` (Android Platform-Tools) zum Installieren der App auf der Uhr |

## Download

Fertige Dateien gibt es unter **[Releases](https://github.com/Herobr1ne/wearos-heart-rate-obs/releases)**:

- `HR_Bridge-watch.apk`: App für die Uhr
- `HR_Bridge-x86_64.AppImage`: PC-App für Linux
- `HR_Bridge-windows-x64.exe`: PC-App für Windows (einzelne .exe, keine Installation)

## Uhr-App installieren und einrichten

Die App ist nicht im Play Store, sie wird einmalig per **WLAN-Debugging** mit `adb` installiert.

### 1. adb auf dem PC installieren

Über die Paketverwaltung:

```bash
sudo pacman -S android-tools        # Arch-basiert
sudo apt install adb                 # Debian / Ubuntu
```

oder die offiziellen [Platform-Tools](https://developer.android.com/tools/releases/platform-tools) entpacken.

**Windows:** `winget install Google.PlatformTools` oder die [Platform-Tools](https://developer.android.com/tools/releases/platform-tools) als ZIP entpacken und `adb.exe` in diesem Ordner aus PowerShell aufrufen (`.\adb.exe pair …`). Alle `adb`-Befehle unten funktionieren unter Windows genauso.

### 2. Uhr ins WLAN bringen

Auf der Uhr: **Einstellungen → Verbindungen → WLAN** → dasselbe Netz wie der PC auswählen.

### 3. Entwickleroptionen freischalten

1. **Einstellungen → Info zur Uhr → Softwareinformationen**
2. **7× auf „Softwareversion“ tippen**, bis „Entwicklermodus aktiviert“ erscheint
3. **Einstellungen → Entwickleroptionen**:
   - **ADB-Debugging** → an
   - **Debugging über WLAN** → an

### 4. Uhr mit dem PC koppeln

Auf der Uhr: **Entwickleroptionen → Debugging über WLAN → Neues Gerät koppeln**.
Die Uhr zeigt eine **IP:Port** und einen **6-stelligen Code** an. Auf dem PC:

```bash
adb pair 192.168.1.20:41263      # IP:Port aus dem Kopplungsfenster
# "Enter pairing code:" -> Code von der Uhr eingeben
```

Danach verbindet sich adb meist automatisch. Falls nicht, mit IP:Port vom **Hauptbildschirm** von „Debugging über WLAN“ (anderer Port als beim Koppeln!):

```bash
adb connect 192.168.1.20:35195
adb devices                       # Uhr muss als "device" erscheinen
```

> Tipp: Kommt `error: protocol fault`, war der adb-Server gerade erst gestartet. Kopplungsfenster auf der Uhr neu öffnen und `adb pair` mit dem neuen Port wiederholen.

### 5. App installieren

```bash
adb install -r HR_Bridge-watch.apk
```

### 6. Ziel-PC eintragen

Die App hat **kein voreingestelltes Ziel**. Die IP des PCs einmal eintragen (die PC-App zeigt sie unter **„Enter on watch:“** an):

- **Auf der Uhr:** App öffnen → nach unten scrollen → Feld **„PC (IP:Port)“**, z. B. `192.168.1.10:5555` (nur möglich, solange gestoppt). Der Port ist optional, Standard ist 5555.
- **Oder per adb:**
  ```bash
  adb shell am start -n de.hrbridge.watch/.MainActivity --es target 192.168.1.10:5555
  ```

### 7. Weg wählen: WLAN direkt oder über Handy

Ganz unten in der App: Knopf **„Via: Wi-Fi“** (WLAN direkt) / **„Via: Phone“** (über Handy) (nur umschaltbar, solange gestoppt).

| | WLAN direkt | Über Handy (empfohlen) |
|---|---|---|
| Akku der Uhr | WLAN bleibt an, ~25 mAh/h extra | WLAN aus, nutzt die Bluetooth-Verbindung |
| Braucht | Uhr im Heim-WLAN | Handy per Bluetooth verbunden **und** im Heim-WLAN |
| Protokoll | UDP | TCP |
| Status auf der Uhr | `Wi-Fi · UDP · 123` | `Phone · TCP · 123` |

Für „über Handy“ das **WLAN der Uhr ausschalten** (Einstellungen → Verbindungen → WLAN), sonst nimmt die Uhr trotzdem WLAN. Der PC sieht die Daten dann vom **Handy** kommen (dessen IP).

Per adb: `adb shell am start -n de.hrbridge.watch/.MainActivity --es via phone` (bzw. `--es via wifi`).

### 8. Starten und Berechtigungen erlauben

In der App auf **Start** tippen und erlauben:
- **Herzfrequenz / Körpersensoren** (Pflicht)
- **Benachrichtigungen** (für die Daueranzeige während der Messung)

Die Uhr zeigt jetzt den Puls und darunter Weg, Protokoll und Anzahl gesendeter Werte, z. B. `Phone · TCP · 42`. Solange gemessen wird, steht eine feste Benachrichtigung „Sending heart rate to …“ auf der Uhr.

### 9. Akku-Optimierung ausschalten (empfohlen)

Damit One UI die Messung bei langen Streams nicht beendet:

```bash
adb shell dumpsys deviceidle whitelist +de.hrbridge.watch
adb shell cmd appops set de.hrbridge.watch RUN_ANY_IN_BACKGROUND allow
```

Rückgängig: `adb shell dumpsys deviceidle whitelist -de.hrbridge.watch`
(oder auf der Uhr: **Einstellungen → Apps → HR Bridge → Akku**).

### 10. Aufräumen

**Debugging über WLAN** kann danach wieder ausgeschaltet werden (spart Akku). Die App bleibt installiert. Für Updates einfach Schritt 4–5 wiederholen.

### Bedienung im Alltag

- **Start** tippen → misst und sendet, auch bei ausgeschaltetem Display
- **Stop** tippen → beendet Messung, Verbindung und Wakelock
- Nach einem Neustart der Uhr einmal **Start** tippen

> **Akku:** Während der Messung bleiben Pulssensor und CPU aktiv, im Modus „WLAN direkt“ zusätzlich das WLAN. Für Streams von einigen Stunden kein Problem, für Dauerbetrieb über den ganzen Tag nicht gedacht. „Über Handy“ hält deutlich länger.

## PC-App einrichten

### 1. Firewall öffnen

Die PC-App empfängt auf **Port 5555, UDP („WLAN direkt“) und TCP („über Handy“)**. Am besten beide freigeben.

**Windows:** Beim ersten Start fragt die Windows-Firewall nach. **„Private Netzwerke“ erlauben**, dann ist alles erledigt (die Regel gilt für die App, also UDP und TCP). Wurde die Abfrage weggeklickt, in einer Admin-PowerShell:

```powershell
New-NetFirewallRule -DisplayName "HR Bridge UDP" -Direction Inbound -Protocol UDP -LocalPort 5555 -Profile Private -Action Allow
New-NetFirewallRule -DisplayName "HR Bridge TCP" -Direction Inbound -Protocol TCP -LocalPort 5555 -Profile Private -Action Allow
```

Das Heimnetz muss in Windows als **privates** Netzwerk eingestuft sein (Einstellungen → Netzwerk und Internet → WLAN/Ethernet → Netzwerkprofil).

**Linux:** Bei aktiver Firewall (einige Distributionen haben `ufw` oder `firewalld` standardmäßig an) nur fürs Heimnetz freigeben. `192.168.1.0/24` durch das eigene Netz ersetzen:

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

### 2. App starten

**Linux:**

```bash
chmod +x HR_Bridge-x86_64.AppImage
./HR_Bridge-x86_64.AppImage
```

Tipp: in `~/Applications/` ablegen, dann können Desktops wie KDE es ins Startmenü aufnehmen.

**Windows:** `HR_Bridge-windows-x64.exe` doppelklicken. Die .exe ist nicht signiert, daher zeigt SmartScreen beim ersten Mal „Der Computer wurde durch Windows geschützt“ → **Weitere Informationen → Trotzdem ausführen**. Der erste Start dauert ein paar Sekunden, weil sich die App entpackt.

### 3. Einstellungen im Fenster

| Feld | Bedeutung |
|---|---|
| **Listen IP** | Auf welcher IP der PC lauscht. `0.0.0.0` = alle Netzwerke (Standard). Liste zeigt alle IPv4-Adressen des PCs, eigene Eingabe möglich. ↻ liest die Liste neu ein. |
| **Port** | Muss zum Port auf der Uhr passen (Standard 5555). Gilt für UDP und TCP. |
| **Apply** | Wendet IP/Port sofort an und speichert sie |
| **Enter on watch** | Diese Adresse in der Uhr-App eintragen |
| **OBS browser** | Overlay-Server an/aus, URL für OBS |
| **OBS text file** | Pfad der Textdatei für OBS |

Einstellungen: `~/.config/hr-bridge/config.json` (Windows: `%APPDATA%\hr-bridge\config.json`)

### Ohne Oberfläche

Für Autostart oder einen Rechner ohne Desktop gibt es die Kommandozeilen-Variante (nur Python-Standardbibliothek):

```bash
python3 desktop/hr_bridge_cli.py --port 5555 --http-port 8765 --csv puls.csv
```

## In OBS einbinden

**Variante A: Overlay (empfohlen)**
Quelle hinzufügen → **Browser** → URL `http://localhost:8765/`, Breite **400**, Höhe **120**.
Zeigt ein schlagendes Herz im Puls-Takt, Hintergrund transparent. Ohne Daten wird es grau mit „--“.

**Variante B: eigener Text-Stil**
Quelle hinzufügen → **Text (FreeType 2)** (Windows: **Text (GDI+)**) → **Aus Datei lesen** → `~/.local/share/hr-bridge/heartrate.txt` (Windows: `%APPDATA%\hr-bridge\heartrate.txt`).

**Variante C: eigene Tools**
`curl http://localhost:8765/hr` →
```json
{"bpm": 78, "live": true, "age": 0.6, "acc": 3, "source": "192.168.1.20", "transport": "TCP", "via": "phone"}
```

> Die PC-App muss laufen, damit OBS Werte bekommt. Overlay und JSON sind nur lokal (`127.0.0.1`) erreichbar.

## Selbst bauen

### Uhr-App

Benötigt JDK 17+ und das Android SDK (Platform 36, Build-Tools).

```bash
cd watch-app
echo "sdk.dir=$HOME/Android/Sdk" > local.properties
./gradlew assembleDebug
# -> app/build/outputs/apk/debug/app-debug.apk
```

Optional ein Standard-Ziel einbauen (auf der Uhr trotzdem änderbar):

```bash
./gradlew assembleDebug -PpcHost=192.168.1.10 -PpcPort=5555
```

Direkt auf die verbundene Uhr installieren: `./gradlew installDebug`

| | Version |
|---|---|
| Android Gradle Plugin | 9.5.3 (eingebautes Kotlin) |
| Gradle | 9.9.3 (Wrapper) |
| compileSdk / targetSdk / minSdk | 36 / 35 / 30 |

### PC-App (Linux-AppImage)

Benötigt PySide6, PyInstaller und appimagetool:

```bash
mkdir -p ~/.local/opt/hr-bridge-build && cd ~/.local/opt/hr-bridge-build
uv venv venv && uv pip install --python venv/bin/python pyside6 pyinstaller
curl -L -o appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x appimagetool

cd -   # zurück ins Repo
./desktop/build-appimage.sh
# -> desktop/dist/HR_Bridge-x86_64.AppImage
```

Direkt aus dem Quellcode starten (PySide6 muss installiert sein):

```bash
python3 desktop/hr_bridge_app.py
```

### PC-App (Windows)

[`desktop/build-windows.ps1`](desktop/build-windows.ps1) braucht nichts vorinstalliert: es holt `uv`, darüber Python 3.13, PySide6 und PyInstaller, baut eine einzelne `.exe` und startet sie danach zur Probe (schickt Testwerte wie die Uhr per UDP und TCP und prüft die Antwort). Auf einem Windows-PC:

```powershell
powershell -ExecutionPolicy Bypass -File desktop\build-windows.ps1
# -> desktop\dist\HR_Bridge-windows-x64.exe
```

[`.gitlab-ci.yml`](.gitlab-ci.yml) führt dasselbe Skript auf einem GitLab-Windows-Runner aus (Shell-Executor, Tag `windows`) und lädt die `.exe` bei Versions-Tags in die Paket-Registry.

## Fehlersuche

| Problem | Lösung |
|---|---|
| Uhr zeigt „Enter your PC's IP first“ | Noch kein Ziel gesetzt. IP des PCs eintragen (Schritt 6). |
| Uhr zeigt „Waiting for Wi-Fi …“ | Modus „WLAN direkt“, aber Uhr ist nicht im WLAN. Einstellungen → Verbindungen → WLAN prüfen, oder auf „über Handy“ umstellen. |
| Uhr zeigt „…: connecting …“ bzw. „Error: TCP: …“ | Modus „über Handy“: TCP 5555 in der **Firewall** freigeben. Handy im Heim-WLAN? IP des PCs auf der Uhr richtig? |
| Modus „über Handy“, Uhr zeigt trotzdem `Wi-Fi · …` | WLAN der Uhr ist noch an, Wear OS nimmt dann WLAN als Standardnetz. Auf der Uhr WLAN ausschalten. |
| Uhr zeigt `… · 123` (zählt hoch), PC zeigt „Waiting for the watch“ | **Firewall** (siehe oben), falsche IP auf der Uhr, oder Uhr/Handy in anderem Netz/Gast-WLAN. Test: `sudo tcpdump -ni any port 5555` |
| PC: „Could not open port …“ | Läuft die App/CLI schon? Anderen Port wählen (auf der Uhr anpassen). |
| PC: OBS browser „Error: Address already in use“ | Port 8765 ist belegt, meist durch eine zweite Instanz. |
| „no skin contact“ | Uhr enger tragen, Sensor sauber machen. Die ersten Sekunden nach Start sind normal. |
| Messung hört nach längerer Zeit auf | Akku-Optimierung ausschalten (Schritt 9). |
| `adb pair`: `protocol fault` | Kopplungsfenster neu öffnen, neuer Port, nochmal. |
| `adb devices` zeigt `offline` | `adb disconnect`, Uhr neu koppeln. |
| Windows: Tray-Symbol nicht zu sehen | Windows 11 legt neue Symbole in den Überlauf (**^** neben der Uhr). Dauerhaft einblenden: Einstellungen → Personalisierung → Taskleiste → Weitere Symbole in der Taskleiste → **HR Bridge** an. |
| Windows: Uhr sendet, App zeigt nichts | Windows-Firewall: Regeln für UDP und TCP 5555 anlegen und Netzwerk auf **Privat** stellen (siehe oben). |
| Meldung `Failed to register with host portal` beim Start | Harmlos, kommt, weil das AppImage nicht als System-App registriert ist. |

Logs der Uhr: `adb logcat --pid=$(adb shell pidof de.hrbridge.watch)`

## Technische Details

**Protokoll:** Die Uhr schickt jede Sekunde einen Wert als JSON an `PC-IP:5555`:

- **WLAN direkt:** ein UDP-Paket pro Wert
- **Über Handy:** eine dauerhafte TCP-Verbindung, eine JSON-Zeile (mit `\n`) pro Wert; bei Abbruch baut die Uhr sie alle 5 s neu auf

```json
{"bpm": 78, "acc": 3, "seq": 1234, "age": 0.4, "via": "phone"}
```

| Feld | Bedeutung |
|---|---|
| `bpm` | Herzfrequenz, `0` = kein Hautkontakt / noch kein Wert |
| `acc` | Sensor-Genauigkeit (`SensorManager.SENSOR_STATUS_*`, 3 = hoch, -1 = kein Kontakt) |
| `seq` | Laufende Nummer |
| `age` | Sekunden seit dem letzten Sensorwert, `-1` = noch keiner |
| `via` | `wifi` oder `phone`, der eingestellte Weg auf der Uhr |

**Warum TCP über das Handy, UDP über WLAN?** Die Bluetooth-Weiterleitung von Wear OS/Samsung reicht TCP-Verbindungen zuverlässig ins Heimnetz durch (getestet), bei UDP ist das nicht gesichert. Im WLAN ist UDP einfacher: kein Verbindungsaufbau, ein verlorenes Paket fällt bei einem Wert pro Sekunde nicht auf.

Der PC wertet einen Wert als „live“, wenn `bpm > 0` und das letzte Paket jünger als 5 s ist.

**Uhr-App:**
- Pulssensor über `SensorManager` (`TYPE_HEART_RATE`), Berechtigung `BODY_SENSORS` (Wear OS 6 mappt sie auf `health.READ_HEART_RATE`)
- Vordergrunddienst Typ `health` + `PARTIAL_WAKE_LOCK`
- „WLAN direkt“: `ConnectivityManager.requestNetwork(TRANSPORT_WIFI)`, UDP-Socket wird an dieses Netz gebunden
- „Über Handy“: `registerDefaultNetworkCallback`, TCP-Socket über das Standardnetz (Bluetooth-Proxy des Handys)
- Keine Bibliotheken außer dem Android-Framework (APK ca. 2,5 MB)

**PC-App:** Python 3 + PySide6 (Qt 6), UDP über `QUdpSocket` und TCP über `QTcpServer` auf demselben Port, Overlay über einen kleinen HTTP-Server auf `127.0.0.1`. Linux: AppImage mit PyInstaller + appimagetool. Windows: einzelne .exe mit PyInstaller (`--onefile`).

## Projektstruktur

```
.
├── watch-app/                  Wear-OS-App (Kotlin, Gradle)
│   └── app/src/main/
│       ├── AndroidManifest.xml
│       └── java/de/hrbridge/watch/
│           ├── MainActivity.kt      Oberfläche, Berechtigungen, Ziel-IP
│           ├── HeartRateService.kt  Sensor lesen, per UDP (WLAN) oder TCP (Handy) senden
│           └── Prefs.kt             gespeicherte Ziel-IP/Port und Weg
├── desktop/                    PC-Seite
│   ├── hr_bridge_app.py        Desktop-App (Qt)
│   ├── hr_bridge_cli.py        Variante ohne Oberfläche
│   ├── overlay.html            OBS-Browserquelle
│   ├── hr-bridge.png / .ico    Icons
│   ├── build-appimage.sh       baut das AppImage (Linux)
│   └── build-windows.ps1       baut die .exe (Windows)
└── .gitlab-ci.yml              Windows-Build auf einem GitLab-Runner
```

## Lizenz

[MIT](LICENSE)
