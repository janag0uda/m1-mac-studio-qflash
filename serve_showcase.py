#!/usr/bin/env python3
"""Lightweight LAN/Tailscale read-only server for QFlash showcase.html + live /health telemetry."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import urllib.request

HTML_PATH = Path(__file__).resolve().parent / "showcase.html"
HTML_128K_PATH = Path(__file__).resolve().parent / "showcase-128k.html"
HEALTH_UPSTREAM = "http://127.0.0.1:8080/health"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/showcase", "/showcase.html", "/128k", "/showcase-128k", "/showcase-128k.html"):
            target = HTML_128K_PATH if "128k" in path else HTML_PATH
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)
        elif path == "/health":
            try:
                with urllib.request.urlopen(HEALTH_UPSTREAM, timeout=1.0) as r:
                    data = r.read()
                    status = r.status
            except Exception:
                data = b'{"status":"offline"}'
                status = 503
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_error(404)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", 8081), Handler)
    print("Serving QFlash showcase on http://0.0.0.0:8081", flush=True)
    srv.serve_forever()
