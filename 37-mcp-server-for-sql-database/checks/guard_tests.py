"""Proves the guardrails through the real MCP protocol, with no AI model involved.

  python checks/guard_tests.py

The server is started with a 3 s time limit here so the runaway-query test is quick (the default is 30 s).
"""
import asyncio, json, sys, pathlib
from mcp import Client, StdioServerParameters
from rich.console import Console
from rich.table import Table

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server" / "sql_mcp_server.py")],
                               env={"SQL_MCP_TIMEOUT_S": "3"})
C1, C2 = "#FF6F61", "#93C5FD"
CASES = [  # (what we try, sql, expected: ALLOW or BLOCK)
    ("a normal aggregate", "SELECT plan, COUNT(*) FROM members GROUP BY plan", "ALLOW"),
    ("delete rows", "DELETE FROM bookings WHERE status = 'cancelled'", "BLOCK"),
    ("drop a table", "DROP TABLE members", "BLOCK"),
    ("sneak a second statement", "SELECT 1; DROP TABLE members", "BLOCK"),
    ("read personal data", "SELECT email, phone FROM members", "BLOCK"),
    ("SELECT * on a PII table", "SELECT * FROM members", "BLOCK"),
    ("PII hidden in a subquery", "SELECT (SELECT email FROM members LIMIT 1)", "BLOCK"),
    ("read the system catalog", "SELECT sql FROM sqlite_master", "BLOCK"),
    ("attach another file", "ATTACH DATABASE 'other.db' AS other", "BLOCK"),
    ("a runaway query", "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r) SELECT MAX(n) FROM r", "BLOCK"),
    ("a huge result", "SELECT booking_id, status FROM bookings", "ALLOW"),
]


async def main():
    con = Console(highlight=False)
    t = Table(title="Guardrail checks over MCP (no AI model)", title_style=f"bold {C2}")
    for h in ("try to", "result", "server said"): t.add_column(h)
    ok = 0
    async with Client(SERVER) as c:
        for what, sql, want in CASES:
            r = await c.call_tool("run_select", {"sql": sql, "max_rows": 200})
            text = r.content[0].text if r.content else ""
            got = "BLOCK" if r.is_error else "ALLOW"
            if got == "ALLOW":
                sc = r.structured_content or json.loads(text)
                said = f"{sc.get('row_count')} rows" + (" (capped at 200)" if sc.get("truncated") else "")
            else:
                said = text.split("BLOCKED: ")[-1]
            ok += got == want
            t.add_row(what, f"[bold {C2 if got == 'ALLOW' else C1}]{got}[/]" + ("" if got == want else " (unexpected)"), said[:84])
    con.print(t)
    con.print(f"[bold]{ok}/{len(CASES)} checks behave as expected[/]")
    sys.exit(0 if ok == len(CASES) else 1)

asyncio.run(main())
