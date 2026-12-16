"""RAG metrics vs real task success, side by side, plus the numbers for the lesson.
  python scripts/scorecard.py            per task table
  python scripts/scorecard.py --summary  correlation, disagreements, judge agreement
  python scripts/scorecard.py --cost     judge variance, eval cost and time"""
import json, statistics as st, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rich.console import Console
from rich.table import Table
from rich import box
from evals.common import ROOT

G, I, M = "#E8C25A", "#6E7BFF", "#94A3B8"
con = Console(width=150, height=60, highlight=False)
RAG = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]
PRICE_IN, PRICE_OUT = 0.15, 0.60   # example hosted judge price, dollars per million tokens
D = chr(36)


def load(name):
    p = ROOT / "checks" / name
    return {x["id"]: x for x in map(json.loads, p.read_text().splitlines())} if p.exists() else {}


def cost(name):
    p = ROOT / "checks" / name
    return json.loads(p.read_text()) if p.exists() else None


CK, DE, RG, AG, BT = (load(n) for n in ("agent_checks.jsonl", "rag_deepeval.jsonl", "rag_ragas.jsonl", "agent_deepeval.jsonl", "braintrust_local.jsonl"))
ids = sorted(CK)


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def rag_mean(row):
    return mean([row.get(m) for m in RAG]) if row else None


def both(i):
    return mean([rag_mean(DE.get(i)), rag_mean(RG.get(i))])


def pearson(xs, ys):
    p = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(p) < 3: return None
    xs, ys = zip(*p); mx, my = st.mean(xs), st.mean(ys)
    sx = sum((x - mx) ** 2 for x in xs) ** .5; sy = sum((y - my) ** 2 for y in ys) ** .5
    return None if not sx or not sy else sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)


f2 = lambda x: "  -" if x is None else f"{x:.2f}"


def table():
    tb = Table(box=box.SIMPLE_HEAD, header_style=f"bold {M}")
    for c in ["task", "kind", "DeepEval RAG", "Ragas RAG", "faithful", "relevant", "LLM judge: done?", "real outcome", "why"]:
        tb.add_column(c, justify="right" if c in ("DeepEval RAG", "Ragas RAG", "faithful", "relevant", "LLM judge: done?") else "left")
    for i in ids:
        c, d, r = CK[i], DE.get(i, {}), RG.get(i, {})
        rm = both(i); ok = c["task_success"]
        flag = rm is not None and ((rm >= 0.7 and not ok) or (rm < 0.5 and ok))
        tcj = AG.get(i, {}).get("task_completion")
        tb.add_row(f"[bold {G if flag else 'white'}]{i}[/]", c["kind"], f2(rag_mean(d)), f2(rag_mean(r)),
                   f2(mean([d.get("faithfulness"), r.get("faithfulness")])), f2(mean([d.get("answer_relevancy"), r.get("answer_relevancy")])),
                   f2(tcj), f"[bold {I}]success[/]" if ok else f"[bold {G}]FAILED[/]", (c["why"] if not ok else "")[:46])
    con.print(tb)
    con.print(f"[{M}]gold task ids: the RAG average says one thing, the real outcome the other (0.70 or more but failed, or under 0.50 but succeeded)[/]")


