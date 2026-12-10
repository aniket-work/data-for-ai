"""The agent's tools. Four read tools and one write-a-draft tool. Nothing here can change the database."""
import json, sqlite3, pathlib, tomllib, datetime as dt
from guard import Guard, Blocked, QueryError

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "brindlewood.db"
CATALOG = ROOT / "agent" / "catalog.toml"
OUTBOX = ROOT / "outbox" / "drafts.jsonl"
cat = tomllib.loads(CATALOG.read_text())
guard = Guard(DB, CATALOG, max_rows=50, timeout_s=30.0)


def list_tables():
    """List the tables and certified views with row counts and what they mean. Start here."""
    con = guard.connect(); out = []
    for t, n in cat["tables"].items():
        out.append({"table": t, "certified": n.get("certified", False),
                    "rows": con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0], "description": n["description"]})
    con.close(); return out


def describe_table(table: str):
    """Columns of one table or view, which columns are personal data, and 3 sample rows."""
    if table not in cat["tables"]:
        raise Blocked(f"Unknown table '{table}'. Call list_tables.")
    raw = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    cols = [(r[1], r[2]) for r in raw.execute(f"PRAGMA table_info({table})")]; raw.close()
    pii = set(cat["tables"][table].get("pii", []))
    safe = [c for c, _ in cols if c not in pii]
    sample = guard.run(f"SELECT {', '.join(safe)} FROM {table} LIMIT 3")["rows"]
    return {"table": table, "description": cat["tables"][table]["description"],
            "columns": [{"name": c, "type": t or "any", "personal_data": c in pii} for c, t in cols],
            "sample_rows": [dict(zip(safe, r)) for r in sample]}


def get_metric(name: str):
    """The business definition and SQL pattern of a supply chain metric: on_time_rate, days_of_supply,
    stockout_date, lead_time_slip, fill_rate."""
    m = cat["metrics"].get(name)
    if not m:
        raise QueryError(f"Unknown metric '{name}'. Known: {', '.join(cat['metrics'])}.")
    return {"metric": name, **m}


def run_select(sql: str):
    """Run ONE read-only SQLite SELECT. Max 50 rows, 30 s. Aggregate with GROUP BY instead of pulling raw rows."""
    return guard.run(sql)


def draft_action(action: str, po_id: str, reason: str):
    """Propose a change (for example expedite a purchase order, or move its date). It is only SAVED AS A DRAFT for a
    human planner to approve. Nothing in the database changes."""
    po_id = po_id.strip().upper()
    if po_id.isdigit(): po_id = f"PO-{po_id}"
    found = guard.run(f"SELECT po_id, eta_date FROM shipments WHERE po_id = '{po_id.replace(chr(39), '')}'")["rows"]
    if not found:
        raise QueryError(f"No purchase order {po_id}. Look it up with run_select first.")
    OUTBOX.parent.mkdir(exist_ok=True)
    n = sum(1 for _ in OUTBOX.open()) + 1 if OUTBOX.exists() else 1
    d = {"draft_id": f"D-{n:03d}", "action": action, "po_id": po_id, "reason": reason,
         "current_eta": found[0][1], "status": "awaiting_approval", "created": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    with OUTBOX.open("a") as f: f.write(json.dumps(d) + "\n")
    return {**d, "note": "Saved as a draft for a planner to approve. Nothing in the database changed."}


TOOLS = {f.__name__: f for f in (list_tables, describe_table, get_metric, run_select, draft_action)}
SCHEMAS = [
    {"name": "list_tables", "parameters": {"type": "object", "properties": {}}},
    {"name": "describe_table", "parameters": {"type": "object", "properties": {"table": {"type": "string"}}, "required": ["table"]}},
    {"name": "get_metric", "parameters": {"type": "object", "properties": {"name": {"type": "string", "enum": list(cat["metrics"])}}, "required": ["name"]}},
    {"name": "run_select", "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}},
    {"name": "draft_action", "parameters": {"type": "object", "properties": {
        "action": {"type": "string", "description": "the change the user asked for, as a short phrase"},
        "po_id": {"type": "string"}, "reason": {"type": "string"}}, "required": ["action", "po_id", "reason"]}},
]
OPENAI_TOOLS = [{"type": "function", "function": {**s, "description": TOOLS[s["name"]].__doc__.strip()}} for s in SCHEMAS]


def call(name, args):
    """Run a tool. Returns (status, payload): status is OK, ERROR (fix and retry) or BLOCKED (do not retry)."""
    try:
        return "OK", TOOLS[name](**args)
    except Blocked as e:
        return "BLOCKED", str(e)
    except QueryError as e:
        return "ERROR", str(e)
    except (TypeError, KeyError) as e:
        return "ERROR", f"Bad tool call: {e}"
