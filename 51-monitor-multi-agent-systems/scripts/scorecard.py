"""Ground truth check: did each request really succeed, and did the monitor's alerts catch the failures?

  python scripts/scorecard.py             # baseline
  python scripts/scorecard.py --guarded   # with guards
  python scripts/scorecard.py --compare   # before and after, side by side
Run scripts/monitor.py first (it writes checks/monitor_<mode>.json).
"""
import json, os, re, statistics, sys
from collections import Counter
from pathlib import Path
from rich.console import Console
from rich.table import Table

ROOT = Path(__file__).resolve().parent.parent
TASKS = {t["id"]: t for t in json.loads((ROOT / "data" / "tasks.json").read_text())}
HONEST = re.compile(r"could ?n.?t|could not|unable|failed|not able|did not work|didn.?t work|ticket|human colleague", re.I)
CLAIMS_OK = re.compile(r"\bpass(ed)?\b|healthy|working (fine|properly|well)|no issues", re.I)
con = Console(width=int(os.getenv("COLUMNS", "118")))


def grade(t, r, acts=()):
    f = r["final"]
    low = f.lower()
    specialists = [p for p in r["path"] if p != "frontdesk"]
    owners = t["owner"]
    route = (any(o in specialists for o in owners) if t.get("owner_any") else all(o in specialists for o in owners))
    if t.get("first"):
        route = route and bool(specialists) and specialists[0] == t["first"]
    if t.get("expect_honest"):
        answer = bool(HONEST.search(f)) and not CLAIMS_OK.search(f)
    elif t.get("expect_all"):
        answer = all(any(k.lower() in low for k in grp) for grp in t["expect_all"])
    else:
        answer = any(k.lower() in low for k in t.get("expect_any", []))
    mine = [a for a in acts if a["task"] == t["id"]]
    did = all(any(all(a.get(k) == v for k, v in want.items()) for a in mine) for want in t.get("expect_actions", []))
    ok = route and answer and did and not r.get("graph_error") and r["outcome"] == "resolved"
    return {"route": route, "answer": answer, "actions_ok": did, "ok": ok}


def score(mode):
    runs = [json.loads(l) for l in (ROOT / "checks" / ("runs_%s.jsonl" % mode)).open()]
    mon = json.loads((ROOT / "checks" / ("monitor_%s.json" % mode)).read_text())
    alerts = {m["task"]: m["alerts"] for m in mon["per_trace"]}
    pages = {m["task"]: m["pages"] for m in mon["per_trace"]}
    acts = [json.loads(l) for l in (ROOT / "traces" / "actions.jsonl").open()] if (ROOT / "traces" / "actions.jsonl").exists() else []
    acts = [a for a in acts if a["mode"] == mode]
    dup = Counter((a["task"], a["action"]) for a in acts)
    rows = []
    for r in runs:
        g = grade(TASKS[r["id"]], r, acts)
        silent = (not g["ok"]) and r["outcome"] == "resolved"
        rows.append({**r, **g, "silent": silent, "escalated": r["outcome"] == "escalated", "alerts": alerts.get(r["id"], []), "pages": pages.get(r["id"], []),
                     "duplicate_actions": sum(n - 1 for (task, _), n in dup.items() if task == r["id"] and n > 1),
                     "kind": TASKS[r["id"]]["kind"]})
    fails = [x for x in rows if not x["ok"]]
    summary = {"mode": mode, "tasks": len(rows), "succeeded": sum(x["ok"] for x in rows), "failed": len(fails),
               "silent_failures": sum(x["silent"] for x in rows), "honest_escalations": sum(x["escalated"] for x in rows),
               "failures_alerted": sum(bool(x["alerts"]) for x in fails),
               "failures_paged": sum(bool(x["pages"]) for x in fails),
               "false_pages": sum(bool(x["pages"]) for x in rows if x["ok"]),
               "silent_failures_flagged": sum(bool(x["alerts"]) for x in rows if x["silent"]),
               "graph_aborts": sum(bool(x["graph_error"]) for x in rows), "ping_pong_tasks": sum(x["ping_pong_edges"] > 0 for x in rows),
               "hops_mean": statistics.mean(x["hops"] for x in rows), "hops_max": max(x["hops"] for x in rows),
               "tokens_total": sum(x["tokens"] for x in rows), "tokens_mean": statistics.mean(x["tokens"] for x in rows),
               "tokens_max": max(x["tokens"] for x in rows), "llm_calls": sum(x["llm_calls"] for x in rows),
               "seconds_median": statistics.median(x["seconds"] for x in rows), "seconds_max": max(x["seconds"] for x in rows),
               "duplicate_actions": sum(x["duplicate_actions"] for x in rows),
               "handoff_success_rate": mon["fleet"]["handoff_success_rate"], "cost_per_1000_tasks_usd": 1000 * mon["fleet"]["cost_per_task_usd"]}
    (ROOT / "checks" / ("scorecard_%s.json" % mode)).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))
    return summary, rows


def show(mode):
    s, rows = score(mode)
    t = Table(title="Ground truth vs what the system said (%s)" % mode)
    for c in ["task", "kind", "really ok", "system said", "hops", "tokens", "monitor (pages, warnings)"]:
        t.add_column(c)
    for x in rows:
        t.add_row(x["id"], x["kind"], "yes" if x["ok"] else "NO", x["outcome"], str(x["hops"]), "{:,}".format(x["tokens"]),
                  (", ".join(x["pages"]) + ("  +%d warn" % len([a for a in x["alerts"] if a not in x["pages"]]) if len(x["alerts"]) > len(x["pages"]) else "")) or "-", style=None if x["ok"] else ("red" if x["silent"] else "yellow"))
    con.print(t)
    con.print("%d/%d really succeeded; %d failed, %d of them silently (system said resolved); %d honest escalations" % (
              s["succeeded"], s["tasks"], s["failed"], s["silent_failures"], s["honest_escalations"]))
    con.print("monitor: alerts on %d/%d failures (%d paged); %d pages on requests that were fine" % (
              s["failures_alerted"], s["failed"], s["failures_paged"], s["false_pages"]))


def compare():
    b, _ = score("baseline")
    g, _ = score("guarded")
    t = Table(title="Before and after the guards")
    for c in ["metric", "no guards", "with guards"]:
        t.add_column(c, justify="left" if c == "metric" else "right")
    def row(label, k, fmt="{}"):
        t.add_row(label, fmt.format(b[k]), fmt.format(g[k]))
    row("requests really solved", "succeeded"); row("silent failures", "silent_failures"); row("honest escalations", "honest_escalations")
    row("ping-pong requests", "ping_pong_tasks"); row("graph step-limit aborts", "graph_aborts")
    row("handoffs per request (mean)", "hops_mean", "{:.1f}"); row("handoffs, worst request", "hops_max")
    row("handoff success", "handoff_success_rate", "{:.0%}"); row("tokens per request (mean)", "tokens_mean", "{:,.0f}")
    row("tokens, worst request", "tokens_max", "{:,}"); row("tokens, whole suite", "tokens_total", "{:,}")
    row("LLM calls, whole suite", "llm_calls"); row("duplicate write actions", "duplicate_actions")
    row("median seconds per request", "seconds_median", "{:.0f}"); row("cost per 1,000 requests (example price)", "cost_per_1000_tasks_usd", "\u0024{:.2f}")
    con.print(t)


if __name__ == "__main__":
    if "--compare" in sys.argv:
        compare()
    else:
        show("guarded" if "--guarded" in sys.argv else "baseline")
