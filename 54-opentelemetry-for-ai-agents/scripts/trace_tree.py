"""Print one request's trace as a tree: every agent, tool and LLM call across all services.
Spans on the critical path are marked with a star. Usage: python scripts/trace_tree.py Q02 before [--full]"""
import sys
from collections import defaultdict
from rich.console import Console
from common import traces_for, root, dur, critical_path

C = Console(width=146, highlight=False)
COL = {"web": "white", "concierge": "#C6F432", "estimator": "#3DA5FF", "scheduler": "#FFB547", "backend": "grey62"}


def main():
    rid, run = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "before"
    full = "--full" in sys.argv
    spans = traces_for(run)[rid]
    r = root(spans); t0 = r["start"]; T = dur(r)
    by_id = {s["id"]: s for s in spans}
    on_cp = set()
    for s, sec in critical_path(spans):           # a span is on the path if it, or anything it waits on, is
        x = s if sec > 0.02 else None
        while x is not None and x["id"] not in on_cp:
            on_cp.add(x["id"]); x = by_id.get(x["parent"])
    kids = defaultdict(list)
    for s in spans:
        kids[s["parent"]].append(s)
    keep = lambda s: full or s["attrs"].get("gen_ai.operation.name") or s["parent"] is None
    C.print(f"[bold]{rid}[/]  run={run}  trace {r['trace'][:16]}...  {T:.1f} s  {len(spans)} spans in {len({s['service'] for s in spans})} services")
    W = 40

    def show(s, depth):
        kid = sorted(kids[s["id"]], key=lambda c: c["start"])
        if keep(s):
            a = s["attrs"]; d = dur(s)
            x0 = int((s["start"] - t0) / T * W); x1 = max(x0 + 1, int((s["end"] - t0) / T * W))
            bar = " " * x0 + "█" * (x1 - x0) + " " * (W - x1)
            tok = f'in {a["gen_ai.usage.input_tokens"]:>5,} out {a["gen_ai.usage.output_tokens"]:>3}' if "gen_ai.usage.input_tokens" in a else ""
            star = "★" if s["id"] in on_cp else " "
            name = ("  " * depth + s["name"])[:50]
            err = " [red]503, retried[/]" if any(c["error"] for c in spans if c["parent"] == s["id"] or c["id"] == s["id"]) else ""
            C.print(f"{star} [{COL.get(s['service'], 'white')}]{s['service']:<10}[/] {name:<50} {d:6.1f}s [{COL.get(s['service'], 'white')}]{bar}[/] {tok}{err}")
            depth += 1
        # collapse runs of identical sibling tool calls in compact mode
        i = 0
        while i < len(kid):
            c = kid[i]; j = i
            while not full and j + 1 < len(kid) and kid[j + 1]["name"] == c["name"] and c["name"].startswith("execute_tool"):
                j += 1
            if j > i:
                grp = kid[i:j + 1]; span_t = max(g["end"] for g in grp) - min(g["start"] for g in grp)
                serial = span_t > 0.8 * sum(dur(g) for g in grp)
                x0 = int((grp[0]["start"] - t0) / T * W); x1 = max(x0 + 1, int((max(g["end"] for g in grp) - t0) / T * W))
                bar = " " * x0 + "█" * (x1 - x0) + " " * (W - x1)
                star = "★" if any(g["id"] in on_cp for g in grp) else " "
                name = ("  " * depth + f"{c['name']} x{len(grp)} {'serial' if serial else 'parallel'}")[:50]
                C.print(f"{star} [{COL.get(c['service'], 'white')}]{c['service']:<10}[/] {name:<50} {span_t:6.1f}s [{COL.get(c['service'], 'white')}]{bar}[/]")
            else:
                show(c, depth)
            i = j + 1
    show(r, 0)
    C.print("[dim]★ = on the critical path (the chain of work that decides how long the customer waits)[/]")


if __name__ == "__main__":
    main()
