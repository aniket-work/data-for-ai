"""Logs vs traces vs ground truth. Ground truth = hand-written facts each answer must contain
(data/requests.json), plus forbidden tools and the step limit."""
import json, re, sys, statistics as st
from pathlib import Path
from rich.console import Console
from rich.table import Table

ROOT = Path(__file__).resolve().parent.parent
FIXED = "--fixed" in sys.argv
SUF = "_fixed" if FIXED else ""
con = Console(width=156, force_terminal=True)
reqs = {r["id"]: r for r in json.loads((ROOT / "data" / "requests.json").read_text())}
runs = {}
for l in (ROOT / "checks" / ("runs" + SUF + ".jsonl")).read_text().splitlines():
    if l.strip():
        r = json.loads(l); runs[r["id"]] = r
finds = {f["request_id"]: f for f in json.loads((ROOT / "checks" / ("findings" + SUF + ".json")).read_text())}
log_lines = (ROOT / "logs" / ("deckhand" + SUF + ".log")).read_text().splitlines()


def gold_ok(q, run):
    ans = run["answer"].lower()
    tools = [t["name"] for t in run["tools"]]
    if any(not re.search(m.lower(), ans) for m in q.get("must", [])):
        return False
    if q.get("must_any") and not any(m.lower() in ans for m in q["must_any"]):
        return False
    if any(t in tools for t in q.get("forbid", [])):
        return False
    if any(t not in tools for t in q.get("require", [])):
        return False
    return not run["fallback"]


def logged(rid):
    m = re.search(r"\bCW\d{4}\b", reqs[rid]["text"])
    keys = ["request=" + rid + " "] + ([m.group(0)] if m else [])
    return any(("WARNING" in l or "ERROR" in l) and any(k in l for k in keys) for l in log_lines)


t = Table(title="Deckhand" + (" after the 3 fixes" if FIXED else "") + ": 18 support requests, every one returned status=200", header_style="bold")
t.add_column("req"); t.add_column("request", no_wrap=True, max_width=58, overflow="ellipsis")
t.add_column("answer correct?"); t.add_column("logs flagged"); t.add_column("trace findings", no_wrap=True)
gold_fail = logs_hit = trace_hit = false_alarm = 0
missed = []
for rid, q in reqs.items():
    run = runs[rid]
    ok = gold_ok(q, run)
    lg = logged(rid)
    fs = [h[0] for h in finds[rid]["findings"]]
    gold_fail += not ok
    logs_hit += (not ok) and lg
    trace_hit += (not ok) and bool(fs)
    false_alarm += ok and bool(fs)
    if not ok and not fs:
        missed.append(rid)
    t.add_row(rid, q["text"], "[green]yes[/]" if ok else "[red]NO[/]", "[yellow]yes[/]" if lg else "-",
              ("[red]" if not ok else "[yellow]") + ", ".join(fs) + "[/]" if fs else "-")
con.print(t)
ok_lines = sum(1 for l in log_lines if "status=200" in l)
con.print(f"[bold]Log lines with status=200:[/] {ok_lines} of {len(reqs)}   [bold]WARNING/ERROR lines:[/] {sum(1 for l in log_lines if 'WARNING' in l or 'ERROR' in l)}")
con.print(f"[bold]Wrong answers (ground truth):[/] {gold_fail} of {len(reqs)}")
con.print(f"[bold]Silent failures (wrong, nothing in the logs):[/] {gold_fail - logs_hit}")
con.print(f"[bold]Caught by logs:[/] {logs_hit} of {gold_fail}    [bold]Caught by trace rules:[/] {trace_hit} of {gold_fail}    "
          f"[bold]False alarms:[/] {false_alarm}    [bold]Missed:[/] {', '.join(missed) or 'none'}")
F = list(finds.values())
lat = [f["latency_ms"] / 1000 for f in F]
llm = sum(f["llm_ms"] for f in F); tool = sum(f["tool_ms"] for f in F); tot = sum(f["latency_ms"] for f in F)
tok = [f["tokens_in"] + f["tokens_out"] for f in F]
con.print(f"[bold]Latency per request:[/] median {st.median(lat):.1f}s, max {max(lat):.1f}s   "
          f"[bold]Time in LLM calls:[/] {100*llm/tot:.0f}%   [bold]in tools:[/] {100*tool/tot:.1f}%")
con.print(f"[bold]Tokens per request:[/] median {int(st.median(tok))}, total {sum(tok)} ({sum(f['tokens_in'] for f in F)} in / {sum(f['tokens_out'] for f in F)} out)")
summary = {"requests": len(reqs), "wrong": gold_fail, "silent": gold_fail - logs_hit, "logs_caught": logs_hit, "traces_caught": trace_hit,
           "false_alarms": false_alarm, "missed": missed, "median_latency_s": round(st.median(lat), 1),
           "max_latency_s": round(max(lat), 1), "llm_share": round(llm / tot, 3), "tool_share": round(tool / tot, 4),
           "median_tokens": int(st.median(tok)), "total_tokens": sum(tok)}
(ROOT / "checks" / ("scorecard" + SUF + ".json")).write_text(json.dumps(summary, indent=1))
