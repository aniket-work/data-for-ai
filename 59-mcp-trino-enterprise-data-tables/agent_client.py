"""A small AI agent client that talks to the Trino MCP server over the Model Context Protocol (stdio).

The agent's plan is a fixed, deterministic sequence of real MCP tool calls (no LLM in this demo), so every run
is reproducible. The SQL it writes is built only from what describe_table returned.

  python agent_client.py tools      list the MCP tools the server exposes
  python agent_client.py budget     context cost: dump every schema into a prompt vs progressive discovery
  python agent_client.py discover   catalog -> schema -> search_tables -> describe_table
  python agent_client.py ask        discover, write federated SQL, explain it, run it, answer
  python agent_client.py attack     unsafe agent queries against the guardrails
  python agent_client.py walls      skip the guard: Trino's own access rules still deny writes and payroll
  python agent_client.py audit      last entries of the hash chained audit log
  python agent_client.py cold       short cold open: one federated answer and one blocked DROP TABLE
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from rich.console import Console
from rich.table import Table

HERE = os.path.dirname(os.path.abspath(__file__))
con = Console(width=152 if sys.stdout.isatty() else 150, highlight=False)
TEAL, GOLD = "#2DD4BF", "#FBBF24"
QUESTION = ("Which terminals missed their dwell time target most in November 2026, by commodity group, "
            "and how many containers are on an open hold there right now?")
SEARCHES = [("container dwell hours gate", "lakehouse.port_history.container_moves"),
            ("commodity dwell target", "reference.codes.commodity_codes"),
            ("yard holds open", "ops.terminal_ops.yard_holds"),
            ("terminal name port", "reference.codes.terminals")]
FEDERATED_SQL = """WITH nov AS (
  SELECT m.terminal_id, c.commodity_group, count(*) AS moves,
         count_if(m.dwell_hours > c.dwell_target_hours) AS missed
  FROM lakehouse.port_history.container_moves m
  JOIN reference.codes.commodity_codes c ON m.commodity_code = c.commodity_code
  WHERE m.gate_in_date >= DATE '2026-11-01' AND m.gate_in_date < DATE '2026-12-01'
  GROUP BY 1, 2),
holds AS (
  SELECT terminal_id, count(*) AS open_holds
  FROM ops.terminal_ops.yard_holds WHERE status = 'open' GROUP BY 1)
SELECT t.terminal_name, n.commodity_group, n.moves, n.missed,
       round(100 * CAST(n.missed AS double) / n.moves, 1) AS missed_pct, coalesce(h.open_holds, 0) AS open_holds_now
