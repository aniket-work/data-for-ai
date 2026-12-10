"""The stages of a text-to-SQL pipeline, one function each, so every intermediate artifact can be printed and saved.

  1 parse_question   question -> intent, time range, values, business words
  2 link_schema      -> the few tables and columns that matter, plus the join path between them
  3 build_prompt     -> the exact messages sent to the model (schema slice + few-shot examples + rules)
  4 generate         -> the model's raw text, and the SQL extracted from it
  5 validate         -> sqlglot parse tree; every column resolved (hallucinated? ambiguous?)
  6 safety           -> one SELECT, known tables, no personal data, LIMIT added
  7 execute          -> read-only connection with time, memory and row caps
  8 repair_message   -> a precise error + hint sent back to the model when a stage fails
  9 verify           -> sanity checks on the result: rows, NULLs, join keys, fan-out
"""
import re, json, time, difflib, sqlite3, pathlib, os
from collections import deque
import httpx, sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import traverse_scope, Scope
from catalog import TABLES, FKS, PII, SYNONYMS, VALUE_COLUMNS, columns
from examples import EXAMPLES

DB = pathlib.Path(__file__).resolve().parent.parent / "data" / "thistledown.db"
LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8799/v1/chat/completions")
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
STOP = set("a an the of in on at for to and or by is are was were what which who how many much each per show list give me "
           "with their there that this from as do does did number total most".split())


def words(text):
    return re.findall(r"[a-z0-9_]+", text.lower().replace("no-show", "no_show"))


# ---------------------------------------------------------------------------------------------- 1. parse the question
def value_index():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True); idx = {}
    for tc in VALUE_COLUMNS:
        t, c = tc.split(".")
        for (v,) in con.execute(f"SELECT DISTINCT {c} FROM {t}"):
            idx.setdefault(str(v).lower(), []).append((tc, v))
    con.close(); return idx


def parse_question(q):
    low = q.lower().replace("no-show", "no_show"); toks = words(q)
    intent = []
    if re.search(r"\bhow many\b|\bnumber of\b|\bcount\b", low): intent.append("COUNT")
    if re.search(r"\btotal\b|\bsum\b", low): intent.append("SUM")
    if re.search(r"\baverage\b|\bmean\b", low): intent.append("AVG")
    if re.search(r"\bmost\b|\btop\b|\bhighest\b|\blargest\b", low): intent.append("TOP 1 (ORDER BY ... DESC LIMIT 1)")
    if re.search(r"\beach\b|\bper\b|\bby\b", low): intent.append("GROUP BY")
    time_range = None
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(20\d\d)\b", low)
    if m:
        y, mo = int(m.group(2)), MONTHS[m.group(1)]
        ny, nm = (y + 1, 1) if mo == 12 else (y, mo + 1)
        time_range = dict(text=m.group(0), start=f"{y}-{mo:02d}-01", end=f"{ny}-{nm:02d}-01", month=f"{y}-{mo:02d}")
    values = []
    for v, hits in value_index().items():
        if re.search(r"\b" + re.escape(v) + r"\b", low):
            values += [dict(column=tc, value=val) for tc, val in hits]
    terms = [dict(word=w, column=SYNONYMS[w]) for w in dict.fromkeys(toks) if w in SYNONYMS]
    return dict(question=q, tokens=[t for t in toks if t not in STOP], intent=intent, time=time_range, values=values, terms=terms)


# ---------------------------------------------------------------------------------------------- 2. link the schema
def fk_graph():
    g = {t: set() for t in TABLES}
    for (child, _), parent in FKS.items(): g[child].add(parent); g[parent].add(child)
    return g


def path(a, b):
    g, prev, dq = fk_graph(), {a: None}, deque([a])
    while dq:
        n = dq.popleft()
        if n == b: break
        for m in sorted(g[n]):
            if m not in prev: prev[m] = n; dq.append(m)
    out, n = [], b
    while n is not None: out.append(n); n = prev.get(n)
    return out[::-1]