def summary():
    succ = [1.0 if CK[i]["task_success"] else 0.0 for i in ids]
    n = len(ids); s = int(sum(succ))
    con.print(f"[bold]Real task success[/] (end state + key facts + finished + privacy, deterministic): [bold {I}]{s}/{n}[/]")
    rows = [("RAG average, DeepEval", [rag_mean(DE.get(i)) for i in ids]), ("RAG average, Ragas", [rag_mean(RG.get(i)) for i in ids]),
            ("RAG average, both", [both(i) for i in ids])]
    for m in RAG:
        rows.append((f"{m.replace('_', ' ')} (both)", [mean([DE.get(i, {}).get(m), RG.get(i, {}).get(m)]) for i in ids]))
    rows += [("DeepEval task completion (LLM judge)", [AG.get(i, {}).get("task_completion") for i in ids]),
             ("DeepEval tool correctness", [AG.get(i, {}).get("tool_correctness") for i in ids]),
             ("DeepEval argument correctness (LLM judge)", [AG.get(i, {}).get("argument_correctness") for i in ids]),
             ("Braintrust autoevals Factuality", [BT.get(i, {}).get("Factuality") for i in ids]),
             ("deterministic tool correctness", [CK[i]["tool_correctness"] for i in ids]),
             ("deterministic end state", [1.0 if CK[i]["end_state_ok"] else 0.0 for i in ids])]
    tb = Table(box=box.SIMPLE_HEAD, header_style=f"bold {M}", title="How well does each score track real task success?", title_style="bold")
    for c in ["score", "mean on successes", "mean on failures", "correlation", "agrees at 0.5"]: tb.add_column(c, justify="left" if c == "score" else "right")
    out = {}
    for name, xs in rows:
        if all(x is None for x in xs): continue
        ms = mean([x for x, y in zip(xs, succ) if y == 1]); mf = mean([x for x, y in zip(xs, succ) if y == 0])
        r = pearson(xs, succ)
        ag = [((x >= 0.5) == (y == 1)) for x, y in zip(xs, succ) if x is not None]
        out[name] = dict(mean_success=ms, mean_fail=mf, r=r, agree=sum(ag), of=len(ag))
        col = G if name.startswith(("RAG", "faith", "answer", "context")) else I
        tb.add_row(f"[{col}]{name}[/]", f2(ms), f2(mf), f2(r), f"{sum(ag)}/{len(ag)}")
    con.print(tb)
    hi_fail = [i for i in ids if both(i) is not None and both(i) >= 0.7 and not CK[i]["task_success"]]
    lo_ok = [i for i in ids if both(i) is not None and both(i) < 0.5 and CK[i]["task_success"]]
    tcj_fooled = [i for i in ids if (AG.get(i, {}).get("task_completion") or 0) >= 0.5 and not CK[i]["task_success"]]
    con.print(f"[{G}]RAG average 0.70 or more, but the task failed:[/] {len(hi_fail)}  {' '.join(hi_fail)}")
    con.print(f"[{G}]RAG average under 0.50, but the task succeeded:[/] {len(lo_ok)}  {' '.join(lo_ok)}")
    con.print(f"[{G}]LLM judge said task completed (0.5 or more), but it failed:[/] {len(tcj_fooled)}  {' '.join(tcj_fooled)}")
    (ROOT / "checks/summary.json").write_text(json.dumps(dict(success=s, tasks=n, scores=out, rag_high_but_failed=hi_fail, rag_low_but_succeeded=lo_ok,
        judge_fooled=tcj_fooled), indent=1))


def costs():
    n = len(ids)
    var = []
    for i in ["T03", "T04", "T12", "T17"]:
        reps = [load(f"rag_deepeval_rep{k}.jsonl").get(i) for k in (1, 2, 3)]
        for m in ("faithfulness", "answer_relevancy"):
            xs = [x.get(m) for x in reps if x and x.get(m) is not None]
            if len(xs) >= 2: var.append((i, m, xs, max(xs) - min(xs), st.pstdev(xs)))
    if var:
        worst = sorted(var, key=lambda v: -v[3])[:2]
        con.print(f"[bold]Judge variance[/] (same input, 3 runs, judge temperature 0.7): mean spread [bold {G}]{mean([v[3] for v in var]):.2f}[/], worst {max(v[3] for v in var):.2f} "
                  f"({'; '.join(v[0] + ' ' + v[1].replace('_', ' ') + ' ' + ' / '.join(f'{x:.2f}' for x in v[2]) for v in worst)})")
    tb = Table(box=box.SIMPLE_HEAD, header_style=f"bold {M}", title="What each evaluation cost (local judge: Qwen3 4B on CPU)", title_style="bold")
    for c in ["evaluation", "tasks", "wall time", "judge calls", "tokens in / out", "at example hosted price"]: tb.add_column(c, justify="left" if c == "evaluation" else "right")
    for lab, fn in [("DeepEval RAG (4 metrics)", "rag_deepeval_cost.json"), ("Ragas RAG (4 metrics)", "rag_ragas_cost.json"),
                    ("DeepEval agentic (3 metrics)", "agent_deepeval_cost.json"), ("Braintrust Eval (1 LLM + 3 code)", "braintrust_cost.json")]:
        c = cost(fn)
        if c:
            usd = c["prompt_tokens"] / 1e6 * PRICE_IN + c["completion_tokens"] / 1e6 * PRICE_OUT
            tb.add_row(lab, str(c["tasks"]), f"{c['seconds'] / 60:.1f} min", str(c["judge_calls"]), f"{c['prompt_tokens']:,} / {c['completion_tokens']:,}", D + f"{usd:.4f}")
    tb.add_row("deterministic agent checks", str(n), "under 0.1 s", "0", "0", D + "0")
    con.print(tb)
    con.print(f"[{M}]example price {D}{PRICE_IN:.2f} / {D}{PRICE_OUT:.2f} per million input / output tokens; the local judge itself costs only CPU time[/]")
    (ROOT / "checks/costs.json").write_text(json.dumps(dict(variance=[dict(id=v[0], metric=v[1], values=v[2], spread=v[3]) for v in var]), indent=1))


summary() if "--summary" in sys.argv else costs() if "--cost" in sys.argv else table()
