"""FastAPI Agent Data Branching & Merge Diff Workbench (Port 8599).

Fictional Enterprise: Cairnstone Clearing & Treasury (250,000 rows).
Run: uvicorn app:app --host 127.0.0.1 --port 8599
"""
from __future__ import annotations

import json
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from branch_engine import CoWBranchStore

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BASE_DB = DATA_DIR / "cairnstone_main.db"
STORE_DIR = DATA_DIR / "workbench_store"
BENCH_JSON = DATA_DIR / "benchmark_results.json"
HTML_FILE = Path(__file__).resolve().parent / "workbench.html"

app = FastAPI(title="Cairnstone Agent Data Branching Workbench", version="1.0.0")


def get_store() -> CoWBranchStore:
    return CoWBranchStore(STORE_DIR, BASE_DB)


def load_bench() -> dict:
    return json.loads(BENCH_JSON.read_text(encoding="utf-8"))


@app.get("/api/overview")
def api_overview():
    store = get_store()
    bench = load_bench()
    return {
        "enterprise": bench["enterprise"],
        "dataset": bench["dataset"],
        "exp1_50": bench["exp1_scaling"]["at_50_branches"],
        "exp2": bench["exp2_isolation"],
        "exp3": bench["exp3_merge_gate"],
        "branches": store.list_branches(),
        "commits": store.list_commits(),
    }


@app.get("/api/branch/{branch_name}")
def api_branch_detail(branch_name: str):
    store = get_store()
    try:
        info = store.get_branch(branch_name)
    except KeyError:
        raise HTTPException(status_code=404, detail="Branch not found")
    diff = store.diff_branch(branch_name)
    inv = store.check_invariants(branch_name)
    conflicts = []
    if info["status"] == "conflict":
        ov_map = store._load_overlay_map(branch_name)
        main_since = store._main_deltas_since(info["base_commit_id"])
        for entry in ov_map.values():
            tbl, pk = entry["table_name"], entry["pk_val"]
            for col, ch in entry["changed_cols"].items():
                key = (tbl, pk, col)
                if key in main_since and main_since[key] != ch["new"]:
                    conflicts.append({
                        "table": tbl, "pk": pk, "column": col,
                        "base_val": ch["old"], "main_val": main_since[key], "branch_val": ch["new"],
                    })
    return {"branch": info, "diff": diff, "invariants": inv, "conflicts": conflicts}


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(HTML_FILE.read_text(encoding="utf-8"))
