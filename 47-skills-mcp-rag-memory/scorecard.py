"""Aggregates runs/base (accuracy, tokens, latency) and runs/after (freshness after data/change_data.py)."""
import sys, os, json, glob, statistics as st
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rich.console import Console; from rich.table import Table
from agent.routes import ROUTES
C = Console(highlight=False); T, A = "#FF8C42", "#5CE1E6"
def load(state): return [json.loads(l) for p in sorted(glob.glob(f"runs/{state}/run*.jsonl")) for l in open(p)]
base, after = load("base"), load("after")
KINDS = ["live", "docs", "procedure", "memory", "combined"]
out = {}
for r in ROUTES:
    rows = [x for x in base if x["route"] == r]; fr = [x for x in after if x["route"] == r]
    pct = lambda xs: round(100 * sum(x["verdict"] == "correct" for x in xs) / len(xs)) if xs else None
    out[r] = dict(accuracy=pct(rows), by_kind={k: pct([x for x in rows if x["kind"] == k]) for k in KINDS},
                  freshness=pct(fr), tokens=round(st.mean(x["tokens"] for x in rows)), seconds=round(st.mean(x["seconds"] for x in rows), 1),
                  wrong=sum(x["verdict"] == "wrong" for x in rows), abstain=sum(x["verdict"] == "abstain" for x in rows), n=len(rows))
json.dump(out, open("runs/scorecard.json", "w"), indent=1)
nruns = len(glob.glob("runs/base/run*.jsonl"))
t = Table(title=f"[bold {T}]20 questions x {nruns} runs per route[/] · % correct", title_justify="left", header_style=f"bold {A}")
for h in ["route", "all"] + KINDS + ["fresh*", "tokens", "seconds", "wrong", "abstain"]: t.add_column(h, justify="left" if h == "route" else "right")
for r, v in out.items():
    best = lambda k, val: f"[bold {T}]{val}[/]" if val is not None and val == max(out[x]["by_kind"][k] or 0 for x in ROUTES) else str(val)
    t.add_row(r, f"[bold]{v['accuracy']}[/]", *[best(k, v["by_kind"][k]) for k in KINDS], str(v["freshness"]), str(v["tokens"]), str(v["seconds"]), str(v["wrong"]), str(v["abstain"]))
C.print(t)
C.print("[dim]* fresh = % correct on the 5 questions whose answer changed after data/change_data.py (no re-index, no memory update)[/]")
