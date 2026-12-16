"""Before vs after, measured: latency, LLM calls, tokens, cost, and whether the quotes are still right.
Usage: python scripts/compare.py   (adds the second round of runs as a range when present)"""
import json
from rich.console import Console
from rich.table import Table
from common import load_spans, traces_for, llm_spans, dur, root, pct, cost, runs, ROOT

C = Console(width=146, highlight=False)


def stats(run, spans):
    tr = {k: v for k, v in traces_for(run, spans).items() if v}
    if not tr:
        return None
    wall = [dur(root(v)) for v in tr.values()]
    calls = sum(len(llm_spans(v)) for v in tr.values())
    tin = sum(s["attrs"].get("gen_ai.usage.input_tokens", 0) for v in tr.values() for s in llm_spans(v))
    tout = sum(s["attrs"].get("gen_ai.usage.output_tokens", 0) for v in tr.values() for s in llm_spans(v))
    rr = runs(run); n = len(tr)
    return {"n": n, "p50": pct(wall, .5), "p95": pct(wall, .95), "mean": sum(wall) / n, "calls": calls / n,
            "tokens": (tin + tout) / n, "tin": tin / n, "cost1k": cost(tin, tout) / n * 1000,
            "spans": sum(len(v) for v in tr.values()) / n, "ok": sum(r["ok"] for r in rr), "errors": sum(any(s["error"] for s in v) for v in tr.values())}


def main():
    spans = load_spans()
    S = {r: stats(r, spans) for r in ("before", "after", "before_r2", "after_r2")}
    b, a = S["before"], S["after"]
    t = Table(title="Before vs after reading the traces (12 quote requests each)", title_justify="left")
    for col in ("metric", "before", "after", "change"):
        t.add_column(col, justify="left" if col == "metric" else "right")
    def row(label, k, fmt, rng=True):
        ch = (a[k] - b[k]) / b[k] if b[k] else 0
        extra_b = f' ({S["before_r2"][k]:{fmt}} in round 2)' if rng and S["before_r2"] else ""
        extra_a = f' ({S["after_r2"][k]:{fmt}} in round 2)' if rng and S["after_r2"] else ""
        t.add_row(label, f"{b[k]:{fmt}}{extra_b}", f"{a[k]:{fmt}}{extra_a}", f"{ch:+.0%}")
    row("median latency, s", "p50", ".1f"); row("p95 latency, s", "p95", ".1f")
    row("LLM calls per request", "calls", ".1f", False); row("tokens per request", "tokens", ",.0f", False)
    row("USD per 1,000 quotes (example price)", "cost1k", ".2f", False); row("spans per trace", "spans", ".0f", False)
    t.add_row("quotes passing all checks", f'{b["ok"]}/{b["n"]}', f'{a["ok"]}/{a["n"]}', "")
    C.print(t)
    (ROOT / "reports").mkdir(exist_ok=True)
    json.dump(S, open(ROOT / "reports" / "compare.json", "w"), indent=1)


if __name__ == "__main__":
    main()
