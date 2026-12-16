"""Token consumption and cost per agent, straight from gen_ai.usage.* span attributes.
Usage: python scripts/tokens.py [before after]"""
import sys
from collections import defaultdict
from rich.console import Console
from rich.table import Table
from common import load_spans, traces_for, llm_spans, cost, PRICE_IN, PRICE_OUT

C = Console(width=146, highlight=False)


def per_agent(run, spans):
    tr = {k: v for k, v in traces_for(run, spans).items() if v}
    agg = defaultdict(lambda: {"calls": 0, "in": 0, "out": 0, "cached": 0, "sec": 0.0})
    for sp in tr.values():
        for s in llm_spans(sp):
            a = s["attrs"]; g = agg[s["service"]]
            g["calls"] += 1; g["in"] += a.get("gen_ai.usage.input_tokens", 0); g["out"] += a.get("gen_ai.usage.output_tokens", 0)
            g["cached"] += a.get("gen_ai.usage.cache_read.input_tokens", 0) or 0; g["sec"] += s["end"] - s["start"]
    return tr, agg


def main():
    runs = sys.argv[1:] or ["before", "after"]
    spans = load_spans()
    for run in runs:
        tr, agg = per_agent(run, spans)
        if not tr:
            continue
        n = len(tr); tin = sum(g["in"] for g in agg.values()); tout = sum(g["out"] for g in agg.values())
        t = Table(title=f"Tokens per agent, run '{run}' ({n} requests)", title_justify="left")
        for col in ("agent", "LLM calls", "input tokens", "output tokens", "share of input", "input per request", "LLM seconds"):
            t.add_column(col, justify="left" if col == "agent" else "right")
        for svc, g in sorted(agg.items(), key=lambda x: -x[1]["in"]):
            t.add_row(svc, str(g["calls"]), f'{g["in"]:,}', f'{g["out"]:,}', f'{g["in"] / tin:.0%}', f'{g["in"] / n:,.0f}', f'{g["sec"]:,.0f}')
        t.add_row("[bold]total[/]", str(sum(g["calls"] for g in agg.values())), f"[bold]{tin:,}[/]", f"{tout:,}", "100%", f"{tin / n:,.0f}", f'{sum(g["sec"] for g in agg.values()):,.0f}')
        C.print(t)
        c = cost(tin, tout) / n * 1000
        C.print(f"  cost at an example hosted price (USD {PRICE_IN} in / {PRICE_OUT} out per million tokens): USD {c:.2f} per 1,000 quotes; "
                f"cache-read input tokens (llama.cpp prompt cache) {sum(g['cached'] for g in agg.values()):,}\n")


if __name__ == "__main__":
    main()
