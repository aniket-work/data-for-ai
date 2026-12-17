"""Text-to-SQL with table and column descriptions only, versus the semantic layer + enterprise ontology.

A SQL generator that sees only the schema and the SQL COMMENT ON metadata has to guess the business rules.
The queries below are fixed, deterministic, reproducible queries that represent what such a schema-comments-only
Text-to-SQL generator writes. No language model runs in this script. Each query is valid and runs without errors,
but it answers the wrong business question.

Usage:
  python text2sql_demo.py schema          tables, columns and their descriptions
  python text2sql_demo.py f1              failure 1: join fan-out inflates Net Revenue
  python text2sql_demo.py f2              failure 2: draft, void and internal invoices leak into Gross Revenue
  python text2sql_demo.py f3              failure 3: group roll-up and Net Revenue rules missed
  python text2sql_demo.py active          Active Customer: same count, different customers
  python text2sql_demo.py compare         scoreboard of all questions
"""
from __future__ import annotations

import os
import sys

import duckdb
from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table

import semantic_engine as se

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "warehouse.duckdb")
out = Console(width=int(os.environ["L57_WIDTH"]) if "L57_WIDTH" in os.environ else None)

RAW = {
 "f1": ("What was our Net Revenue in November 2026?",
        """SELECT SUM(i.amount) - COALESCE(SUM(cm.amount), 0) AS net_revenue
FROM invoices i
LEFT JOIN credit_memos cm ON cm.invoice_id = i.invoice_id
WHERE i.invoice_date BETWEEN DATE '2026-11-01' AND DATE '2026-11-30'""",
        "Join fan-out: an invoice with three credit memos is counted three times, and draft, void and internal invoices are included."),
 "f2": ("What was our Gross Revenue in November 2026?",
        """SELECT SUM(amount) AS gross_revenue
FROM invoices
WHERE invoice_date BETWEEN DATE '2026-11-01' AND DATE '2026-11-30'""",
        "No governed filter: draft and void invoices, plus the sandbox and internal training accounts, are counted as revenue."),
 "f3": ("What is total Net Revenue for the Northstar Holding group across all subsidiaries in November 2026?",
        """SELECT SUM(i.amount) AS net_revenue
FROM invoices i JOIN accounts a ON a.account_id = i.account_id
WHERE a.account_name = 'Northstar Holding'
  AND i.invoice_date BETWEEN DATE '2026-11-01' AND DATE '2026-11-30'""",
        "Matches the holding company by name only: subsidiaries, the credits, and posted-only rules are missed."),
}


def q(sql):
    con = duckdb.connect(DB, read_only=True)
    rows = con.execute(sql).fetchall()
    con.close()
    return rows


def fmt(v):
    return f"{v:,.2f}" if hasattr(v, "quantize") else f"{v:,}"


def schema(_):
    con = duckdb.connect(DB, read_only=True)
    out.print("[bold]What a description-only Text-to-SQL agent sees: tables, columns and SQL comments[/bold]")
    for t, c in con.execute("SELECT table_name, comment FROM duckdb_tables() ORDER BY table_name").fetchall():
        cols = con.execute("SELECT column_name, comment FROM duckdb_columns() WHERE table_name = ? AND database_name = current_database() ORDER BY column_index", [t]).fetchall()
        out.print(f"\n[bold]{t}[/bold]  [dim]{c}[/dim]")
        line = "   ".join(f"{col} ({cm.rstrip('.')})" for col, cm in cols)
        out.print("  " + line, highlight=False)
    con.close()


def schema_old(_):
    con = duckdb.connect(DB, read_only=True)
    tabs = con.execute("SELECT table_name, comment FROM duckdb_tables() ORDER BY table_name").fetchall()
    for t, c in tabs:
        tb = Table(title=f"{t}: {c}", title_justify="left", show_header=True)
        tb.add_column("column"); tb.add_column("type"); tb.add_column("description")
        for col, typ, cm in con.execute("SELECT column_name, data_type, comment FROM duckdb_columns() WHERE table_name = ? ORDER BY column_index", [t]).fetchall():
            tb.add_row(col, typ, cm or "")
        out.print(tb)
    con.close()


def semantic_value(case):
    if case == "f1":
        return q(se.compile_revenue("net_revenue", "2026-11"))[0][0]
    if case == "f2":
        return q(se.compile_revenue("gross_revenue", "2026-11"))[0][0]
    if case == "f3":
        ids = [i for i, _ in se.group_members(se.ontology(), "Northstar Holding")]
        return q(se.compile_revenue("net_revenue", "2026-11", None, ids))[0][0]


def failure(case):
    question, sql, why = RAW[case]
    out.print(f"[bold]Question:[/bold] {question}")
    out.print("[bold]Text-to-SQL with table and column descriptions only:[/bold]")
    out.print(Syntax(sql, "sql", theme="ansi_dark", word_wrap=True))
    raw = q(sql)[0][0]
    out.print(f"Runs without error. Answer: [bold]{fmt(raw)}[/bold]")
    out.print(f"Why it is wrong: {why}")
    good = semantic_value(case)
    label = "Semantic layer + enterprise ontology" if case == "f3" else "Semantic layer"
    out.print(f"[bold]{label}:[/bold] [bold]{fmt(good)}[/bold]")
    diff = raw - good
    out.print(f"Difference: {fmt(diff)} ({(diff / good * 100):+.1f}% versus the governed answer)")


def active(_):
    naive = """SELECT DISTINCT a.account_id, a.account_name
FROM subscriptions s JOIN accounts a ON a.account_id = s.account_id
WHERE s.status = 'active'
ORDER BY a.account_id"""
    out.print("[bold]Question:[/bold] How many Active Customers do we have as of 30 November 2026?")
    out.print("[bold]Text-to-SQL with descriptions only:[/bold] status = 'active'")
    n = q(naive)
    gov = q("""SELECT DISTINCT a.account_id, a.account_name FROM subscriptions s JOIN accounts a ON a.account_id = s.account_id
WHERE """ + se.metric_where("active_customers", "2026-11-30") + " ORDER BY a.account_id")
    t = Table(show_header=True)
    t.add_column("Descriptions only: status = 'active'"); t.add_column("Semantic layer: Active Customer rule")
    for i in range(max(len(n), len(gov))):
        t.add_row(n[i][1] if i < len(n) else "", gov[i][1] if i < len(gov) else "")
    t.add_row(f"count = {len(n)}", f"count = {len(gov)}")
    out.print(t)
    out.print("Same count, different customers: the naive query counts two internal accounts and misses two customers still inside the 30 day renewal grace period.")


def compare(_):
    t = Table(title="Same questions, two ways of answering", show_header=True)
    t.add_column("Question"); t.add_column("Text-to-SQL + descriptions", justify="right")
    t.add_column("Semantic layer + ontology", justify="right"); t.add_column("Silent bug")
    bugs = {"f1": "join fan-out", "f2": "draft, void, internal", "f3": "group roll-up + netting"}
    for c in ["f1", "f2", "f3"]:
        t.add_row(RAW[c][0].replace(" in November 2026", "").replace("?", ""), fmt(q(RAW[c][1])[0][0]), fmt(semantic_value(c)), bugs[c])
    out.print(t)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "compare"
    {"schema": schema, "f1": lambda _: failure("f1"), "f2": lambda _: failure("f2"),
     "f3": lambda _: failure("f3"), "active": active, "compare": compare}[cmd](None)
