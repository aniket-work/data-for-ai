"""Read the collector's file export (OTLP JSON) and rebuild traces. Backend agnostic: it is the same data Jaeger and Phoenix get."""
import json, statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPANS = ROOT / "traces" / "collector" / "spans.jsonl"
# Example hosted price for a small model, USD per million tokens (an assumption for the math, not a quote).
PRICE_IN, PRICE_OUT = 0.15, 0.60


def _val(v):
    if "arrayValue" in v:
        return [_val(x) for x in v["arrayValue"].get("values", [])]
    k, x = next(iter(v.items())) if v else (None, None)
    return int(x) if k == "intValue" else x


def load_spans(path=SPANS):
    spans = {}
    for line in open(path):
        d = json.loads(line)
        for rs in d.get("resourceSpans", []):
            res = {a["key"]: _val(a["value"]) for a in rs["resource"].get("attributes", [])}
            for ss in rs.get("scopeSpans", []):
                for s in ss.get("spans", []):
                    spans[s["spanId"]] = {
                        "trace": s["traceId"], "id": s["spanId"], "parent": s.get("parentSpanId") or None,
                        "name": s["name"], "service": res.get("service.name", "?").replace("thistle-", ""),
                        "variant": res.get("thistle.variant"), "kind": s.get("kind"),
                        "start": int(s["startTimeUnixNano"]) / 1e9, "end": int(s["endTimeUnixNano"]) / 1e9,
                        "attrs": {a["key"]: _val(a["value"]) for a in s.get("attributes", [])},
                        "error": s.get("status", {}).get("code") == "STATUS_CODE_ERROR" or s.get("status", {}).get("code") == 2,
                    }
    return list(spans.values())


def runs(name):
    p = ROOT / "runs" / f"{name}.jsonl"
    return [json.loads(l) for l in open(p)] if p.exists() else []


def traces_for(name, spans=None):
    """{request id: [spans]} for one run file (before, after, before_r2, after_r2)."""
    spans = spans if spans is not None else load_spans()
    by_trace = defaultdict(list)
    for s in spans:
        by_trace[s["trace"]].append(s)
    return {r["id"]: by_trace.get(r["trace_id"], []) for r in runs(name)}


def root(spans):
    return next(s for s in spans if s["parent"] is None)


def dur(s):
    return s["end"] - s["start"]


def category(s, by_id=None):
    """LLM <agent>, tool <name>, or glue. Spans under a tool (its HTTP calls, the backend) count as that tool."""
    if by_id:
        x = s
        while x is not None and x["attrs"].get("gen_ai.operation.name") not in ("chat", "execute_tool"):
            x = by_id.get(x["parent"])
        s = x if x is not None else s
    a = s["attrs"]; op = a.get("gen_ai.operation.name")
    if op == "chat":
        return f"LLM {s['service']}"
    if op == "execute_tool":
        return f"tool {a.get('gen_ai.tool.name')}"
    return "glue (HTTP, code)"


def critical_path(spans):
    """Jaeger-style critical path: walk back from the end of each span through the child that finished last.
    Returns [(span, seconds of its own time on the critical path)]."""
    kids = defaultdict(list)
    for s in spans:
        kids[s["parent"]].append(s)
    out = []

    def walk(s, end):
        t = end
        for c in sorted(kids[s["id"]], key=lambda c: c["end"], reverse=True):
            if c["start"] >= t or c["end"] <= s["start"]:
                continue
            ce = min(c["end"], t)
            if ce < t:
                out.append((s, t - ce))
            walk(c, ce)
            t = max(c["start"], s["start"])
        if t > s["start"]:
            out.append((s, t - s["start"]))
    r = root(spans)
    walk(r, r["end"])
    return out


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return 0
    i = (len(xs) - 1) * q
    lo = int(i); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def llm_spans(spans):
    return [s for s in spans if s["attrs"].get("gen_ai.operation.name") == "chat"]


def cost(tin, tout):
    return tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT
