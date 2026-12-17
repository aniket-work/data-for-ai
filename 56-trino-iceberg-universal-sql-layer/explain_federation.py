"""Look inside Trino: one query over two sources, and why it is fast.

  python explain_federation.py sources      one engine, two catalogs
  python explain_federation.py federate     the federated SLA query, timed (5 runs)
  python explain_federation.py plan         EXPLAIN (TYPE DISTRIBUTED): pushdown into PostgreSQL, broadcast joins
  python explain_federation.py prune        Iceberg partition pruning: files and rows actually read
  python explain_federation.py pushdown     PostgreSQL predicate and join pushdown, and how to lose it
  python explain_federation.py all

Runs as the Trino "admin" user (an engineer at the console), not through the agent gateway.
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys
import time

import trino
from rich.console import Console
from rich.markup import escape
from rich.table import Table

HERE = os.path.dirname(os.path.abspath(__file__))
con = Console(width=int(os.environ["L56_WIDTH"]) if "L56_WIDTH" in os.environ else None, highlight=False)
CONN = trino.dbapi.connect(host="127.0.0.1", port=18562, user="admin", source="explain-federation")

FEDERATED = """SELECT s.site_name, c.tier, c.sla_uptime_pct, u.uptime_pct, p1.open_p1,
       c.monthly_fee_cad * c.service_credit_pct / 100 AS credit_at_risk_cad
FROM iceberg.analytics.site_monthly_uptime u                       -- Iceberg: 12 months of history
JOIN postgres.ops.sites s     ON s.site_id = u.site_id             -- PostgreSQL: live master data
JOIN postgres.ops.contracts c ON c.site_id = u.site_id             -- PostgreSQL: live contracts and SLAs
JOIN (SELECT site_id, count(*) AS open_p1
      FROM postgres.ops.open_work_orders WHERE priority = 'P1'
      GROUP BY site_id) p1 ON p1.site_id = u.site_id               -- PostgreSQL: open right now