def link_schema(p, threshold=1.0):
    toks = set(p["tokens"]); stems = toks | {t[:-1] for t in toks if t.endswith("s")}
    value_cols = {v["column"] for v in p["values"]}; term_cols = {t["column"] for t in p["terms"]}
    scored = []
    for t, meta in TABLES.items():
        why, col_scores = [], {}
        tscore = 1.0 if (t in toks or t.rstrip("s") in stems) else 0.0
        if tscore: why.append(f"table name '{t}'")
        for c, d in meta["cols"].items():
            if (t, c) in PII: continue
            s = 0.0; tc = f"{t}.{c}"
            if tc in value_cols: s += 1.2; why.append(f"value -> {tc}")
            if tc in term_cols: s += 1.0; why.append(f"word -> {tc}")
            parts = [x for x in c.split("_") if x not in ("id", "on", "cents")]
            if c in toks or any(x in stems for x in parts): s += 0.5
            s += min(0.4, 0.2 * len(set(words(d)) & stems - STOP))
            if s: col_scores[c] = round(s, 2)
        best = sorted(col_scores.values(), reverse=True)
        score = round(tscore + (best[0] if best else 0) + 0.25 * sum(best[1:3]), 2)
        scored.append(dict(table=t, score=score, columns=col_scores, why=sorted(set(why))))
    scored.sort(key=lambda r: -r["score"])
    picked = [r["table"] for r in scored if r["score"] >= threshold]
    keep, bridges = list(picked), []
    for i, a in enumerate(picked):
        for b in picked[i + 1:]:
            for n in path(a, b):
                if n not in keep: keep.append(n); bridges.append(n)
    joins = sorted({(c, col, par) for (c, col), par in FKS.items() if c in keep and par in keep})
    return dict(ranked=scored, picked=picked, bridges=bridges, tables=keep,
                joins=[f"{c}.{col} = {par}.{TABLES[par]['pk']}" for c, col, par in joins])


# ---------------------------------------------------------------------------------------------- 3. build the prompt
SYSTEM = """You are a careful SQLite analyst for Thistledown Music Schools.
Write ONE SQLite SELECT statement that answers the question.
Rules:
- Use only the tables and columns listed in the schema. Never invent a column.
- Give every table an alias and qualify every column (alias.column).
- Join only on the listed keys.
- Dates are TEXT 'YYYY-MM-DD'. Filter a month with >= first day and < first day of next month.
- Return only the SQL, inside a ```sql code block."""


def schema_line(t, cols=None):
    parts = []
    for c in (cols or columns(t)):
        if (t, c) in PII: continue
        note = TABLES[t]["cols"][c]; tag = ""
        if c == TABLES[t]["pk"]: tag = " PK"
        elif (t, c) in FKS: tag = f" -> {FKS[(t, c)]}"
        elif "|" in note or "YYYY" in note or "cents" in note: tag = f" [{note}]"
        parts.append(c + tag)
    return f"{t}({', '.join(parts)})"


def pick_examples(q, k=2):
    qa = set(words(q)) - STOP
    sims = [(len(qa & (set(words(eq)) - STOP)) / len(qa | (set(words(eq)) - STOP)), eq, es) for eq, es in EXAMPLES]
    return sorted(sims, key=lambda x: -x[0])[:k]


def build_prompt(p, link, no_schema=False):
    lines = []
    if no_schema:
        lines += ["Tables: " + ", ".join(TABLES)]
    else:
        lines += ["Schema (only the tables linked to this question):"] + ["  " + schema_line(t) for t in link["tables"]]
        lines += ["Join keys:"] + ["  " + j for j in link["joins"]]
    hints = [f"{v['column']} = '{v['value']}'" for v in p["values"]]
    if p["time"]: hints.append(f"time: {p['time']['text']} = dates >= '{p['time']['start']}' and < '{p['time']['end']}' (billing_month '{p['time']['month']}')")
    if hints and not no_schema: lines += ["Values found in the question:"] + ["  " + h for h in hints]
    shots = pick_examples(p["question"])
    if not no_schema:
        for i, (_, eq, es) in enumerate(shots, 1):
            lines += [f"Example {i}: {eq}", "```sql", es, "```"]
    lines += [f"Question: {p['question']}"]
    user = "\n".join(lines)
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}], shots


# ---------------------------------------------------------------------------------------------- 4. generate
def generate(messages):
    t0 = time.time()
    r = httpx.post(LLM_URL, json={"messages": messages, "temperature": 0, "seed": 40, "max_tokens": 500}, timeout=600)
    r.raise_for_status(); js = r.json()
    raw = js["choices"][0]["message"]["content"]
    return dict(raw=raw, sql=extract_sql(raw), seconds=round(time.time() - t0, 1),
                prompt_tokens=js.get("usage", {}).get("prompt_tokens"), output_tokens=js.get("usage", {}).get("completion_tokens"))


