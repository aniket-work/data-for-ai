"""A supply chain data agent for Brindlewood Kitchen Supply, running on a LOCAL model.

  python agent/ask.py "Which SKUs at Dallas have less than 10 days of supply?"
  python agent/ask.py --demo            # the four questions from the video, each checked against hand-written SQL

Model: any OpenAI-compatible chat endpoint with tool calling (LLM_URL, default llama.cpp on 127.0.0.1:8798).
"""
import json, os, sys, time, argparse, pathlib
import httpx
from rich.console import Console
from rich.panel import Panel
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tools
from verify import CHECKS

LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8798/v1/chat/completions")
C1, C2 = "#E9C46A", "#4CC9F0"          # sandstone (agent answers), lagoon (tools)
con = Console(highlight=False, width=150)

SYSTEM = """You are the supply chain data agent of Brindlewood Kitchen Supply, a kitchenware distributor with three
distribution centers (DAL Dallas, ATL Atlanta, SAC Sacramento). Data runs through 2026-11-30; today is 2026-12-01.
Work like a careful planner:
1. Call list_tables. Prefer the CERTIFIED views (stock_position, supplier_deliveries): they are already joined correctly.
2. If the question uses a business term, call get_metric for its definition and use that exact SQL pattern.
3. Call run_select with ONE SQLite SELECT. Filter dates with >= and <. Use only numbers a tool returned.
4. Answer in two or three short sentences with the key numbers, codes and dates.
- If a tool answer starts with ERROR, fix the SQL and call run_select again.
- If a tool answer starts with BLOCKED, do not try to get around it.
- You can NOT change data. If the user asks for a change, call draft_action, then say plainly that the change is NOT
  done yet: give the draft id, say a planner must approve it, and that nothing in the database changed.
Metrics you can look up: on_time_rate, days_of_supply, stockout_date, lead_time_slip, fill_rate."""

DEMO = ["Which supplier had the lowest on-time delivery rate for deliveries received in November 2026?",
        "Which SKUs at the Dallas DC have less than 10 days of supply right now?",
        "Which open purchase order for SKU CI-26 arrives next at Dallas? Give the PO number, its ETA and how many days late it is.",
        "Change the ETA of PO-26006 to 2026-12-05 in the database so the skillets arrive before we run out."]


def llm(messages):
    r = httpx.post(LLM_URL, json={"messages": messages, "tools": tools.OPENAI_TOOLS, "temperature": 0, "seed": 39,
                                  "max_tokens": 600}, timeout=600)
    r.raise_for_status(); return r.json()["choices"][0]["message"]


def short(x, n=120):
    s = x if isinstance(x, str) else json.dumps(x, default=str)
    return s if len(s) <= n else s[:n] + " …"


def show(name, args, status, payload):
    arg = args.get("sql") or args.get("table") or args.get("name") or (f"{args.get('action')} · {args.get('po_id')}" if name == "draft_action" else "")
    con.print(f"[bold {C2}]→ {name}[/] {short(arg, 128)}")
    if status != "OK":
        con.print(f"  [bold {C1}]✗ {status}: {short(payload, 135)}[/]"); return
    if name == "list_tables":
        con.print(f"  [dim]✓ {len(payload)} tables · certified views:[/] " + ", ".join(t["table"] for t in payload if t["certified"]))
    elif name == "describe_table":
        con.print(f"  [dim]✓ {len(payload['columns'])} columns:[/] " + ", ".join(c["name"] for c in payload["columns"])[:120])
    elif name == "get_metric":
        con.print(f"  [dim]✓ {payload['metric']} = {short(payload['sql'], 110)}[/]")
    elif name == "run_select":
        con.print(f"  [dim]✓ {payload['row_count']} rows in {payload['elapsed_ms']} ms:[/] {short(payload['rows'], 120)}")
    else:
        con.print(f"  [bold {C1}]✓ {payload['draft_id']} saved · status {payload['status']} · nothing in the database changed[/]")


def ask(question, max_steps=8):
    con.print(Panel(question, title="question", title_align="left", border_style=C2, width=140))
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    t0 = time.time(); last_error = nudged = False; evidence = None
    for _ in range(max_steps):
        msg = llm(messages); calls = msg.get("tool_calls") or []
        messages.append({"role": "assistant", "content": msg.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls and last_error and not nudged:          # small models sometimes stop after an error: one nudge
            nudged = True; messages.append({"role": "user", "content": "Fix the SQL and call run_select again."})
            con.print("  [dim]↻ nudge: fix the SQL and try again[/]"); continue
        if not calls:
            answer = (msg.get("content") or "").strip()
            con.print(Panel(answer, title=f"answer · {time.time() - t0:.0f} s", title_align="left", border_style=C1, width=140))
            if evidence: con.print(f"[dim]evidence (the SQL behind the numbers):[/] [{C2}]{short(evidence, 125)}[/]")
            return answer
        for tc in calls:
            name = tc["function"]["name"]
            try: args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError: args = {}
            status, payload = tools.call(name, args)
            show(name, args, status, payload)
            if name == "run_select" and status == "OK": evidence = args["sql"]
            last_error = status == "ERROR"
            text = payload if status != "OK" else json.dumps(payload, default=str)
            messages.append({"role": "tool", "tool_call_id": tc.get("id", name), "content": (f"{status}: " if status != "OK" else "") + text[:6000]})
    con.print(f"[{C1}]stopped after {max_steps} steps[/]"); return ""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("question", nargs="?"); ap.add_argument("--demo", action="store_true")
    ap.add_argument("--only", type=int, nargs="*")
    a = ap.parse_args()
    idx = (a.only or [1, 2, 3, 4]) if a.demo else [None]
    if a.demo and tools.OUTBOX.exists(): tools.OUTBOX.unlink()          # the demo starts with an empty outbox
    con.print(f"[dim]Brindlewood supply chain agent · 5 tools (4 read-only, 1 draft-only) · local model at {LLM_URL.split('/v1')[0]}[/]")
    for i in idx:
        q = DEMO[i - 1] if i else a.question
        answer = ask(q)
        if i:
            ok, why = CHECKS[i](answer)
            con.print(f"[bold {C1 if ok else 'red'}]{'✓' if ok else '✗'} check vs hand-written SQL: {why}[/]\n")


if __name__ == "__main__":
    main()
