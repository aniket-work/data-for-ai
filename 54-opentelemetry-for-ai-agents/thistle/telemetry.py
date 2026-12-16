"""OpenTelemetry setup shared by every Thistlegate service.

Each process (web client, three agents, backend) is its own OpenTelemetry *service*.
Spans leave the process over OTLP to ONE place: the OpenTelemetry Collector.
The collector decides which backends get them (Jaeger, Phoenix, a file). The code never knows.
Trace context crosses process boundaries in the W3C 'traceparent' HTTP header.
"""
import json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
import requests
from opentelemetry import trace, propagate, context
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.trace import SpanKind, Status, StatusCode

VARIANT = os.getenv("THISTLE_VARIANT", "before")
OTLP = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:14554")   # the collector, not a backend


def setup(service):
    provider = TracerProvider(resource=Resource.create({
        "service.name": service,
        "service.namespace": "thistlegate",
        "service.version": "1.0" if VARIANT == "before" else "1.1",
        "deployment.environment.name": "local",
        "thistle.variant": VARIANT,
    }))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=OTLP + "/v1/traces", timeout=10)))
    trace.set_tracer_provider(provider)
    return trace.get_tracer("thistlegate")


def http_call(method, url, body=None, timeout=300):
    """Outgoing HTTP: a CLIENT span, plus the W3C traceparent header so the callee joins the same trace."""
    tracer = trace.get_tracer("thistlegate")
    u = urlparse(url)
    with tracer.start_as_current_span(method, kind=SpanKind.CLIENT, attributes={
            "http.request.method": method, "url.full": url, "server.address": u.hostname, "server.port": u.port}) as span:
        headers = {}
        propagate.inject(headers)                      # adds traceparent: 00-<trace id>-<span id>-01
        r = requests.request(method, url, json=body, headers=headers, timeout=timeout)
        span.set_attribute("http.response.status_code", r.status_code)
        if r.status_code >= 500:
            span.set_status(Status(StatusCode.ERROR, f"HTTP {r.status_code}"))
        return r


class TracedHandler(BaseHTTPRequestHandler):
    """Incoming HTTP: read traceparent, continue the caller's trace in a SERVER span."""
    routes = {}            # (method, path prefix) -> fn(handler, path, query, body) -> (status, dict)

    def log_message(self, *a):
        pass

    def _handle(self, method):
        u = urlparse(self.path)
        body = None
        if method == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        fn = next((f for (m, p), f in self.routes.items() if m == method and u.path.startswith(p)), None)
        ctx = propagate.extract(dict(self.headers))
        tracer = trace.get_tracer("thistlegate")
        route = next((p for (m, p) in self.routes if m == method and u.path.startswith(p)), u.path)
        with tracer.start_as_current_span(f"{method} {route}", context=ctx, kind=SpanKind.SERVER, attributes={
                "http.request.method": method, "url.path": u.path, "http.route": route}) as span:
            try:
                status, out = fn(self, u.path, u.query, body) if fn else (404, {"error": "not found"})
            except Exception as e:  # noqa: BLE001
                span.record_exception(e); span.set_status(Status(StatusCode.ERROR, str(e)))
                status, out = 500, {"error": str(e)}
            span.set_attribute("http.response.status_code", status)
            if status >= 500:
                span.set_status(Status(StatusCode.ERROR, f"HTTP {status}"))
        data = json.dumps(out).encode()
        self.send_response(status); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


def serve(port, routes):
    TracedHandler.routes = routes
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("127.0.0.1", port), TracedHandler).serve_forever()


def run_in_context(fn, *args):
    """Thread pools do not carry the current span; capture it so parallel work stays in the trace."""
    ctx = context.get_current()
    def wrapped():
        token = context.attach(ctx)
        try:
            return fn(*args)
        finally:
            context.detach(token)
    return wrapped
