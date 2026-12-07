#!/usr/bin/env python3
"""
HR Bridge – desktop app.

Receives the heart rate from the watch app (UDP and TCP on the same port),
shows it in a small window and provides it to OBS (browser source + text file).
The UI strings are German.
"""
import json
import math
import os
import socket
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QFont, QGuiApplication, QIcon, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtNetwork import (QAbstractSocket, QHostAddress, QNetworkInterface, QTcpServer,
                               QUdpSocket)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QSpinBox, QSystemTrayIcon, QVBoxLayout, QWidget)

APP_NAME = "HR Bridge"
STALE_AFTER = 5.0
HISTORY_SECONDS = 120
HEART_RED = QColor(0xE5, 0x39, 0x50)

if sys.platform == "win32":
    # Windows: everything lives in %APPDATA%\hr-bridge
    CONFIG_DIR = DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "hr-bridge"
else:
    CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hr-bridge"
    DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "hr-bridge"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULTS = {
    "listen_ip": "0.0.0.0",
    "udp_port": 5555,
    "http_port": 8765,
    "overlay": True,
    "on_top": False,
}


def resource(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text()))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))


def primary_ip() -> str | None:
    """IP the PC uses to reach the LAN (no packet is actually sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return None


def local_ipv4() -> list[str]:
    ips = []
    for a in QNetworkInterface.allAddresses():
        if a.protocol() == QAbstractSocket.NetworkLayerProtocol.IPv4Protocol and not a.isLoopback():
            ips.append(a.toString())
    prim = primary_ip()
    ips.sort(key=lambda ip: (ip != prim, not ip.startswith("192.168."), ip))
    return ips


# ---------------------------------------------------------------- State

class HrState:
    def __init__(self):
        self.lock = threading.Lock()
        self.bpm = 0
        self.acc = None
        self.ts = 0.0
        self.src = None
        self.transport = None
        self.via = None

    def update(self, bpm: int, acc, src: str, transport: str, via=None):
        with self.lock:
            self.bpm, self.acc, self.ts, self.src = bpm, acc, time.time(), src
            self.transport, self.via = transport, via

    def snapshot(self) -> dict:
        with self.lock:
            bpm, acc, ts, src = self.bpm, self.acc, self.ts, self.src
            transport, via = self.transport, self.via
        age = time.time() - ts if ts else None
        live = age is not None and age < STALE_AFTER and bpm > 0
        return {"bpm": bpm if live else None, "live": live,
                "age": round(age, 1) if age is not None else None,
                "acc": acc, "source": src, "transport": transport, "via": via}


STATE = HrState()


# ---------------------------------------------------------------- OBS-Overlay

class OverlayHandler(BaseHTTPRequestHandler):
    page = b""

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/hr":
            body, ctype = json.dumps(STATE.snapshot()).encode(), "application/json"
        elif path in ("/", "/overlay"):
            body, ctype = self.page, "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class OverlayServer:
    def __init__(self):
        self.httpd = None
        OverlayHandler.page = resource("overlay.html").read_bytes()

    def start(self, port: int) -> str | None:
        self.stop()
        try:
            self.httpd = ThreadingHTTPServer(("127.0.0.1", port), OverlayHandler)
        except OSError as e:
            self.httpd = None
            return str(e)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return None

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


# ---------------------------------------------------------------- Widgets

def heart_path(rect: QRectF) -> QPainterPath:
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    p = QPainterPath()
    p.moveTo(x + w / 2, y + h * 0.95)
    p.cubicTo(x - w * 0.05, y + h * 0.55, x + w * 0.05, y - h * 0.05, x + w / 2, y + h * 0.25)
    p.cubicTo(x + w * 0.95, y - h * 0.05, x + w * 1.05, y + h * 0.55, x + w / 2, y + h * 0.95)
    return p


class HeartWidget(QWidget):
    """Heart that beats in time with the pulse."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(72, 72)
        self.bpm = 0
        self.phase = 0.0
        self.last = time.monotonic()
        t = QTimer(self)
        t.timeout.connect(self._tick)
        t.start(16)

    def _tick(self):
        now = time.monotonic()
        if self.bpm > 0:
            self.phase = (self.phase + (now - self.last) * self.bpm / 60.0) % 1.0
        self.last = now
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.bpm > 0:
            ph = self.phase
            scale = 1 + 0.16 * math.exp(-((ph - 0.12) ** 2) / 0.004) + 0.08 * math.exp(-((ph - 0.36) ** 2) / 0.004)
            color = HEART_RED
        else:
            scale, color = 1.0, QColor(128, 128, 128)
        s = 52 * scale
        rect = QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s)
        p.fillPath(heart_path(rect), color)


