"""Ask Deckhand one of the 18 requests, live, and print what a user, a log file and a trace each see.
  python scripts/ask.py R01          # run live (traced to file + Phoenix + Langfuse when configured)
  python scripts/ask.py R01 --replay # replay the stored suite run, no LLM needed
"""
import json, os, sys, logging, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rich.console import Console
from rich.tree import Tree
from rich.panel import Panel

ROOT = Path(__file__).resolve().parent.parent
con = Console(width=156, force_terminal=True)
rid = sys.argv[1]
q = {r["id"]: r for r in json.loads((ROOT / "data" / "requests.json").read_text())}[rid]
con.print(Panel(q["text"], title="customer asks (" + rid + ")", border_style="bright_magenta", width=110))

if "--replay" in sys.argv:
    run = [json.loads(l) for l in (ROOT / "checks" / "runs.jsonl").read_text().splitlines() if json.loads(l)["id"] == rid][-1]
    trace_file = ROOT / "traces" / "spans.jsonl"
    logline = next((l for l in (ROOT / "logs" / "deckhand.log").read_text().splitlines() if "request=" + rid + " " in l), "")
    logline = logline.split(" ", 2)[-1] if logline else ""
else:
    from deckhand import telemetry
    provider, _ = telemetry.setup()
    from deckhand import agent
    buf = io.StringIO()
    h = logging.StreamHandler(buf); h.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    logging.getLogger("deckhand").addHandler(h); logging.getLogger("deckhand").setLevel(logging.INFO)
    run = agent.answer(rid, q["text"], session="live")
    provider.force_flush()
    trace_file = Path(os.getenv("TRACE_FILE", ROOT / "traces" / "spans.jsonl"))
    logline = buf.getvalue().strip().splitlines()[-1]

con.print(Panel(run["answer"], title="Deckhand answers", border_style="green", width=110))
con.print("[bold]app log:[/] [green]" + logline + "[/]")
con.print()
spans = [json.loads(l) for l in trace_file.read_text().splitlines() if l.strip() and json.loads(l)["trace_id"] == run["trace_id"]]
kids = {}
for s in spans:
    kids.setdefault(s["parent_id"], []).append(s)
for v in kids.values():
    v.sort(key=lambda s: s["start_ns"])


def label(s):
    a = s["attributes"]; ms = (s["end_ns"] - s["start_ns"]) / 1e6
    err = s["status"] == "ERROR"
    txt = ("[bold red]" if err else "[bold cyan]") + s["name"] + "[/]" + f"  [dim]{ms:,.0f} ms[/]"
    if a.get("gen_ai.operation.name") == "chat":
        out = json.loads(a.get("gen_ai.output.messages", "{}"))
        txt += f"  tokens {a.get('gen_ai.usage.input_tokens')} in / {a.get('gen_ai.usage.output_tokens')} out"
        if out.get("tool_calls"):
            txt += "  [magenta]-> " + ", ".join(c["name"] + c["arguments"] for c in out["tool_calls"]) + "[/]"
        else:
            txt += "  [magenta]-> final answer[/]"
    elif a.get("gen_ai.operation.name") == "execute_tool":
        txt += "  result " + a.get("gen_ai.tool.call.result", "")[:70]
    elif a.get("gen_ai.operation.name") == "retrieval":
        hits = a.get("deckhand.retrieval.hits")
        txt += f"  {a.get('gen_ai.data_source.id')}  query={a.get('gen_ai.retrieval.query.text', '')[:40]!r}  " + ("[bold red]0 docs[/]" if hits == 0 else f"{hits} docs")
    if err:
        txt += f"  [bold red]status=ERROR {s['status_message']}[/]"
    return txt


root = next(s for s in spans if s["name"].startswith("invoke_agent"))
tree = Tree(label(root) + f"  steps={root['attributes'].get('deckhand.steps')}")


def walk(node, s):
    for c in kids.get(s["span_id"], []):
        walk(node.add(label(c)), c)


walk(tree, root)
con.print(Panel(tree, title="the trace (OpenTelemetry, GenAI semantic conventions)", border_style="cyan", width=156))
