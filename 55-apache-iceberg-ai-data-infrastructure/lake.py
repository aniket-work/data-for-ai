"""Shared helpers for Lesson 55: one Apache Iceberg table, read by three engines.

Fictional company: Pellbrook Cold Chain, a pharmaceutical cold-chain carrier. Every row is synthetic.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc

REST_URI = os.environ.get("ICEBERG_REST_URI", "http://127.0.0.1:18551")
TRINO_HOST = os.environ.get("TRINO_HOST", "127.0.0.1")
TRINO_PORT = int(os.environ.get("TRINO_PORT", "18552"))
NAMESPACE = "cold_chain"
TABLE = f"{NAMESPACE}.shipment_legs"
RUNS_TABLE = f"{NAMESPACE}.model_runs"
FEATURES = ["transit_hours", "ambient_max_c", "door_open_events", "reefer_age_years", "logger_temp_p95_c"]
LABEL = "lot_rejected"
TAGS = {"S1": "s1_train_baseline", "S2": "s2_schema_evolved", "S3": "s3_bad_batch"}
REGIONS = ["Atlantic", "Ontario", "Prairies", "Quebec"]
HERE = os.path.dirname(os.path.abspath(__file__))
RUNS_DIR = os.path.join(HERE, "runs")


def catalog():
    from pyiceberg.catalog import load_catalog
    return load_catalog("lake", type="rest", uri=REST_URI)


def snapshot_ids(tbl) -> dict:
    """S1..S3 come from real Iceberg tags; S4 is whatever main points at after the rollback."""
    refs = tbl.metadata.refs
    out = {k: refs[t].snapshot_id for k, t in TAGS.items() if t in refs}
    out["S4"] = tbl.metadata.current_snapshot_id
    return out


def schema_for_snapshot(tbl, sid):
    snap = tbl.snapshot_by_id(sid)
    sch = next(s for s in tbl.metadata.schemas if s.schema_id == snap.schema_id)
    return sch


def read_snapshot(tbl, sid, row_filter=None, columns=None) -> pa.Table:
    sch = schema_for_snapshot(tbl, sid)
    names = [f.name for f in sch.fields]
    cols = tuple(columns) if columns else tuple(names)
    kw = {"snapshot_id": sid, "selected_fields": cols}
    if row_filter is not None:
        kw["row_filter"] = row_filter
    t = tbl.scan(**kw).to_arrow()
    return t.sort_by([("leg_id", "ascending")]) if "leg_id" in t.column_names else t


def data_sha256(t: pa.Table) -> str:
    """Content hash of the training rows (sorted by leg_id), used for model lineage."""
    t = t.sort_by([("leg_id", "ascending")])
    h = hashlib.sha256()
    for name in t.column_names:
        h.update(name.encode())
        h.update(json.dumps(t.column(name).to_pylist(), default=str).encode())
    return h.hexdigest()


def split(t: pa.Table):
    leg = np.asarray(t["leg_id"].to_pylist())
    hold = (leg % 5) == 0
    return t.filter(pa.array(~hold)), t.filter(pa.array(hold))


def xy(t: pa.Table):
    X = np.column_stack([np.asarray(t[c].to_pylist(), dtype=float) for c in FEATURES])
    y = np.asarray(t[LABEL].to_pylist(), dtype=int)
    return X, y


def train(t: pa.Table):
    from sklearn.ensemble import RandomForestClassifier
    tr, _ = split(t)
    X, y = xy(tr)
    m = RandomForestClassifier(n_estimators=200, max_depth=8, random_state=55, n_jobs=1)
    m.fit(X, y)
    return m


def metrics(model, t: pa.Table) -> dict:
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
    if t.num_rows == 0:
        return {"rows": 0}
    X, y = xy(t)
    p = model.predict(X)
    r4 = lambda v: float(round(v, 4))
    return {
        "rows": int(t.num_rows),
        "accuracy": r4(accuracy_score(y, p)),
        "precision": r4(precision_score(y, p, zero_division=0)),
        "recall": r4(recall_score(y, p, zero_division=0)),
        "f1": r4(f1_score(y, p, zero_division=0)),
        "predicted_rejects": int(p.sum()),
        "actual_rejects": int(y.sum()),
    }


def save_model(model, path):
    import pickle
    with open(path, "wb") as f:
        pickle.dump(model, f)


def load_model(path):
    import pickle
    with open(path, "rb") as f:
        return pickle.load(f)


def half_up(v, nd):
    if v is None:
        return None
    q = Decimal(1).scaleb(-nd)
    return float(Decimal(repr(float(v))).quantize(q, rounding=ROUND_HALF_UP))


GOLD_SQL = """SELECT region,
       count(*) AS legs,
       sum(CASE WHEN lot_rejected THEN 1 ELSE 0 END) AS rejected,
       round(avg(logger_temp_p95_c), 3) AS avg_p95_c,
       round(sum(transit_hours), 2) AS transit_hours
