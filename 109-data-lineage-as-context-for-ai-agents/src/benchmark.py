"""
Lesson 109 — 3-Experiment Local CPU Benchmark
Runs:
  Exp 1: Root-Cause Accuracy, False-Blame Rate & Candidate Search Space Pruned (30 Metric Discrepancies)
  Exp 2: Lineage Subgraph Context Compression (Token Reduction % & p50/p95 Trace Latency ms)
  Exp 3: Precision Forward Blast-Radius Impact Analysis (Table-Level vs Column-Level Forward Lineage)
Saves outputs to data/benchmark_results.json
"""
from __future__ import annotations

import json
import random
import statistics
import time
from pathlib import Path

from lineage_context_engine import (
    LineageContextEngine,
    build_30_incidents,
    diagnose_column_lineage,
    diagnose_schema_only,
    diagnose_table_lineage,
    estimate_tokens,
    run_live_duckdb_demo,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def run_all() -> dict:
    engine = LineageContextEngine()
    stats = engine.stats()
    incidents = build_30_incidents(engine)
    duckdb_demo = run_live_duckdb_demo()

    # ---------------- EXP 1: 30 Metric Discrepancies ----------------
    rng1 = random.Random(2026109)
    rng2 = random.Random(2026109)

    exp1_rows = []
    agg = {
        "schema_only": {"correct": 0, "cands": [], "pruned": []},
        "table_lineage": {"correct": 0, "cands": [], "pruned": []},
        "column_lineage": {"correct": 0, "cands": [], "pruned": []},
    }
    by_class = {}

    for inc in incidents:
        r_s = diagnose_schema_only(engine, inc, rng1)
        r_t = diagnose_table_lineage(engine, inc, rng2)
        r_c = diagnose_column_lineage(engine, inc)

        for key, res in [("schema_only", r_s), ("table_lineage", r_t), ("column_lineage", r_c)]:
            if res["exact_match"]:
                agg[key]["correct"] += 1
            agg[key]["cands"].append(res["candidates_searched"])
            agg[key]["pruned"].append(res["pruned_pct"])

        bc = inc.bug_class
        by_class.setdefault(bc, {"total": 0, "schema_only": 0, "table_lineage": 0, "column_lineage": 0})
        by_class[bc]["total"] += 1
        by_class[bc]["schema_only"] += int(r_s["exact_match"])
        by_class[bc]["table_lineage"] += int(r_t["exact_match"])
        by_class[bc]["column_lineage"] += int(r_c["exact_match"])

        exp1_rows.append({
            "incident_id": inc.incident_id,
            "bug_class": inc.bug_class,
            "kpi": inc.affected_kpi,
            "root_column": inc.root_column,
            "schema_only_ok": r_s["exact_match"],
            "table_lineage_ok": r_t["exact_match"],
            "column_lineage_ok": r_c["exact_match"],
            "col_cands": r_c["candidates_searched"],
            "tbl_cands": r_t["candidates_searched"],
        })

    n = len(incidents)
    exp1_summary = {}
    for key, label in [
        ("schema_only", "Metric + Schema Only"),
        ("table_lineage", "Table-Level Lineage"),
        ("column_lineage", "Column-Level Lineage + SQL AST"),
    ]:
        acc = round(agg[key]["correct"] / n * 100.0, 1)
        exp1_summary[key] = {
            "label": label,
            "correct": agg[key]["correct"],
            "total": n,
            "accuracy_pct": acc,
            "false_blame_pct": round(100.0 - acc, 1),
            "avg_candidates": round(statistics.mean(agg[key]["cands"]), 1),
            "avg_pruned_pct": round(statistics.mean(agg[key]["pruned"]), 1),
        }

    # ---------------- EXP 2: Context Compression & Latency ----------------
    full_ctx = engine.build_full_codebase_context()
    full_tokens = estimate_tokens(full_ctx)

    tbl_tokens_list = []
    col_tokens_list = []
    latencies_ms = []

    for inc in incidents:
        t_ctx = engine.build_table_lineage_context(inc.affected_kpi)
        c_ctx = engine.build_column_lineage_context(inc.affected_kpi)
        tbl_tokens_list.append(estimate_tokens(t_ctx))
        col_tokens_list.append(estimate_tokens(c_ctx))

    # Measure trace latency across 150 iterations (5x all 30 incidents) for stable p50/p95
    for _ in range(5):
        for inc in incidents:
            t0 = time.perf_counter()
            _ = engine.build_column_lineage_context(inc.affected_kpi)
            _ = diagnose_column_lineage(engine, inc)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    latencies_ms.sort()
    p50_ms = round(latencies_ms[int(0.50 * len(latencies_ms))], 3)
    p95_ms = round(latencies_ms[int(0.95 * len(latencies_ms))], 3)
    avg_tbl_tokens = round(statistics.mean(tbl_tokens_list), 1)
    avg_col_tokens = round(statistics.mean(col_tokens_list), 1)
    tbl_reduction_pct = round((1.0 - avg_tbl_tokens / full_tokens) * 100.0, 1)
    col_reduction_pct = round((1.0 - avg_col_tokens / full_tokens) * 100.0, 1)

    exp2_summary = {
        "full_codebase_tokens": full_tokens,
        "table_lineage_avg_tokens": avg_tbl_tokens,
        "table_lineage_reduction_pct": tbl_reduction_pct,
        "column_lineage_avg_tokens": avg_col_tokens,
        "column_lineage_reduction_pct": col_reduction_pct,
        "p50_trace_latency_ms": p50_ms,
        "p95_trace_latency_ms": p95_ms,
        "timed_runs": len(latencies_ms),
    }

    # ---------------- EXP 3: Precision Forward Blast-Radius Impact ----------------
    # Across all 30 incident root columns, compare Table-Level forward alerts vs Column-Level forward alerts
    # Ground truth = exact column-level impacted KPIs (since only KPIs depending on the changed column can drift)
    tbl_tp = tbl_fp = tbl_fn = 0
    col_tp = col_fp = col_fn = 0
    total_tbl_alerts = 0
    total_col_alerts = 0
    exp3_samples = []

    for inc in incidents:
        true_kpis = engine.forward_column_impacted_kpis(inc.root_column)
        tbl_pred = engine.forward_table_impacted_kpis(inc.root_column)
        col_pred = engine.forward_column_impacted_kpis(inc.root_column)

        total_tbl_alerts += len(tbl_pred)
        total_col_alerts += len(col_pred)

        tbl_tp += len(tbl_pred & true_kpis)
        tbl_fp += len(tbl_pred - true_kpis)
        tbl_fn += len(true_kpis - tbl_pred)

        col_tp += len(col_pred & true_kpis)
        col_fp += len(col_pred - true_kpis)
        col_fn += len(true_kpis - col_pred)

        if len(exp3_samples) < 6:
            exp3_samples.append({
                "incident_id": inc.incident_id,
                "root_column": inc.root_column,
                "table_level_alerts": len(tbl_pred),
                "column_level_alerts": len(col_pred),
                "false_alerts_avoided": len(tbl_pred - true_kpis),
                "true_kpis": sorted(k.split(".")[1] for k in true_kpis),
            })

    tbl_prec = round(tbl_tp / max(tbl_tp + tbl_fp, 1) * 100.0, 1)
    tbl_rec = round(tbl_tp / max(tbl_tp + tbl_fn, 1) * 100.0, 1)
    col_prec = round(col_tp / max(col_tp + col_fp, 1) * 100.0, 1)
    col_rec = round(col_tp / max(col_tp + col_fn, 1) * 100.0, 1)
    noise_reduction_pct = round((1.0 - total_col_alerts / max(total_tbl_alerts, 1)) * 100.0, 1)

    exp3_summary = {
        "table_level": {
            "total_alerts": total_tbl_alerts,
            "true_positives": tbl_tp,
            "false_positives": tbl_fp,
            "precision_pct": tbl_prec,
            "recall_pct": tbl_rec,
        },
        "column_level": {
            "total_alerts": total_col_alerts,
            "true_positives": col_tp,
            "false_positives": col_fp,
            "precision_pct": col_prec,
            "recall_pct": col_rec,
        },
        "false_alerts_avoided": tbl_fp - col_fp,
        "alert_noise_reduction_pct": noise_reduction_pct,
        "samples": exp3_samples,
    }

    results = {
        "enterprise": "Brightspan Industrial",
        "graph_stats": stats,
        "duckdb_live_demo": duckdb_demo,
        "exp1_root_cause": exp1_summary,
        "exp1_by_bug_class": by_class,
        "exp2_context_compression": exp2_summary,
        "exp3_blast_radius": exp3_summary,
        "incidents_detail": exp1_rows,
    }
    out_path = DATA_DIR / "benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("=== BRIGHTSPAN INDUSTRIAL LINEAGE BENCHMARK ===")
    print("Graph stats:", stats)
    print("DuckDB live demo:", duckdb_demo)
    print("Exp 1:", json.dumps(exp1_summary, indent=2))
    print("Exp 2:", json.dumps(exp2_summary, indent=2))
    print("Exp 3:", json.dumps({k: v for k, v in exp3_summary.items() if k != "samples"}, indent=2))
    return results


if __name__ == "__main__":
    run_all()
