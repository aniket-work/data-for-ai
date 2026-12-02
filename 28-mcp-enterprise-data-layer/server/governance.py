"""Catalog, roles, SQL checks and the audit log. No MCP code here, so it is easy to test."""
import json, re, time, pathlib, threading
import duckdb, yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CATALOG = yaml.safe_load(open(ROOT / "catalog" / "semantic_catalog.yaml"))
TOKENS = yaml.safe_load(open(ROOT / "auth" / "tokens.yaml"))
DB_PATH = ROOT / "data" / "tidewind.duckdb"
AUDIT = ROOT / "audit" / "audit.jsonl"
POLICIES = CATALOG["policies"]
TABLES = CATALOG["tables"]
SHORT = {name.split(".")[1]: name for name in TABLES}          # incidents -> ops.incidents
PII = {f"{t}.{c}" for t, meta in TABLES.items() for c in meta.get("pii_columns", [])}
_lock = threading.Lock()


class PermissionDenied(Exception):
    """Raised when a role asks for something its policy does not allow."""


def connect():
    return duckdb.connect(str(DB_PATH), read_only=True)        # read-only at the engine level too


def role_policy(role):
    return POLICIES["roles"][role]


def audit(client_id, role, kind, name, args, decision, reason="", rows=None):
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "client": client_id, "role": role, "kind": kind,
           "name": name, "args": args, "decision": decision, "reason": reason, "rows": rows}
    AUDIT.parent.mkdir(exist_ok=True)
    with _lock, open(AUDIT, "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")
    return rec


def require_scope(role, scope):
    if scope not in role_policy(role)["scopes"]:
        raise PermissionDenied(f"role '{role}' lacks scope '{scope}'")


def table_columns(con, full):
    schema, table = full.split(".")
    return [r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema=? AND table_name=? ORDER BY ordinal_position",
        [schema, table]).fetchall()]


def check_sql(role, sql, con):
    """Allow one read-only SELECT over the role's tables, with no PII columns."""
    stmts = duckdb.extract_statements(sql)
    if len(stmts) != 1:
        raise PermissionDenied("exactly one statement is allowed")
    if stmts[0].type != duckdb.StatementType.SELECT:
        raise PermissionDenied(f"{stmts[0].type.name} statements are blocked: this server is read-only")
    allowed = set(role_policy(role)["tables"])
    used = set()
    for raw in con.get_table_names(sql, qualified=True):
        name = raw.split(" AS ")[0].replace('"', "").strip().lower()
        full = name if "." in name else SHORT.get(name, name)
        used.add(full)
    for full in sorted(used):
        if full not in TABLES:
            raise PermissionDenied(f"table '{full}' is not in the governed catalog")
        if full not in allowed:
            raise PermissionDenied(f"role '{role}' may not read table '{full}' ({TABLES[full]['classification']})")
    for full in used:
        for col in TABLES[full].get("pii_columns", []):
            if re.search(rf"\b{col}\b", sql, re.I):
                raise PermissionDenied(f"column '{full}.{col}' is PII and is never exposed through MCP")
        if TABLES[full].get("pii_columns") and re.search(r"select\s+(\w+\.)?\*|,\s*(\w+\.)?\*", sql, re.I):
            raise PermissionDenied(f"SELECT * on '{full}' would include PII columns; name the columns you need")
    return sorted(used)


def compile_metric(role, metric, group_by=None, month=None):
    m = CATALOG["metrics"].get(metric)
    if m is None:
        raise PermissionDenied(f"'{metric}' is not a governed metric; read catalog://metrics")
    if metric not in role_policy(role)["metrics"]:
        raise PermissionDenied(f"role '{role}' may not query metric '{metric}'")
    dims = CATALOG["dimensions"]
    group_by = [g for g in (group_by or []) if g]
    for g in group_by:
        if g not in dims:
            raise PermissionDenied(f"unknown dimension '{g}'; allowed: {', '.join(dims)}")
    src = m["source"]
    tcol = CATALOG["time_column"][src]
    gsql = {g: dims[g]["sql"].replace("g.day", tcol) for g in group_by}
    where = [next(x["sql"] for x in CATALOG["guardrails"] if x["id"] == gid) for gid in m["guardrails"]]
    if m.get("filter"): where.append(m["filter"])
    if month:
        if not re.fullmatch(r"\d{4}-\d{2}", month):
            raise PermissionDenied("month must look like 2026-10")
        where.append(f"strftime({tcol}, '%Y-%m') = '{month}'")
    sel = [f"{s} AS {g}" for g, s in gsql.items()] + [f"{m['sql']} AS {metric}"]
    sql = f"SELECT {', '.join(sel)}\nFROM {CATALOG['sources'][src]}\nWHERE {' AND '.join(where)}"
    if group_by:
        sql += f"\nGROUP BY {', '.join(gsql.values())}\nORDER BY {metric}"
    return m, sql


def rows_of(cur, limit):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, [v if isinstance(v, (int, float, str)) or v is None else str(v) for v in r])) for r in cur.fetchmany(limit)]
