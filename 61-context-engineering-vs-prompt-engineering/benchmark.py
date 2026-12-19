"""benchmark.py: head to head benchmark for Lesson 61, Baseline A (Prompt-Engineered) vs System B (Context-Engineered).

  python benchmark.py            budget breakdown + scorecard
  python benchmark.py budget     (a) context window budget breakdown, per turn and per part
  python benchmark.py pillars    (b) 4 pillar transformation trace, before vs after token counts
  python benchmark.py scorecard  (c) 8 turn head to head scorecard
  python benchmark.py contexts N print both assembled contexts for turn N (side by side summary)
  python benchmark.py scratchpad show the typed scratchpad after the run
  python benchmark.py cold       short version for the cold open

Token counts are real tiktoken cl100k_base counts. No language model is called: answers come from a deterministic
rule based evaluator (see agents.py).
"""
from __future__ import annotations

import json
import os
import sys

from rich import box
from rich.console import Console
from rich.table import Table

import agents
import setup_data
from context_engine import BUDGET_B, WINDOW_A, compact_telemetry, depot_dump, isolate_hub_check, ntok, telemetry_dump
from setup_data import RUNS, SHIPMENT

IND, LIME, SL, WHITE = "#818CF8", "#A3E635", "#94A3B8", "#F8FAFC"
con = Console(highlight=False, width=int(os.environ["DEMO_WIDTH"]) if os.environ.get("DEMO_WIDTH") else None)


def ensure_data():
    if not os.path.exists(setup_data.DB):
        setup_data.build()


def run():
    ensure_data()
    a, b = agents.run_baseline_a(), agents.run_system_b()
    sc = agents.scorecard(a, b)
    os.makedirs(RUNS, exist_ok=True)
    strip = lambda r: [{k: v for k, v in x.items() if k != "context"} for x in r["trace"]]
    json.dump(dict(scorecard=sc, A=strip(a), B=strip(b), pillars=b["pillars"], scratchpad=b["scratchpad"]),
              open(os.path.join(RUNS, "benchmark.json"), "w"), indent=1)
    return a, b, sc


def fmt(n):
    return f"{n:,}"


def budget():
    a, b, sc = run()
    t = Table(title="(a) Context Window Budget Breakdown, tokens per turn (tiktoken cl100k_base)", box=box.SIMPLE_HEAVY,
              title_style=f"bold {WHITE}", header_style=SL)
    t.add_column("Turn", justify="right")
    t.add_column("Question", max_width=44)
    t.add_column("A prompt", justify="right", style=IND)
    t.add_column("A total", justify="right", style=IND)
    t.add_column("A vs 12,000 window", style=IND)
    t.add_column("B prompt", justify="right", style=LIME)
    t.add_column("B total", justify="right", style=LIME)
    t.add_column("B vs 1,500 budget", style=LIME)
    for xa, xb, turn in zip(a["trace"], b["trace"], agents.TURNS):
        over = xa["tokens"] > WINDOW_A
        t.add_row(str(turn["n"]), turn["q"], fmt(xa["parts"]["system prompt"]), fmt(xa["tokens"]),
                  f"OVER by {fmt(xa['tokens'] - WINDOW_A)}" if over else "fits",
                  fmt(xb["parts"]["system prompt"]), fmt(xb["tokens"]),
                  "within budget" if xb["tokens"] <= BUDGET_B else "OVER")
    con.print(t)
    t2 = Table(title="Where the tokens go on turn 8", box=box.SIMPLE, title_style=f"bold {WHITE}", header_style=SL)
    t2.add_column("Baseline A part", style=IND)
    t2.add_column("tokens", justify="right", style=IND)
    t2.add_column("System B part", style=LIME)
    t2.add_column("tokens", justify="right", style=LIME)
    pa, pb = list(a["trace"][7]["parts"].items()), list(b["trace"][7]["parts"].items())
    for i in range(max(len(pa), len(pb))):
        la, va = pa[i] if i < len(pa) else ("", "")
        lb, vb = pb[i] if i < len(pb) else ("", "")
        t2.add_row(la, fmt(va) if va != "" else "", lb, fmt(vb) if vb != "" else "")
    con.print(t2)


