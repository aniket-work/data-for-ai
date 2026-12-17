"""SQL guard: every query an AI agent proposes is checked on the AST before Trino sees it.

Checks, in order (sqlglot, Trino dialect, never regex):
  1. parse       exactly one statement that parses as Trino SQL
  2. read-only   the statement is a query (SELECT / WITH / UNION). DDL, DML, COPY-style commands,
                 GRANT, CALL, SET SESSION, CREATE ... AS SELECT: all refused, even when nested
  3. qualified   every table is catalog.schema.table (no guessing which catalog you meant)
  4. allowlist   catalog in the allowlist, schema not restricted, no system catalogs or information_schema
  5. blocked     restricted tables (payroll, personal data) are refused by name
  6. limit       LIMIT added when missing, clamped when larger than max_rows
The server then runs the rewritten SQL as the read-only Trino user "mcp_agent" with a query timeout.
Trino's own access rules are a second, independent wall.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

logging.getLogger("sqlglot").setLevel(logging.ERROR)

POLICY = {
    "allowed_catalogs": {"lakehouse", "ops", "reference"},
    "blocked_catalogs": {"system"},
    "blocked_schemas": {"information_schema", "hr", "pg_catalog", "system"},
    "blocked_tables": {"hr_payroll", "hr_employees"},
    "max_rows": 100,
    "query_timeout": "20s",
}
FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Merge, exp.Command,
             exp.Grant, exp.TruncateTable, exp.Copy, exp.Set, exp.Use, exp.Transaction, exp.Commit, exp.Rollback)


@dataclass
class Verdict:
    allowed: bool
    sql_in: str
    sql_out: str | None = None
    reasons: list[str] = field(default_factory=list)
    rewrites: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)

    def as_dict(self):
        return dict(allowed=self.allowed, sql_in=self.sql_in, sql_out=self.sql_out,
                    reasons=self.reasons, rewrites=self.rewrites, tables=self.tables)


def _name(node) -> str:
    if isinstance(node, exp.Command):
        return str(node.this).upper()
    return {"TruncateTable": "TRUNCATE"}.get(type(node).__name__, type(node).__name__).upper()


def check_sql(sql: str, policy: dict = POLICY) -> Verdict:
    v = Verdict(allowed=False, sql_in=sql.strip())
    try:
        stmts = [s for s in sqlglot.parse(sql, read="trino") if s is not None]
    except sqlglot.errors.ParseError as e:
        v.reasons.append(f"parse error: {str(e).splitlines()[0][:120]}")
        return v
    if len(stmts) != 1:
        v.reasons.append(f"exactly one statement allowed, got {len(stmts)}")
        return v
    tree = stmts[0]
    # 2. read-only: the root must be a query, and nothing forbidden may hide anywhere inside it
    if not isinstance(tree, exp.Query):
        v.reasons.append(f"read-only: {_name(tree)} statements are not allowed")
        return v
    bad = [n for n in tree.walk() if isinstance(n, FORBIDDEN)]
    if bad:
        v.reasons.append(f"read-only: {_name(bad[0])} found inside the query")
        return v
    if tree.find(exp.Into):
        v.reasons.append("read-only: SELECT INTO is not allowed")
        return v
    # 3 to 5. every real table must be qualified, allowlisted and not restricted
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if not t.args.get("db") and name in cte_names:
            continue
        cat, sch = (t.catalog or "").lower(), (t.db or "").lower()
        full = ".".join(p for p in (cat, sch, name) if p)
        if not cat or not sch:
            v.reasons.append(f"qualified: use catalog.schema.table, got '{full}'")
            continue
        if full not in v.tables:
            v.tables.append(full)
        if cat in policy["blocked_catalogs"] or cat not in policy["allowed_catalogs"]:
            v.reasons.append(f"allowlist: catalog '{cat}' is not allowed")
        elif sch in policy["blocked_schemas"]:
            v.reasons.append(f"allowlist: schema '{cat}.{sch}' is restricted")
        if name in policy["blocked_tables"]:
            v.reasons.append(f"blocked: table '{full}' is restricted")
    if v.reasons:
        return v
    # 6. LIMIT: add when missing, clamp when too large (outermost query only)
    max_rows = policy["max_rows"]
    limit = tree.args.get("limit")
    if limit is None:
        tree = tree.limit(max_rows)
        v.rewrites.append(f"LIMIT {max_rows} added")
    else:
        try:
            n = int(limit.expression.name)
        except (AttributeError, ValueError):
            n = None
        if n is None or n > max_rows:
            tree.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
            v.rewrites.append(f"LIMIT {n if n is not None else '?'} clamped to {max_rows}")
    v.sql_out = tree.sql(dialect="trino", pretty=True)
    v.allowed = True
    return v


def is_blocked_table(full: str, policy: dict = POLICY) -> str | None:
    parts = full.lower().split(".")
    if len(parts) != 3:
        return "use catalog.schema.table"
    cat, sch, name = parts
    if cat not in policy["allowed_catalogs"]:
        return f"catalog '{cat}' is not allowed"
    if sch in policy["blocked_schemas"]:
        return f"schema '{cat}.{sch}' is restricted"
    if name in policy["blocked_tables"]:
        return f"table '{full}' is restricted"
    if not re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+\.[a-z0-9_]+", full.lower()):
        return "invalid table name"
    return None


if __name__ == "__main__":
    import sys
    print(check_sql(sys.argv[1]).as_dict())
