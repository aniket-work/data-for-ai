#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Baseline: naive text-to-SQL. The LLM sees only the raw warehouse schema (table and column
names and types, plus the values of small text columns), writes one DuckDB query, we run it,
and the LLM words the answer.
No business definitions, no retries, no guardrails: what many "chat with your database" demos do.

  python agent/naive_sql.py "What was our RevPAR in October 2026 at each hotel?"
"""
from __future__ import annotations

import re
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import duckdb  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.syntax import Syntax  # noqa: E402
from rich.table import Table  # noqa: E402

from common import LAVENDER, QUERY_TIMEOUT_S, ROOT, SAFE_DUCKDB, SLATE, Usage, chat, console  # noqa: E402

WAREHOUSE = ROOT / "warehouse" / "wrenfield.duckdb"


def schema_ddl() -> str:
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    lines = []
    for (table,) in con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'main' ORDER BY 1").fetchall():
        cols = con.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ? ORDER BY ordinal_position",
                           [table]).fetchall()
        lines.append(f"CREATE TABLE {table} (" + ", ".join(f"{c} {t}" for c, t in cols) + ");")
        for c, t in cols:   # a common upgrade: show the values of low-cardinality text columns
            if t == "VARCHAR" and c != "phone":
                vals = [v for (v,) in con.execute(f"SELECT DISTINCT {c} FROM {table} ORDER BY 1 LIMIT 13").fetchall()]
                if len(vals) <= 12:
                    lines.append(f"-- {table}.{c} values: " + ", ".join(repr(v) for v in vals))
    con.close()
    return "\n".join(lines)


def extract_sql(text: str) -> str:
    m = re.search(r"```(?:sql)?\s*(.*?)```", text, re.S | re.I)
    sql = (m.group(1) if m else text).strip().rstrip(";")
    return sql


def run(question: str, seed: int = 1, show: bool = True) -> dict:
    usage = Usage()
    ddl = schema_ddl()
    if show:
        console.print(f"[bold {LAVENDER}]Naive text-to-SQL[/] [{SLATE}]· the LLM sees only the raw warehouse schema "
                      f"({ddl.count('CREATE TABLE')} tables, {ddl.count(' values: ')} columns with sample values)[/]")
    msg = chat([{"role": "system", "content": "You write DuckDB SQL for a hotel company's data warehouse. "
                 "Reply with one SQL query in a ```sql block and nothing else."},
                {"role": "user", "content": f"Schema:\n{ddl}\n\nQuestion: {question}"}], usage, seed=seed, max_tokens=500)
    sql = extract_sql(msg.get("content") or "")
    if show:
        console.print(Panel(Syntax(sql, "sql", theme="ansi_dark", background_color="default", word_wrap=True),
                            title="generated SQL", title_align="left", border_style=LAVENDER))
    record = {"agent": "naive", "question": question, "sql": sql}
    try:
        con = duckdb.connect(str(WAREHOUSE), read_only=True, config=SAFE_DUCKDB)
        timer = threading.Timer(QUERY_TIMEOUT_S, con.interrupt)
        timer.start()
        try:
            cur = con.execute(sql)
        finally:
            timer.cancel()
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(50)
        con.close()
        record["result"] = {"columns": cols, "rows": [[str(v) for v in r] for r in rows]}
        if show:
            t = Table(header_style=f"bold {LAVENDER}", border_style="#334155", title="DuckDB result", title_justify="left")
            for c in cols:
                t.add_column(str(c))
            for r in rows[:8]:
                t.add_row(*[f"{v:,.4f}" if isinstance(v, float) else str(v) for v in r])
            console.print(t)
        result_text = "\n".join([", ".join(cols)] + [", ".join(str(v) for v in r) for r in rows[:30]])
    except Exception as exc:  # the baseline does not retry
        err = (f"query stopped after {QUERY_TIMEOUT_S} s (timeout)" if isinstance(exc, duckdb.InterruptException)
               else str(exc).splitlines()[0][:220])
        record["error"] = err
        if show:
            console.print(f"[{LAVENDER}]SQL error:[/] {err}")
        result_text = f"ERROR: {err}"
    msg = chat([{"role": "system", "content": "Answer the user's question from the SQL result in at most 60 words. "
                 "Give the numbers rounded to 2 decimals."},
                {"role": "user", "content": f"Question: {question}\nSQL:\n{sql}\nResult:\n{result_text}"}], usage, seed=seed, max_tokens=250)
    answer = (msg.get("content") or "").strip()
    record["answer"] = answer
    record["usage"] = usage.as_dict()
    if show:
        console.print(Panel(answer, title="answer", title_align="left", border_style=LAVENDER))
    return record


if __name__ == "__main__":
    run(" ".join(sys.argv[1:]) or "What was our RevPAR in October 2026 at each hotel?")