def extract_sql(raw):
    m = re.search(r"```(?:sql|sqlite)?\s*(.*?)```", raw, re.S | re.I)
    sql = m.group(1) if m else raw[re.search(r"\b(WITH|SELECT)\b", raw, re.I).start():] if re.search(r"\b(WITH|SELECT)\b", raw, re.I) else raw
    return sql.strip().rstrip(";").strip()


# ---------------------------------------------------------------------------------------------- 5. validate (parse + resolve)
class StageError(Exception):
    def __init__(self, stage, kind, message, hint=""):
        super().__init__(message); self.stage, self.kind, self.message, self.hint = stage, kind, message, hint


def _source_columns(src):
    if isinstance(src, exp.Table): return columns(src.name) if src.name in TABLES else None
    if isinstance(src, Scope): return list(src.expression.named_selects)
    return None


def validate(sql):
    try:
        stmts = [s for s in sqlglot.parse(sql, read="sqlite") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise StageError(5, "syntax error", f"the SQL could not be parsed: {str(e).splitlines()[0]}") from None
    if len(stmts) != 1: raise StageError(6, "more than one statement", "send exactly one SQL statement")
    tree = stmts[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        return tree, dict(type=tree.key.upper(), tables=[], columns=[], joins=[], aggregates=[])
    resolved, issues = [], []
    for scope in traverse_scope(tree):
        aliases = {s.alias_or_name for s in scope.expression.selects if isinstance(s, exp.Alias)}
        srcs = {a: src for a, (_, src) in scope.selected_sources.items()}
        for col in scope.columns:
            name, qual = col.name, col.table
            if qual:
                src = srcs.get(qual)
                cols = _source_columns(src) if src is not None else None
                tname = src.name if isinstance(src, exp.Table) else qual
                if src is None:
                    issues.append(("unknown table alias", f"'{qual}.{name}': no table or alias called '{qual}'", ""))
                elif cols is not None and name not in cols:
                    near = difflib.get_close_matches(name, cols, 2, 0.4)
                    issues.append(("hallucinated column", f"{tname} has no column '{name}'",
                                   f"columns of {tname}: {', '.join(c for c in cols if (tname, c) not in PII)}" + (f" (did you mean {near[0]}?)" if near else "")))
                else: resolved.append(f"{tname}.{name}")
            else:
                owners = [(a, s.name if isinstance(s, exp.Table) else a) for a, s in srcs.items()
                          if (_source_columns(s) or []) and name in _source_columns(s)]
                if len(owners) == 1: resolved.append(f"{owners[0][1]}.{name}")
                elif len(owners) > 1:
                    issues.append(("ambiguous column", f"'{name}' exists in {' and '.join(o[1] for o in owners)}",
                                   "qualify it: " + " or ".join(f"{a}.{name}" for a, _ in owners)))
                elif name not in aliases:
                    allc = sorted({f"{t}.{c}" for a, s in srcs.items() if isinstance(s, exp.Table) and s.name in TABLES
                                   for t in [s.name] for c in columns(t) if (t, c) not in PII})
                    near = difflib.get_close_matches(name, [x.split(".")[1] for x in allc], 2, 0.4)
                    issues.append(("hallucinated column", f"no table in the query has a column '{name}'",
                                   f"available: {', '.join(allc)}" + (f" (did you mean {near[0]}?)" if near else "")))
    if issues:
        issues = list(dict.fromkeys(issues))
        kinds = sorted({k for k, _, _ in issues}); hints = list(dict.fromkeys(h for _, _, h in issues if h))
        msg = (f"{len(issues)} problems: " if len(issues) > 1 else "") + "; ".join(m for _, m, _ in issues[:8]) + (" …" if len(issues) > 8 else "")
        raise StageError(5, " + ".join(kinds), msg, "\n".join(hints[:6]))
    info = dict(type="SELECT",
                tables=sorted({t.name for t in tree.find_all(exp.Table)} - {c.alias_or_name for c in tree.find_all(exp.CTE)}),
                columns=sorted(set(resolved)),
                joins=[j.args["on"].sql("sqlite") for j in tree.find_all(exp.Join) if j.args.get("on")],
                aggregates=sorted({a.sql("sqlite") for a in tree.find_all(exp.AggFunc)}),
                where=[w.this.sql("sqlite") for w in tree.find_all(exp.Where)],
                group_by=[g.sql("sqlite") for g in tree.find_all(exp.Group)])
    return tree, info


# ---------------------------------------------------------------------------------------------- 6. safety
def safety(tree, max_rows=200):
    checks = []
    def need(ok, name, kind, msg):
        checks.append((name, ok))
        if not ok: raise StageError(6, kind, msg)
    need(isinstance(tree, (exp.Select, exp.Union)), "one SELECT statement", "not a SELECT",
         f"{tree.key.upper()} is not allowed: this pipeline only reads")
    need(not any(tree.find(x) for x in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command, exp.Pragma)),
         "no writes or DDL inside", "write inside the query", "the query contains a write or DDL operation")
    ctes = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    unknown = sorted({t.name for t in tree.find_all(exp.Table)} - ctes - set(TABLES))
    need(not unknown, "known tables only", "unknown table", f"unknown or restricted table(s): {', '.join(unknown)}")
    pii = sorted({c.name for c in tree.find_all(exp.Column) if any((t, c.name) in PII for t in TABLES)})
    need(not pii, "no personal data columns", "personal data", f"column(s) {', '.join(pii)} hold personal data and are never returned")
    for d in tree.find_all(exp.Div): d.set("this", exp.cast(d.this, "REAL"))
    checks.append(("divisions made decimal", True))
    if isinstance(tree, exp.Select) and not tree.args.get("limit"): tree = tree.limit(max_rows); checks.append((f"LIMIT {max_rows} added", True))
    else: checks.append(("LIMIT present", True))
    return tree.sql("sqlite", pretty=True), checks


# ---------------------------------------------------------------------------------------------- 7. execute
def connect():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.execute("PRAGMA query_only = ON"); con.execute(f"PRAGMA hard_heap_limit = {256 * 1024 * 1024}")
    def auth(action, a1, a2, *_):
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE): return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ: return sqlite3.SQLITE_DENY if (a1, a2) in PII else sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    con.set_authorizer(auth); return con


