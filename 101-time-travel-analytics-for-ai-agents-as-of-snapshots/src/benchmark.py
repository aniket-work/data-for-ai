"""
3-Experiment Local CPU Benchmark for Lesson 101: Time-Travel Analytics for AI Agents.
"""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any

import numpy as np

from time_travel_lakehouse import TimeTravelLakehouse, build_lakehouse


def p95(vals: list[float]) -> float:
    return float(np.percentile(vals, 95))


def build_exp1_queries() -> list[dict[str, Any]]:
    """30 historical agent analytics queries across Q1, Q2, and Q3 board dates."""
    queries: list[dict[str, Any]] = []
    targets = [
        # (target_version, as_of_date, label)
        (1, "2026-01-31", "Jan Close"),
        (2, "2026-02-28", "Feb Close"),
        (3, "2026-03-31", "Q1 Board Close"),
        (5, "2026-04-30", "Apr Close"),
        (7, "2026-06-30", "Q2 Board Close"),
        (11, "2026-09-30", "Q3 Board Close"),
    ]
    lanes = ["Trans-Pacific", "Asia-Europe", "Trans-Atlantic", "Intra-Asia", "Latin-America"]
    qid = 1
    for ver, dt, label in targets:
        # 1. Total net revenue as of date
        queries.append({
            "id": f"Q{qid:02d}",
            "version": ver,
            "as_of_date": dt,
            "label": f"{label} — Total Net Revenue",
            "sql_base": "SELECT ROUND(SUM(net_revenue_usd), 2) AS val FROM freight_revenue_ledger",
            "sql_naive_date": f"SELECT ROUND(SUM(net_revenue_usd), 2) AS val FROM freight_revenue_ledger WHERE event_date <= '{dt}'",
        })
        qid += 1
        # 2. Total margin as of date
        queries.append({
            "id": f"Q{qid:02d}",
            "version": ver,
            "as_of_date": dt,
            "label": f"{label} — Total Gross Margin",
            "sql_base": "SELECT ROUND(SUM(margin_usd), 2) AS val FROM freight_revenue_ledger",
            "sql_naive_date": f"SELECT ROUND(SUM(margin_usd), 2) AS val FROM freight_revenue_ledger WHERE event_date <= '{dt}'",
        })
        qid += 1
        # 3-4. Two trade lane net revenues as of date
        for lane in [lanes[(ver - 1) % len(lanes)], lanes[ver % len(lanes)]]:
            queries.append({
                "id": f"Q{qid:02d}",
                "version": ver,
                "as_of_date": dt,
                "label": f"{label} — {lane} Revenue",
                "sql_base": f"SELECT ROUND(SUM(net_revenue_usd), 2) AS val FROM freight_revenue_ledger WHERE trade_lane = '{lane}'",
                "sql_naive_date": f"SELECT ROUND(SUM(net_revenue_usd), 2) AS val FROM freight_revenue_ledger WHERE trade_lane = '{lane}' AND event_date <= '{dt}'",
            })
            qid += 1
        # 5. EUR/JPY currency slice revenue
        queries.append({
            "id": f"Q{qid:02d}",
            "version": ver,
            "as_of_date": dt,
            "label": f"{label} — EUR+JPY FX Revenue",
            "sql_base": "SELECT ROUND(SUM(net_revenue_usd), 2) AS val FROM freight_revenue_ledger WHERE currency IN ('EUR', 'JPY')",
            "sql_naive_date": f"SELECT ROUND(SUM(net_revenue_usd), 2) AS val FROM freight_revenue_ledger WHERE currency IN ('EUR', 'JPY') AND event_date <= '{dt}'",
        })
        qid += 1
    assert len(queries) == 30
    return queries


