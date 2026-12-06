#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Lumenford DataOps agent: diagnose a failed pipeline run, test a fix, ask a human, repair, validate.

  python agent/agent.py                 handle the latest failed Dagster run
  python agent/agent.py --yes           approve automatically (CI-style; not recommended)

1. Diagnose (local LLM + read-only tools): Dagster run log, lineage, ontology (Saiku MCP),
   source profile, and sandbox tests of candidate fixes.
2. Propose: the runtime turns the last fix that passed every check into a contract diff.
3. Approve: a human types y or n. Nothing reaches production without it.
4. Repair: apply the approved adapter to contracts/fare_taps.yaml and rerun the day in Dagster.
5. Validate: every check passes, and Saiku (MCP run_ossie_query) serves the day with the same
   numbers as plain SQL on the published files.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import time
import urllib.request
import warnings
from datetime import date, datetime, timedelta
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.syntax import Syntax  # noqa: E402

from tools import ROOT, SCHEMAS, Tools  # noqa: E402

RUNS = ROOT / "checks" / "agent_runs"
LLM = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8093/v1").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3-4b-instruct")
console = Console(width=int(os.environ.get("AGENT_WIDTH", "120")), force_terminal=sys.stdout.isatty() or None)

PROMPT = (
    "You are the on-call DataOps agent for Lumenford Transit's fare pipeline. A pipeline run failed. "
    "Investigate with tools in this order: get_failed_run, get_lineage for the failed asset, get_ontology, "
    "profile_source for the service date. Then call test_fix with the column adapter the evidence supports. "
    "test_fix only runs in a sandbox; if any check fails, read the failures and try a corrected adapter. "
    "You cannot change production: a human approves every fix. When a fix passes every check, stop calling tools and "
    "answer in plain text with four short sections: DIAGNOSIS (what changed upstream and why the run failed), "
    "IMPACT (which assets did not run, which Saiku metrics depend on them, and the last day Saiku still serves), "
    "PROPOSED FIX (the adapter), EVIDENCE (the sandbox checks and the history it matches). "
    "Only use numbers that appear in tool results. At most 170 words. No markdown tables."
)
NUM = re.compile(r"(?<![\w-])\$?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{3,})(?![\w-])")


def numbers_in(text: str) -> set[float]:
    out = set()
    for m in NUM.finditer(text):
        try:
            out.add(float(m.group(1).replace(",", "")))
        except ValueError:
            pass
    return out


def ungrounded(answer: str, tool_text: str) -> list[str]:
    known = numbers_in(tool_text) | {float(x) for x in re.findall(r"\b\d+(?:\.\d+)?\b", tool_text)}
    bad = []
    for n in numbers_in(answer):
        if 2000 <= n <= 2100:  # years
            continue
        if not any(abs(n - k) < 0.006 or (k and abs(n - k) / abs(k) < 0.001) for k in known):
            bad.append(f"{n:g}")
    return bad


