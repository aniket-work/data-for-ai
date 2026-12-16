"""Where does the customer's waiting time go? Critical path time by category, summed over all 12 requests.
Usage: python scripts/critical_path.py [before after]"""
import sys
from collections import Counter
from rich.console import Console
from rich.table import Table
from common import load_spans, traces_for, critical_path, category, dur, root, pct, llm_spans

C = Console(width=146, highlight=False)


def summary(run, spans):
    tr = {k: v for k, v in traces_for(run, spans).items() if v}
    cp = Counter(); wall = []; work = []
    for rid, sp in tr.items():
        wall.append(dur(root(sp)))
        work.append(sum(dur(s) for s in llm_spans(sp)))
        by_id = {s["id"]: s for s in sp}
        for s, sec in critical_path(sp):
            cp[category(s, by_id)] += sec
    return tr, cp, wall, work


def main():
    runs = sys.argv[1:] or ["before", "after"]
    spans = load_spans()
    for run in runs:
        tr, cp, wall, work = summary(run, spans)
        if not tr:
            continue
        total = sum(wall)
        t = Table(title=f"Critical path, run '{run}': {len(tr)} requests, median {pct(wall, .5):.1f} s, p95 {pct(wall, .95):.1f} s", title_justify="left")
        t.add_column("category"); t.add_column("seconds on critical path", justify="right"); t.add_column("share", justify="right"); t.add_column("")
        for k, v in cp.most_common(8):
            t.add_row(k, f"{v:,.1f}", f"{v / total:.0%}", "█" * int(v / total * 50))
        C.print(t)
        C.print(f"  LLM busy time {sum(work):,.0f} s vs wall time {total:,.0f} s  (ratio {sum(work) / total:.2f}; above 1.0 means calls overlap)\n")


if __name__ == "__main__":
    main()
