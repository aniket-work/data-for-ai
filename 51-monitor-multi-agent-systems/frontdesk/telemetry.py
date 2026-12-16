"""OpenTelemetry setup: one tracer provider, several places to send spans.

The agents only talk to the OpenTelemetry API. OBS_SINKS (comma separated) decides where spans go:
  file      -> traces/spans_<mode>.jsonl (plain JSON lines, used by the monitor and the tests)
  langfuse  -> self hosted Langfuse, OTLP over HTTP (Docker, see langfuse/)
  otlp      -> any OTLP/HTTP collector at OTEL_EXPORTER_OTLP_ENDPOINT (Jaeger, Tempo, a vendor ...)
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
    """Writes every finished span as one JSON line, so scripts can monitor and test traces."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans):
        with self.path.open("a") as f:
            for s in spans:
                f.write(json.dumps({
                    "service": s.resource.attributes.get("service.name"),
                    "trace_id": format(s.context.trace_id, "032x"),
                    "span_id": format(s.context.span_id, "016x"),
                    "parent_id": format(s.parent.span_id, "016x") if s.parent else None,
                    "name": s.name, "kind": s.kind.name,
                    "start_ns": s.start_time, "end_ns": s.end_time,
                    "status": s.status.status_code.name, "status_message": s.status.description,
                    "attributes": {k: (list(v) if isinstance(v, tuple) else v) for k, v in (s.attributes or {}).items()},
                }) + "\n")
        return SpanExportResult.SUCCESS


def trace_file():
    if os.getenv("TRACE_FILE"):
        return Path(os.environ["TRACE_FILE"])
    return ROOT / "traces" / ("spans_guarded.jsonl" if os.getenv("GUARDS") == "1" else "spans_baseline.jsonl")


def setup(service="frontdesk"):
    sinks = [s.strip() for s in os.getenv("OBS_SINKS", "file").split(",") if s.strip()]
    provider = TracerProvider(resource=Resource.create({
        "service.name": service, "service.version": "0.51.0", "deployment.environment": "local"}))
    if "file" in sinks:
        provider.add_span_processor(SimpleSpanProcessor(JsonlExporter(trace_file())))
    if "langfuse" in sinks:
        base = os.getenv("LANGFUSE_HOST", "http://127.0.0.1:13251")
        pair = os.environ["LANGFUSE_PUBLIC_KEY"] + ":" + os.environ["LANGFUSE_SECRET_KEY"]
        auth = "Basic " + base64.b64encode(pair.encode()).decode()
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            endpoint=base + "/api/public/otel/v1/traces", headers={"Authorization": auth}, timeout=10)))
    if "otlp" in sinks:
        base = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:4318")
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=base + "/v1/traces", timeout=10)))
    trace.set_tracer_provider(provider)
    return provider, sinks