def run_benchmark(root_dir: Path) -> dict[str, Any]:
    lh_dir = root_dir / "data" / "lakehouse"
    if not (lh_dir / "manifest.json").exists():
        build_lakehouse(lh_dir)
    lh = TimeTravelLakehouse(lh_dir)

    # Warm up DuckDB Parquet reader once
    lh.query_as_of_version("SELECT COUNT(*) FROM freight_revenue_ledger", 1)

    # ------------------------------------------------------------------
    # EXPERIMENT 1: 30 Historical Agent Analytics Queries
    # ------------------------------------------------------------------
    queries = build_exp1_queries()
    strategies = {
        "mutable_latest": {"exact": 0, "abs_err_usd": [], "pct_err": [], "lat_ms": []},
        "naive_where_date": {"exact": 0, "abs_err_usd": [], "pct_err": [], "lat_ms": []},
        "as_of_snapshot": {"exact": 0, "abs_err_usd": [], "pct_err": [], "lat_ms": []},
    }
    q1_board_example: dict[str, Any] = {}

    for q in queries:
        truth_rows, t_snap = lh.query_as_of_version(q["sql_base"], q["version"])
        truth_val = float(truth_rows[0]["val"])

        mut_rows, t_mut = lh.query_mutable(q["sql_base"])
        mut_val = float(mut_rows[0]["val"])

        naive_rows, t_naive = lh.query_mutable(q["sql_naive_date"])
        naive_val = float(naive_rows[0]["val"])

        # Re-query via timestamp resolution to include manifest lookup in AS OF timing
        snap_meta = lh.get_snapshot(q["version"])
        _, tt_rows, t_tt = lh.query_as_of_timestamp(q["sql_base"], snap_meta["committed_at"])
        tt_val = float(tt_rows[0]["val"])

        for name, val, lat in [
            ("mutable_latest", mut_val, t_mut),
            ("naive_where_date", naive_val, t_naive),
            ("as_of_snapshot", tt_val, t_tt),
        ]:
            err = abs(val - truth_val)
            pct = (err / truth_val * 100.0) if truth_val else 0.0
            if err < 0.01:
                strategies[name]["exact"] += 1
            strategies[name]["abs_err_usd"].append(round(err, 2))
            strategies[name]["pct_err"].append(round(pct, 4))
            strategies[name]["lat_ms"].append(round(lat, 2))

        if q["version"] == 3 and "Total Net Revenue" in q["label"]:
            q1_board_example = {
                "query": q["label"],
                "as_of_date": q["as_of_date"],
                "true_as_of_v3_usd": truth_val,
                "naive_where_date_usd": naive_val,
                "mutable_latest_usd": mut_val,
                "naive_silent_drift_usd": round(naive_val - truth_val, 2),
                "naive_silent_drift_pct": round((naive_val - truth_val) / truth_val * 100.0, 2),
            }

    exp1_summary = {}
    for name, s in strategies.items():
        exp1_summary[name] = {
            "exact_repro_count": s["exact"],
            "total_queries": len(queries),
            "exact_repro_pct": round(s["exact"] / len(queries) * 100.0, 1),
            "mean_abs_error_usd": round(statistics.mean(s["abs_err_usd"]), 2),
            "max_abs_error_usd": round(max(s["abs_err_usd"]), 2),
            "mean_pct_error": round(statistics.mean(s["pct_err"]), 2),
            "max_pct_error": round(max(s["pct_err"]), 2),
            "p50_latency_ms": round(statistics.median(s["lat_ms"]), 2),
            "p95_latency_ms": round(p95(s["lat_ms"]), 2),
        }

    # ------------------------------------------------------------------
    # EXPERIMENT 2: Multi-Step Agent Investigation Consistency (20 runs)
    # ------------------------------------------------------------------
    # Interleaved concurrent ETL commits during a 3-step agent investigation:
    # Step 1: Total Net Revenue
    # Step 2: Sum of Net Revenue grouped by Trade Lane
    # Step 3: Sum of Net Revenue grouped by Customer Tier
    concurrent_windows = [
        (3, 4, 5),
        (4, 5, 6),
        (5, 6, 7),
        (6, 7, 8),
        (8, 9, 10),
    ]
    unpinned_consistent = 0
    pinned_consistent = 0
    unpinned_drifts_usd: list[float] = []
    pinned_drifts_usd: list[float] = []
    pinned_latencies: list[float] = []

    for run_idx in range(20):
        v_s1, v_s2, v_s3 = concurrent_windows[run_idx % len(concurrent_windows)]

        # Unpinned agent: reads whatever latest version is active at each step
        r1, _ = lh.query_as_of_version("SELECT ROUND(SUM(net_revenue_usd), 2) AS total FROM freight_revenue_ledger", v_s1)
        r2, _ = lh.query_as_of_version("SELECT trade_lane, ROUND(SUM(net_revenue_usd), 2) AS total FROM freight_revenue_ledger GROUP BY 1", v_s2)
        r3, _ = lh.query_as_of_version("SELECT customer_tier, ROUND(SUM(net_revenue_usd), 2) AS total FROM freight_revenue_ledger GROUP BY 1", v_s3)

        t1 = float(r1[0]["total"])
        t2 = round(sum(float(x["total"]) for x in r2), 2)
        t3 = round(sum(float(x["total"]) for x in r3), 2)
        max_drift = max(abs(t1 - t2), abs(t2 - t3), abs(t1 - t3))
        unpinned_drifts_usd.append(round(max_drift, 2))
        if max_drift < 0.01:
            unpinned_consistent += 1

        # Pinned agent session: locks v_s1 at session start
        sess = lh.pin_session(v_s1)
        p1, l1 = sess.query("SELECT ROUND(SUM(net_revenue_usd), 2) AS total FROM freight_revenue_ledger")
        p2, l2 = sess.query("SELECT trade_lane, ROUND(SUM(net_revenue_usd), 2) AS total FROM freight_revenue_ledger GROUP BY 1")
        p3, l3 = sess.query("SELECT customer_tier, ROUND(SUM(net_revenue_usd), 2) AS total FROM freight_revenue_ledger GROUP BY 1")
        pinned_latencies.append(round(l1 + l2 + l3, 2))

        pt1 = float(p1[0]["total"])
        pt2 = round(sum(float(x["total"]) for x in p2), 2)
        pt3 = round(sum(float(x["total"]) for x in p3), 2)
        p_drift = max(abs(pt1 - pt2), abs(pt2 - pt3), abs(pt1 - pt3))
        pinned_drifts_usd.append(round(p_drift, 2))
        if p_drift < 0.01:
            pinned_consistent += 1

    exp2_summary = {
        "total_investigations": 20,
        "unpinned": {
            "consistent_count": unpinned_consistent,
            "consistency_pct": round(unpinned_consistent / 20 * 100.0, 1),
            "mean_step_drift_usd": round(statistics.mean(unpinned_drifts_usd), 2),
            "max_step_drift_usd": round(max(unpinned_drifts_usd), 2),
        },
        "snapshot_pinned": {
            "consistent_count": pinned_consistent,
            "consistency_pct": round(pinned_consistent / 20 * 100.0, 1),
            "mean_step_drift_usd": round(statistics.mean(pinned_drifts_usd), 2),
            "max_step_drift_usd": round(max(pinned_drifts_usd), 2),
            "p95_3step_total_ms": round(p95(pinned_latencies), 2),
        },
    }

    # ------------------------------------------------------------------
    # EXPERIMENT 3: Snapshot Diff & Zero-Copy Rollback Audit (v8 -> v9 -> v10)
    # ------------------------------------------------------------------
    diff_latencies = []
    diff_res = None
    for _ in range(5):
        diff_res = lh.diff_snapshots(8, 9, sample_limit=8)
        diff_latencies.append(diff_res["latency_ms"])

    diff_rollback = lh.diff_snapshots(8, 10, sample_limit=5)
    v8_snap = lh.get_snapshot(8)
    v9_snap = lh.get_snapshot(9)
    v10_snap = lh.get_snapshot(10)

    exp3_summary = {
        "v8_baseline_revenue_usd": v8_snap["total_net_revenue_usd"],
        "v9_corrupted_revenue_usd": v9_snap["total_net_revenue_usd"],
        "v10_rollback_revenue_usd": v10_snap["total_net_revenue_usd"],
        "v9_inflation_usd": round(v9_snap["total_net_revenue_usd"] - v8_snap["total_net_revenue_usd"], 2),
        "v9_margin_loss_usd": round(v9_snap["total_margin_usd"] - v8_snap["total_margin_usd"], 2),
        "detected_corrupted_rows": sum(x["row_count"] for x in diff_res["summary"]),
        "expected_corrupted_rows": 4100,
        "detection_recall_pct": round(sum(x["row_count"] for x in diff_res["summary"]) / 4100 * 100.0, 1),
        "diff_p50_ms": round(statistics.median(diff_latencies), 2),
        "diff_p95_ms": round(p95(diff_latencies), 2),
        "by_lane": diff_res["by_lane"],
        "rollback_residual_diff_rows": sum(x["row_count"] for x in diff_rollback["summary"]),
        "rollback_checksum_match": v8_snap["checksum"] == v10_snap["checksum"],
        "rollback_zero_copy": v10_snap["zero_copy_rollback_of"] == 8,
        "samples": diff_res["samples"][:5],
    }

    results = {
        "company": "Vespera Maritime Logistics",
        "table": "freight_revenue_ledger",
        "total_snapshots": len(lh.list_snapshots()),
        "max_rows": 120_000,
        "q1_board_example": q1_board_example,
        "exp1": exp1_summary,
        "exp2": exp2_summary,
        "exp3": exp3_summary,
        "snapshots": lh.list_snapshots(),
    }

    out_path = root_dir / "data" / "benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    res = run_benchmark(root)
    print("=== EXP 1: 30 HISTORICAL QUERIES ===")
    for k, v in res["exp1"].items():
        print(f"  {k:18s}: repro={v['exact_repro_pct']:5.1f}% ({v['exact_repro_count']}/30) | mean_err=${v['mean_abs_error_usd']:>13,.2f} ({v['mean_pct_error']:.2f}%) | p95={v['p95_latency_ms']:.2f} ms")
    print("  Q1 Board Close example:", res["q1_board_example"])
    print("\n=== EXP 2: 20 MULTI-STEP INVESTIGATIONS ===")
    print("  Unpinned       :", res["exp2"]["unpinned"])
    print("  Snapshot-Pinned:", res["exp2"]["snapshot_pinned"])
    print("\n=== EXP 3: SNAPSHOT DIFF & ROLLBACK ===")
    print(f"  v8 -> v9 inflation: +${res['exp3']['v9_inflation_usd']:,.2f} | margin drop: ${res['exp3']['v9_margin_loss_usd']:,.2f}")
    print(f"  Detected rows     : {res['exp3']['detected_corrupted_rows']}/4100 ({res['exp3']['detection_recall_pct']}%) in {res['exp3']['diff_p95_ms']} ms p95")
    print(f"  Rollback v10==v8  : checksum_match={res['exp3']['rollback_checksum_match']}, residual_diff={res['exp3']['rollback_residual_diff_rows']}, zero_copy={res['exp3']['rollback_zero_copy']}")
