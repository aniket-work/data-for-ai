"""A tiny stand-in for Copperwick's reservation system (127.0.0.1:18750).

Two bookings live on a shard that times out. That is the realistic part:
the upstream answers 503 for them, every time.
"""
import json, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent.parent / "data" / "bookings.json").read_text())
UNHEALTHY_SHARD = {"CW5307", "CW8036"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        parts = self.path.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "bookings":
            ref = parts[1].upper()
            if ref in UNHEALTHY_SHARD:
                time.sleep(0.4)
                return self._send(503, {"error": "reservation shard 3 timed out"})
            if ref in DATA:
                return self._send(200, dict(ref=ref, **DATA[ref]))
            return self._send(404, {"error": "no such booking"})
        if self.path == "/health":
            return self._send(200, {"ok": True})
        self._send(404, {"error": "not found"})

    def _send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 18750), Handler).serve_forever()
