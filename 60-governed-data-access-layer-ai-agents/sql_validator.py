"""sql_validator.py: AST-level SQL validation with sqlglot (no regular expressions).

Checks, in order: parses, exactly one statement, a plain SELECT, no write or session commands anywhere in the tree,
only governed views the role may use, no system catalogs, no dangerous functions, no SELECT *, no blocked columns,
and a LIMIT added or clamped to the role's maximum. Returns the rewritten SQL that actually runs.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

logging.getLogger("sqlglot").setLevel(logging.ERROR)   # unsupported statements become exp.Command; we block them

FORBIDDEN = tuple(getattr(exp, n) for n in (
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "Merge", "TruncateTable", "Command", "Set", "Grant",
    "Revoke", "Transaction", "Commit", "Rollback", "Copy", "Into", "Lock", "Use", "Pragma") if hasattr(exp, n))
HIDDEN_SCHEMAS = {"pg_catalog", "information_schema", "lending", "hr", "governance", "public", "pg_toast"}
DENY_FUNCTIONS = {"set_config", "current_setting", "pg_sleep", "pg_read_file", "pg_read_binary_file", "pg_ls_dir",
                  "pg_stat_file", "lo_import", "lo_export", "dblink", "dblink_exec", "pg_terminate_backend",
                  "pg_cancel_backend", "query_to_xml", "pg_reload_conf", "pg_rotate_logfile", "has_table_privilege"}


@dataclass
class Validation:
    ok: bool
    reason: str = ""
    rewritten_sql: str = ""
    views: list = field(default_factory=list)
    limit: int | None = None


def _blocked(reason: str) -> Validation:
    return Validation(ok=False, reason=reason)


def validate(sql: str, ctx) -> Validation:
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except Exception as e:  # sqlglot.errors.ParseError and friends
        return _blocked(f"SQL does not parse: {str(e).splitlines()[0][:80]}")
    if len(statements) != 1:
        return _blocked(f"exactly one statement allowed, got {len(statements)} (stacked queries)")
    tree = statements[0]
    if not isinstance(tree, exp.Select):
        kind = " ".join(sql.split()[:2]).upper() if isinstance(tree, exp.Command) else tree.key.upper()
        return _blocked(f"only SELECT is allowed, got {kind}")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN):
            return _blocked(f"forbidden operation inside the query: {node.key.upper()}")
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    views = []
    for t in tree.find_all(exp.Table):
        name, schema = t.name.lower(), (t.db or "").lower()
        if not name:
            continue
        if not schema and name in ctes:
            continue
        if name.startswith("pg_") or schema in HIDDEN_SCHEMAS:
            return _blocked(f"{(schema + '.') if schema else ''}{name} is not exposed to agents")
        if schema != "governed":
            return _blocked(f"table {name!r} must be a governed view (governed.<view>)")
        if name not in ctx.views:
            return _blocked(f"view governed.{name} is not permitted for role {ctx.role}")
        views.append(name)
    for f in tree.find_all(exp.Func):
        fname = (f.name if isinstance(f, exp.Anonymous) else f.sql_name()).lower()
        if fname in DENY_FUNCTIONS:
            return _blocked(f"function {fname}() is not allowed")
    for star in tree.find_all(exp.Star):
        if not isinstance(star.parent, exp.Count):
            return _blocked("SELECT * is not allowed: name the columns you need")
    for col in tree.find_all(exp.Column):
        if col.name.lower() in ctx.blocked_columns:
            return _blocked(f"column {col.name.lower()} is blocked for role {ctx.role}")
    limit = tree.args.get("limit")
    cap = ctx.max_rows
    value = None
    if limit is not None:
        lit = limit.expression if isinstance(limit, exp.Limit) else None
        if isinstance(lit, exp.Literal) and lit.is_int:
            value = int(lit.this)
    if value is None or value > cap:
        tree = tree.limit(cap if value is None or value > cap else value)
        value = cap if value is None or value > cap else value
    return Validation(ok=True, rewritten_sql=tree.sql(dialect="postgres"), views=sorted(set(views)), limit=value)