def chat(messages: list[dict], tools: list[dict]) -> dict:
    body = {"model": LLM_MODEL, "messages": messages, "tools": tools, "temperature": 0.1, "max_tokens": 700, "seed": 33}
    req = urllib.request.Request(LLM + "/chat/completions", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer local"})
    with urllib.request.urlopen(req, timeout=900) as resp:
        return json.loads(resp.read().decode())["choices"][0]["message"]


def short(name: str, r: dict) -> str:
    if "error" in r:
        return f"error: {r['error']}"
    if name == "get_failed_run":
        f = r["failed_checks"][0] if r["failed_checks"] else {}
        return f"run {r['run_id']} {r['service_date']}: {f.get('check')} FAILED ({f.get('detail', '')}); not executed: {', '.join(r['not_executed'])}"
    if name == "get_lineage":
        sl = r.get("semantic_layer") or {}
        return f"downstream {' → '.join(r['downstream'])}; {len(sl.get('metrics', []))} Saiku metrics depend on it"
    if name == "get_ontology":
        return f"{r['concepts']} concepts, {len(r['links'])} relationships from {r['source']}"
    if name == "profile_source":
        nc = r["new_columns"]
        fa = next((f"{k}: median {v['median']}, x100 matches fare_cents history: {v.get('values_x100_match_fare_cents_history')}"
                   for k, v in nc.items() if v.get("numeric")), "")
        return f"export {r['export_version']}; missing {list(r['missing_contract_columns'])}; new {list(nc)}; {fa}"
    if name == "test_fix":
        a = r["adapter"]
        fails = [c for c in r["checks"] if c.startswith("FAIL")]
        head = f"sandbox: {a['source']} → {a['target']} × {a['multiply_by']}: "
        return head + ("all checks passed" if r["all_checks_passed"] else "; ".join(fails))
    return json.dumps(r)[:110]


def diagnose(tools: Tools) -> dict:
    allowed = list(SCHEMAS)
    messages = [{"role": "system", "content": PROMPT}, {"role": "user", "content": "The fare pipeline failed. Diagnose it and propose a fix."}]
    seen: dict[str, dict] = {}
    trace, tool_text, rejections, calls_made, nudges = [], "", 0, 0, 0
    for _step in range(12):
        msg = chat(messages, [SCHEMAS[n] for n in allowed])
        calls = msg.get("tool_calls") or []
        if calls and calls_made < 10:
            messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for call in calls[:3]:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                key = name + json.dumps(args, sort_keys=True)
                if name not in allowed:
                    result = {"error": f"tool {name} is not available"}
                elif key in seen:
                    result = seen[key]
                else:
                    calls_made += 1
                    console.print(f"[bold #8CC7A1]→ {name}[/] [grey62]{json.dumps(args)}[/]")
                    result = tools.run(name, args)
                    seen[key] = result
                    console.print(f"  [grey62]←[/] {short(name, result)}")
                    tool_text += json.dumps(result) + "\n"
                    trace.append({"tool": name, "args": args, "result": result})
                messages.append({"role": "tool", "tool_call_id": call.get("id", name), "content": json.dumps(result)})
            continue
        answer = (msg.get("content") or "").strip()
        if tools.last_passing_fix is None and nudges < 3 and calls_made < 10:
            nudges += 1
            console.print("[grey62]· runtime: no fix has passed the sandbox yet, asking the agent to test one[/]")
            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": "No fix has passed test_fix yet. Call test_fix with the adapter "
                             "your evidence supports, then answer."})
            continue
        bad = ungrounded(answer, tool_text)
        if bad and rejections < 2:
            rejections += 1
            console.print(f"[#D9467A]✗ grounding check: {', '.join(bad)} not in any tool result, asking again[/]")
            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": f"These numbers are not in any tool result: {', '.join(bad)}. "
                             "Rewrite the answer using only numbers from tool results."})
            continue
        console.print("[#8CC7A1]✓ grounding check: every number came from a tool result[/]" if not bad else
                      f"[#D9467A]! grounding check still failing: {', '.join(bad)}[/]")
        return {"answer": answer, "trace": trace, "grounded": not bad, "rejections": rejections}
    raise SystemExit("error: agent did not finish")


def contract_text(tools: Tools, fix: dict, reason: str, approval: dict | None = None) -> str:
    old = tools.env.contract_path.read_text()
    adapter = {"target": fix["target"], "source": fix["source"], "multiply_by": fix["multiply_by"],
               "since_export_version": tools.profile_source(fix["service_date"]).get("export_version"),
               "reason": reason, **(approval or {"approval": "pending"})}
    body = yaml.safe_dump([adapter], sort_keys=False, width=200).rstrip("\n")
    body = "\n".join("  " + line for line in body.splitlines())
    return re.sub(r"^adapters: \[\]\s*$", "adapters:\n" + body, old, flags=re.M)


def contract_diff(tools: Tools, new: str) -> str:
    old = tools.env.contract_path.read_text()
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), "contracts/fare_taps.yaml (production)",
                                        "contracts/fare_taps.yaml (proposed)", n=1))


