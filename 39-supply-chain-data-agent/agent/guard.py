"""Read-only guardrails for SQL written by the supply chain agent (reused from Lesson 37, unchanged in spirit).

Two walls, on purpose:
1. A parser check (sqlglot) gives the agent a clear, actionable error.
2. The database engine itself refuses anything else: the file is opened read-only, PRAGMA query_only is on,
   and an SQLite authorizer allows only SELECT, reads of allowed columns and plain functions.
"""
import sqlite3, time, tomllib, pathlib
import sqlglot
from sqlglot import exp


class Blocked(Exception):
    """The query is not allowed. The message tells the agent why and what to do instead."""


class QueryError(Exception):
    """The query was allowed but failed (typo, wrong column...). The agent may fix it and try again."""


class Guard:
    def __init__(self, db_path, notes_path, max_rows=200, timeout_s=30.0, heap_mb=256):
        self.db_path = pathlib.Path(db_path)
        self.notes = tomllib.loads(pathlib.Path(notes_path).read_text())["tables"]
        self.max_rows, self.timeout_s = max_rows, timeout_s
        self.pii = {(t, c) for t, n in self.notes.items() for c in n.get("pii", [])}
        self.pii_names = {c for _, c in self.pii}
        self.heap_mb = heap_mb

    # ------------------------------------------------------------------ step 4: connection (engine-level wall)
    def connect(self):
        con = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, check_same_thread=False)
        con.execute("PRAGMA query_only = ON")
        con.execute(f"PRAGMA hard_heap_limit = {self.heap_mb * 1024 * 1024}")
        allowed_tables = set(self.notes)

        def authorizer(action, arg1, arg2, dbname, source):
            if action == sqlite3.SQLITE_SELECT or action == sqlite3.SQLITE_FUNCTION or action == sqlite3.SQLITE_RECURSIVE:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ:
                if arg1 not in allowed_tables:
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_DENY if (arg1, arg2) in self.pii else sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY          # INSERT, UPDATE, DELETE, DROP, ATTACH, PRAGMA, ...
        con.set_authorizer(authorizer)
        return con

    # ------------------------------------------------------------------ step 3: parser-level wall (clear errors)
    def check(self, sql):
        try:
            stmts = [s for s in sqlglot.parse(sql, read="sqlite") if s is not None]
        except sqlglot.errors.ParseError as e:
            raise QueryError(f"SQL could not be parsed: {str(e).splitlines()[0]}") from None
        if len(stmts) != 1:
            raise Blocked("Send exactly one SQL statement.")
        q = stmts[0]
        if not isinstance(q, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
            raise Blocked(f"Only SELECT queries are allowed. The database is read-only for the agent, so {q.key.upper()} is blocked. To request a change, call draft_action so a planner can approve it.")
        for bad in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command, exp.Pragma):
            if q.find(bad):
                raise Blocked("Only SELECT queries are allowed. The database is read-only for the agent. To request a change, call draft_action.")
        ctes = {c.alias_or_name for c in q.find_all(exp.CTE)}
        tables = {t.name for t in q.find_all(exp.Table)} - ctes
        unknown = sorted(tables - set(self.notes))
        if unknown:
            raise Blocked(f"Unknown or restricted table(s): {', '.join(unknown)}. Call list_tables to see what exists.")
        pii_tables = {t for t, _ in self.pii if t in tables}
        if pii_tables and any(not isinstance(s.parent, exp.Count) for s in q.find_all(exp.Star)):
            raise Blocked(f"SELECT * is not allowed on {', '.join(sorted(pii_tables))} because it holds personal data. List the columns you need.")
        for col in q.find_all(exp.Column):
            if col.name in self.pii_names and any((t, col.name) in self.pii for t in tables):
                raise Blocked(f"Column '{col.name}' is personal data (PII) and is never returned. Use supplier_name or supplier_id instead.")
        for div in q.find_all(exp.Div):       # SQLite: 7 / 10 = 0. Make every division a decimal division.
            div.set("this", exp.cast(div.this, "REAL"))
        return q

    # ------------------------------------------------------------------ run with caps
    def run(self, sql, max_rows=None):
        q = self.check(sql)
        limit = min(max_rows or self.max_rows, self.max_rows)
        con = self.connect(); t0 = time.monotonic()
        con.set_progress_handler(lambda: 1 if time.monotonic() - t0 > self.timeout_s else 0, 10_000)
        try:
            cur = con.execute(q.sql(dialect="sqlite"))
            rows = cur.fetchmany(limit + 1)
            cols = [d[0] for d in cur.description]
        except sqlite3.OperationalError as e:
            if "interrupted" in str(e):
                raise Blocked(f"Query stopped after {self.timeout_s:g} s (time limit). Add filters or aggregate first.") from None
            if "not authorized" in str(e) or "prohibited" in str(e):
                raise Blocked("The database refused this query (read-only, no personal data).") from None
            raise QueryError(f"SQLite error: {e}. Check table and column names with describe_table, then try again.") from None
        finally:
            con.close()
        truncated = len(rows) > limit
        return dict(columns=cols, rows=[list(r) for r in rows[:limit]], row_count=min(len(rows), limit),
                    truncated=truncated, elapsed_ms=round((time.monotonic() - t0) * 1000, 1))
