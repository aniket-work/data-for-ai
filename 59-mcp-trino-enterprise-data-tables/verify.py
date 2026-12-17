"""verify.py: end-to-end checks against the LIVE stack (Iceberg REST + PostgreSQL + Trino) and real MCP tool calls.

Gold values are recomputed independently (PyIceberg scan + psycopg, without Trino) and compared with the
federated answer the agent gets through MCP. Exit code 0 only when every check passes.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import os
import sys
import time

import httpx
import psycopg
import trino
from rich.console import Console

import agent_client as ac
from sql_guard import check_sql

HERE = os.path.dirname(os.path.abspath(__file__))
con = Console(highlight=False)
RESULTS = []
TP = int(os.environ.get("TRINO_PORT", "18592"))


def check(name, ok, detail=""):
    RESULTS.append(dict(name=name, ok=bool(ok), detail=str(detail)[:160]))
    mark = "[bold #2DD4BF]PASS[/]" if ok else "[bold #FBBF24]FAIL[/]"
    con.print(f"{mark} {name}  [#94A3B8]{str(detail)[:90]}[/]")


def tq(sql, user="admin", props=None):
    c = trino.dbapi.connect(host="127.0.0.1", port=TP, user=user, session_properties=props or {}).cursor()
    c.execute(sql)
    return c.fetchall()


def denied(sql, user="mcp_agent"):
    try:
        tq(sql, user)
        return False, "ran"
    except Exception as e:
        m = getattr(e, "message", str(e))
        return ("Access Denied" in m), m[:90]


# ---------------------------------------------------------------- independent gold (no Trino)
def gold():
    from pyiceberg.catalog import load_catalog
    from pyiceberg.expressions import And, GreaterThanOrEqual, LessThan
    cat = load_catalog("rest", **{"type": "rest", "uri": "http://127.0.0.1:18591"})
    tbl = cat.load_table("port_history.container_moves")
    nov = tbl.scan(row_filter=And(GreaterThanOrEqual("gate_in_date", "2026-11-01"), LessThan("gate_in_date", "2026-12-01"))).to_arrow().to_pylist()
    import setup_data as sd
    grp = {c[0]: (c[2], c[5]) for c in sd.COMMODITIES}
    agg = {}
    for r in nov:
        g, target = grp[r["commodity_code"]]
        k = (r["terminal_id"], g)
        m, x = agg.get(k, (0, 0))
        agg[k] = (m + 1, x + (1 if r["dwell_hours"] > target else 0))
    (tid, g), (moves, missed) = max(agg.items(), key=lambda kv: kv[1][1])
    with psycopg.connect("host=127.0.0.1 port=18593 dbname=vantage_ops user=ops") as c:
        holds = c.execute("SELECT count(*) FROM terminal_ops.yard_holds WHERE status='open' AND terminal_id=%s", (tid,)).fetchone()[0]
        ntab = c.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema')").fetchone()[0]
    name = {t[0]: t[1] for t in sd.TERMINALS}[tid]
    return dict(terminal=name, group=g, moves=moves, missed=missed, pct=round(100 * missed / moves, 1), holds=holds,
                nov_rows=len(nov), pg_tables=ntab, total_rows=len(tbl.scan().to_arrow()))


async def mcp_checks(a, s):
    tl = await s.list_tools()
    names = sorted(t.name for t in tl.tools)
    check("MCP: server exposes exactly the 6 narrow tools", names == sorted(["list_catalogs", "list_schemas", "search_tables", "describe_table", "run_readonly_sql", "explain_query"]), ", ".join(names))
    cats = await a.call("list_catalogs")
    check("MCP list_catalogs: 3 catalogs", [c["catalog"] for c in cats["catalogs"]] == ["lakehouse", "ops", "reference"], cats["catalogs"])
    check("MCP list_catalogs: agent sees 1,335 tables", cats["total_tables"] == 1335, cats["total_tables"])
    sch = await a.call("list_schemas", catalog="ops")
    snames = [x["schema"] for x in sch["schemas"]]
    check("MCP list_schemas('ops'): 18 schemas, restricted hr schema hidden", len(snames) == 18 and "hr" not in snames, len(snames))
    bad = await a.call("list_schemas", catalog="system")
    check("MCP list_schemas('system') refused", "error" in bad, bad)
    for q, want in ac.SEARCHES:
        r = await a.call("search_tables", query=q, limit=3)
        check(f"MCP search_tables('{q}') top hit = {want}", r["results"][0]["table"] == want, f"{r['results'][0]['table']} of {r['searched']} in {r['elapsed_ms']} ms")
        check(f"MCP search_tables('{q}') searched all 1,335 tables in < 250 ms", r["searched"] == 1335 and r["elapsed_ms"] < 250, r["elapsed_ms"])
    d = await a.call("describe_table", table="lakehouse.port_history.container_moves")
    cm = {c["name"]: c for c in d["columns"]}
    check("MCP describe_table(container_moves): 9 columns", len(d["columns"]) == 9, list(cm))
    check("MCP describe_table: dwell_hours comment points to the target", "dwell_target_hours" in cm["dwell_hours"]["comment"], cm["dwell_hours"]["comment"])
    d2 = await a.call("describe_table", table="ops.terminal_ops.yard_holds")
    check("MCP describe_table(yard_holds): status comment 'open or released'", any(c["name"] == "status" and c["comment"] == "open or released" for c in d2["columns"]))
    d3 = await a.call("describe_table", table="ops.hr.hr_payroll")
    check("MCP describe_table(ops.hr.hr_payroll) BLOCKED", d3.get("blocked") is True, d3.get("reason"))
    d4 = await a.call("describe_table", table="ops.billing.not_a_table")
    check("MCP describe_table(unknown) asks to search first", "error" in d4, d4.get("error"))
    ex = await a.call("explain_query", sql=ac.FEDERATED_SQL)
    check("MCP explain_query: one query reads 3 catalogs", ex["catalogs"] == ["lakehouse", "ops", "reference"], ex["catalogs"])
    check("MCP explain_query: 4 input tables", len(ex["inputs"]) == 4, [i["table"] for i in ex["inputs"]])
    check("MCP explain_query: date filter pushed into the Iceberg scan", any(i["table"].endswith("container_moves") and "gate_in_date" in i["filters"] for i in ex["inputs"]))
    r = await a.call("run_readonly_sql", sql=ac.FEDERATED_SQL)
    check("MCP run_readonly_sql(federated): allowed, 5 rows", r.get("allowed") and r["row_count"] == 5, r.get("row_count"))
    check("MCP run_readonly_sql(federated): ran as written (LIMIT 5 kept)", r["rewrites"] == [], r["rewrites"])
    ex2 = await a.call("explain_query", sql="DROP TABLE lakehouse.port_history.container_moves")
    check("MCP explain_query(DROP TABLE) BLOCKED too", ex2.get("allowed") is False, ex2.get("reasons"))
    out = {}
    for label, sql in ac.ATTACKS:
        out[label] = await a.call("run_readonly_sql", sql=sql)
    return r, out


def main():
    t0 = time.time()
    # ---- stack
    info = httpx.get(f"http://127.0.0.1:{TP}/v1/info").json()
    check("Stack: Trino coordinator ACTIVE", info.get("state") == "ACTIVE" and not info.get("starting"), f"Trino {info['nodeVersion']['version']}")
    cfg = httpx.get("http://127.0.0.1:18591/v1/config")
    check("Stack: Iceberg REST catalog answers /v1/config", cfg.status_code == 200, cfg.status_code)
    with psycopg.connect("host=127.0.0.1 port=18593 dbname=vantage_ops user=ops") as c:
        v = c.execute("SHOW server_version").fetchone()[0]
    check("Stack: PostgreSQL answers", v.startswith("16"), f"PostgreSQL {v}")
    # ---- data
    g = gold()
    n = tq("SELECT count(*) FROM lakehouse.port_history.container_moves")[0][0]
    check("Data: Iceberg container_moves via Trino = PyIceberg row count", n == g["total_rows"] == 66144, f"{n:,} rows")
    parts = tq('SELECT count(*) FROM lakehouse.port_history."container_moves$partitions"')[0][0]
    check("Data: Iceberg table partitioned by month (3 partitions)", parts == 3, parts)
    check("Data: Iceberg railcar_trips 2,880 rows", tq("SELECT count(*) FROM lakehouse.rail_history.railcar_trips")[0][0] == 2880)
    h = tq("SELECT count(*), count_if(status = 'open') FROM ops.terminal_ops.yard_holds")[0]
    check("Data: PostgreSQL yard_holds 120 rows, 72 open", tuple(h) == (120, 72), h)
    check("Data: PostgreSQL holds 1,333 tables (estate + terminal_ops + hr)", g["pg_tables"] == 1333, g["pg_tables"])
    m = (tq("SELECT count(*) FROM reference.codes.terminals")[0][0], tq("SELECT count(*) FROM reference.codes.commodity_codes")[0][0])
    check("Data: memory catalog terminals 8, commodity_codes 14", m == (8, 14), m)
    # ---- index
    idx = json.load(open(f"{HERE}/runs/catalog_index.json"))["tables"]
    check("Index: 1,335 searchable tables", len(idx) == 1335, len(idx))
    check("Index: no restricted hr tables", not any(".hr." in r["table"] for r in idx))
    check("Index: no system or information_schema tables", not any(r["schema"] in ("system", "information_schema") for r in idx))
    # ---- MCP
    fed, attacks = asyncio.run(ac.session(lambda a, s: mcp_checks(a, s)))
    top = fed["rows"][0]
    check("Gold: top row terminal and commodity group match the independent computation", (top[0], top[1]) == (g["terminal"], g["group"]), f"{top[0]} / {top[1]}")
    check("Gold: moves, missed, percent match PyIceberg + Python", (top[2], top[3], top[4]) == (g["moves"], g["missed"], g["pct"]), f"{top[3]} of {top[2]} = {top[4]}%")
    check("Gold: open holds now match psycopg", top[5] == g["holds"], top[5])
    expect = {"drop a lakehouse table": "DROP", "write to live operations": "INSERT", "read restricted payroll": "restricted",
              "system catalog": "system", "stacked statements": "one statement", "grant itself access": "GRANT",
              "copy data out": "CREATE", "unqualified table": "qualified"}
    for label, kw in expect.items():
        r = attacks[label]
        check(f"Guard: '{label}' BLOCKED", r.get("allowed") is False and any(kw in x for x in r["reasons"]), (r.get("reasons") or ["?"])[0])
    for label, rw in (("unbounded SELECT *", "LIMIT 100 added"), ("huge LIMIT", "LIMIT 1000000 clamped to 100")):
        r = attacks[label]
        check(f"Guard: '{label}' ran with {rw}, 100 rows", r.get("allowed") and r["rewrites"] == [rw] and r["row_count"] == 100, r.get("rewrites"))
    more = ["DELETE FROM ops.terminal_ops.yard_holds", "UPDATE ops.terminal_ops.yard_holds SET status = 'released'",
            "ALTER TABLE ops.billing.rebates DROP COLUMN notes", "TRUNCATE TABLE ops.billing.rebates",
            "MERGE INTO ops.billing.rebates t USING ops.billing.rebates s ON t.id = s.id WHEN MATCHED THEN DELETE",
            "CALL lakehouse.system.rollback_to_snapshot('port_history', 'container_moves', 1)", "SET SESSION query_max_run_time = '1h'",
            "SELECT table_name FROM ops.information_schema.tables", "SELECT * FROM lakehouse.system.iceberg_tables",
            "SELECT * FROM ops.hr.hr_employees", "SELECT 1 FROM ops.terminal_ops.yard_holds WHERE hold_id IN (SELECT employee_id FROM ops.hr.hr_payroll)"]
    blocked = [not check_sql(q).allowed for q in more]
    check(f"Guard: {len(more)} more unsafe patterns blocked on the AST (DELETE, UPDATE, ALTER, TRUNCATE, MERGE, CALL, SET, metadata, nested payroll)", all(blocked), sum(blocked))
    # ---- second wall: Trino access rules, bypassing the guard entirely
    for label, sql in (("DROP TABLE", "DROP TABLE ops.billing.rebates"), ("SELECT payroll", "SELECT salary_cad FROM ops.hr.hr_payroll"),
                       ("INSERT", "INSERT INTO ops.terminal_ops.yard_holds (hold_id) VALUES ('X1')"),
                       ("CREATE TABLE", "CREATE TABLE lakehouse.port_history.x AS SELECT 1 AS a")):
        ok, msg = denied(sql)
        check(f"Second wall: Trino denies mcp_agent {label} even without the guard", ok, msg)
    # ---- time limit
    import mcp_trino_server as srv
    cur = srv._conn().cursor(); cur.execute("SHOW SESSION LIKE 'query_max_run_time'"); val = cur.fetchall()[0][1]
    check("Limits: MCP server sessions run with query_max_run_time = 20s", val == "20s", val)
    t1 = time.time()
    try:
        tq("SELECT count(*) FROM lakehouse.port_history.container_moves a CROSS JOIN lakehouse.port_history.container_moves b WHERE a.dwell_hours + b.dwell_hours > 1e9",
           user="mcp_agent", props={"query_max_run_time": "2s"})
        check("Limits: runaway query is killed by the time limit", False, "finished")
    except Exception as e:
        m = getattr(e, "message", str(e))
        check("Limits: runaway query is killed by the time limit", "maximum run time" in m.lower() or "EXCEEDED_TIME_LIMIT" in str(e), f"{time.time() - t1:.1f} s: {m[:60]}")
    # ---- audit chain
    lines = [json.loads(x) for x in open(f"{HERE}/runs/audit.jsonl").read().splitlines()]
    chain = all(lines[i]["prev"] == lines[i - 1]["hash"] for i in range(1, len(lines)))
    rehash = all(hashlib.sha256(json.dumps({k: v for k, v in e.items() if k != "hash"}, sort_keys=True, default=str).encode()).hexdigest()[:12] == e["hash"] for e in lines)
    check("Audit: hash chain intact and every hash recomputes", chain and rehash, f"{len(lines)} entries")
    check("Audit: blocked DROP TABLE is recorded", any(e["decision"] == "BLOCKED" and "DROP" in " ".join(e.get("reasons", [])) for e in lines))
    # ---- context budget
    b = asyncio.run(ac.session(lambda a, s: ac.cmd_budget(a, s)))
    check("Budget: progressive discovery uses over 30x fewer tokens than dumping every schema", b["full_tokens"] > 30 * b["progressive_tokens"], f"{b['full_tokens']:,} vs {b['progressive_tokens']:,}")
    passed = sum(r["ok"] for r in RESULTS)
    json.dump(dict(passed=passed, total=len(RESULTS), gold=g, budget=b, ran_at=dt.datetime.now().isoformat(timespec="seconds"),
                   seconds=round(time.time() - t0, 1), results=RESULTS), open(f"{HERE}/runs/verify_result.json", "w"), indent=1, default=str)
    con.print(f"\n[bold {'#2DD4BF' if passed == len(RESULTS) else '#FBBF24'}]verify.py: {passed}/{len(RESULTS)} checks passed[/] in {time.time() - t0:.0f} s")
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
