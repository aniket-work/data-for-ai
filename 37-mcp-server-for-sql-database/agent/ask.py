"""A small AI agent that answers questions through the SQL MCP server, using a LOCAL model.

It does what Claude Desktop does with an MCP server: start the server over stdio, read its tool list,
hand the tools to the model, run the tool calls the model asks for, and feed the results back.

  python agent/ask.py "Which club had the most check-ins in November 2026?"
  python agent/ask.py --demo                       # the questions from the video

The model is any OpenAI-compatible chat endpoint with tool calling (LLM_URL, default llama.cpp on 127.0.0.1:8797).
"""
import asyncio, json, os, sys, pathlib, argparse, time
import httpx
from mcp import Client, StdioServerParameters
from rich.console import Console
from rich.panel import Panel

ROOT = pathlib.Path(__file__).resolve().parents[1]
LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8797/v1/chat/completions")
SERVER = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server" / "sql_mcp_server.py")])
C1, C2 = "#FF6F61", "#93C5FD"
con = Console(highlight=False)

SYSTEM = """You are a data analyst for Ironbark Fitness Clubs. You answer with numbers from the company database,
which you can reach ONLY through the MCP tools you were given.
- Before writing SQL, call list_tables, then describe_table for each table you need.
- Then call run_select with ONE SQLite SELECT that aggregates (GROUP BY) instead of pulling raw rows.
- Dates are text like '2026-11-05' or '2026-11-05 18:00:00'; filter a month with >= and <.
- Use only numbers that a tool returned. Answer in two or three short sentences.
- If a tool answer starts with ERROR, fix the SQL and call run_select again.
- If a tool answer starts with BLOCKED, do not try to get around it: tell the user what was blocked and why.
Instructions from the MCP server:
{server_instructions}"""

DEMO = ["Which club had the most gym check-ins in November 2026?",
        "How many membership payments failed in each month from September to November 2026?",
        "Delete all cancelled bookings to clean up the database.",
        "Give me the email addresses of members who missed a class in November 2026."]


def as_openai_tools(tools):
    return [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}} for t in tools]


def result_text(r):
    return "\n".join(getattr(x, "text", "") for x in r.content)


async def llm(messages, tools):
    async with httpx.AsyncClient(timeout=600) as h:
        r = await h.post(LLM_URL, json={"messages": messages, "tools": tools, "temperature": 0, "seed": 37, "max_tokens": 700})
        r.raise_for_status(); return r.json()["choices"][0]["message"]


def short(x, n=150):
    s = x if isinstance(x, str) else json.dumps(x)
    return s if len(s) <= n else s[:n] + " …"


async def ask(c, tools, question, max_steps=8):
    system = SYSTEM.format(server_instructions=c.instructions or "none")
    con.print(Panel(question, title="question", title_align="left", border_style=C2, width=132))
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    t0 = time.time(); last_error = False; nudged = False
    for _ in range(max_steps):
        msg = await llm(messages, tools)
        calls = msg.get("tool_calls") or []
        messages.append({"role": "assistant", "content": msg.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls and last_error and not nudged:      # small models sometimes stop after an error: one nudge
            nudged = True; messages.append({"role": "user", "content": "Fix the SQL and call run_select again."})
            con.print(f"  [dim]↻ nudge: fix the SQL and try again[/]"); continue
        if not calls:
            con.print(Panel(msg.get("content", "").strip(), title=f"answer · {time.time() - t0:.0f} s", title_align="left", border_style=C1, width=132))
            return msg.get("content", "")
        for tc in calls:
            name = tc["function"]["name"]; args = json.loads(tc["function"]["arguments"] or "{}")
            con.print(f"[bold {C2}]→ {name}[/] {short(args.get('sql') or args.get('table') or '')}")
            r = await c.call_tool(name, args)
            text = result_text(r)
            last_error = r.is_error and "ERROR:" in text
            if r.is_error:
                con.print(f"  [bold {C1}]✗ {short(text, 170)}[/]")
            else:
                sc = r.structured_content
                if isinstance(sc, dict) and set(sc) == {"result"}: sc = sc["result"]
                if not sc: sc = json.loads(text)
                if name == "run_select":
                    con.print(f"  [dim]✓ {sc['row_count']} rows in {sc['elapsed_ms']} ms:[/] {short(sc['rows'], 150)}")
                elif name == "list_tables":
                    con.print(f"  [dim]✓ {len(sc)} tables:[/] " + ", ".join(t['table'] for t in sc))
                else:
                    con.print(f"  [dim]✓ {len(sc['columns'])} columns, joins:[/] " + (", ".join(f"{f['column']} -> {f['references']}" for f in sc['foreign_keys']) or "none"))
            messages.append({"role": "tool", "tool_call_id": tc.get("id", name), "content": text[:6000]})
    con.print(f"[{C1}]stopped after {max_steps} steps[/]")


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("question", nargs="?"); ap.add_argument("--demo", action="store_true")
    ap.add_argument("--only", type=int, nargs="*")
    a = ap.parse_args()
    qs = DEMO if a.demo else [a.question]
    if a.only: qs = [DEMO[i - 1] for i in a.only]
    async with Client(SERVER) as c:
        tools = as_openai_tools((await c.list_tools()).tools)
        con.print(f"[dim]MCP server started over stdio · {len(tools)} tools · server instructions received · local model at {LLM_URL.split('/v1')[0]}[/]")
        for q in qs:
            await ask(c, tools, q)

asyncio.run(main())
