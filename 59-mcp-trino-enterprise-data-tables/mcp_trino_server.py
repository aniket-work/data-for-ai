"""MCP server over Trino: six narrow tools that let an AI agent discover and query enterprise data safely.

Tools (Model Context Protocol, stdio transport by default):
  list_catalogs()                      which data sources exist, with table counts
  list_schemas(catalog)                schemas in one catalog, with table counts
  search_tables(query, limit)          keyword search over the whole table index (names, comments, columns)
  describe_table(table)                columns, types and comments of ONE table
  run_readonly_sql(sql)                guarded, read-only, row-limited, time-limited SQL through Trino
  explain_query(sql)                   which catalogs, tables and filters Trino will read, before running anything

The agent never sees the whole estate at once. It narrows: catalog -> schema -> search -> describe -> SQL.
Run:  python mcp_trino_server.py            (stdio, for any MCP client)
      python mcp_trino_server.py --refresh  (rebuild the table index from Trino metadata, then exit)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time

import trino
from mcp.server.mcpserver import MCPServer

from sql_guard import POLICY, check_sql, is_blocked_table

HERE = os.path.dirname(os.path.abspath(__file__))
TRINO = dict(host=os.environ.get("TRINO_HOST", "127.0.0.1"), port=int(os.environ.get("TRINO_PORT", "18592")))
AGENT_USER = "mcp_agent"                      # read-only Trino user, see trino/rules.json
INDEX_PATH = os.environ.get("INDEX_PATH", f"{HERE}/runs/catalog_index.json")
AUDIT_LOG = os.environ.get("AUDIT_LOG", f"{HERE}/runs/audit.jsonl")
CATALOG_NOTES = {
    "lakehouse": "Apache Iceberg lakehouse (REST catalog): history, large, partitioned",
    "ops": "PostgreSQL operational database: live terminal operations plus the enterprise estate",
    "reference": "Trino memory catalog: small reference and code tables",
}
STOP = {"the", "a", "an", "of", "for", "per", "by", "and", "or", "in", "on", "at", "to", "which", "what", "how", "many", "is", "are", "with", "now", "right"}
NOISE = ("stg_", "raw_", "_archive_", "_backup", "_test", "tmp_", "copy_of_", "_eu")


def _conn(user=AGENT_USER):
    return trino.dbapi.connect(**TRINO, user=user, catalog="system", schema="runtime",
                               session_properties={"query_max_run_time": POLICY["query_timeout"]},
                               request_timeout=30)


def _query(sql, user=AGENT_USER):
    cur = _conn(user).cursor()
    cur.execute(sql)
    rows = cur.fetchall()
    cols = [d[0] for d in (cur.description or [])]
    return cols, rows


# ---------------------------------------------------------------- table index (built from Trino metadata)
def build_index():
    cats = "'" + "','".join(sorted(POLICY["allowed_catalogs"])) + "'"
    _, tabs = _query(f"SELECT catalog_name, schema_name, table_name, comment FROM system.metadata.table_comments "
                     f"WHERE catalog_name IN ({cats}) AND schema_name NOT IN ('information_schema', 'system')")
    cols = {}
    for cat in sorted(POLICY["allowed_catalogs"]):
        _, rows = _query(f"SELECT table_schema, table_name, column_name, data_type FROM {cat}.information_schema.columns "
                         f"WHERE table_schema NOT IN ('information_schema', 'system') ORDER BY table_schema, table_name, ordinal_position")
        for s, t, c, ty in rows:
            cols.setdefault(f"{cat}.{s}.{t}", []).append((c, ty))
    idx = []
    for c, s, t, com in tabs:
        full = f"{c}.{s}.{t}"
        if is_blocked_table(full):
            continue
        cl = cols.get(full, [])
        idx.append(dict(table=full, catalog=c, schema=s, name=t, comment=com or "",
                        columns=[n for n, _ in cl], types=[ty for _, ty in cl]))
    idx.sort(key=lambda r: r["table"])
    os.makedirs(os.path.dirname(INDEX_PATH), exist_ok=True)
    json.dump(dict(built_at=dt.datetime.now().isoformat(timespec="seconds"), tables=idx), open(INDEX_PATH, "w"))
    return idx


def load_index(refresh=False):
    if refresh or not os.path.exists(INDEX_PATH):
        return build_index()
    return json.load(open(INDEX_PATH))["tables"]


INDEX: list[dict] = []


def _stem(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _tokens(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


def _score(row, terms):
    name_toks = set(_tokens(row["name"].replace("_", " ")))
    com_toks = set(_tokens(row["comment"]))
    col_toks = set(_tokens(" ".join(row["columns"]).replace("_", " ")))
    score, hits = 0.0, []
    for w in terms:
        if w in name_toks:
            score += 5; hits.append(w)
        elif w in row["name"]:
            score += 3; hits.append(w)
        elif w in com_toks:
            score += 2; hits.append(w)
        elif w in col_toks:
            score += 1; hits.append(w)
    if score == 0:
        return 0.0, []
    if row["comment"].startswith("[certified]"):
        score += 3
    if any(n in row["name"] for n in NOISE) or "DEPRECATED" in row["comment"]:
        score -= 4
    return score, hits


# ---------------------------------------------------------------- audit log (hash chained JSONL)
def audit(tool, decision, **kw):
    prev = "0" * 12
    if os.path.exists(AUDIT_LOG):
        lines = open(AUDIT_LOG).read().splitlines()
        if lines:
            prev = json.loads(lines[-1])["hash"]
    e = dict(ts=dt.datetime.now().isoformat(timespec="seconds"), tool=tool, decision=decision, prev=prev, **kw)
    e["hash"] = hashlib.sha256(json.dumps(e, sort_keys=True, default=str).encode()).hexdigest()[:12]
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(e, default=str) + "\n")
    return e["hash"]


# ---------------------------------------------------------------- the MCP server and its six tools
mcp = MCPServer(name="vantage-trino", version="1.0.0",
                instructions="Discover before you query: list_catalogs, list_schemas, search_tables, describe_table, "
                             "then run_readonly_sql. Always use catalog.schema.table names. Read-only, max 100 rows.")


@mcp.tool()
def list_catalogs() -> dict:
    """List the data sources (Trino catalogs) the agent may use, with table counts."""
    out = []
    for c in sorted(POLICY["allowed_catalogs"]):
        n = sum(1 for r in INDEX if r["catalog"] == c)
        out.append(dict(catalog=c, tables=n, about=CATALOG_NOTES.get(c, "")))
    return dict(catalogs=out, total_tables=len(INDEX))


@mcp.tool()
def list_schemas(catalog: str) -> dict:
    """List schemas in one catalog with their table counts."""
    if catalog not in POLICY["allowed_catalogs"]:
        return dict(error=f"catalog '{catalog}' is not allowed")
    counts = {}
    for r in INDEX:
        if r["catalog"] == catalog:
            counts[r["schema"]] = counts.get(r["schema"], 0) + 1
    return dict(catalog=catalog, schemas=[dict(schema=s, tables=n) for s, n in sorted(counts.items())])


@mcp.tool()
def search_tables(query: str, limit: int = 5, catalog: str | None = None) -> dict:
    """Keyword search over every table the agent may see (names, comments, column names). Returns the best few."""
    t0 = time.perf_counter()
    terms = _tokens(query)
    scored = []
    for r in INDEX:
        if catalog and r["catalog"] != catalog:
            continue
        s, hits = _score(r, terms)
        if s > 0:
            scored.append((s, r, hits))
    scored.sort(key=lambda x: (-x[0], x[1]["table"]))
    limit = max(1, min(int(limit), 10))
    res = [dict(table=r["table"], score=round(s, 1), matched=sorted(set(h)), comment=r["comment"][:110]) for s, r, h in scored[:limit]]
    ms = round((time.perf_counter() - t0) * 1000, 1)
    audit("search_tables", "ALLOWED", query=query, results=len(res))
    return dict(query=query, searched=len(INDEX), candidates=len(scored), elapsed_ms=ms, results=res)


@mcp.tool()
def describe_table(table: str) -> dict:
    """Columns, types and comments of one table (catalog.schema.table)."""
    why = is_blocked_table(table)
    if why:
        audit("describe_table", "BLOCKED", table=table, reasons=[why])
        return dict(table=table, blocked=True, reason=why)
    row = next((r for r in INDEX if r["table"] == table.lower()), None)
    if row is None:
        return dict(table=table, error="unknown table: use search_tables first")
    c, s, t = row["table"].split(".")
    _, cols = _query(f'SHOW COLUMNS FROM "{c}"."{s}"."{t}"')
    audit("describe_table", "ALLOWED", table=table)
    return dict(table=row["table"], comment=row["comment"],
                columns=[dict(name=n, type=ty, comment=com) for n, ty, _extra, com in cols])


@mcp.tool()
def run_readonly_sql(sql: str) -> dict:
    """Run ONE read-only query through Trino. Guarded on the AST, row-limited and time-limited."""
    v = check_sql(sql)
    if not v.allowed:
        h = audit("run_readonly_sql", "BLOCKED", sql=v.sql_in, reasons=v.reasons)
        return dict(allowed=False, reasons=v.reasons, audit=h)
    t0 = time.perf_counter()
    try:
        cols, rows = _query(v.sql_out)
    except Exception as e:  # Trino is the second wall: access denied, timeout, bad SQL
        msg = getattr(e, "message", str(e))
        h = audit("run_readonly_sql", "FAILED", sql=v.sql_out, reasons=[msg[:160]])
        return dict(allowed=True, error=msg[:300], sql=v.sql_out, audit=h)
    ms = round((time.perf_counter() - t0) * 1000)
    h = audit("run_readonly_sql", "ALLOWED", sql=v.sql_out, tables=v.tables, rewrites=v.rewrites, rows=len(rows))
    return dict(allowed=True, sql=v.sql_out, rewrites=v.rewrites, tables=v.tables, columns=cols,
                rows=[[x if isinstance(x, (int, float, str, bool)) or x is None else str(x) for x in r] for r in rows],
                row_count=len(rows), elapsed_ms=ms, audit=h)


@mcp.tool()
def explain_query(sql: str) -> dict:
    """Show which catalogs, tables and filters Trino would read for a query, without running it."""
    v = check_sql(sql)
    if not v.allowed:
        audit("explain_query", "BLOCKED", sql=v.sql_in, reasons=v.reasons)
        return dict(allowed=False, reasons=v.reasons)
    _, rows = _query("EXPLAIN (TYPE IO, FORMAT JSON) " + v.sql_out)
    io = json.loads(rows[0][0])
    inputs = []
    for t in io.get("inputTableColumnInfos", []):
        tbl = t["table"]
        cons = t.get("constraint", {}).get("columnConstraints", [])
        inputs.append(dict(catalog=tbl["catalog"], table=f'{tbl["catalog"]}.{tbl["schemaTable"]["schema"]}.{tbl["schemaTable"]["table"]}',
                           filters=[c["columnName"] for c in cons]))
    audit("explain_query", "ALLOWED", sql=v.sql_out, inputs=len(inputs))
    return dict(allowed=True, catalogs=sorted({i["catalog"] for i in inputs}), inputs=inputs, sql=v.sql_out)


if __name__ == "__main__":
    if "--refresh" in sys.argv:
        idx = load_index(refresh=True)
        print(f"indexed {len(idx)} tables -> {os.path.relpath(INDEX_PATH, HERE)}")
        sys.exit(0)
    INDEX[:] = load_index()
    mcp.run("stdio")
