"""Line diagnostics service (a separate process, like a real downstream system).

It continues the caller's trace: the W3C traceparent header joins its span to the agent's trace,
so one trace covers the supervisor, the specialist agents and this service.
BB-1006 sits behind an overloaded test queue: the service answers 503 after 3 seconds.
"""
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from opentelemetry import trace, propagate
from opentelemetry.trace import SpanKind, Status, StatusCode
from frontdesk import telemetry

provider, _ = telemetry.setup("brackenridge-diagnostics")
tracer = trace.get_tracer("brackenridge.diagnostics", "0.51.0")
RESULTS = {"BB-1008": {"result": "fail", "detail": "no sync: router hardware fault"}}
PORT = int(os.getenv("DIAG_PORT", "18751"))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        ctx = propagate.extract(dict(self.headers))
        acct = self.path.rsplit("/", 1)[-1]
        with tracer.start_as_current_span("GET /line/{account_id}", context=ctx, kind=SpanKind.SERVER) as sp:
            sp.set_attributes({"http.request.method": "GET", "url.path": self.path, "http.route": "/line/{account_id}",
                               "brackenridge.account_id": acct})
            if acct == "BB-1006":
                time.sleep(3)
                code, body = 503, {"error": "line test queue overloaded"}
                sp.set_status(Status(StatusCode.ERROR, "503 queue overloaded"))
                sp.set_attribute("error.type", "503")
            else:
                code, body = 200, RESULTS.get(acct, {"result": "pass", "sync_mbps": 940, "noise_margin_db": 9.5})
            sp.set_attribute("http.response.status_code", code)
            data = json.dumps(body).encode()
            try:
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)
            except BrokenPipeError:
                sp.set_attribute("brackenridge.client_gone", True)


if __name__ == "__main__":
    print("diagnostics on 127.0.0.1:%d" % PORT, flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
