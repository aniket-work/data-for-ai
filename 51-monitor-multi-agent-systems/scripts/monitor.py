"""Multi-agent monitoring from OpenTelemetry spans: per-agent metrics, loop detection, handoff success,
cost per task and alert rules (monitoring/alerts.yaml).

  python scripts/monitor.py            # baseline run
  python scripts/monitor.py --guarded  # run with guards
The same spans are in Langfuse; this script shows what you would put on a dashboard and page on.
"""
import json, os, re, statistics, sys
from collections import defaultdict
from pathlib import Path
import yaml
from rich.console import Console
from rich.table import Table

ROOT = Path(__file__).resolve().parent.parent
MODE = "guarded" if "--guarded" in sys.argv else "baseline"
PRICE_IN, PRICE_OUT = 0.15, 0.60          # example hosted price, dollars per million tokens (we run locally for free)
con = Console(width=int(os.getenv("COLUMNS", "118")))
sys.path.insert(0, str(ROOT))
from frontdesk.claims import phantom as find_phantom


def load():
    spans = []
    for f in [ROOT / "traces" / ("spans_%s.jsonl" % MODE), ROOT / "traces" / "spans_diagnostics.jsonl"]:
        if f.exists():
            spans += [json.loads(l) for l in f.open()]
    by_trace = defaultdict(list)
    for s in spans:
        by_trace[s["trace_id"]].append(s)
    return {t: ss for t, ss in by_trace.items() if any(s["name"] == "invoke_agent brackenridge_support" for s in ss)}


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))] if xs else 0


def trace_metrics(ss):
    root = next(s for s in ss if s["name"] == "invoke_agent brackenridge_support")
    a = root["attributes"]
    by_id = {s["span_id"]: s for s in ss}
    hand = sorted([s for s in ss if s["name"].startswith("handoff ")], key=lambda s: s["start_ns"])
    edges = [(h["attributes"]["multiagent.handoff.from"], h["attributes"]["multiagent.handoff.to"]) for h in hand]
    ping = sum(1 for i in range(1, len(edges)) if edges[i] == edges[i - 1][::-1])
    agents = [s for s in ss if s["name"].startswith("invoke_agent ") and s is not root]
    visits = defaultdict(int)
    for s in agents:
        if s["attributes"].get("multiagent.role") == "specialist":
            visits[s["attributes"]["gen_ai.agent.name"]] += 1
    # a bounce: a specialist visit that transferred without calling any real tool
    bounces = 0
    for s in agents:
        if s["attributes"].get("multiagent.outcome") == "transfer":
            kids = [k for k in ss if k["parent_id"] == s["span_id"] and k["name"].startswith("execute_tool")]
            bounces += not kids
    lost = sum(1 for h in hand if not h["attributes"].get("multiagent.handoff.account_id_carried")
               and not h["attributes"].get("multiagent.handoff.repaired") is True)
    blocked = sum(1 for h in hand if h["attributes"].get("multiagent.handoff.blocked"))
    # errors nobody recovered from: a failed tool that never succeeded later, or a failed downstream call
    tools = sorted([s for s in ss if s["name"].startswith("execute_tool")], key=lambda s: s["start_ns"])
    errors, bad_args = [], []
    for s in ss:
        if s["status"] != "ERROR" or s["name"].startswith("handoff ") or s["name"].startswith("invoke_agent "):
            continue
        if s["name"].startswith("execute_tool"):
            later_ok = any(t["name"] == s["name"] and t["status"] == "OK" and t["start_ns"] > s["start_ns"] for t in tools)
            if later_ok:
                continue
        if any(k in (s.get("status_message") or "") for k in ("unknown account id", "unknown plan", "unknown area")):
            bad_args.append(s)           # the agent invented an argument (lost context at a handoff)
            continue
        errors.append(s)
    # a tool that came back empty: often a wrong argument (an account id where an area was expected)
    empty = sum(1 for t in tools if re.search(r'":\s*\[\]', t["attributes"].get("gen_ai.tool.call.result", "")))
    # an action the reply claims, with no tool span that did it
    reply = a.get("langfuse.trace.output", "")
    used = {t["attributes"].get("gen_ai.tool.name") for t in tools if t["status"] != "ERROR"}
    phantom = find_phantom(reply, used)
    tin, tout = a.get("gen_ai.usage.input_tokens", 0), a.get("gen_ai.usage.output_tokens", 0)
    return {"task": a.get("multiagent.task.id"), "outcome": a.get("multiagent.outcome"), "hops": a.get("multiagent.hops", 0),
            "tokens": tin + tout, "cost_usd": (tin * PRICE_IN + tout * PRICE_OUT) / 1e6,
            "seconds": (root["end_ns"] - root["start_ns"]) / 1e9, "ping_pong": ping, "max_visits": max(visits.values() or [0]),
            "bounces": bounces, "handoffs": len(hand), "handoffs_without_account": lost, "blocked": blocked,
            "error_spans": len(errors), "bad_args": len(bad_args), "empty_results": empty, "phantom_actions": len(phantom), "phantom": phantom, "error_names": sorted({e["service"] + ":" + e["name"] for e in errors}),
            "failure_reported": bool(a.get("multiagent.failure_reported")), "graph_error": a.get("multiagent.graph_error", ""),
            "guard_events": a.get("multiagent.guard_events", []), "edges": edges}


