"""Compile Apache Ossie metric definitions into SQL and run them where the data lives (no copies).

The Ossie model is the definition. engine_binding.yaml is this lesson's small binding: which engine serves each
source prefix and which time dimension each metric filters on.
"""
import os, re, sqlite3
import duckdb, yaml
from common import OSSIE_MODEL, FINANCE_DB, OMS_DB, ROOT

MODEL = yaml.safe_load(open(OSSIE_MODEL))
BINDING = yaml.safe_load(open(os.path.join(ROOT, "brain", "ossie", "engine_binding.yaml")))
DS = {d["name"]: d for d in MODEL["datasets"]}
METRICS = {m["name"]: m for m in MODEL["metrics"]}

def list_metrics():
    return [dict(name=m["name"], display_name=m.get("display_name"), description=" ".join(m["description"].split()),
                 expression=" ".join(m["expression"]["sql"].split()), group=(m.get("extended_metadata") or {}).get("group_labels", [""])[0])
            for m in MODEL["metrics"]]

def _field_sql(ds, field):
    for f in DS[ds]["fields"]:
        if f["name"] == field: return f["expression"]["sql"]
    raise KeyError(f"{ds}.{field} is not defined in the Ossie model")

def compile_metric(name, start=None, end=None, customer_id=None, group_by=None):
    m = METRICS[name]; expr = " ".join(m["expression"]["sql"].split())
    used = set(re.findall(r"\b([a-z_]+)\.([a-z_]+)\b", expr))
    dsets = {d for d, _ in used if d in DS}
    if len(dsets) != 1: raise ValueError("this lesson compiler supports single-dataset metrics only")
    ds = dsets.pop(); src = DS[ds]["source"]
    sql_expr = re.sub(r"\b" + ds + r"\.([a-z_]+)\b", lambda mm: _field_sql(ds, mm.group(1)), expr)
    tf = BINDING["metrics"][name]["time_field"].split(".")[1]; tcol = _field_sql(ds, tf)
    where, args = [], []
    if start: where.append(f"{tcol} BETWEEN ? AND ?"); args += [start, end]
    if customer_id: where.append(f"{_field_sql(ds, 'customer_id')} = ?"); args.append(customer_id)
    eng = BINDING["sources"][src.split(".")[0]]
    table = src.split(".", 1)[1] if eng["engine"] == "duckdb" else src.split(".")[-1]
    gb = _field_sql(ds, group_by) if group_by else None
    sql = (f"SELECT {gb + ' AS ' + group_by + ', ' if gb else ''}ROUND({sql_expr}, 2) AS {name} FROM {table}"
           + (" WHERE " + " AND ".join(where) if where else "") + (f" GROUP BY 1 ORDER BY 2 DESC" if gb else ""))
    return dict(metric=name, dataset=ds, source=src, engine=eng["engine"], system=eng["system"], time_field=f"{ds}.{tf}",
                ossie_expression=expr, sql=sql, args=args)

def run_metric(name, start=None, end=None, customer_id=None, group_by=None):
    c = compile_metric(name, start, end, customer_id, group_by)
    if c["engine"] == "duckdb":
        con = duckdb.connect(FINANCE_DB, read_only=True); rows = con.execute(c["sql"], c["args"]).fetchall(); con.close()
    else:
        con = sqlite3.connect(f"file:{OMS_DB}?mode=ro", uri=True); rows = con.execute(c["sql"], c["args"]).fetchall(); con.close()
    rows = [[float(v) if hasattr(v, "as_integer_ratio") or type(v).__name__ == "Decimal" else v for v in r] for r in rows]
    c["rows"] = rows; c["value"] = rows[0][-1] if rows and not group_by else None
    return c