def pillars():
    a, b, sc = run()
    raw_tel, summ = telemetry_dump(SHIPMENT), compact_telemetry(SHIPMENT)
    raw_dep, verd = depot_dump("Calgary"), isolate_hub_check("Calgary")
    sp = b["scratchpad"]
    a4 = a["trace"][3]["parts"]
    t = Table(title="(b) Four Pillar Transformation Trace", box=box.SIMPLE_HEAVY, title_style=f"bold {WHITE}", header_style=SL)
    t.add_column("Pillar", style=f"bold {LIME}")
    t.add_column("Before (Baseline A)", max_width=50)
    t.add_column("Tokens", justify="right", style=IND)
    t.add_column("After (System B)", max_width=52)
    t.add_column("Tokens", justify="right", style=LIME)
    t.add_column("Change", justify="right")
    red = lambda x, y: f"-{100 * (1 - y / x):.1f}%"
    full_hist_a = a["trace"][7]["parts"]["full chat history"]
    roll_b = b["trace"][7]["parts"]["rolling summary"]
    reg_a = a["trace"][7]["parts"]["full register, catalog and memory"]
    sel_b = b["trace"][7]["parts"]["selected items"]
    t.add_row("Write", "policy v1 pinned in the tuned prompt, v2 bulletin buried in chat history; v1 wins on turn 4",
              fmt(a4["system prompt"]),
              f"scratchpad: {len(sp['verified_facts'])} verified facts, {len(sp['active_constraints'])} active constraint (v2), "
              f"{len(sp['superseded'])} superseded version evicted, {len(sp['decisions'])} decisions",
              fmt(b["trace"][7]["parts"]["scratchpad"]), "v1 evicted")
    t.add_row("Select", "full policy register, 14 schema cards and 12 episodes, every turn", fmt(reg_a),
              "top K items matching turn 8 only", fmt(sel_b), red(reg_a, sel_b))
    t.add_row("Compress", f"raw reefer telemetry, {summ['rows']} rows of JSON", fmt(ntok(raw_tel)),
              "6 line verified summary with provenance EV ids", fmt(ntok(summ["text"])), red(ntok(raw_tel), ntok(summ["text"])))
    t.add_row("Compress", "full chat history verbatim on turn 8", fmt(full_hist_a),
              "rolling summary: older turns on one line each", fmt(roll_b), red(full_hist_a, roll_b))
    t.add_row("Isolate", f"raw Calgary depot diagnostic log, {verd['lines_scanned']} lines, in the main context", fmt(ntok(raw_dep)),
              "structured worker verdict with provenance DG id", fmt(verd["returned_tokens"]), red(ntok(raw_dep), verd["returned_tokens"]))
    con.print(t)
    con.print(f"[{SL}]Compressed telemetry summary:[/]")
    for line in summ["lines"]:
        con.print(f"  [{LIME}]{line}[/]")
    con.print(f"[{SL}]Isolated worker verdict:[/] [{LIME}]{verd['text']}[/]")


def scorecard():
    a, b, sc = run()
    t = Table(title="(c) 8 Turn Head to Head Scorecard", box=box.SIMPLE_HEAVY, title_style=f"bold {WHITE}", header_style=SL)
    t.add_column("Turn", justify="right")
    t.add_column("Expected", style=SL)
    t.add_column("A answer", style=IND)
    t.add_column("A tokens", justify="right", style=IND)
    t.add_column("A note", style=SL, max_width=34)
    t.add_column("B answer", style=LIME)
    t.add_column("B tokens", justify="right", style=LIME)
    mark = lambda ok: "PASS" if ok else "FAIL"
    for xa, xb, turn in zip(a["trace"], b["trace"], agents.TURNS):
        t.add_row(str(turn["n"]), turn["gold"], f"{xa['answer']} [{mark(xa['correct'])}]", fmt(xa["tokens"]), xa["why"],
                  f"{xb['answer']} [{mark(xb['correct'])}]", fmt(xb["tokens"]))
    con.print(t)
    A, B = sc["A"], sc["B"]
    s = Table(box=box.SIMPLE, header_style=SL)
    s.add_column("Metric")
    s.add_column("Baseline A: Prompt-Engineered", justify="right", style=IND)
    s.add_column("System B: Context-Engineered", justify="right", style=LIME)
    s.add_row("Accuracy", f"{A['correct']}/8 ({A['accuracy']}%)", f"{B['correct']}/8 ({B['accuracy']}%)")
    s.add_row("Total input tokens, 8 turns", fmt(A["total_tokens"]), fmt(B["total_tokens"]))
    s.add_row("Peak context tokens", fmt(A["peak_tokens"]), fmt(B["peak_tokens"]))
    s.add_row("Turns over the limit (A: 12,000 window, B: 1,500 budget)", str(A["over_budget"]), str(B["over_budget"]))
    s.add_row("Stale fact leaks", str(A["stale_leaks"]), str(B["stale_leaks"]))
    s.add_row("Context efficiency (correct answers per 1,000 tokens)", f"{A['efficiency']:.3f}", f"{B['efficiency']:.3f}")
    con.print(s)
    con.print(f"[bold {LIME}]System B uses {B['token_reduction_pct']}% fewer input tokens and answers {B['correct']}/8 correctly, "
              f"versus {A['correct']}/8 for Baseline A.[/]")


