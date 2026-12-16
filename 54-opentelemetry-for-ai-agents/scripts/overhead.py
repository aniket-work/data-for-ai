"""What does tracing cost? Span creation time with the real SDK pipeline, and trace size with and without prompt capture."""
import json, os, time
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry import trace
from common import load_spans, traces_for, root, ROOT


class Null(SpanExporter):
    def export(self, spans):
        return SpanExportResult.SUCCESS


def bench(tracer, n=20000):
    t = time.perf_counter()
    for i in range(n):
        with tracer.start_as_current_span("chat qwen3-4b", attributes={"gen_ai.operation.name": "chat", "gen_ai.request.model": "qwen3-4b",
                                                                       "gen_ai.usage.input_tokens": 1636, "gen_ai.usage.output_tokens": 150}):
            pass
    return (time.perf_counter() - t) / n * 1e6


def main():
    p = TracerProvider(); p.add_span_processor(BatchSpanProcessor(Null(), max_queue_size=50000))
    on = min(bench(p.get_tracer("x")) for _ in range(3))
    off = min(bench(trace.NoOpTracerProvider().get_tracer("x")) for _ in range(3))
    spans = load_spans(); tr = {k: v for k, v in traces_for("before", spans).items() if v}
    per = sum(len(v) for v in tr.values()) / len(tr)
    wall = sum(root(v)["end"] - root(v)["start"] for v in tr.values()) / len(tr)
    size_full = sum(len(json.dumps([s["attrs"] for s in v])) for v in tr.values()) / len(tr)
    size_lean = sum(len(json.dumps([{k: x for k, x in s["attrs"].items() if not k.endswith("messages") and not k.endswith("arguments")} for s in v])) for v in tr.values()) / len(tr)
    print(f"span cost with the SDK: {on:.1f} microseconds (tracing off: {off:.1f})")
    print(f"spans per request: {per:.0f}  ->  {per * on / 1000:.2f} ms of tracing per request ({per * on / 1e6 / wall * 100:.4f}% of the time; LLM calls dominate)")
    (ROOT / "reports").mkdir(exist_ok=True)
    json.dump({"span_us": round(on, 1), "noop_us": round(off, 2), "spans_per_req": round(per), "ms_per_req": round(per * on / 1000, 2),
               "pct_of_request": round(per * on / 1e6 / wall * 100, 4), "kb_full": round(size_full / 1024, 1), "kb_lean": round(size_lean / 1024, 1)},
              open(ROOT / "reports" / "overhead.json", "w"), indent=1)
    print(f"attribute payload per trace: {size_full / 1024:.1f} KB with prompts captured, {size_lean / 1024:.1f} KB without ({size_full / size_lean:.0f}x)")


if __name__ == "__main__":
    main()