class Sparkline(QWidget):
    """History of the last two minutes."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(80)
        self.points: deque[tuple[float, int]] = deque()

    def add(self, bpm: int):
        now = time.time()
        self.points.append((now, bpm))
        while self.points and now - self.points[0][0] > HISTORY_SECONDS:
            self.points.popleft()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(4, 6, -4, -14)
        grid = self.palette().mid().color()
        p.setPen(QPen(grid, 1, Qt.DotLine))
        p.drawLine(r.bottomLeft(), r.bottomRight())
        if len(self.points) < 2:
            return
        vals = [b for _, b in self.points]
        lo, hi = min(vals) - 5, max(vals) + 5
        now = time.time()
        path = QPainterPath()
        for i, (t, b) in enumerate(self.points):
            x = r.left() + r.width() * (1 - (now - t) / HISTORY_SECONDS)
            y = r.bottom() - (b - lo) / (hi - lo) * r.height()
            path.lineTo(x, y) if i else path.moveTo(x, y)
        p.setPen(QPen(HEART_RED, 2))
        p.drawPath(path)
        p.setPen(self.palette().placeholderText().color())
        f = p.font()
        f.setPointSizeF(f.pointSizeF() * 0.8)
        p.setFont(f)
        p.drawText(QPointF(r.left(), self.height() - 2), f"2 min · min {min(vals)} · max {max(vals)}")


# ---------------------------------------------------------------- Main window

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())

        self.udp = QUdpSocket(self)
        self.udp.readyRead.connect(self._read_packets)
        # TCP on the same port: also passes proxies that do not forward UDP
        # (e.g. watch -> Bluetooth -> phone -> PC).
        self.tcp = QTcpServer(self)
        self.tcp.newConnection.connect(self._tcp_new)
        self._tcp_clients = []
        self.overlay = OverlayServer()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.txt_file = DATA_DIR / "heartrate.txt"
        self._last_txt = None
        self._last_sample = 0.0

        # --- Display
        self.heart = HeartWidget()
        self.bpm_label = QLabel("--")
        f = QFont()
        f.setPointSize(44)
        f.setBold(True)
        self.bpm_label.setFont(f)
        unit = QLabel("bpm")
        unit.setStyleSheet("font-size: 16px;")
        top = QHBoxLayout()
        top.addWidget(self.heart)
        top.addSpacing(8)
        top.addWidget(self.bpm_label)
        top.addWidget(unit, 0, Qt.AlignBottom)
        top.addStretch()

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.graph = Sparkline()

        # --- Settings
        self.ip_box = QComboBox()
        self.ip_box.setEditable(True)
        self.ip_box.setToolTip("Auf welcher IP der PC auf die Uhr hört.\n0.0.0.0 = alle Netzwerke")
        self.port_box = QSpinBox()
        self.port_box.setRange(1, 65535)
        self.port_box.setValue(int(self.cfg["udp_port"]))
        apply_btn = QPushButton("Übernehmen")
        apply_btn.clicked.connect(self.apply_settings)
        refresh_btn = QPushButton("↻")
        refresh_btn.setToolTip("Netzwerk-IPs neu einlesen")
        refresh_btn.setFixedWidth(32)
        refresh_btn.clicked.connect(self._fill_ips)
        self._fill_ips()

        ip_row = QHBoxLayout()
        ip_row.addWidget(self.ip_box, 1)
        ip_row.addWidget(refresh_btn)

        self.watch_hint = QLabel()
        self.watch_hint.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.overlay_cb = QCheckBox()
        self.overlay_cb.setChecked(bool(self.cfg["overlay"]))
        self.overlay_cb.toggled.connect(self._toggle_overlay)
        self.overlay_label = QLabel()
        self.overlay_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        ov_row = QHBoxLayout()
        ov_row.addWidget(self.overlay_cb)
        ov_row.addWidget(self.overlay_label, 1)

        txt_label = QLabel(str(self.txt_file))
        txt_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        txt_label.setWordWrap(True)

        self.ontop_cb = QCheckBox("Immer im Vordergrund")
        self.ontop_cb.setChecked(bool(self.cfg["on_top"]))
        self.ontop_cb.toggled.connect(self._toggle_on_top)

        form = QFormLayout()
        form.addRow("Empfangs-IP:", ip_row)
        form.addRow("Port (UDP+TCP):", self.port_box)
        form.addRow("", apply_btn)
        form.addRow("Auf der Uhr:", self.watch_hint)
        form.addRow("OBS-Browser:", ov_row)
        form.addRow("OBS-Textdatei:", txt_label)
        form.addRow("", self.ontop_cb)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)

        root = QVBoxLayout()
        root.addLayout(top)
        root.addWidget(self.status)
        root.addWidget(self.graph)
        root.addWidget(line)
        root.addLayout(form)
        w = QWidget()
        w.setLayout(root)
        self.setCentralWidget(w)
        self.resize(420, 470)

        quit_act = QAction(self)
        quit_act.setShortcut("Ctrl+Q")
        quit_act.triggered.connect(self.close)
        self.addAction(quit_act)

        self._tray_text = None
        self.tray = self._make_tray()

        self.apply_settings(initial=True)
        self._toggle_overlay(self.overlay_cb.isChecked())
        self._toggle_on_top(self.ontop_cb.isChecked())

        timer = QTimer(self)
        timer.timeout.connect(self._refresh)
        timer.start(250)
        self._refresh()

    # --- System tray

    def _make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(app_icon(), self)
        menu = QMenu(self)
        menu.addAction("Fenster anzeigen", self._show_window)
        menu.addSeparator()
        menu.addAction("Beenden", QApplication.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_clicked)
        tray.setToolTip(APP_NAME)
        tray.show()
        return tray

    def _tray_clicked(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self._show_window()

    def _show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # --- Settings

    def _fill_ips(self):
        current = self.ip_box.currentText() or self.cfg["listen_ip"]
        self.ip_box.clear()
        self.ip_box.addItem("0.0.0.0")
        for ip in local_ipv4():
            self.ip_box.addItem(ip)
        idx = self.ip_box.findText(current)
        if idx >= 0:
            self.ip_box.setCurrentIndex(idx)
        else:
            self.ip_box.setEditText(current)

    def apply_settings(self, initial=False):
        ip = self.ip_box.currentText().strip() or "0.0.0.0"
        port = self.port_box.value()
        addr = QHostAddress(ip)
        if addr.isNull():
            QMessageBox.warning(self, APP_NAME, f"„{ip}“ ist keine gültige IP-Adresse.")
            return
        self.udp.close()
        self.tcp.close()
        for c in self._tcp_clients:
            c.abort()
        self._tcp_clients.clear()
        if not self.tcp.listen(addr, port):
            print(f"TCP {ip}:{port}: {self.tcp.errorString()}", file=sys.stderr)
        ok = self.udp.bind(addr, port, QUdpSocket.ShareAddress | QUdpSocket.ReuseAddressHint)
        if not ok:
            msg = f"Port {port} auf {ip} konnte nicht geöffnet werden:\n{self.udp.errorString()}"
            if initial:
                self.status.setText(msg)
            else:
                QMessageBox.warning(self, APP_NAME, msg)
            self.bind_error = msg
        else:
            self.bind_error = None
            self.cfg.update(listen_ip=ip, udp_port=port)
            save_config(self.cfg)
        shown_ip = ip if ip != "0.0.0.0" else (primary_ip() or "IP-des-PCs")
        self.watch_hint.setText(f"<b>{shown_ip}:{port}</b>")
        self._refresh()

    def _toggle_overlay(self, on: bool):
        self.cfg["overlay"] = on
        save_config(self.cfg)
        port = int(self.cfg["http_port"])
        if on:
            err = self.overlay.start(port)
            self.overlay_label.setText(f"Fehler: {err}" if err else f"http://localhost:{port}/")
        else:
            self.overlay.stop()
            self.overlay_label.setText("aus")

    def _toggle_on_top(self, on: bool):
        self.cfg["on_top"] = on
        save_config(self.cfg)
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) == on:
            return
        # Changing window flags recreates the native window and hides it.
        # Show it again only if it was visible before (not during startup).
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        if visible:
            self.show()

    # --- Data

    def _read_packets(self):
        while self.udp.hasPendingDatagrams():
            dg = self.udp.receiveDatagram(2048)
            try:
                msg = json.loads(bytes(dg.data()))
                bpm = int(msg.get("bpm", 0))
            except (ValueError, TypeError, AttributeError):
                continue
            STATE.update(bpm, msg.get("acc"), dg.senderAddress().toString().removeprefix("::ffff:"),
                         "UDP", msg.get("via"))

    def _tcp_new(self):
        while self.tcp.hasPendingConnections():
            c = self.tcp.nextPendingConnection()
            self._tcp_clients.append(c)
            c.readyRead.connect(lambda c=c: self._tcp_read(c))
            c.disconnected.connect(lambda c=c: self._tcp_gone(c))

    def _tcp_gone(self, c):
        if c in self._tcp_clients:
            self._tcp_clients.remove(c)
        c.deleteLater()

    def _tcp_read(self, c):
        while c.canReadLine():
            line = bytes(c.readLine()).strip()
            if len(line) > 2048:
                c.abort()
                return
            try:
                msg = json.loads(line)
                bpm = int(msg.get("bpm", 0))
            except (ValueError, TypeError, AttributeError):
                continue
            STATE.update(bpm, msg.get("acc"), c.peerAddress().toString().removeprefix("::ffff:"),
                         "TCP", msg.get("via"))

    def _refresh(self):
        snap = STATE.snapshot()
        live = snap["live"]
        self.bpm_label.setText(str(snap["bpm"]) if live else "--")
        self.heart.bpm = snap["bpm"] if live else 0

        if self.bind_error:
            text = self.bind_error
        elif snap["age"] is None:
            text = "Warte auf die Uhr … (auf der Uhr in HR Bridge auf Start tippen)"
        elif live:
            way = {"phone": "über Handy", "wifi": "WLAN direkt"}.get(snap["via"], "")
            text = f"Verbunden mit {snap['source']} ({snap['transport']}{', ' + way if way else ''})"
        elif snap["age"] < STALE_AFTER:
            text = f"Uhr {snap['source']} sendet, aber kein Hautkontakt"
        else:
            text = f"Keine Daten seit {int(snap['age'])} s (zuletzt von {snap['source']})"
        self.status.setText(text)

        if live and time.time() - self._last_sample >= 1.0:
            self.graph.add(snap["bpm"])
            self._last_sample = time.time()

        txt = str(snap["bpm"]) if live else "--"
        if txt != self._last_txt:
            tmp = self.txt_file.with_name(self.txt_file.name + ".tmp")
            try:
                tmp.write_text(txt, encoding="utf-8")
                os.replace(tmp, self.txt_file)
                self._last_txt = txt
            except OSError:
                pass

        self.setWindowTitle(f"♥ {snap['bpm']} – {APP_NAME}" if live else APP_NAME)

        if self.tray and txt != self._tray_text:
            self._tray_text = txt
            self.tray.setIcon(tray_icon(snap["bpm"] if live else None))
            self.tray.setToolTip(f"{APP_NAME}: {txt} bpm" if live else f"{APP_NAME}: keine Daten")

    def closeEvent(self, e):
        self.overlay.stop()
        self.udp.close()
        self.tcp.close()
        if self.tray:
            self.tray.hide()
        super().closeEvent(e)
        QApplication.quit()


ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def heart_pixmap(size: int, color: QColor = HEART_RED, text: str | None = None) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    m = size * 0.04
    p.fillPath(heart_path(QRectF(m, m * 1.5, size - 2 * m, size - 2 * m)), color)
    if text:
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(size * (0.46 if len(text) < 3 else 0.36)))
        p.setFont(f)
        p.setPen(Qt.white)
        p.drawText(QRectF(0, -size * 0.04, size, size), Qt.AlignCenter, text)
    p.end()
    return pm


def app_icon() -> QIcon:
    """Heart icon in every size Windows/KDE need for taskbar and title bar."""
    icon = QIcon()
    for s in ICON_SIZES:
        icon.addPixmap(heart_pixmap(s))
    return icon


def tray_icon(bpm: int | None) -> QIcon:
    """Tray icon: heart with the current BPM, grey while there is no data."""
    icon = QIcon()
    for s in (16, 20, 24, 32, 40, 48, 64):
        if bpm:
            icon.addPixmap(heart_pixmap(s, HEART_RED, str(bpm)))
        else:
            icon.addPixmap(heart_pixmap(s, QColor(140, 140, 140)))
    return icon


def main():
    if sys.platform == "win32":
        # Own taskbar icon instead of the Python one (Windows AppUserModelID)
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("hrbridge.desktop")
    else:
        QGuiApplication.setDesktopFileName("hr-bridge")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
