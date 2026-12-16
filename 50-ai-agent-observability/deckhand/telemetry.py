"""OpenTelemetry setup: one tracer, many backends.

The agent code only talks to OpenTelemetry. Where the spans go is decided here,
from the OBS_SINKS environment variable (comma separated):
  file      -> traces/spans.jsonl (always handy for scripts and tests)
  phoenix   -> Arize Phoenix, OTLP over HTTP (self hosted, local)
  langfuse  -> Langfuse, OTLP over HTTP (self hosted, Docker)
  langsmith -> LangSmith cloud, OTLP over HTTP (needs your own API key)
"""
import base64, json, os
from pathlib import Path
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

ROOT = Path(__file__).resolve().parent.parent


class JsonlExporter(SpanExporter):
    """Writes every finished span as one JSON line. Plain files make traces testable."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans):
        with self.path.open("a") as f:
            for s in spans:
                f.write(json.dumps({
                    "trace_id": format(s.context.trace_id, "032x"),
                    "span_id": format(s.context.span_id, "016x"),
                    "parent_id": format(s.parent.span_id, "016x") if s.parent else None,
                    "name": s.name,
                    "start_ns": s.start_time, "end_ns": s.end_time,
                    "status": s.status.status_code.name,
                    "status_message": s.status.description,
                    "attributes": dict(s.attributes or {}),
                    "events": [{"name": e.name, "attributes": dict(e.attributes or {})} for e in s.events],
                }) + "\n")
        return SpanExportResult.SUCCESS


def _otlp(endpoint, headers=None):
    return OTLPSpanExporter(endpoint=endpoint, headers=headers or {}, timeout=10)


def setup(service="deckhand"):
    sinks = [s.strip() for s in os.getenv("OBS_SINKS", "file").split(",") if s.strip()]
    provider = TracerProvider(resource=Resource.create({
        "service.name": service,
        "service.version": "0.5.0",
        "deployment.environment": "local",
        "openinference.project.name": os.getenv("PHOENIX_PROJECT", "copperwick-deckhand"),
    }))
    if "file" in sinks:
        provider.add_span_processor(SimpleSpanProcessor(JsonlExporter(os.getenv("TRACE_FILE", ROOT / "traces" / ("spans_fixed.jsonl" if os.getenv("DECKHAND_FIXES") == "1" else "spans.jsonl")))))
    if "phoenix" in sinks:
        base = os.getenv("PHOENIX_URL", "http://127.0.0.1:16150")
        provider.add_span_processor(BatchSpanProcessor(_otlp(base + "/v1/traces")))
    if "langfuse" in sinks:
        base = os.getenv("LANGFUSE_HOST", "http://127.0.0.1:13150")
        pair = os.environ["LANGFUSE_PUBLIC_KEY"] + ":" + os.environ["LANGFUSE_SECRET_KEY"]
        auth = "Basic " + base64.b64encode(pair.encode()).decode()
        provider.add_span_processor(BatchSpanProcessor(_otlp(base + "/api/public/otel/v1/traces", {"Authorization": auth})))
    if "langsmith" in sinks:
        # LangSmith accepts OTLP at <api url>/otel/v1/traces with an x-api-key header.
        base = os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")
        headers = {"x-api-key": os.environ["LANGSMITH_API_KEY"]}
        if os.getenv("LANGSMITH_PROJECT"):
            headers["Langsmith-Project"] = os.environ["LANGSMITH_PROJECT"]
        provider.add_span_processor(BatchSpanProcessor(_otlp(base + "/otel/v1/traces", headers)))
    trace.set_tracer_provider(provider)
    return provider, sinks
