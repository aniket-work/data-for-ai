"""Two Text-to-SQL agents over the same warehouse and the same local model.

raw:      the model sees only the table definitions and writes SQL itself.
semantic: the model picks governed metrics from the semantic layer; the compiler
          writes the SQL from Finance's definitions.
"""
import json
import re
import time
from pathlib import Path

import duckdb

from . import llm
from .semantic_layer import LAYER, PlanError, catalog_text, compile_metric, lineage, validate

DB = Path(__file__).resolve().parent.parent / "data" / "halcyon.duckdb"
NOTE = "The data ends on 2026-09-30. 'This quarter' means Q3 2026 (2026-07-01 to 2026-09-30)."


def schema_ddl():
    """What a typical Text-to-SQL tool sends: table DDL plus three sample rows per table."""
    con = duckdb.connect(str(DB), read_only=True)
    out = []
    for name, ddl in con.execute("SELECT table_name, sql FROM duckdb_tables() ORDER BY table_name").fetchall():
        cur = con.execute(f"SELECT * FROM {name} USING SAMPLE 3 ROWS (reservoir, 27)")
        cols = [d[0] for d in cur.description]
        sample = "\n".join("  " + ", ".join(f"{c}={v}" for c, v in zip(cols, r)) for r in cur.fetchall())
        out.append(f"{ddl}\n-- sample rows:\n{sample}")
    con.close()
    return "\n\n".join(out) + "\n\n" + COLUMN_NOTES


# The one-line column docs most teams already have in their data catalog.
COLUMN_NOTES = """Column notes:
- accounts.segment: Enterprise, Mid-Market or SMB. accounts.region: North America, EMEA, APAC, LATAM.
- subscription_lines: one row per subscription line; mrr_usd is monthly recurring revenue, ARR = MRR x 12.
- invoices.doc_type: invoice, credit_note or refund. amount_usd is the document amount."""


def run_sql(sql):
    con = duckdb.connect(str(DB), read_only=True)
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        return cols, [list(r) for r in cur.fetchall()]
    finally:
        con.close()


def _clean(v):
    try:
        f = float(v)
        return round(f, 6)
    except (TypeError, ValueError):
        return v


def _rows(cols, rows):
    return {"columns": cols, "rows": [[_clean(v) for v in r] for r in rows[:20]]}


RAW_SYSTEM = ("You are a senior analytics engineer. Write ONE DuckDB SQL query that answers the question. "
              "DuckDB dialect: write dates as DATE 'YYYY-MM-DD'; subtracting two DATEs gives an integer number of days. "
              "Return only SQL, no explanation.")


def _extract_sql(out):
    m = re.search(r"```(?:sql)?\s*(.*?)```", out, re.S)
    return (m.group(1) if m else out).strip().rstrip(";")


def ask_raw(question):
    """Schema-only Text-to-SQL with one self-repair attempt, like most agent frameworks."""
    t0 = time.time()
    prompt = f"Database schema:\n{schema_ddl()}\n\n{NOTE}\n\nQuestion: {question}\nSQL:"
    sql = _extract_sql(llm.chat(RAW_SYSTEM, prompt, max_tokens=600))
    res = {"agent": "raw", "question": question, "attempts": 1}
    for attempt in range(2):
        try:
            cols, rows = run_sql(sql)
            res["result"] = _rows(cols, rows)
            res.pop("error", None)
            break
        except Exception as e:  # noqa: BLE001 - show the error like a BI tool would
            res["error"] = str(e).splitlines()[0]
            if attempt == 0:
                fix = (f"{prompt}\n{sql}\n\nDuckDB returned this error:\n{res['error']}\n"
                       "Return the corrected SQL only.")
                sql = _extract_sql(llm.chat(RAW_SYSTEM, fix, max_tokens=600))
                res["attempts"] = 2
    res["sql"] = sql
    res["seconds"] = round(time.time() - t0, 1)
    return res


SEM_SYSTEM = ("You translate business questions into a query plan for a governed semantic layer. "
              "Use ONLY the metric and dimension names listed. Reply with JSON: "
              '{"metrics": [...], "group_by": [...], "filters": {"dimension": "value"}, "period": "YYYY-QN"}. '
              "If a question asks for a metric that is not listed, reply with an empty metrics list.")


def plan_for(question):
    out = llm.chat(SEM_SYSTEM, f"{catalog_text()}\n\n{NOTE}\n\nQuestion: {question}\nJSON plan:", json_mode=True,
                   max_tokens=200)
    return json.loads(out)


def ask_semantic(question):
    t0 = time.time()
    res = {"agent": "semantic", "question": question}
    try:
        plan = validate(plan_for(question))
        res["plan"] = plan
        parts = []
        for it in plan["metrics"]:
            sql = compile_metric(it, plan["period"])
            cols, rows = run_sql(sql)
            parts.append({"metric": it["name"], "sql": sql, "result": _rows(cols, rows)})
        res["parts"] = parts
        res["sql"] = "\n\n".join(f"-- {p['metric']}\n{p['sql']}" for p in parts)
        res["lineage"] = lineage(plan)
    except PlanError as e:
        res["refused"] = str(e)
    res["seconds"] = round(time.time() - t0, 1)
    return res