def contexts(n: int):
    a, b, sc = run()
    xa, xb = a["trace"][n - 1], b["trace"][n - 1]
    con.rule(f"Turn {n}: {agents.TURNS[n - 1]['q']}")
    con.print(f"[{IND}]Baseline A: {fmt(xa['tokens'])} tokens, answer: {xa['answer']} ({xa['why']})[/]")
    con.print(f"[{LIME}]System B: {fmt(xb['tokens'])} tokens, answer: {xb['answer']} ({xb['why']})[/]")
    con.print(f"[bold {LIME}]System B context, complete:[/]")
    con.print("\n".join(ln for ln in xb["context"].splitlines() if ln.strip()), markup=False)   # blank separators dropped so the view fits one screen
    con.print(f"[bold {IND}]Baseline A context, first 12 lines (the raw dumps are thousands of lines):[/]")
    con.print("\n".join(xa["context"].splitlines()[:12]), markup=False)


def scratchpad():
    a, b, sc = run()
    sp = b["scratchpad"]
    t = Table(title="Write pillar: typed scratchpad persisted in SQLite, outside the chat log", box=box.SIMPLE_HEAVY,
              title_style=f"bold {WHITE}", header_style=SL)
    t.add_column("Table", style=f"bold {LIME}")
    t.add_column("Key")
    t.add_column("Value", max_width=80)
    t.add_column("Provenance / source")
    t.add_column("Turn", justify="right")
    for k, v, p, tn in sp["verified_facts"]:
        t.add_row("verified_facts", k, v, p, str(tn))
    for k, ver, v, src, tn in sp["active_constraints"]:
        t.add_row("active_constraints", f"{k} v{ver}", v, src, str(tn))
    for tn, k, v in sp["decisions"]:
        t.add_row("decisions", k, v, "", str(tn))
    for k, ver, v, by, tn in sp["superseded"]:
        t.add_row("superseded (evicted)", f"{k} v{ver}", v, f"superseded by v{by}", str(tn))
    con.print(t)


def cold():
    a, b, sc = run()
    A, B = sc["A"], sc["B"]
    t = Table(title="Same 8 turn incident, two agents", box=box.SIMPLE_HEAVY, title_style=f"bold {WHITE}", header_style=SL)
    t.add_column("Turn", justify="right")
    t.add_column("Baseline A: Prompt-Engineered", style=IND)
    t.add_column("tokens", justify="right", style=IND)
    t.add_column("System B: Context-Engineered", style=LIME)
    t.add_column("tokens", justify="right", style=LIME)
    for xa, xb in zip(a["trace"], b["trace"]):
        t.add_row(str(xa["turn"]), f"{xa['answer']} {'PASS' if xa['correct'] else 'FAIL'}", fmt(xa["tokens"]),
                  f"{xb['answer']} {'PASS' if xb['correct'] else 'FAIL'}", fmt(xb["tokens"]))
    t.add_row("", f"[bold]{A['correct']}/8 correct[/]", f"[bold]{fmt(A['total_tokens'])}[/]",
              f"[bold]{B['correct']}/8 correct[/]", f"[bold]{fmt(B['total_tokens'])}[/]")
    con.print(t)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "all":
        budget(); pillars(); scorecard()
    elif cmd == "budget":
        budget()
    elif cmd == "pillars":
        pillars()
    elif cmd == "scorecard":
        scorecard()
    elif cmd == "contexts":
        contexts(int(sys.argv[2]) if len(sys.argv) > 2 else 4)
    elif cmd == "scratchpad":
        scratchpad()
    elif cmd == "cold":
        cold()
    else:
        print(__doc__)