def execute(sql, timeout_s=30, max_rows=200):
    con = connect(); t0 = time.monotonic()
    con.set_progress_handler(lambda: 1 if time.monotonic() - t0 > timeout_s else 0, 10_000)
    try:
        cur = con.execute(sql); rows = cur.fetchmany(max_rows); cols = [d[0] for d in cur.description]
    except sqlite3.Error as e:
        if "interrupted" in str(e): raise StageError(7, "time limit", f"stopped after {timeout_s} s") from None
        raise StageError(7, "database error", f"SQLite: {e}") from None
    finally: con.close()
    return dict(columns=cols, rows=[list(r) for r in rows], row_count=len(rows), ms=round((time.monotonic() - t0) * 1000, 1))


# ---------------------------------------------------------------------------------------------- 9. verify the result
def _edges(scope):
    """FK joins between physical tables inside one scope: (child, parent) pairs, plus joins that are not on a key."""
    alias = {a: s.name for a, s in scope.sources.items() if isinstance(s, exp.Table) and s.name in TABLES}
    eqs = []
    for j in scope.expression.args.get("joins") or []:
        if j.args.get("on"): eqs += list(j.args["on"].find_all(exp.EQ))
    if scope.expression.args.get("where"): eqs += list(scope.expression.args["where"].find_all(exp.EQ))
    fk, bad = [], []
    for e in eqs:
        l, r = e.this, e.expression
        if not (isinstance(l, exp.Column) and isinstance(r, exp.Column)): continue
        lt, rt = alias.get(l.table), alias.get(r.table)
        if not lt or not rt: continue
        hit = None
        for (a, ac, b, bc) in [(lt, l.name, rt, r.name), (rt, r.name, lt, l.name)]:
            if FKS.get((a, ac)) == b and bc == TABLES[b]["pk"]: hit = (a, b)
        if hit: fk.append(hit)
        else: bad.append(e.sql("sqlite"))
    return set(alias.values()), fk, bad


def literal_hints(tree):
    """For every column compared with a literal, show what the real values look like (and flag literals that never occur)."""
    out = []
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    for scope in traverse_scope(tree):
        src = {a: x for a, (_, x) in scope.selected_sources.items()}
        for cmp in scope.expression.find_all(exp.EQ, exp.GTE, exp.GT, exp.LT, exp.LTE):
            col, lit = cmp.this, cmp.expression
            if not (isinstance(col, exp.Column) and isinstance(lit, exp.Literal) and lit.is_string): continue
            t = src.get(col.table) if col.table else next((x for x in src.values() if isinstance(x, exp.Table) and col.name in columns(x.name)), None)
            if not isinstance(t, exp.Table) or t.name not in TABLES or col.name not in columns(t.name) or (t.name, col.name) in PII: continue
            vals = [v for (v,) in con.execute(f"SELECT DISTINCT {col.name} FROM {t.name} ORDER BY 1 LIMIT 8")]
            if isinstance(cmp, exp.EQ) and lit.this not in vals:
                near = [v for v in vals if str(v).lower() == lit.this.lower()]
                out.append(f"'{lit.this}' is not a value of {t.name}.{col.name}" + (f" (use '{near[0]}')" if near else "")
                           + f"; values: {', '.join(repr(v) for v in vals)}")
            elif not isinstance(cmp, exp.EQ):
                out.append(f"{t.name}.{col.name} looks like {', '.join(repr(v) for v in vals[:3])}; '{lit.this}' does not match that format")
    con.close()
    return list(dict.fromkeys(out))



