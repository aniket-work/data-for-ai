"""Legacy Two-Copy ETL + Separate Serving Cache benchmark (baseline)."""
from __future__ import annotations
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow.parquet as pq
from deltalake import DeltaTable

ROOT = Path(__file__).resolve().parent.parent
LAKEHOUSE = ROOT / "lakehouse"
DELTA_DIR = LAKEHOUSE / "delta"
REPORTS_DIR = ROOT / "reports"

# Deterministic 120-request agent workload during the 6:15 PM heat-wave spike
def build_workload() -> list[dict]:
    requests = []
    reg_prefixes = ["NORTH", "HARBOR", "SOUTH", "WEST"]
    hot_targets = [
        ("SUB-HARBOR-04", 3.5),
        ("SUB-HARBOR-04", 4.0),
        ("SUB-HARBOR-04", 3.0),
        ("SUB-HARBOR-04", 4.5),
    ]
    for i in range(120):
        if i < 24:
            sub_id, mwh = hot_targets[i % len(hot_targets)]
        elif i < 48:
            idx = (i % 8) + 5  # 5..12
            sub_id = f"SUB-{reg_prefixes[(idx - 1) % 4]}-{idx:02d}"
            mwh = 4.0
        else:
            idx = (i % 48) + 13  # 13..60
            sub_id = f"SUB-{reg_prefixes[(idx - 1) % 4]}-{idx:02d}"
            mwh = 2.5
        requests.append(
            {
                "order_id": f"ORD-{i + 1:04d}",
                "agent_id": f"dispatch-agent-{(i % 24) + 1:02d}",
                "substation_id": sub_id,
                "requested_mwh": mwh,
            }
        )
    return requests


def run_two_copy_benchmark() -> dict:
    t0 = time.perf_counter()
    dt = DeltaTable(str(DELTA_DIR / "substations"))
    rows = dt.to_pyarrow_table().to_pylist()

    # Copy #1: Operational OLTP database (SQLite)
    oltp_path = LAKEHOUSE / "legacy_oltp.db"
    if oltp_path.exists():
        oltp_path.unlink()
    conn = sqlite3.connect(str(oltp_path), check_same_thread=False)
    conn.execute(
        """CREATE TABLE substations (
            substation_id TEXT PRIMARY KEY,
            region TEXT,
            max_capacity_mwh REAL,
            available_mwh REAL,
            reserved_mwh REAL,
            tariff_usd_per_mwh REAL,
            operator_email TEXT
        )"""
    )
    conn.executemany(
        "INSERT INTO substations VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (
                r["substation_id"],
                r["region"],
                r["max_capacity_mwh"],
                r["available_mwh"],
                r["reserved_mwh"],
                r["tariff_usd_per_mwh"],
                r["operator_email"],
            )
            for r in rows
        ],
    )
    conn.commit()

    # Copy #2: Batch-synced analytical lakehouse snapshot + separate serving cache
    # (Refreshed every 15 minutes — currently 14 minutes stale during the 6:15 PM spike)
    t_etl0 = time.perf_counter()
    olap_copy_dir = LAKEHOUSE / "legacy_olap_copy"
    olap_copy_dir.mkdir(parents=True, exist_ok=True)
    pq.write_table(dt.to_pyarrow_table(), olap_copy_dir / "substations_batch.parquet")
    serving_cache = {r["substation_id"]: dict(r) for r in rows}  # Stale snapshot + unmasked email (governance drift!)
    etl_sync_ms = round((time.perf_counter() - t_etl0) * 1000, 2)

    workload = build_workload()
    db_lock = threading.Lock()
    double_bookings = 0
    overcommitted_mwh = 0.0
    penalty_usd = 0.0
    harbor04_overbook_orders = 0
    governance_drift_leaks = 0
    approved_orders = 0
    latencies_ms: list[float] = []

    # True remaining capacity tracked in OLTP
    true_avail = {r["substation_id"]: float(r["available_mwh"]) for r in rows}
    tariffs = {r["substation_id"]: float(r["tariff_usd_per_mwh"]) for r in rows}

    def handle_agent_request(req: dict) -> None:
        nonlocal double_bookings, overcommitted_mwh, penalty_usd, harbor04_overbook_orders
        nonlocal governance_drift_leaks, approved_orders
        req_t0 = time.perf_counter()

        # Agent queries the separate serving cache (stale by 14-min ETL lag, and missing PII mask)
        cached = serving_cache.get(req["substation_id"])
        if cached is None:
            return
        if "@mariner-harbor.example.com" in cached["operator_email"]:
            with db_lock:
                governance_drift_leaks += 1

        # Because the serving cache is stale, it still reports pre-spike headroom!
        if cached["available_mwh"] >= req["requested_mwh"]:
            with db_lock:
                cur_real = true_avail[req["substation_id"]]
                if cur_real < req["requested_mwh"]:
                    # Double-booking! Real battery bank is already depleted!
                    double_bookings += 1
                    deficit = round(req["requested_mwh"] - max(0.0, cur_real), 2)
                    overcommitted_mwh += deficit
                    # Emergency spot-tariff penalty is 2.5x base peak tariff
                    penalty_usd += round(deficit * tariffs[req["substation_id"]] * 2.5, 2)
                    if req["substation_id"] == "SUB-HARBOR-04":
                        harbor04_overbook_orders += 1
                true_avail[req["substation_id"]] = cur_real - req["requested_mwh"]
                conn.execute(
                    "UPDATE substations SET available_mwh = ?, reserved_mwh = reserved_mwh + ? WHERE substation_id = ?",
                    (true_avail[req["substation_id"]], req["requested_mwh"], req["substation_id"]),
                )
                conn.commit()
                approved_orders += 1
        latencies_ms.append((time.perf_counter() - req_t0) * 1000)

    with ThreadPoolExecutor(max_workers=24) as pool:
        list(pool.map(handle_agent_request, workload))

    # Measure analytical query on stale Parquet copy (shows wrong headroom vs OLTP)
    t_olap0 = time.perf_counter()
    con = duckdb.connect()
    stale_harbor04 = con.execute(
        f"SELECT available_mwh FROM read_parquet('{olap_copy_dir}/substations_batch.parquet') "
        "WHERE substation_id = 'SUB-HARBOR-04'"
    ).fetchone()[0]
    con.close()
    olap_ms = round((time.perf_counter() - t_olap0) * 1000, 2)

    conn.close()
    latencies_ms.sort()
    p50 = round(latencies_ms[len(latencies_ms) // 2], 2)
    p95 = round(latencies_ms[int(len(latencies_ms) * 0.95)], 2)

    result = {
        "architecture": "Legacy Two-Copy ETL + Separate Serving Cache",
        "storage_copies": 2,
        "etl_batch_lag_minutes": 14,
        "etl_copy_ms": etl_sync_ms,
        "total_requests": len(workload),
        "approved_orders": approved_orders,
        "double_bookings": double_bookings,
        "harbor04_overbook_orders": harbor04_overbook_orders,
        "overcommitted_mwh": round(overcommitted_mwh, 2),
        "tariff_penalty_usd": round(penalty_usd, 2),
        "governance_drift_unmasked_reads": governance_drift_leaks,
        "stale_olap_harbor04_mwh": stale_harbor04,
        "true_oltp_harbor04_mwh": round(true_avail["SUB-HARBOR-04"], 2),
        "tx_p50_ms": p50,
        "tx_p95_ms": p95,
        "olap_query_ms": olap_ms,
        "total_benchmark_ms": round((time.perf_counter() - t0) * 1000, 2),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    (REPORTS_DIR / "02_two_copy_etl.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
