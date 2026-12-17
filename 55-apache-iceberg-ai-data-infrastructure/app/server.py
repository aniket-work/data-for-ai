"""Lesson 55 console: a small FastAPI app over the live Iceberg table (no cached numbers on disk).

    ../venv/bin/python -m uvicorn app.server:app --port 18553
"""
from __future__ import annotations

import os
import sys
import threading

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import inspect_tree  # noqa: E402
import lake  # noqa: E402

app = FastAPI(title="Pellbrook Cold Chain, Iceberg console")
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
_cache: dict = {}
_lock = threading.Lock()


def cached(key, fn, fresh=False):
    with _lock:
        if fresh or key not in _cache:
            _cache[key] = fn()
        return _cache[key]


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


@app.get("/api/overview")
def overview():
    tbl = lake.catalog().load_table(lake.TABLE)
    ids = lake.snapshot_ids(tbl)
    return {"company": "Pellbrook Cold Chain", "table": lake.TABLE, "snapshots": {k: str(v) for k, v in ids.items()},
            "current": str(tbl.metadata.current_snapshot_id), "format_version": tbl.metadata.format_version,
            "features": lake.FEATURES}


@app.get("/api/tree/{key}")
def tree(key: str, fresh: int = 0):
    return JSONResponse(_str_ids(cached("tree" + key, lambda: inspect_tree.tree(key), bool(fresh))))


@app.get("/api/snapshot/{key}")
def snapshot(key: str, fresh: int = 0):
    return JSONResponse(_str_ids(cached("snap" + key, lambda: lake.snapshot_view(key), bool(fresh))))


@app.get("/api/engines/{key}")
def engines(key: str):
    tbl = lake.catalog().load_table(lake.TABLE)
    sid = lake.snapshot_ids(tbl)[key]
    return JSONResponse(_str_ids(lake.run_engines(sid)))


LINEAGE_SQL = """SELECT r.run_id, r.purpose, r.model_name, r.source_tag, r.source_snapshot_id,
       s.operation, r.train_rows, substr(r.data_sha256, 1, 16) AS data_sha256, r.accuracy, r.f1
FROM lake.cold_chain.model_runs r
JOIN lake.cold_chain."shipment_legs$snapshots" s ON r.source_snapshot_id = s.snapshot_id
ORDER BY r.run_id"""


@app.get("/api/lineage")
def lineage():
    rows = lake.trino_query(LINEAGE_SQL)
    cols = ["run_id", "purpose", "model_name", "source_tag", "source_snapshot_id", "operation", "train_rows",
            "data_sha256", "accuracy", "f1"]
    return JSONResponse(_str_ids({"engine": "Trino", "sql": LINEAGE_SQL, "rows": [dict(zip(cols, r)) for r in rows]}))


def _str_ids(o):
    """JavaScript cannot hold 64-bit snapshot ids as numbers, so send big ints as strings."""
    if isinstance(o, dict):
        return {k: _str_ids(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_str_ids(v) for v in o]
    if isinstance(o, int) and not isinstance(o, bool) and abs(o) > 2**53:
        return str(o)
    return o


app.mount("/static", StaticFiles(directory=STATIC), name="static")