def agent_table(traces):
    rows = defaultdict(lambda: {"visits": 0, "errors": 0, "secs": [], "tokens": 0, "tools": 0, "tool_errors": 0, "handoffs_out": 0})
    for ss in traces.values():
        by_parent = defaultdict(list)
        for s in ss:
            by_parent[s["parent_id"]].append(s)
        for s in ss:
            if s["name"].startswith("invoke_agent ") and s["attributes"].get("gen_ai.agent.name") != "brackenridge_support":
                r = rows[s["attributes"]["gen_ai.agent.name"]]
                r["visits"] += 1
                r["errors"] += s["status"] == "ERROR"
                r["secs"].append((s["end_ns"] - s["start_ns"]) / 1e9)
                for k in by_parent[s["span_id"]]:
                    if k["name"].startswith("chat "):
                        r["tokens"] += k["attributes"].get("gen_ai.usage.input_tokens", 0) + k["attributes"].get("gen_ai.usage.output_tokens", 0)
                    if k["name"].startswith("execute_tool"):
                        r["tools"] += 1
                        r["tool_errors"] += k["status"] == "ERROR"
                    if k["name"].startswith("handoff "):
                        r["handoffs_out"] += 1
    return rows


def main():
    traces = load()
    rules = yaml.safe_load((ROOT / "monitoring" / "alerts.yaml").read_text())
    per = sorted((trace_metrics(ss) for ss in traces.values()), key=lambda m: m["task"])
    for m in per:
        m["alerts"] = [r["name"] for r in rules["per_trace"] if eval(r["expr"], {}, dict(m))]
        m["pages"] = [r["name"] for r in rules["per_trace"] if r["severity"] == "page" and r["name"] in m["alerts"]]
    hand = sum(m["handoffs"] for m in per)
    bad = sum(m["handoffs_without_account"] + m["bounces"] + m["ping_pong"] for m in per)
    fleet = {"traces": len(per), "handoffs": hand, "handoff_success_rate": (1 - bad / hand) if hand else 1.0,
             "tokens_mean": statistics.mean(m["tokens"] for m in per), "tokens_p95": pct([m["tokens"] for m in per], 95),
             "tokens_max": max(m["tokens"] for m in per), "cost_per_task_usd": statistics.mean(m["cost_usd"] for m in per),
             "seconds_median": statistics.median(m["seconds"] for m in per), "hops_mean": statistics.mean(m["hops"] for m in per),
             "hops_max": max(m["hops"] for m in per)}
    fleet["alerts"] = [r["name"] for r in rules["fleet"] if eval(r["expr"], {}, dict(fleet))]

    t = Table(title="Per agent (%s)" % MODE)
    for c in ["agent", "visits", "p50 s", "tokens", "tool calls", "tool errors", "handoffs out", "errors"]:
        t.add_column(c, justify="right" if c != "agent" else "left")
    rows = agent_table(traces)
    for name in ["frontdesk", "billing", "tech_support", "plans", "retention"]:
        r = rows.get(name)
        if r:
            t.add_row(name, str(r["visits"]), "%.1f" % statistics.median(r["secs"]), "{:,}".format(r["tokens"]), str(r["tools"]),
                      str(r["tool_errors"]), str(r["handoffs_out"]), str(r["errors"]))
    con.print(t)
    t = Table(title="Per request (%s)" % MODE)
    for c in ["task", "hops", "max visits", "tokens", "cost $", "secs", "pages", "warnings"]:
        t.add_column(c)
    for m in per:
        warns = [a for a in m["alerts"] if a not in m["pages"]]
        t.add_row(m["task"], str(m["hops"]), str(m["max_visits"]), "{:,}".format(m["tokens"]), "%.4f" % m["cost_usd"], "%.0f" % m["seconds"],
                  ", ".join(m["pages"]) or "-", ", ".join(w.replace("_handoff", "").replace("_tool_result", "").replace("_argument", "_arg") for w in warns) or "-",
                  style="red" if m["pages"] else ("yellow" if m["alerts"] else None))
    con.print(t)
    con.print("handoffs %d, handoff success %.0f%%, tokens per task mean %s / p95 %s / max %s, cost per 1,000 tasks $%.2f (example price), median %.0f s"
              % (hand, 100 * fleet["handoff_success_rate"], "{:,.0f}".format(fleet["tokens_mean"]), "{:,}".format(fleet["tokens_p95"]),
                 "{:,}".format(fleet["tokens_max"]), 1000 * fleet["cost_per_task_usd"], fleet["seconds_median"]))
    con.print("fleet alerts: " + (", ".join(fleet["alerts"]) or "none"))
    (ROOT / "checks").mkdir(exist_ok=True)
    (ROOT / "checks" / ("monitor_%s.json" % MODE)).write_text(json.dumps({"fleet": fleet, "per_trace": per,
        "agents": {k: {**v, "secs": None, "p50_s": statistics.median(v["secs"])} for k, v in rows.items()}}, indent=1, default=str))


if __name__ == "__main__":
    main()
