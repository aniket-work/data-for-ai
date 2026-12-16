"""Send one support request through the multi-agent team and print its trace, one line per agent turn.

  python scripts/ask.py T05                      # live run (local LLM), then print the new trace
  python scripts/ask.py T05 --replay             # print the trace recorded by the baseline suite
  python scripts/ask.py T05 --replay --guarded   # ... or by the guarded suite
"""
import json, os, sys, time
from collections import defaultdict
from pathlib import Path
from rich.console import Console
from rich.text import Text
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
con = Console(width=int(os.getenv("COLUMNS", "150")), highlight=False, soft_wrap=True)


def pad(markup, width):
    return markup + " " * max(0, width - Text.from_markup(markup).cell_len)
args = [a for a in sys.argv[1:] if not a.startswith("--")]
tid = args[0] if args else "T05"
TASKS = {t["id"]: t for t in json.loads((ROOT / "data" / "tasks.json").read_text())}
mode = "guarded" if "--guarded" in sys.argv else "baseline"


def load(files):
    out = []
    for f in files:
        if Path(f).exists():
            out += [json.loads(l) for l in Path(f).open()]
    return out


if "--replay" in sys.argv:
    spans = load([ROOT / "traces" / ("spans_%s.jsonl" % mode), ROOT / "traces" / "spans_diagnostics.jsonl"])
    roots = [s for s in spans if s["name"] == "invoke_agent brackenridge_support" and s["attributes"].get("multiagent.task.id") == tid]
    root = roots[-1]
else:
    if "--guarded" in sys.argv:
        os.environ["GUARDS"] = "1"
    from frontdesk import telemetry
    provider, _ = telemetry.setup()
    from frontdesk import graph
    import logging
    logging.basicConfig(level=logging.WARNING)
    rec = graph.run_task(TASKS[tid], "live")
    provider.force_flush(); time.sleep(1.5)
    spans = load([telemetry.trace_file(), ROOT / "traces" / "spans_diagnostics.jsonl"])
    root = [s for s in spans if s["name"] == "invoke_agent brackenridge_support" and s["attributes"].get("multiagent.task.id") == tid][-1]

tr = [s for s in spans if s["trace_id"] == root["trace_id"]]
kids = defaultdict(list)
for s in sorted(tr, key=lambda s: s["start_ns"]):
    kids[s["parent_id"]].append(s)
t = TASKS[tid]
for h in t.get("history", []):
    con.print("[grey50]" + h + "[/]")
con.print("[bold]Customer:[/] " + t["request"])
con.print("[grey50]trace %s…  (%s)[/]" % (root["trace_id"][:12], mode))
n = 0
for s in kids[root["span_id"]]:
    if not s["name"].startswith("invoke_agent "):
        continue
    n += 1
    a = s["attributes"]; name = a["gen_ai.agent.name"]
    toks = sum(k["attributes"].get("gen_ai.usage.input_tokens", 0) + k["attributes"].get("gen_ai.usage.output_tokens", 0)
               for k in kids[s["span_id"]] if k["name"].startswith("chat "))
    tools = []
    for k in kids[s["span_id"]]:
        if k["name"].startswith("execute_tool"):
            bad = k["status"] == "ERROR"
            deep = [d for c in kids[k["span_id"]] for d in [c] + kids[c["span_id"]] if d["status"] == "ERROR"]
            mark = "[red]✗[/]" if bad else ("[green]✓[/]" + (" [red](%s: %s ✗)[/]" % (deep[-1]["service"].replace("brackenridge-", ""), deep[-1]["status_message"]) if deep else ""))
            tools.append(k["attributes"]["gen_ai.tool.name"] + " " + mark)
    nxt = ""
    for k in kids[s["span_id"]]:
        if k["name"].startswith("handoff "):
            ka = k["attributes"]
            blk = ka.get("multiagent.handoff.blocked")
            ctx = "" if ka.get("multiagent.handoff.account_id_carried") or ka.get("multiagent.handoff.repaired") else " [yellow](no account id)[/]"
            nxt = ("[red]✋ %s blocked: %s[/]" % (k["name"].replace("handoff ", ""), blk)) if blk else ("[#FF7F6B]→ %s[/]%s" % (ka["multiagent.handoff.to"], ctx))
    if not nxt:
        dec = a.get("multiagent.decision") or a.get("multiagent.outcome", "")
        nxt = "[#38D9F5]FINISH[/]" if dec == "FINISH" else ("[grey70]report → frontdesk[/]" if dec == "report" else dec)
    col = "#38D9F5" if name == "frontdesk" else "white"
    con.print(" %2d  [%s]%-13s[/] %s %s [grey50]%s tok %4.1fs[/]" % (n, col, name, pad(", ".join(tools), 46), pad(nxt, 34),
              "{:,}".format(toks).rjust(6), (s["end_ns"] - s["start_ns"]) / 1e9))
ra = root["attributes"]
con.print("[bold]Reply:[/] " + ra.get("langfuse.trace.output", ""))
con.print("[grey50]hops %s · agent turns %d · tokens %s · %.0f s · outcome %s%s[/]" % (ra.get("multiagent.hops"), n,
          "{:,}".format(ra.get("multiagent.tokens.total", 0)), (root["end_ns"] - root["start_ns"]) / 1e9, ra.get("multiagent.outcome"),
          (" · graph stopped: " + ra["multiagent.graph_error"]) if ra.get("multiagent.graph_error") else ""))
