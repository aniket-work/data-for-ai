"""Talk to the MCP server WITHOUT any AI model: start it over stdio, list what it offers, call a few tools.

  python client/poke.py
"""
import asyncio, json, sys, pathlib
from mcp import Client, StdioServerParameters
from rich.console import Console
from rich.table import Table

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server" / "sql_mcp_server.py")])
con = Console(highlight=False)
C1, C2 = "#FF6F61", "#93C5FD"


def body(r):
    if r.structured_content is not None:
        sc = r.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(r.content[0].text)


async def main():
    async with Client(SERVER) as c:
        info = c.server_info if hasattr(c, "server_info") else None
        con.print(f"[bold {C2}]Connected over stdio[/] to [bold]ironbark-sql[/] (the server is a subprocess of this script)\n")
        t = Table(title="Tools", title_style=f"bold {C1}", show_lines=False); t.add_column("name", style=f"bold {C2}"); t.add_column("description")
        for tool in (await c.list_tools()).tools: t.add_row(tool.name, tool.description.splitlines()[0])
        con.print(t)
        res = (await c.list_resources()).resources; pr = (await c.list_prompts()).prompts
        con.print(f"[bold {C1}]Resources:[/] " + ", ".join(str(r.uri) for r in res) + f"    [bold {C1}]Prompts:[/] " + ", ".join(p.name for p in pr) + "\n")

        con.print(f"[bold {C1}]call[/] list_tables")
        t = Table(show_lines=False); [t.add_column(h) for h in ("table", "rows", "description")]
        for row in body(await c.call_tool("list_tables", {})): t.add_row(f"[{C2}]{row['table']}[/]", f"{row['rows']:,}", row["description"][:78])
        con.print(t)

        con.print(f"[bold {C1}]call[/] describe_table  table=members")
        d = body(await c.call_tool("describe_table", {"table": "members"}))
        con.print("  columns: " + ", ".join((f"[{C1}]{x['name']} (hidden)[/]" if x["personal_data"] else x["name"]) for x in d["columns"]))
        con.print("  joins:   " + ", ".join(f"{f['column']} -> {f['references']}" for f in d["foreign_keys"]))
        con.print(f"  sample:  {d['sample_rows'][0]}\n")

        sql = "SELECT c.name AS club, COUNT(*) AS check_ins FROM check_ins ci JOIN clubs c ON c.club_id = ci.club_id GROUP BY c.name ORDER BY check_ins DESC"
        con.print(f"[bold {C1}]call[/] run_select  sql=[{C2}]{sql}[/]")
        r = body(await c.call_tool("run_select", {"sql": sql}))
        con.print(f"  {r['columns']}  {r['rows']}  ({r['row_count']} rows, {r['elapsed_ms']} ms)")

asyncio.run(main())