def validate(tools: Tools, day: str) -> bool:
    import duckdb
    prev = str(date.fromisoformat(day) - timedelta(days=7))
    res = tools.mcp.call("run_ossie_query", {
        "connection": "Lumenford Ridership", "model": "lumenford_ridership",
        "rows": [{"dataset": "ridership_daily", "field": "service_date"}],
        "values": [{"metric": "boardings"}, {"metric": "fare_revenue"}, {"metric": "avg_fare_per_boarding"}],
        "filters": [{"dataset": "ridership_daily", "field": "service_date", "op": "IN", "values": [prev, day]}], "limit": 10})
    got = {}
    for rec in res.get("records") or []:
        d = str(rec.get("ridership_daily.service_date"))[:10]
        got[d] = {k: rec[k]["value"] for k in ("boardings", "fare_revenue", "avg_fare_per_boarding")}
    con = duckdb.connect()
    sql = (f"SELECT CAST(service_date AS VARCHAR), sum(boardings), sum(fare_revenue), sum(fare_revenue)/sum(boardings) "
           f"FROM read_parquet('{tools.env.serving / 'ridership_daily' / '*.parquet'}') WHERE service_date IN ('{prev}', '{day}') GROUP BY 1")
    ref = {r[0]: r[1:] for r in con.execute(sql).fetchall()}
    ok = day in got and all(abs(got[d]["fare_revenue"] - ref[d][1]) < 0.01 and got[d]["boardings"] == ref[d][0] for d in got)
    for d in (prev, day):
        if d in got:
            g = got[d]
            console.print(f"  Saiku MCP {d}: {int(g['boardings']):,} boardings, ${g['fare_revenue']:,.2f} fare revenue, "
                          f"${g['avg_fare_per_boarding']:.2f} per boarding  [grey62](plain SQL: ${ref[d][1]:,.2f})[/]")
    console.print("[#8CC7A1]✓ validated: Saiku serves the repaired day and matches plain SQL[/]" if ok else
                  "[#D9467A]✗ validation failed[/]")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="approve without asking (not recommended)")
    ap.add_argument("--approver", default="on-call data engineer")
    a = ap.parse_args()
    tools = Tools()
    failed = tools.get_failed_run()
    if "error" in failed:
        console.print("[#8CC7A1]no failed runs[/]")
        return 0
    day = failed["service_date"]
    console.print(Panel(f"Dagster run {failed['run_id']} for {day} failed. Diagnose, test a fix in a sandbox, ask a human.",
                        title="[bold]DataOps agent[/] · local LLM · read-only tools", border_style="#8CC7A1"))
    t0 = time.time()
    out = diagnose(tools)
    console.print(Panel(out["answer"].replace("`", "").replace("**", ""), title="diagnosis and proposal", border_style="#8CC7A1"))
    RUNS.mkdir(parents=True, exist_ok=True)
    record = {"service_date": day, "failed_run": failed["run_id"], **out, "seconds": round(time.time() - t0, 1)}
    fix = tools.last_passing_fix
    if not fix:
        console.print("[#D9467A]No candidate fix passed every check in the sandbox. Escalating to a human; nothing changed.[/]")
        (RUNS / "agent_last_run.json").write_text(json.dumps(record, indent=2, default=str) + "\n")
        return 1
    reason = f"export {tools.profile_source(day).get('export_version')} sends {fix['source']} in dollars; x{fix['multiply_by']} = integer cents"
    diff = contract_diff(tools, contract_text(tools, fix, reason))
    console.print(Panel(Syntax(diff, "diff", theme="ansi_dark", background_color="default"),
                        title="proposed change · needs human approval", border_style="#D9467A"))
    (RUNS / "pending_approval.json").write_text(json.dumps({"service_date": day, "fix": fix, "diff": diff}, indent=2) + "\n")
    if a.yes:
        answer = "y"
    else:
        try:
            answer = console.input("[bold]Approve and apply to production? \\[y/N] [/]").strip().lower()
        except EOFError:
            answer = "n"
    (RUNS / "pending_approval.json").unlink(missing_ok=True)
    approved = answer in ("y", "yes")
    with (ROOT / "checks" / "approvals.jsonl").open("a") as fh:
        fh.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "service_date": day, "approved": approved,
                             "approver": a.approver, "fix": {k: fix[k] for k in ("source", "target", "multiply_by")}}) + "\n")
    record["approved"] = approved
    if not approved:
        console.print("[#D9467A]Rejected. Production unchanged; the incident stays open for a human.[/]")
        (RUNS / "agent_last_run.json").write_text(json.dumps(record, indent=2, default=str) + "\n")
        return 1
    tools.env.contract_path.write_text(contract_text(tools, fix, reason, {
        "approved_by": a.approver, "approved_at": datetime.now().strftime("%Y-%m-%d %H:%M")}))
    console.print(f"[#8CC7A1]✓ approved by {a.approver}: contracts/fare_taps.yaml updated, rerunning {day} in Dagster[/]")
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_pipeline import run_day
    ok = run_day(day, trigger="agent-fix (approved)")
    record["rerun_ok"] = ok
    record["validated"] = ok and validate(tools, day)
    (RUNS / "agent_last_run.json").write_text(json.dumps(record, indent=2, default=str) + "\n")
    return 0 if record["validated"] else 1


if __name__ == "__main__":
    sys.exit(main())