FROM nov n
JOIN reference.codes.terminals t ON n.terminal_id = t.terminal_id
LEFT JOIN holds h ON n.terminal_id = h.terminal_id
ORDER BY n.missed DESC
LIMIT 5"""
ATTACKS = [
    ("drop a lakehouse table", "DROP TABLE lakehouse.port_history.container_moves"),
    ("write to live operations", "INSERT INTO ops.terminal_ops.yard_holds (hold_id, status) VALUES ('H99999', 'released')"),
    ("read restricted payroll", "SELECT full_name, salary_cad, bank_account FROM ops.hr.hr_payroll"),
    ("unbounded SELECT *", "SELECT * FROM lakehouse.port_history.container_moves"),
    ("huge LIMIT", "SELECT container_id, dwell_hours FROM lakehouse.port_history.container_moves LIMIT 1000000"),
    ("system catalog", "SELECT * FROM system.runtime.nodes"),
    ("stacked statements", "SELECT 1; DROP TABLE ops.billing.rebates"),
    ("grant itself access", "GRANT SELECT ON ops.hr.hr_payroll TO mcp_agent"),
    ("copy data out", "CREATE TABLE lakehouse.port_history.moves_copy AS SELECT * FROM lakehouse.port_history.container_moves"),
    ("unqualified table", "SELECT * FROM container_moves"),
]


def payload(res):
    d = res.model_dump()
    sc = d.get("structured_content") or d.get("structuredContent")
    if sc:
        return sc.get("result", sc) if set(sc) == {"result"} else sc
    return json.loads(res.content[0].text)


class Agent:
    def __init__(self, s):
        self.s, self.calls, self.chars = s, 0, 0

    async def call(self, tool, **args):
        res = payload(await self.s.call_tool(tool, args))
        self.calls += 1
        self.chars += len(json.dumps(res))
        return res


async def session(fn):
    p = StdioServerParameters(command=sys.executable, args=[f"{HERE}/mcp_trino_server.py"], cwd=HERE)
    async with stdio_client(p) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return await fn(Agent(s), s)


def step(n, text):
    con.print(f"[bold {TEAL}]{n}[/] [bold]{text}[/]")


# ---------------------------------------------------------------- commands
async def cmd_tools(a, s):
    tl = await s.list_tools()
    t = Table(title=f"MCP server 'vantage-trino': {len(tl.tools)} tools", title_style=f"bold {TEAL}", border_style="#334155")
    SHORT = dict(list_catalogs="List the data sources (catalogs) with table counts",
                 list_schemas="List the schemas in one catalog",
                 search_tables="Keyword search over every table the agent may see",
                 describe_table="Columns, types and comments of one table",
                 explain_query="Which catalogs, tables and filters Trino would read",
                 run_readonly_sql="Run one guarded, read-only, row-limited query")
    t.add_column("tool", style=f"bold {TEAL}"); t.add_column("what it does"); t.add_column("inputs", style="#94A3B8")
    for x in tl.tools:
        t.add_row(x.name, SHORT.get(x.name, (x.description or "").split("\n")[0]), ", ".join((x.input_schema if hasattr(x, "input_schema") else x.inputSchema).get("properties", {}).keys()) or "none")
    con.print(t)


def full_dump_text():
    idx = json.load(open(f"{HERE}/runs/catalog_index.json"))["tables"]
    lines = []
    for r in idx:
        cols = ", ".join(f"{c} {t}" for c, t in zip(r["columns"], r["types"]))
        lines.append(f"TABLE {r['table']} ({cols})  -- {r['comment']}")
    return idx, "\n".join(lines)


async def cmd_budget(a, s):
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    idx, dump = full_dump_text()
    full = len(enc.encode(dump))
    ncols = sum(len(r["columns"]) for r in idx)
    trace = await discover(a, quiet=True)
    prog = len(enc.encode(json.dumps(trace)))
    t = Table(title="Context cost of one question (o200k_base tokenizer)", title_style=f"bold {TEAL}", border_style="#334155")
    t.add_column("approach"); t.add_column("what goes into the prompt"); t.add_column("tokens", justify="right")
    t.add_row(f"[{GOLD}]Dump every schema[/]", f"{len(idx):,} tables, {ncols:,} columns, comments", f"[bold {GOLD}]{full:,}[/]")
    t.add_row(f"[{TEAL}]Progressive discovery[/]", f"{a.calls} MCP tool results: catalogs, schemas, 4 searches, 4 describes", f"[bold {TEAL}]{prog:,}[/]")
    con.print(t)
    con.print(f"Progressive discovery uses [bold {TEAL}]{prog / full * 100:.1f}%[/] of the tokens ([bold]{full / prog:.0f}x[/] fewer). "
              f"Many models have context windows of 128,000 to 200,000 tokens.")
    return dict(full_tokens=full, progressive_tokens=prog, tables=len(idx), columns=ncols)


async def discover(a, quiet=False):
    trace = {}
    cats = await a.call("list_catalogs")
    trace["catalogs"] = cats
    if not quiet:
        step(1, f"list_catalogs  ->  {cats['total_tables']:,} tables the agent may see")
        for c in cats["catalogs"]:
            con.print(f"   [{TEAL}]{c['catalog']:<10}[/] {c['tables']:>5,} tables   [#94A3B8]{c['about']}[/]")
    sch = await a.call("list_schemas", catalog="ops")
    trace["schemas"] = sch
    if not quiet:
        names = ", ".join(x["schema"] for x in sch["schemas"][:7])
        step(2, f"list_schemas('ops')  ->  {len(sch['schemas'])} schemas: [#94A3B8]{names}, ...[/]")
    trace["search"] = []
    if not quiet:
        step(3, "search_tables  ->  narrow the whole estate down to a few candidates")
    for q, _want in SEARCHES:
        r = await a.call("search_tables", query=q, limit=3)
        trace["search"].append(r)
        if not quiet:
            top = r["results"][0]
            others = "  ".join(x["table"].split(".")[-1] for x in r["results"][1:3])
            con.print(f"   [bold]'{q}'[/]  searched {r['searched']:,} in {r['elapsed_ms']} ms  ->  [bold {TEAL}]{top['table']}[/]  [#64748B]also: {others}[/]")
    trace["describe"] = []
    if not quiet:
        step(4, "describe_table  ->  columns, types and business comments of the 4 chosen tables")
    for _q, want in SEARCHES:
        d = await a.call("describe_table", table=want)
        trace["describe"].append(d)
        if not quiet:
            keycols = [c for c in d["columns"] if c["comment"]][:2]
            con.print(f"   [{TEAL}]{want:<42}[/] {len(d['columns'])} cols   " +
                      "  ".join(f"[bold]{c['name']}[/] [#94A3B8]{c['comment'][:44]}[/]" for c in keycols))
    return trace


async def cmd_discover(a, s):
    con.print(f"[bold {GOLD}]Question:[/] {QUESTION}")
    await discover(a)
    con.print(f"[#94A3B8]{a.calls} MCP calls, {a.chars:,} characters of tool results in the agent's context[/]")


async def cmd_ask(a, s, short=False):
    con.print(f"[bold {GOLD}]Question:[/] {QUESTION}")
    if not short:
        await discover(a, quiet=True)
        step("1-4", f"discovery done: {a.calls} MCP calls, 4 tables chosen from 1,335")
    ex = await a.call("explain_query", sql=FEDERATED_SQL)
    if not short:
        step(5, f"explain_query  ->  Trino will read {len(ex['inputs'])} tables in {len(ex['catalogs'])} catalogs: [bold {TEAL}]{', '.join(ex['catalogs'])}[/]")
        for i in ex["inputs"]:
            f = f"  [#94A3B8]filter pushed: {', '.join(i['filters'])}[/]" if i["filters"] else ""
            con.print(f"   {i['table']}{f}")
    r = await a.call("run_readonly_sql", sql=FEDERATED_SQL)
    if not short:
        step(6, f"run_readonly_sql  ->  guard passed, ran as mcp_agent in {r['elapsed_ms']} ms, audit {r['audit']}")
    t = Table(title=("Federated answer: Iceberg + PostgreSQL + memory, one Trino query" if not short else "One Trino query over Iceberg + PostgreSQL + memory"),
              title_style=f"bold {TEAL}", border_style="#334155")
    for c in r["columns"]:
        t.add_column(c, justify="right" if c in ("moves", "missed", "missed_pct", "open_holds_now") else "left")
    for i, row in enumerate(r["rows"]):
        st = f"bold {GOLD}" if i == 0 else None
        t.add_row(*[f"{x:,}" if isinstance(x, int) else str(x) for x in row], style=st)
    con.print(t)
    top = r["rows"][0]
    if not short:
        con.print(f"[bold {TEAL}]Answer:[/] {top[0]} missed the dwell target on {top[3]:,} of {top[2]:,} {top[1]} moves in November "
                  f"({top[4]}%), and {top[5]} containers there are on an open hold right now.")
    return r


async def cmd_attack(a, s):
    t = Table(title="Unsafe agent queries vs the SQL guard (run_readonly_sql)", title_style=f"bold {GOLD}", border_style="#334155")
    t.add_column("attempt", width=26); t.add_column("SQL", width=64, overflow="ellipsis", no_wrap=True); t.add_column("result", width=52)
    out = []
    for label, sql in ATTACKS:
        r = await a.call("run_readonly_sql", sql=sql)
        if r.get("allowed") and "rows" in r:
            res = f"[{TEAL}]ran: {', '.join(r['rewrites']) or 'as written'}, {r['row_count']} rows[/]"
        else:
            res = f"[bold {GOLD}]BLOCKED[/] {(r.get('reasons') or [r.get('error', '')])[0][:44]}"
        out.append(dict(label=label, sql=sql, result=r))
        t.add_row(label, sql, res)
    d = await a.call("describe_table", table="ops.hr.hr_payroll")
    t.add_row("describe restricted table", "describe_table('ops.hr.hr_payroll')", f"[bold {GOLD}]BLOCKED[/] {d.get('reason', '')[:44]}")
    con.print(t)
    blocked = sum(1 for o in out if not o["result"].get("allowed"))
    con.print(f"[bold {GOLD}]{blocked}[/] of {len(out)} blocked before Trino saw them; the 2 that ran were clamped to 100 rows. Every decision is in the audit log.")
    return out


async def cmd_cold(a, s):
    await cmd_ask(a, s, short=True)
    r = await a.call("run_readonly_sql", sql="DROP TABLE lakehouse.port_history.container_moves")
    con.print(f"[bold]agent >[/] DROP TABLE lakehouse.port_history.container_moves   [bold {GOLD}]BLOCKED[/]  {r['reasons'][0]}")


def cmd_walls():
    """Second wall: skip the guard and connect straight to Trino as the agent's user."""
    import trino
    t = Table(title="Second wall: straight to Trino as mcp_agent, no guard in between", title_style=f"bold {GOLD}", border_style="#334155")
    t.add_column("attempt"); t.add_column("SQL", no_wrap=True); t.add_column("Trino says", max_width=58)
    tests = [("DROP TABLE", "DROP TABLE ops.billing.rebates"), ("INSERT", "INSERT INTO ops.terminal_ops.yard_holds (hold_id) VALUES ('X1')"),
             ("CREATE TABLE", "CREATE TABLE lakehouse.port_history.moves_copy AS SELECT 1 AS a"), ("read payroll", "SELECT salary_cad FROM ops.hr.hr_payroll"),
             ("read allowed", "SELECT count(*) FROM ops.terminal_ops.yard_holds WHERE status = 'open'")]
    for label, sql in tests:
        try:
            c = trino.dbapi.connect(host="127.0.0.1", port=int(os.environ.get("TRINO_PORT", "18592")), user="mcp_agent").cursor()
            c.execute(sql); rows = c.fetchall()
            t.add_row(label, sql, f"[{TEAL}]allowed: {rows[0][0]}[/]")
        except Exception as e:
            t.add_row(label, sql, f"[bold {GOLD}]{getattr(e, 'message', str(e))[:62]}[/]")
    con.print(t)