def verify(tree, result, parsed=None):
    checks = []
    checks.append(("returned rows", result["row_count"] > 0, f"{result['row_count']} row(s)"))
    nulls = sum(v is None for r in result["rows"] for v in r)
    checks.append(("no NULLs in the answer", nulls == 0, f"{nulls} NULL value(s)"))
    bad_keys, fan = [], []
    for scope in traverse_scope(tree):
        tables, fk, bad = _edges(scope); bad_keys += bad
        children = {}
        for c, p in fk: children.setdefault(p, set()).add(c)
        aggs = list(scope.expression.find_all(exp.Sum, exp.Avg))
        def linked(a, b, without):          # are a and b connected by other joins (a chain), not only through `without`?
            seen, todo = {a}, [a]
            while todo:
                n = todo.pop()
                for x, y in fk:
                    for u, v in ((x, y), (y, x)):
                        if u == n and v != without and v not in seen: seen.add(v); todo.append(v)
            return b in seen
        for p, cs in children.items():
            cs = sorted(cs)
            sib = [(a, b) for i, a in enumerate(cs) for b in cs[i + 1:] if not linked(a, b, p)]
            if sib and (aggs or scope.expression.find(exp.Count)):
                fan.append(f"{sib[0][0]} and {sib[0][1]} are both many rows per {p}: joining both multiplies rows")
        for a in aggs:
            for col in a.find_all(exp.Column):
                t = scope.sources.get(col.table); t = t.name if isinstance(t, exp.Table) else None
                if t and t in children:
                    fan.append(f"SUM/AVG over {t}.{col.name}, but {t} is joined to many {', '.join(sorted(children[t]))} rows")
    if result["row_count"] == 0 or all(v is None for r in result["rows"] for v in r):
        checks.append(("the answer is not empty", False, "no rows or only NULL; " + ("; ".join(literal_hints(tree)) or "check the filters")))
    if parsed and parsed["intent"] and "GROUP BY" not in parsed["intent"] and result["row_count"] > 1:
        g = tree.args.get("group")
        checks.append(("one row for a single total", False, f"the question asks for one number but the query returned {result['row_count']} rows"
                       + (f"; remove GROUP BY {', '.join(e.sql('sqlite') for e in g.expressions)}" if g else "")))
    checks.append(("joins follow declared keys", not bad_keys, "; ".join(bad_keys) or "all joins on foreign keys"))
    checks.append(("no fan-out under aggregates", not fan, "; ".join(dict.fromkeys(fan)) or "each measure keeps its grain"))
    return checks


# ---------------------------------------------------------------------------------------------- 8. repair message
def repair_message(err, sql):
    hint = err.hint
    if err.kind == "fan-out":
        try:
            g = sqlglot.parse_one(sql, read="sqlite").args.get("group")
            key = ", ".join(e.sql("sqlite") for e in g.expressions) if g else "the output key"
        except Exception: key = "the output key"
        hint = (f"Never join two one-to-many tables before SUM or COUNT. Aggregate each one separately, to the same key ({key}), "
                f"then join the two small results. Pattern:\n"
                f"WITH a AS (SELECT {key} AS k, SUM(...) AS x FROM <first table> JOIN ... WHERE ... GROUP BY {key}),\n"
                f"     b AS (SELECT {key} AS k, COUNT(*) AS y FROM <second table> JOIN ... WHERE ... GROUP BY {key})\n"
                f"SELECT a.k, a.x, b.y FROM a JOIN b ON b.k = a.k")
    return (f"Your SQL failed at stage {err.stage} ({err.kind}): {err.message}.\n" + (f"Hint: {hint}\n" if hint else "")
            + f"Your SQL was:\n```sql\n{sql}\n```\nReturn only the corrected SQL in a ```sql code block.")