WHERE u.month = DATE '2026-11-01' AND u.uptime_pct < c.sla_uptime_pct
ORDER BY credit_at_risk_cad DESC"""

PRUNED = ("SELECT count(*) AS incidents, sum(downtime_minutes) AS downtime_minutes "
          "FROM iceberg.analytics.downtime_events WHERE region = 'harbour' AND event_date >= DATE '2026-11-01' AND event_date < DATE '2026-12-01'")
FUNC_ON_PARTITION = ("SELECT count(*) AS incidents, sum(downtime_minutes) AS downtime_minutes "
                     "FROM iceberg.analytics.downtime_events WHERE region = 'harbour' AND date_format(event_date, '%Y-%m') = '2026-11'")
FULL = "SELECT count(*) AS incidents, sum(downtime_minutes) AS downtime_minutes FROM iceberg.analytics.downtime_events"


def q(sql, conn=None):
    cur = (conn or CONN).cursor()
    cur.execute(sql)
    return cur.fetchall(), cur


def plan(sql, kind=""):
    return q(f"EXPLAIN {kind}{sql}")[0][0][0]


def analyze(sql):
    """EXPLAIN ANALYZE, then pull out the table scan line: rows read, physical bytes, splits."""
    text = q("EXPLAIN ANALYZE " + sql)[0][0][0]
    lines = text.splitlines()
    for i, l in enumerate(lines):
        if re.search(r"Scan\w*\[table = iceberg", l):
            stats = next(x for x in lines[i + 1:] if "Input:" in x)
            m = re.search(r"Input: ([\d,]+) rows.*?Physical input: ([\d.]+\w+).*?Splits: (\d+)", stats)
            return dict(rows=int(m.group(1).replace(",", "")), physical=m.group(2), splits=int(m.group(3)),
                        node=l.strip().split("[")[0].lstrip("└─ "), constraint=re.findall(r"constraint on \[([^\]]*)\]", l))
    raise RuntimeError("no Iceberg scan in plan")


def files(where=""):
    return q(f'SELECT count(*) FROM iceberg.analytics."downtime_events$files" {where}')[0][0][0]


def sources():
    con.rule("[bold]One engine, two sources")
    tb = Table(header_style="bold")
    for c in ("catalog", "connector", "table", "rows", "what it holds"):
        tb.add_column(c)
    about = {"downtime_events": "12 months of incidents (Parquet)", "site_monthly_uptime": "curated monthly uptime",
             "sites": "live site list", "contracts": "live SLAs, fees, PII", "open_work_orders": "open right now",
             "technician_payroll": "HR data, not for agents"}
    for cat, sch, conn_name in (("iceberg", "analytics", "Apache Iceberg (REST catalog)"), ("postgres", "ops", "PostgreSQL 16")):
        for (t,) in q(f"SHOW TABLES FROM {cat}.{sch}")[0]:
            n = q(f"SELECT count(*) FROM {cat}.{sch}.{t}")[0][0][0]
            tb.add_row(cat, conn_name, f"{sch}.{t}", f"{n:,}", about.get(t, ""))
    con.print(tb)


def federate(runs=5):
    con.rule("[bold]One federated query: Iceberg history + live PostgreSQL")
    from rich.syntax import Syntax
    con.print(Syntax(FEDERATED, "sql", theme="ansi_dark", background_color="default"))
    times = []
    for _ in range(runs):
        t0 = time.time(); rows, cur = q(FEDERATED); times.append((time.time() - t0) * 1000)
    tb = Table(header_style="bold")
    for c in cur.description:
        tb.add_column(c[0])
    for r in rows:
        tb.add_row(*[f"{v:,.2f}" if hasattr(v, "normalize") else str(v) for v in r])
    con.print(tb)
    con.print(f"[bold]latency[/] over {runs} runs: first {times[0]:.0f} ms, median {statistics.median(times):.0f} ms  "
              f"(rows processed {cur.stats.get('processedRows')}, splits {cur.stats.get('totalSplits')})")
    return dict(rows=[[float(v) if hasattr(v, "normalize") else v for v in r] for r in rows], ms=[round(t) for t in times])


def show_plan():
    con.rule("[bold]EXPLAIN (TYPE DISTRIBUTED): who does what")
    text = plan(FEDERATED, "(TYPE DISTRIBUTED) ")
    for l in text.splitlines():
        if not re.search(r"^Fragment|Join\[|TableScan\[|ScanFilter\w*\[|ScanProject\[", l):
            continue
        l = re.sub(r"\$data@\d+", "", l)
        l = re.sub(r", dynamicFilterAssignments.*|, dynamicFilters = \{.*?\}(?=[\],])", "", l)
        l = re.sub(r" ?columns=\[[^\]]*\]", "", l)
        l = l.replace("calder_ops.ops.", "").replace(", filter = (uptime_pct < expr_5)", ", filter = (uptime_pct < sla)")
        note = ""
        if "TableScan[table = postgres" in l and "constraint on" in l:
            note = "  [bold green]<- WHERE runs in PostgreSQL[/]"
        elif "distribution = REPLICATED" in l:
            note = "  [bold magenta]<- broadcast[/]"
        elif "table = iceberg" in l:
            note = "  [bold green]<- Iceberg scan[/]"
        con.print(escape(l[:128]) + note)
    return dict(replicated=text.count("distribution = REPLICATED"), pushed=bool(re.search(r"TableScan\[table = postgres:ops.open_work_orders.*constraint on \[priority\]", text)),
                dynamic_filters=text.count("dynamicFilterAssignments"))


def prune():
    con.rule("[bold]Iceberg partition pruning: month(event_date) x region")
    total = files(); match = files("WHERE partition.region = 'harbour' AND partition.event_date_month = 682")
    con.print(f"downtime_events has [bold]{total}[/] data files (12 months x 4 regions). Partition harbour / 2026-11 holds [bold]{match}[/].")
    tb = Table(header_style="bold")
    for c in ("query", "Iceberg scan", "files (splits)", "rows read", "physical", "answer", "ms"):
        tb.add_column(c)
    out = {}
    for name, sql in (("no filter (full scan)", FULL), ("filter on partition columns", PRUNED), ("function on event_date", FUNC_ON_PARTITION)):
        a = analyze(sql)
        t0 = time.time(); rows, _ = q(sql); ms = (time.time() - t0) * 1000
        out[name] = {**a, "answer": rows[0], "ms": round(ms)}
        style = "bold green" if name.startswith("filter") else ""
        tb.add_row(f"[{style}]{name}[/]" if style else name, escape(a["node"] + (f" constraint on [{a['constraint'][0]}]" if a["constraint"] else "")),
                   str(a["splits"]), f"{a['rows']:,}", a["physical"], f"{rows[0][0]} / {rows[0][1]}", f"{ms:.0f}")
    con.print(tb)
    con.print("Same answer for harbour November either way; the partition filter reads 1 file instead of 12, "
              "because a function on event_date hides the month from the planner.")
    return dict(files_total=total, files_match=match, runs=out)


def pushdown():
    con.rule("[bold]PostgreSQL pushdown: let the source do the work")
    cases = [("equality filter", "SELECT wo_id, site_id FROM postgres.ops.open_work_orders WHERE priority = 'P1'"),
             ("function on the column", "SELECT wo_id, site_id FROM postgres.ops.open_work_orders WHERE lower(priority) = 'p1'"),
             ("join of two PostgreSQL tables", "SELECT s.site_name, c.tier FROM postgres.ops.sites s JOIN postgres.ops.contracts c ON c.site_id = s.site_id")]
    out = {}
    for name, sql in cases:
        text = plan(sql)
        node = next(l for l in text.splitlines() if re.search(r"(TableScan|ScanFilter\w*)\[table = postgres", l)).strip().lstrip("└─ ")
        node = node.replace("calder_ops.ops.", "")
        if "Query[" in node:
            verdict = "[bold green]whole join runs inside PostgreSQL[/]"
            node = re.sub(r"Query\[SELECT .*", "Query[SELECT ... INNER JOIN ...]]", node)
        elif "filterPredicate" in node:
            verdict = "[bold red]Trino pulls every row, then filters[/]"
        else:
            verdict = "[bold green]WHERE runs inside PostgreSQL[/]"
        node = re.sub(r" columns=\[.*?\]", "", node)
        con.print(f"[bold]{name}[/]: {escape(sql)}\n   {escape(node[:200])}\n   -> {verdict}\n")
        out[name] = dict(plan_node=node, verdict=re.sub(r"\[/?[a-z ]+\]", "", verdict))
    return out


if __name__ == "__main__":
    cmds = sys.argv[1:] or ["all"]
    res = {}
    on = lambda c: c in cmds or "all" in cmds
    if on("sources"): sources()
    if on("federate"): res["federate"] = federate()
    if on("plan"): res["plan"] = show_plan()
    if on("prune"): res["prune"] = prune()
    if on("pushdown"): res["pushdown"] = pushdown()
    if res:
        path = f"{HERE}/runs/explain.json"
        old = json.load(open(path)) if os.path.exists(path) else {}
        old.update(res); json.dump(old, open(path, "w"), indent=1, default=str)