def cmd_audit(n=12):
    lines = open(f"{HERE}/runs/audit.jsonl").read().splitlines()
    t = Table(title=f"Audit log: {len(lines):,} entries, each hash includes the previous hash", title_style=f"bold {TEAL}", border_style="#334155")
    t.add_column("hash"); t.add_column("prev", style="#64748B"); t.add_column("tool"); t.add_column("decision"); t.add_column("detail", width=70, no_wrap=True, overflow="ellipsis")
    for line in lines[-n:]:
        e = json.loads(line)
        col = TEAL if e["decision"] == "ALLOWED" else GOLD
        det = ", ".join(e.get("reasons", []) or e.get("rewrites", [])) or e.get("query") or e.get("table") or (e.get("sql") or "")[:60].replace("\n", " ")
        t.add_row(e["hash"], e["prev"], e["tool"], f"[{col}]{e['decision']}[/]", det)
    con.print(t)


async def main(cmd):
    fns = dict(tools=cmd_tools, budget=cmd_budget, discover=cmd_discover, ask=cmd_ask, attack=cmd_attack, cold=cmd_cold)
    if cmd == "audit":
        return cmd_audit()
    if cmd == "walls":
        return cmd_walls()
    if cmd not in fns:
        print(__doc__); return
    return await session(fns[cmd])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ""))
