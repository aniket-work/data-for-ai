"""A tiny MCP server over the Kettlewick SQLite database (stdio transport, read-only).
Tools: describe_schema() and run_sql(query). Any MCP client can connect; our agent does in routes.py."""
import sqlite3, os
from mcp.server.mcpserver import MCPServer
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "kettlewick.db")
mcp = MCPServer("kettlewick-data", instructions="Live, read-only access to Kettlewick Tea Co. operational data (SQLite).")
def con():   # opened read-only on every call, so the agent always sees the current data
    return sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
@mcp.tool()
def describe_schema() -> str:
    """List every table with its columns. Today is 2026-12-14; timestamps are 'YYYY-MM-DD HH:MM' text."""
    c = con(); out = []
    for (t,) in c.execute("select name from sqlite_master where type='table' order by name"):
        cols = ", ".join(f"{r[1]} {r[2]}" for r in c.execute(f"pragma table_info({t})"))
        out.append(f"{t}({cols})")
    out.append("notes: orders.status is 'pending' or 'shipped'; subscriptions.status is 'active', 'paused' or 'cancelled'; customers.segment is 'retail' or 'wholesale'; inventory.on_hand_kg is live stock in kg.")
    return "\n".join(out)
@mcp.tool()
def run_sql(query: str) -> str:
    """Run ONE read-only SQLite SELECT and return up to 20 rows as text."""
    q = query.strip().rstrip(";")
    if not q.lower().startswith(("select", "with")): return "error: only SELECT queries are allowed"
    try:
        c = con(); cur = c.execute(q); cols = [d[0] for d in cur.description]; rows = cur.fetchmany(20)
        return " | ".join(cols) + "\n" + "\n".join(" | ".join(str(v) for v in r) for r in rows) if rows else " | ".join(cols) + "\n(no rows). If you filtered on a name or code, check the real values first, for example: select sku, name from products"
    except Exception as ex:
        return f"error: {ex}. Call describe_schema to check table and column names."
if __name__ == "__main__":
    mcp.run()
