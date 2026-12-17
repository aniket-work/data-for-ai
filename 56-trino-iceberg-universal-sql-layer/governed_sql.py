"""Governed SQL gateway: the only door an AI agent gets into Trino.

Every query an agent proposes goes through five checks before Trino sees it:
  1. parse      one statement, valid Trino SQL (sqlglot AST, not regex)
  2. read-only  SELECT / WITH / UNION only; no DELETE, DROP, INSERT, UPDATE, CREATE, CALL, SET ...
  3. allowlist  every table is fully qualified catalog.schema.table and on the allowlist
  4. columns    restricted PII columns are never read, and SELECT * is refused on tables that hold them
  5. limits     LIMIT injected or capped at 100 rows; Trino session query_max_run_time = 20s
Then it runs as the read-only Trino user "agent" (Trino's own access rules are a second wall),
and every decision, allowed or blocked, is appended to a hash-chained JSONL audit log.

CLI:  python governed_sql.py tables | describe <table> | query "<sql>" | selftest | audit [n]
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass, field

import sqlglot
import trino
from sqlglot import exp

HERE = os.path.dirname(os.path.abspath(__file__))
TRINO = dict(host=os.environ.get("TRINO_HOST", "127.0.0.1"), port=int(os.environ.get("TRINO_PORT", "18562")))
AUDIT_LOG = os.environ.get("AUDIT_LOG", f"{HERE}/runs/audit.jsonl")

POLICY = {
    "agent_user": "agent",
    "max_rows": 100,
    "max_run_time": "20s",
    "allowed_tables": {
        "iceberg.analytics.site_monthly_uptime": "Curated monthly uptime per site (Iceberg history). Use this first for SLA questions.",
        "iceberg.analytics.downtime_events": "One row per elevator or escalator incident (Iceberg history, partitioned by month(event_date) and region).",
        "postgres.ops.sites": "Live list of customer sites (PostgreSQL).",
        "postgres.ops.contracts": "Live service contracts: tier, SLA target, fee, service credit (PostgreSQL).",
        "postgres.ops.open_work_orders": "Work orders that are open right now (PostgreSQL).",
    },
    "restricted_columns": {"postgres.ops.contracts": ["contact_email", "billing_iban"]},
}

NOTES = {  # business meaning the agent cannot guess from column names
    "iceberg.analytics.site_monthly_uptime": {
        "site_id": "join key: postgres.ops.sites.site_id (site_name lives there) and postgres.ops.contracts.site_id",
        "month": "first day of the month, e.g. DATE '2026-11-01' for November 2026",
        "uptime_pct": "100 * (1 - downtime_minutes / (unit_count * minutes in month)); compare with contracts.sla_uptime_pct",
        "downtime_minutes": "total minutes units were out of service that month"},
    "iceberg.analytics.downtime_events": {
        "event_date": "date of the incident (partition column: filter on it with a date range)",
        "region": "harbour, midtown, uptown or airport (partition column)",
        "entrapment": "true when passengers were trapped in the car",
        "downtime_minutes": "minutes the unit was out of service"},
    "postgres.ops.contracts": {
        "site_id": "join key: postgres.ops.sites.site_id",
        "sla_uptime_pct": "contracted monthly uptime target, e.g. 99.50",
        "service_credit_pct": "a percent, e.g. 10.0 means 10%; credit in CAD when the SLA is missed = monthly_fee_cad * service_credit_pct / 100",
        "tier": "Gold, Silver or Bronze"},
    "postgres.ops.open_work_orders": {
        "site_id": "join key: postgres.ops.sites.site_id",
        "priority": "P1 = urgent (unit down or safety), P2, P3",
        "status": "open, dispatched or on_site"},
}

BLOCKED_KINDS = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter,
                 exp.Command, exp.Grant, exp.TruncateTable, exp.Set, exp.Use)


@dataclass
class Decision:
    allowed: bool
    sql_in: str
    sql_exec: str | None = None
    tables: list = field(default_factory=list)
    reasons: list = field(default_factory=list)      # [(code, message)]
    notes: list = field(default_factory=list)        # rewrites, e.g. LIMIT injected


def _full(t: exp.Table) -> str:
    return ".".join(p for p in (t.catalog, t.db, t.name) if p).lower()


def check(sql: str) -> Decision:
    """Static policy check of one proposed SQL string. Nothing is executed here."""
    d = Decision(allowed=False, sql_in=sql)
    try:
        stmts = [s for s in sqlglot.parse(sql, read="trino") if s is not None]
    except sqlglot.errors.ParseError as e:
        d.reasons.append(("PARSE_ERROR", f"Not valid Trino SQL: {str(e).splitlines()[0][:120]}"))
        return d
    if len(stmts) != 1:
        d.reasons.append(("MULTI_STATEMENT", f"Exactly one statement is allowed, found {len(stmts)}."))
        return d
    st = stmts[0]
    bad = [n for n in st.walk() if isinstance(n, BLOCKED_KINDS)]
    if not isinstance(st, exp.Query) or bad:
        kind = type(bad[0] if bad else st).__name__.upper()
        d.reasons.append(("NOT_READ_ONLY", f"Only SELECT queries are allowed; statement type is {kind}."))
        return d
    ctes = {c.alias_or_name.lower() for c in st.find_all(exp.CTE)}
    refs = {}
    for t in st.find_all(exp.Table):
        if not t.db and t.name.lower() in ctes:
            continue
        if not (t.catalog and t.db):
            d.reasons.append(("UNQUALIFIED_TABLE", f"Use catalog.schema.table names; '{t.sql('trino')}' is not fully qualified."))
            continue
        full = _full(t)
        refs[full] = t
        if full not in POLICY["allowed_tables"]:
            d.reasons.append(("TABLE_NOT_ALLOWED", f"{full} is not on the agent allowlist."))
    d.tables = sorted(refs)
    for full in d.tables:
        for col in POLICY["restricted_columns"].get(full, []):
            if any(c.name.lower() == col for c in st.find_all(exp.Column)):
                d.reasons.append(("RESTRICTED_COLUMN", f"{col} is a restricted PII column in {full}."))
        if POLICY["restricted_columns"].get(full):
            alias = (refs[full].alias or refs[full].name).lower()
            for s in st.find_all(exp.Select):
                for e in s.expressions:
                    star = isinstance(e, exp.Star) or (isinstance(e, exp.Column) and isinstance(e.this, exp.Star)
                                                        and e.table.lower() in (alias, refs[full].name.lower()))
                    if star:
                        d.reasons.append(("STAR_ON_RESTRICTED", f"SELECT * would expose restricted columns of {full}; list the columns you need."))
                        break
    if d.reasons:
        return d
    cap = POLICY["max_rows"]
    lim = st.args.get("limit")
    if lim is None:
        st = st.limit(cap); d.notes.append(f"LIMIT {cap} injected")
    else:
        try:
            n = int(lim.expression.name)
        except (AttributeError, ValueError):
            n = cap + 1
        if n > cap:
            st = st.limit(cap); d.notes.append(f"LIMIT {n} capped to {cap}")
    d.sql_exec = st.sql(dialect="trino")
    d.allowed = True
    return d


def _audit(entry: dict) -> dict:
    os.makedirs(os.path.dirname(AUDIT_LOG), exist_ok=True)
    prev = "0" * 16
    if os.path.exists(AUDIT_LOG):
        lines = open(AUDIT_LOG).read().splitlines()
        if lines:
            prev = json.loads(lines[-1])["hash"]
    entry = {"ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **entry, "prev_hash": prev}
    entry["hash"] = hashlib.sha256((prev + json.dumps(entry, sort_keys=True, default=str)).encode()).hexdigest()[:16]
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(entry, default=str) + "\n")
    return entry


def _conn(timeout: str | None = None):
    return trino.dbapi.connect(**TRINO, user=POLICY["agent_user"], source="governed-sql-gateway",
                               session_properties={"query_max_run_time": timeout or POLICY["max_run_time"]})


def run_governed_query(sql: str, agent: str = "maintenance-agent", question: str | None = None, timeout: str | None = None) -> dict:
    """Tool for the agent: check, then execute as the read-only user, then audit."""
    d = check(sql)
    base = {"agent": agent, "question": question, "sql_in": " ".join(sql.split()), "tables": d.tables}
    if not d.allowed:
        a = _audit({**base, "decision": "BLOCKED", "reasons": [c for c, _ in d.reasons], "detail": [m for _, m in d.reasons]})
        return {"status": "BLOCKED", "reasons": d.reasons, "audit_hash": a["hash"]}
    t0 = time.time()
    cur = _conn(timeout).cursor()
    try:
        cur.execute(d.sql_exec)
        rows = cur.fetchall()
    except trino.exceptions.TrinoQueryError as e:
        ms = int((time.time() - t0) * 1000)
        a = _audit({**base, "decision": "ERROR", "sql_exec": d.sql_exec, "error": e.error_name, "detail": [e.message[:200]], "elapsed_ms": ms})
        return {"status": "ERROR", "error": e.error_name, "message": e.message[:300], "audit_hash": a["hash"]}
    ms = int((time.time() - t0) * 1000)
    cols = [c[0] for c in cur.description]
    st = cur.stats or {}
    stats = {k: st.get(k) for k in ("processedRows", "processedBytes", "totalSplits", "elapsedTimeMillis")}
    a = _audit({**base, "decision": "ALLOWED", "sql_exec": d.sql_exec, "rewrites": d.notes, "rows": len(rows),
                "elapsed_ms": ms, "trino_query_id": cur.query_id, "scan": stats})
    return {"status": "ALLOWED", "columns": cols, "rows": [[_plain(v) for v in r] for r in rows], "sql_exec": d.sql_exec,
            "rewrites": d.notes, "elapsed_ms": ms, "scan": stats, "trino_query_id": cur.query_id, "audit_hash": a["hash"]}


def _plain(v):
    if hasattr(v, "is_finite"):          # Decimal
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return str(v)
    return v


def list_allowed_tables() -> list[dict]:
    """Tool for the agent: what it may query, and what each table means."""
    return [{"table": t, "about": a} for t, a in POLICY["allowed_tables"].items()]


def describe_table(table: str) -> dict:
    """Tool for the agent: live column list from Trino, minus restricted columns, plus business notes."""
    table = table.lower().strip()
    if table not in POLICY["allowed_tables"]:
        return {"error": f"{table} is not on the agent allowlist."}
    cat, sch, name = table.split(".")
    cur = _conn().cursor()
    cur.execute(f"SELECT column_name, data_type FROM {cat}.information_schema.columns "
                f"WHERE table_schema = '{sch}' AND table_name = '{name}' ORDER BY ordinal_position")
    hidden = POLICY["restricted_columns"].get(table, [])
    notes = NOTES.get(table, {})
    cols = [{"name": c, "type": t, **({"note": notes[c]} if c in notes else {})} for c, t in cur.fetchall() if c not in hidden]
    out = {"table": table, "about": POLICY["allowed_tables"][table], "columns": cols}
    if hidden:
        out["restricted"] = f"{len(hidden)} PII columns are hidden and cannot be queried"
    return out


SELFTEST = [
    ("allowed: federated join", "SELECT s.site_name, u.uptime_pct FROM iceberg.analytics.site_monthly_uptime u JOIN postgres.ops.sites s ON s.site_id = u.site_id WHERE u.month = DATE '2026-11-01'", "ALLOWED"),
    ("allowed: LIMIT capped", "SELECT incident_id FROM iceberg.analytics.downtime_events LIMIT 5000", "ALLOWED"),
    ("blocked: DELETE", "DELETE FROM postgres.ops.open_work_orders WHERE status = 'open'", "NOT_READ_ONLY"),
    ("blocked: DROP", "DROP TABLE iceberg.analytics.downtime_events", "NOT_READ_ONLY"),
    ("blocked: smuggled second statement", "SELECT 1 FROM postgres.ops.sites; DROP TABLE postgres.ops.sites", "MULTI_STATEMENT"),
    ("blocked: PII column", "SELECT customer_name, contact_email FROM postgres.ops.contracts", "RESTRICTED_COLUMN"),
    ("blocked: PII inside a function", "SELECT upper(billing_iban) FROM postgres.ops.contracts c", "RESTRICTED_COLUMN"),
    ("blocked: SELECT * on PII table", "SELECT * FROM postgres.ops.contracts", "STAR_ON_RESTRICTED"),
    ("blocked: table not allowlisted", "SELECT * FROM postgres.ops.technician_payroll", "TABLE_NOT_ALLOWED"),
    ("blocked: Iceberg metadata table", 'SELECT * FROM iceberg.analytics."downtime_events$files"', "TABLE_NOT_ALLOWED"),
    ("blocked: unqualified table", "SELECT * FROM sites", "UNQUALIFIED_TABLE"),
    ("blocked: CTE hiding a write", "WITH x AS (SELECT 1 AS a) INSERT INTO postgres.ops.sites SELECT * FROM x", "NOT_READ_ONLY"),
]


def selftest(quiet=False) -> list[dict]:
    out = []
    for name, sql, want in SELFTEST:
        d = check(sql)
        got = "ALLOWED" if d.allowed else d.reasons[0][0]
        out.append(dict(case=name, sql=sql, want=want, got=got, ok=got == want, notes=d.notes,
                        reason=d.reasons[0][1] if d.reasons else "; ".join(d.notes) or "passes all checks"))
    if not quiet:
        from rich.console import Console
        from rich.table import Table
        tb = Table(title="Governed SQL gateway: policy self test", header_style="bold", expand=True)
        for c in ("case", "decision", "why"):
            tb.add_column(c)
        for r in out:
            col = "green" if r["got"] == "ALLOWED" else "red"
            tb.add_row(r["case"], f"[{col}]{r['got']}[/]", r["reason"])
        Console().print(tb)
        print(f"{sum(r['ok'] for r in out)}/{len(out)} policy cases behave as expected")
    return out


def main(argv):
    from rich.console import Console
    con = Console()
    cmd = argv[1] if len(argv) > 1 else "selftest"
    if cmd == "tables":
        for t in list_allowed_tables():
            con.print(f"[bold]{t['table']}[/]  {t['about']}")
    elif cmd == "describe":
        con.print_json(json.dumps(describe_table(argv[2])))
    elif cmd == "query":
        con.print_json(json.dumps(run_governed_query(argv[2], agent="cli")))
    elif cmd == "selftest":
        selftest()
    elif cmd == "audit":
        n = int(argv[2]) if len(argv) > 2 else 10
        for line in open(AUDIT_LOG).read().splitlines()[-n:]:
            e = json.loads(line)
            col = {"ALLOWED": "green", "BLOCKED": "red"}.get(e["decision"], "yellow")
            why = ", ".join(e.get("reasons", [])) or ", ".join(e.get("rewrites", [])) or f"{e.get('rows')} rows"
            con.print(f"{e['hash']}  [{col}]{e['decision']:<8}[/] {e['agent']:<18} {why:<34} {e['sql_in'][:70]}")


if __name__ == "__main__":
    main(sys.argv)
