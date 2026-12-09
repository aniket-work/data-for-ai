"""An MCP server for a SQL database (SQLite), built step by step in Lesson 37.

It speaks MCP over stdio, the way Claude Desktop, Cursor and most agent hosts launch local servers:
the host starts this script as a subprocess and sends JSON-RPC messages on stdin/stdout.

  python server/sql_mcp_server.py            # normally started by an MCP host, not by hand

Settings (environment variables):
  SQL_MCP_DB          path to the SQLite file        (default: data/ironbark.db)
  SQL_MCP_MAX_ROWS    max rows returned per query    (default: 200)
  SQL_MCP_TIMEOUT_S   time limit per query, seconds  (default: 30)
"""
import json, os, sys, time, pathlib, logging, sqlite3

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from guard import Guard, Blocked, QueryError                     # noqa: E402
from mcp.server.mcpserver import MCPServer            # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

# stdio servers must never print to stdout (that is the protocol channel): log to stderr only
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

guard = Guard(os.environ.get("SQL_MCP_DB", ROOT / "data" / "ironbark.db"), HERE / "schema_notes.toml",
              max_rows=int(os.environ.get("SQL_MCP_MAX_ROWS", 200)), timeout_s=float(os.environ.get("SQL_MCP_TIMEOUT_S", 30)))
AUDIT = ROOT / "logs" / "queries.jsonl"

mcp = MCPServer(
    name="ironbark-sql",
    title="Ironbark Fitness Clubs database (read-only)",
    version="1.0.0",
    instructions="Read-only SQL access to the Ironbark Fitness Clubs database (SQLite). "
                 "Call list_tables, then describe_table, then run_select with one SELECT. "
                 "Personal data (names, emails, phones, birth dates) is never returned. "
                 "Return names, not ids: join clubs.name or class_types.name. "
                 "No-show rate = no_show / (attended + no_show), dated by class_sessions.starts_at.",
)


def audit(tool, args, decision, detail=""):
    AUDIT.parent.mkdir(exist_ok=True)
    with open(AUDIT, "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "tool": tool, "args": args,
                            "decision": decision, "detail": detail}) + "\n")


def table_info(table):
    con = guard.connect(); con.set_authorizer(None)      # schema reads only, on our own read-only connection
    try:
        cols = con.execute(f'PRAGMA table_info("{table}")').fetchall()
        fks = con.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
        n = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    finally:
        con.close()
    return cols, fks, n


# ---------------------------------------------------------------- step 2: schema discovery tools
@mcp.tool(title="List tables")
def list_tables() -> list[dict]:
    """List the tables an agent may query, with a short business description and the row count."""
    out = []
    for t, note in guard.notes.items():
        _, _, n = table_info(t)
        out.append({"table": t, "rows": n, "description": note["description"]})
    audit("list_tables", {}, "ALLOW")
    return out


@mcp.tool(title="Describe a table")
def describe_table(table: str) -> dict:
    """Columns, types, keys, relationships and 3 sample rows for one table. Personal-data columns are marked and hidden."""
    if table not in guard.notes:
        audit("describe_table", {"table": table}, "DENY", "unknown table")
        raise ToolError(f"BLOCKED: unknown table '{table}'. Call list_tables first.")
    cols, fks, n = table_info(table)
    pii = {c for t, c in guard.pii if t == table}
    columns = [{"name": c[1], "type": c[2], "primary_key": bool(c[5]), "personal_data": c[1] in pii} for c in cols]
    safe = [c["name"] for c in columns if not c["personal_data"]]
    sample = guard.run(f"SELECT {', '.join(safe)} FROM {table} LIMIT 3")
    audit("describe_table", {"table": table}, "ALLOW")
    return {"table": table, "description": guard.notes[table]["description"], "metrics": guard.notes[table].get("metrics", {}),
            "rows": n, "columns": columns,
            "foreign_keys": [{"column": f[3], "references": f"{f[2]}.{f[4]}"} for f in fks],
            "sample_rows": [dict(zip(sample["columns"], r)) for r in sample["rows"]]}


# ---------------------------------------------------------------- step 3: one guarded query tool
@mcp.tool(title="Run a read-only SELECT")
def run_select(sql: str, max_rows: int = 50) -> dict:
    """Run ONE read-only SQLite SELECT. Writes, PRAGMA, ATTACH and personal-data columns are blocked.
    Results are capped (rows and time). Division always returns a decimal. Aggregate in SQL instead of pulling raw rows."""
    try:
        r = guard.run(sql, max_rows=max_rows)
    except Blocked as e:
        audit("run_select", {"sql": sql}, "DENY", str(e))
        raise ToolError(f"BLOCKED: {e}") from None
    except QueryError as e:
        audit("run_select", {"sql": sql}, "ERROR", str(e))
        raise ToolError(f"ERROR: {e}") from None
    audit("run_select", {"sql": sql}, "ALLOW", f"{r['row_count']} rows")
    return r


# ---------------------------------------------------------------- step 5: context as a resource, a prompt, and stdio
@mcp.resource("schema://overview", name="schema", title="Database overview", mime_type="text/markdown")
def schema_overview() -> str:
    """All tables, relationships and business notes in one page."""
    lines = ["# Ironbark Fitness Clubs database (SQLite, read-only)", ""]
    for t, note in guard.notes.items():
        cols, fks, n = table_info(t)
        pii = {c for tt, c in guard.pii if tt == t}
        lines.append(f"## {t} ({n:,} rows)\n{note['description']}")
        for k, v in note.get("metrics", {}).items(): lines.append(f"Metric {k} = {v}")
        lines.append("Columns: " + ", ".join(f"{c[1]} {c[2]}" + (" [personal data, hidden]" if c[1] in pii else "") for c in cols))
        if fks: lines.append("Joins: " + ", ".join(f"{t}.{f[3]} -> {f[2]}.{f[4]}" for f in fks))
        lines.append("")
    return "\n".join(lines)


@mcp.prompt(title="Analyst question")
def analyst_question(question: str) -> str:
    """A ready-made prompt that tells the model how to use this server."""
    return (f"Answer this question about Ironbark Fitness Clubs: {question}\n"
            "First call list_tables and describe_table, then write ONE SQLite SELECT for run_select. "
            "Use only numbers returned by the tools.")


if __name__ == "__main__":
    mcp.run()          # stdio transport
