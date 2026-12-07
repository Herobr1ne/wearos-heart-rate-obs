#!/usr/bin/env python3
"""
HR Bridge – headless command-line receiver (e.g. for servers or autostart).

Receives the heart rate from the watch app and provides it to OBS:
  * UDP and TCP on the same port (default 5555):
      - watch in "Wi-Fi" mode   -> UDP, one JSON datagram per value
      - watch in "phone" mode   -> TCP, one JSON line per value
  * heartrate.txt            -> OBS "Text (FreeType 2)" with "Read from file"
  * http://localhost:8765/   -> OBS "Browser" source (ready-made overlay)
  * http://localhost:8765/hr -> JSON for your own tools

Python standard library only, nothing to install. Console output is German.
"""
import argparse
import json
import os
import socket
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
STALE_AFTER = 5.0  # seconds without a valid value -> "--"

_lock = threading.Lock()
_state = {"bpm": 0, "acc": None, "ts": 0.0, "src": None, "transport": None, "via": None}
_seen: set[tuple[str, str]] = set()
_csv = None


def snapshot() -> dict:
    with _lock:
        s = dict(_state)
    age = time.time() - s["ts"] if s["ts"] else None
    live = age is not None and age < STALE_AFTER and s["bpm"] > 0
    return {
        "bpm": s["bpm"] if live else None,
        "live": live,
        "age": round(age, 1) if age is not None else None,
        "acc": s["acc"],
        "source": s["src"],
        "transport": s["transport"],
        "via": s["via"],
    }


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def handle(raw: bytes, src: str, transport: str) -> None:
    """One reading from the watch, received via UDP or TCP."""
    try:
        msg = json.loads(raw)
        bpm = int(msg.get("bpm", 0))
    except (ValueError, TypeError, AttributeError):
        return
    with _lock:
        _state.update(bpm=bpm, acc=msg.get("acc"), ts=time.time(), src=src,
                      transport=transport, via=msg.get("via"))
        new = (src, transport) not in _seen
        _seen.add((src, transport))
    if new:
        way = {"phone": "über Handy", "wifi": "WLAN direkt"}.get(msg.get("via"), "")
        print(f"\n[{transport.lower()}] Uhr verbunden: {src} {('(' + way + ')') if way else ''}", flush=True)
    print(f"\r♥ {bpm if bpm > 0 else '--':>3} bpm ({transport})   ", end="", flush=True)
    if _csv and bpm > 0:
        _csv.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')},{bpm},{transport}\n")
        _csv.flush()


def udp_loop(port: int) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", port))
    while True:
        data, addr = sock.recvfrom(2048)
        handle(data, addr[0], "UDP")


class TcpHandler(socketserver.StreamRequestHandler):
    def handle(self):
        while True:
            line = self.rfile.readline(2048)
            if not line:
                return
            handle(line, self.client_address[0], "TCP")


class TcpServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def file_loop(outfile: Path) -> None:
    last = None
    while True:
        snap = snapshot()
        text = str(snap["bpm"]) if snap["live"] else "--"
        if text != last:
            write_atomic(outfile, text)
            last = text
        time.sleep(0.25)


class Handler(BaseHTTPRequestHandler):
    overlay = b""

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/hr":
            body = json.dumps(snapshot()).encode()
            ctype = "application/json"
        elif path in ("/", "/overlay"):
            body = self.overlay
            ctype = "text/html; charset=utf-8"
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


def main() -> None:
    global _csv
    ap = argparse.ArgumentParser(description="Puls von der Uhr empfangen und für OBS bereitstellen")
    ap.add_argument("--port", "--udp-port", dest="port", type=int, default=5555,
                    help="Port, an den die Uhr sendet, UDP und TCP (Standard 5555)")
    ap.add_argument("--http-port", type=int, default=8765, help="Port für Overlay/JSON (Standard 8765)")
    ap.add_argument("--file", type=Path, default=HERE / "heartrate.txt", help="Textdatei für OBS")
    ap.add_argument("--csv", type=Path, default=None, help="Optional: jeden Wert als CSV mitschreiben")
    args = ap.parse_args()

    Handler.overlay = (HERE / "overlay.html").read_bytes()
    write_atomic(args.file, "--")
    if args.csv:
        _csv = args.csv.open("a", encoding="utf-8")

    tcp = TcpServer(("0.0.0.0", args.port), TcpHandler)
    threading.Thread(target=tcp.serve_forever, daemon=True).start()
    threading.Thread(target=udp_loop, args=(args.port,), daemon=True).start()
    threading.Thread(target=file_loop, args=(args.file,), daemon=True).start()
    print(f"[uhr] warte auf Port {args.port} (UDP für „WLAN direkt“, TCP für „über Handy“) …", flush=True)

    httpd = ThreadingHTTPServer(("127.0.0.1", args.http_port), Handler)
    print(f"[obs] Browser-Quelle: http://localhost:{args.http_port}/")
    print(f"[obs] Textdatei:      {args.file}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbeendet")


if __name__ == "__main__":
    main()
