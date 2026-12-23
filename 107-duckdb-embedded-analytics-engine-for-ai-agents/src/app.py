"""Interactive FastAPI Embedded DuckDB Agent Analytics Workbench on port 8609.
Ironbark Cold-Chain Logistics — 2M-row Hive-partitioned Parquet lake (100% local CPU)."""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from embedded_duckdb_agent import EmbeddedDuckDBAgent
from benchmark import QUERIES, SQLITE_PATH, RESULTS_JSON

app = FastAPI(title="Embedded DuckDB Agent Analytics Workbench", version="1.0.0")
AGENT = EmbeddedDuckDBAgent(memory_limit="512MB", threads=4, lock_external_access=True)
HTML_PATH = Path(__file__).resolve().parent / "workbench.html"


class SqlRequest(BaseModel):
    sql: str
    include_explain: bool = True


@app.get("/api/benchmark")
def get_benchmark() -> dict[str, Any]:
    if RESULTS_JSON.exists():
        return json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    return {"error": "benchmark_results.json not found"}


@app.get("/api/pruning")
def get_pruning(
    year: int | None = Query(default=2026),
    region: str | None = Query(default="midwest"),
    start_date: str | None = Query(default="2026-11-01"),
    end_date: str | None = Query(default="2026-11-15"),
) -> dict[str, Any]:
    y = None if (year is None or year == 0) else year
    r = None if (not region or region == "all") else region
    sd = start_date if start_date else None
    ed = end_date if end_date else None
    return AGENT.inspect_pruning(year=y, region=r, start_date=sd, end_date=ed)


@app.get("/api/race/{qid}")
def run_live_race(qid: str) -> dict[str, Any]:
    q = next((x for x in QUERIES if x["id"] == qid), None)
    if not q:
        return {"error": f"Unknown query {qid}"}
    t0 = time.perf_counter()
    d_rows = AGENT.con.execute(q["duckdb"]).fetchall()
    d_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    scon = sqlite3.connect(f"file:{SQLITE_PATH}?mode=ro", uri=True)
    t1 = time.perf_counter()
    s_rows = scon.execute(q["sqlite"]).fetchall()
    s_ms = round((time.perf_counter() - t1) * 1000.0, 2)
    scon.close()

    return {
        "id": qid,
        "name": q["name"],
        "duckdb_ms": d_ms,
        "sqlite_ms": s_ms,
        "speedup_x": round(s_ms / max(d_ms, 0.01), 2),
        "rows": len(d_rows),
        "parity": len(d_rows) == len(s_rows),
    }


@app.post("/api/sql")
def execute_agent_sql(req: SqlRequest) -> dict[str, Any]:
    v = AGENT.run_agent_sql(req.sql, max_limit=50, include_explain=req.include_explain)
    return {
        "allowed": v.allowed,
        "layer": v.layer,
        "reason": v.reason,
        "elapsed_ms": v.elapsed_ms,
        "row_count": v.row_count,
        "columns": v.columns,
        "rows": v.rows[:15],
        "explain_plan": v.explain_plan,
    }


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(HTML_PATH.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8609, log_level="warning")
