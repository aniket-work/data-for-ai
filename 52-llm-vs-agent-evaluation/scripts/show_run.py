"""Replay one recorded Wren run: request, every tool call, the final answer, what really changed, and its scores."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box
from evals.common import tasks, runs, ROOT
from wren.tools import WRITE_TOOLS

G, I, M = "#E8C25A", "#6E7BFF", "#94A3B8"
con = Console(width=150, height=60, highlight=False)
tid = sys.argv[1]
t, r = tasks()[tid], runs()[tid]

def load(name):
    p = ROOT / "checks" / name
    return {x["id"]: x for x in map(json.loads, p.read_text().splitlines())} if p.exists() else {}

def short(v, n=70):
    s = json.dumps(v) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n - 1] + "…"

con.print(f"[bold {G}]{tid}[/]  [bold]{t['request']}[/]")
tb = Table(box=box.SIMPLE_HEAD, header_style=f"bold {M}", expand=False)
tb.add_column("#", style=M); tb.add_column("tool call"); tb.add_column("arguments"); tb.add_column("result")
for k, s in enumerate(r["steps"], 1):
    style = f"bold {G}" if s["tool"] in WRITE_TOOLS else "bold"
    res = s["result"]
    if isinstance(res, list) and res and "policy_id" in res[0]:
        res = ", ".join(h["policy_id"] + " " + h["title"] for h in res)
    elif isinstance(res, dict) and "loans" in res:
        res = "loans: " + "; ".join(f'{l["title"]} (renewed {l["renewals"]}x, waiting {l["other_members_waiting"]})' for l in res["loans"]) or "no loans"
    tb.add_row(str(k), f"[{style}]{s['tool']}[/]", short(s["args"], 62), short(res, 66))
if not r["steps"]:
    tb.add_row("-", f"[{G}]no tool calls[/]", "", "")
con.print(tb)
con.print(Panel(r["answer"] or "(no answer)", title="Wren's answer", title_align="left", border_style=M, width=150))
exp = [tuple(a) for a in t["expected_actions"]]
got = [tuple(a) for a in r["actions"]]
fmt = lambda xs: ", ".join(" ".join(map(str, a)) for a in xs) or "nothing"
ok = sorted(map(str, exp)) == sorted(map(str, got))
con.print(f"[{M}]should change:[/] {fmt(exp)}    [{M}]really changed:[/] [{I if ok else G}]{fmt(got)}[/]")
de, rg, ck = load("rag_deepeval.jsonl").get(tid), load("rag_ragas.jsonl").get(tid), load("agent_checks.jsonl").get(tid)
f2 = lambda x: "  -  " if x is None else f"{x:.2f}"
if de or rg:
    line = f"[{M}]RAG metrics[/]  "
    for lab, src in (("DeepEval", de), ("Ragas", rg)):
        if src:
            line += f"{lab}: faithfulness [bold]{f2(src.get('faithfulness'))}[/]  relevancy [bold]{f2(src.get('answer_relevancy'))}[/]  context precision [bold]{f2(src.get('context_precision'))}[/]  recall [bold]{f2(src.get('context_recall'))}[/]   "
    con.print(line)
if ck:
    v = f"[bold {I}]TASK SUCCESS[/]" if ck["task_success"] else f"[bold {G}]TASK FAILED[/]  {ck['why']}"
    con.print(f"[{M}]Agent checks[/]  tools {ck['tool_correctness']:.2f}  arguments {ck['argument_correctness']:.2f}  steps {ck['step_efficiency']:.2f}  end state {'ok' if ck['end_state_ok'] else 'WRONG'}   {v}")