FROM {src}
GROUP BY region
ORDER BY region"""


def canon(rows) -> list:
    return [[str(r[0]), int(r[1]), int(r[2]), half_up(r[3], 3), half_up(r[4], 2)] for r in rows]


def engine_pyiceberg(sid):
    t0 = time.perf_counter()
    tbl = catalog().load_table(TABLE)
    t = tbl.scan(snapshot_id=sid, selected_fields=("region", "lot_rejected", "logger_temp_p95_c", "transit_hours")).to_arrow()
    t = t.append_column("rej", pc.cast(t["lot_rejected"], pa.int64()))
    g = t.group_by("region").aggregate([("region", "count"), ("rej", "sum"), ("logger_temp_p95_c", "mean"), ("transit_hours", "sum")])
    rows = sorted(zip(g["region"].to_pylist(), g["region_count"].to_pylist(), g["rej_sum"].to_pylist(),
                      g["logger_temp_p95_c_mean"].to_pylist(), g["transit_hours_sum"].to_pylist()))
    code = (f"tbl = catalog.load_table('{TABLE}')\n"
            f"t = tbl.scan(snapshot_id={sid}).to_arrow()\n"
            "t.group_by('region').aggregate([... count, sum, mean, sum ...])")
    return {"engine": "PyIceberg + PyArrow", "role": "Python ML pipeline", "code": code,
            "rows": canon(rows), "ms": round((time.perf_counter() - t0) * 1000)}


_duck = None


def duck():
    global _duck
    if _duck is None:
        import duckdb
        con = duckdb.connect()
        con.sql("LOAD iceberg;")
        con.sql(f"ATTACH 'warehouse' AS lake (TYPE iceberg, ENDPOINT '{REST_URI}', AUTHORIZATION_TYPE 'none')")
        _duck = con
    return _duck


def engine_duckdb(sid):
    t0 = time.perf_counter()
    sql = GOLD_SQL.format(src=f"lake.{TABLE} AT (VERSION => {sid})")
    rows = duck().sql(sql).fetchall()
    return {"engine": "DuckDB (iceberg extension)", "role": "Analyst laptop SQL", "code": sql,
            "rows": canon(rows), "ms": round((time.perf_counter() - t0) * 1000)}


def trino_conn():
    import trino
    return trino.dbapi.connect(host=TRINO_HOST, port=TRINO_PORT, user="lesson55", catalog="lake", schema=NAMESPACE)


def trino_query(sql):
    cur = trino_conn().cursor()
    cur.execute(sql)
    return cur.fetchall()


def engine_trino(sid):
    t0 = time.perf_counter()
    sql = GOLD_SQL.format(src=f"lake.{TABLE} FOR VERSION AS OF {sid}")
    rows = trino_query(sql)
    return {"engine": "Trino (Iceberg connector)", "role": "Distributed SQL for BI and agents", "code": sql,
            "rows": canon(rows), "ms": round((time.perf_counter() - t0) * 1000)}


def run_engines(sid) -> dict:
    res = [engine_pyiceberg(sid), engine_duckdb(sid), engine_trino(sid)]
    base = json.dumps(res[0]["rows"])
    for r in res:
        r["sha256"] = hashlib.sha256(json.dumps(r["rows"]).encode()).hexdigest()[:16]
    return {"snapshot_id": sid, "engines": res, "identical": all(json.dumps(r["rows"]) == base for r in res)}


# ---------------------------------------------------------------- snapshot view + pruning
PRUNE_QUERIES = {
    "quebec_september": {
        "label": "Quebec legs shipped in September",
        "sql": "WHERE region = 'Quebec' AND ship_date BETWEEN DATE '2026-09-01' AND DATE '2026-09-30'",
    },
    "impossible_temps": {
        "label": "Logger p95 above 30 C (physically impossible in a 2-8 C reefer)",
        "sql": "WHERE logger_temp_p95_c > 30",
    },
}


def prune_filter(key):
    from pyiceberg.expressions import And, EqualTo, GreaterThan, GreaterThanOrEqual, LessThanOrEqual
    if key == "quebec_september":
        return And(EqualTo("region", "Quebec"), And(GreaterThanOrEqual("ship_date", "2026-09-01"),
                                                     LessThanOrEqual("ship_date", "2026-09-30")))
    return GreaterThan("logger_temp_p95_c", 30.0)


def prune(tbl, sid, key) -> dict:
    total = list(tbl.scan(snapshot_id=sid).plan_files())
    kept = list(tbl.scan(snapshot_id=sid, row_filter=prune_filter(key)).plan_files())
    rows = tbl.scan(snapshot_id=sid, row_filter=prune_filter(key), selected_fields=("leg_id",)).to_arrow().num_rows
    short = lambda p: p.split("/data/")[-1]
    return {"query": key, "label": PRUNE_QUERIES[key]["label"], "sql": PRUNE_QUERIES[key]["sql"],
            "files_total": len(total), "files_scanned": len(kept), "files_pruned": len(total) - len(kept),
            "bytes_total": sum(t.file.file_size_in_bytes for t in total),
            "bytes_scanned": sum(t.file.file_size_in_bytes for t in kept),
            "scanned_files": [short(t.file.file_path) for t in kept], "matching_rows": rows}


def snapshot_view(key, model=None) -> dict:
    tbl = catalog().load_table(TABLE)
    ids = snapshot_ids(tbl)
    sid = ids[key]
    snap = tbl.snapshot_by_id(sid)
    sch = schema_for_snapshot(tbl, sid)
    t = read_snapshot(tbl, sid)
    model = model or load_model(os.path.join(RUNS_DIR, "excursion-v1.pkl"))
    _, hold = split(t)
    months = sorted({d.strftime("%Y-%m") for d in t["ship_date"].to_pylist()})
    newest = months[-1]
    newest_t = t.filter(pc.equal(pc.strftime(t["ship_date"], format="%Y-%m"), newest))
    bad = t.filter(pc.greater(t["logger_temp_p95_c"], 30.0))
    by_fw = {}
    for fw in sorted(set(t["logger_firmware"].to_pylist())):
        sub = t.filter(pc.equal(t["logger_firmware"], fw))
        by_fw[fw] = {"rows": sub.num_rows, "avg_p95_c": half_up(pc.mean(sub["logger_temp_p95_c"]).as_py(), 2)}
    return {
        "key": key, "snapshot_id": sid, "tag": TAGS.get(key, "main (after rollback)"),
        "parent_id": snap.parent_snapshot_id, "operation": snap.summary.operation.value,
        "committed_at_ms": snap.timestamp_ms, "schema_id": snap.schema_id,
        "columns": [{"id": f.field_id, "name": f.name, "type": str(f.field_type)} for f in sch.fields],
        "rows": t.num_rows, "months": months, "data_files": len(list(tbl.scan(snapshot_id=sid).plan_files())),
        "summary": {k: v for k, v in snap.summary.additional_properties.items()},
        "is_current": sid == tbl.metadata.current_snapshot_id,
        "eval_holdout": metrics(model, hold), "eval_newest_month": {"month": newest, **metrics(model, newest_t)},
        "impossible_rows": bad.num_rows, "by_firmware": by_fw,
        "avg_p95_newest_month": half_up(pc.mean(newest_t["logger_temp_p95_c"]).as_py(), 2),
        "pruning": [prune(tbl, sid, k) for k in PRUNE_QUERIES],
    }
