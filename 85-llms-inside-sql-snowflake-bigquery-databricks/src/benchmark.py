"""Run the 4-experiment local CPU AISQL benchmark on CinderPeak Field Services.

Experiments:
  1. Predicate Pushdown (WHERE before AI_FILTER/AI_CLASSIFY) on 2,000 tickets
  2. Cartesian AI_JOIN Trap (200 x 50 = 10,000 pairs) vs Vector Top-k Blocking + AI_JOIN
  3. Model Cascade (Pure SQL LIKE vs Small Model vs Large LLM vs Confidence-Gated Cascade) on 500 tickets
  4. AI_REDACT PII Scrubbing before AI_COMPLETE on 300 tickets
  + 1k -> 100k -> 1M row cost-scaling projection
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
import duckdb
from aisql_engine import LocalAISQLEngine, MODEL_PRICING, PII_PATTERNS, est_tokens

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "cinderpeak_warehouse.duckdb"
OUT_PATH = BASE / "data" / "benchmark_results.json"

CATS_CSV = "refrigerant_leak,compressor_failure,sensor_calibration,preventive_pm,billing_dispute"


def has_any_pii(text: str) -> bool:
    return any(pat.search(text or "") for _, pat in PII_PATTERNS)


def run_benchmark() -> dict:
    con = duckdb.connect(":memory:")
    con.execute(f"ATTACH '{DB_PATH}' AS wh (READ_ONLY); USE wh;")
    engine = LocalAISQLEngine()
    engine.register(con)

    # Pre-warm embeddings for tickets & parts so benchmark reflects steady-state local CPU inference
    all_tickets = [r[0] for r in con.execute("SELECT ticket_text FROM service_tickets").fetchall()]
    all_parts = [r[0] for r in con.execute("SELECT part_name || ': ' || description FROM parts_catalog").fetchall()]
    embed_ms = engine.precompute_embeddings(all_tickets + all_parts)
    print(f"Precomputed {len(all_tickets) + len(all_parts)} FastEmbed vectors in {embed_ms:.1f} ms")

    results: dict = {
        "company": "CinderPeak Field Services",
        "warehouse": "DuckDB 2.0.1 + Local CPU FastEmbed (BAAI/bge-small-en-v1.5)",
        "dataset": {
            "service_tickets": 2000,
            "parts_catalog": 50,
            "sla_policies": 8,
            "embed_precompute_ms": round(embed_ms, 1),
        },
        "pricing_model": MODEL_PRICING,
    }

    # =========================================================================
    # EXPERIMENT 1: Predicate Pushdown (WHERE before AI_FILTER)
    # =========================================================================
    engine.telemetry.reset()
    t0 = time.perf_counter()
    con.execute("""
        CREATE OR REPLACE TEMP TABLE naive_ai_staging AS
        SELECT
            ticket_id, status, priority, created_at,
            AI_FILTER(ticket_text, 'is this a refrigerant leak') AS is_leak
        FROM service_tickets
    """)
    naive_exp1 = con.execute("""
        SELECT ticket_id
        FROM naive_ai_staging
        WHERE is_leak = TRUE
          AND status IN ('OPEN', 'ESCALATED')
          AND priority IN ('P1', 'P2')
          AND created_at >= TIMESTAMP '2026-11-22 00:00:00'
        ORDER BY ticket_id
    """).fetchall()
    naive_wall_ms = (time.perf_counter() - t0) * 1000.0
    naive_snap = engine.telemetry.snapshot()

    engine.telemetry.reset()
    t0 = time.perf_counter()
    opt_exp1 = con.execute("""
        WITH urgent_open AS (
            SELECT ticket_id, ticket_text
            FROM service_tickets
            WHERE status IN ('OPEN', 'ESCALATED')
              AND priority IN ('P1', 'P2')
              AND created_at >= TIMESTAMP '2026-11-22 00:00:00'
        )
        SELECT ticket_id
        FROM urgent_open
        WHERE AI_FILTER(ticket_text, 'is this a refrigerant leak') = TRUE
        ORDER BY ticket_id
    """).fetchall()
    opt_wall_ms = (time.perf_counter() - t0) * 1000.0
    opt_snap = engine.telemetry.snapshot()

    # Pure SQL baseline on same filter (keyword LIKE)
    t0 = time.perf_counter()
    sql_exp1 = con.execute("""
        SELECT ticket_id
        FROM service_tickets
        WHERE status IN ('OPEN', 'ESCALATED')
          AND priority IN ('P1', 'P2')
          AND created_at >= TIMESTAMP '2026-11-22 00:00:00'
          AND (LOWER(ticket_text) LIKE '%refrigerant%' OR LOWER(ticket_text) LIKE '%r-448a%')
        ORDER BY ticket_id
    """).fetchall()
    sql_wall_ms = (time.perf_counter() - t0) * 1000.0

    gt_exp1 = set(r[0] for r in con.execute("""
        SELECT ticket_id FROM service_tickets
        WHERE status IN ('OPEN', 'ESCALATED')
          AND priority IN ('P1', 'P2')
          AND created_at >= TIMESTAMP '2026-11-22 00:00:00'
          AND true_category = 'refrigerant_leak'
    """).fetchall())

    naive_ids = set(r[0] for r in naive_exp1)
    opt_ids = set(r[0] for r in opt_exp1)
    sql_ids = set(r[0] for r in sql_exp1)

    def f1_score(pred: set, truth: set) -> dict:
        tp = len(pred & truth)
        p = tp / len(pred) if pred else 0.0
        r = tp / len(truth) if truth else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        return {"tp": tp, "pred": len(pred), "truth": len(truth), "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}

    call_reduction_pct = (1.0 - opt_snap["total_llm_calls"] / naive_snap["total_llm_calls"]) * 100.0
    cost_reduction_pct = (1.0 - opt_snap["estimated_usd"] / naive_snap["estimated_usd"]) * 100.0

    results["exp1_predicate_pushdown"] = {
        "ground_truth_matches": len(gt_exp1),
        "exact_parity_naive_vs_optimized": naive_ids == opt_ids,
        "naive": {**naive_snap, "wall_ms": round(naive_wall_ms, 2), **f1_score(naive_ids, gt_exp1)},
        "optimized": {**opt_snap, "wall_ms": round(opt_wall_ms, 2), **f1_score(opt_ids, gt_exp1)},
        "pure_sql_like": {"total_llm_calls": 0, "estimated_usd": 0.0, "wall_ms": round(sql_wall_ms, 2), **f1_score(sql_ids, gt_exp1)},
        "call_reduction_pct": round(call_reduction_pct, 2),
        "cost_reduction_pct": round(cost_reduction_pct, 2),
    }

    # =========================================================================
    # EXPERIMENT 2: Cartesian AI_JOIN Trap vs Vector Top-k Blocking + AI_JOIN
    # =========================================================================
    # 200 tickets x 50 parts = 10,000 Cartesian pairs
    gt_join = set(con.execute("""
        SELECT ticket_id, true_part_sku
        FROM service_tickets
        WHERE ticket_id <= 200
    """).fetchall())

    engine.telemetry.reset()
    t0 = time.perf_counter()
    naive_join = con.execute("""
        WITH sample_t AS (
            SELECT ticket_id, ticket_text FROM service_tickets WHERE ticket_id <= 200
        )
        SELECT t.ticket_id, p.part_sku
        FROM sample_t t
        JOIN parts_catalog p
          ON AI_JOIN(t.ticket_text, p.part_name || ': ' || p.description, 'ticket requires this part')
    """).fetchall()
    naive_join_ms = (time.perf_counter() - t0) * 1000.0
    naive_join_snap = engine.telemetry.snapshot()

    engine.telemetry.reset()
    t0 = time.perf_counter()
    blocked_join = con.execute("""
        WITH sample_t AS (
            SELECT ticket_id, ticket_text FROM service_tickets WHERE ticket_id <= 200
        ),
        ranked AS (
            SELECT
                t.ticket_id, t.ticket_text,
                p.part_sku, p.part_name || ': ' || p.description AS part_text,
                ROW_NUMBER() OVER (
                    PARTITION BY t.ticket_id
                    ORDER BY AI_SIMILARITY(t.ticket_text, p.part_name || ': ' || p.description) DESC
                ) AS rk
            FROM sample_t t
            CROSS JOIN parts_catalog p
        )
        SELECT ticket_id, part_sku
        FROM ranked
        WHERE rk <= 2
          AND AI_JOIN(ticket_text, part_text, 'ticket requires this part')
    """).fetchall()
    blocked_join_ms = (time.perf_counter() - t0) * 1000.0
    blocked_join_snap = engine.telemetry.snapshot()

    nj_metrics = f1_score(set(naive_join), gt_join)
    bj_metrics = f1_score(set(blocked_join), gt_join)
    join_call_red = (1.0 - blocked_join_snap["total_llm_calls"] / naive_join_snap["total_llm_calls"]) * 100.0
    join_cost_red = (1.0 - blocked_join_snap["estimated_usd"] / naive_join_snap["estimated_usd"]) * 100.0

    results["exp2_ai_join_blocking"] = {
        "tickets": 200,
        "parts": 50,
        "cartesian_pairs": 10000,
        "top_k_candidates": 2,
        "naive_cartesian": {**naive_join_snap, "wall_ms": round(naive_join_ms, 2), **nj_metrics},
        "vector_blocked_top2": {**blocked_join_snap, "wall_ms": round(blocked_join_ms, 2), **bj_metrics},
        "llm_call_reduction_pct": round(join_call_red, 2),
        "cost_reduction_pct": round(join_cost_red, 2),
    }

    # =========================================================================
    # EXPERIMENT 3: Model Cascade (SQL LIKE vs Small vs Large vs Cascade) on 500 tickets
    # =========================================================================
    sample500 = con.execute("""
        SELECT ticket_id, ticket_text, true_category, difficulty
        FROM service_tickets
        WHERE ticket_id <= 500
        ORDER BY ticket_id
    """).fetchall()
    truth500 = {r[0]: r[2] for r in sample500}

    # 3a. Pure SQL LIKE baseline
    t0 = time.perf_counter()
    sql_cls = con.execute("""
        SELECT ticket_id,
            CASE
                WHEN LOWER(ticket_text) LIKE '%refrigerant%' OR LOWER(ticket_text) LIKE '%r-448a%' OR LOWER(ticket_text) LIKE '%evaporator%' THEN 'refrigerant_leak'
                WHEN LOWER(ticket_text) LIKE '%compressor%' OR LOWER(ticket_text) LIKE '%contactor%' OR LOWER(ticket_text) LIKE '%vfd%' THEN 'compressor_failure'
                WHEN LOWER(ticket_text) LIKE '%bms%' OR LOWER(ticket_text) LIKE '%thermistor%' OR LOWER(ticket_text) LIKE '%transducer%' OR LOWER(ticket_text) LIKE '%bacnet%' THEN 'sensor_calibration'
                WHEN LOWER(ticket_text) LIKE '%preventive%' OR LOWER(ticket_text) LIKE '%merv-13%' OR LOWER(ticket_text) LIKE '%belt%' OR LOWER(ticket_text) LIKE '%coil wash%' THEN 'preventive_pm'
                WHEN LOWER(ticket_text) LIKE '%invoice%' OR LOWER(ticket_text) LIKE '%billing%' OR LOWER(ticket_text) LIKE '%warranty%' OR LOWER(ticket_text) LIKE '%sla credit%' THEN 'billing_dispute'
                ELSE 'unknown'
            END AS pred
        FROM service_tickets WHERE ticket_id <= 500
    """).fetchall()
    sql_cls_ms = (time.perf_counter() - t0) * 1000.0
    sql_acc = sum(1 for tid, p in sql_cls if p == truth500[tid]) / len(truth500)

    # 3b. Small model on 100% of rows
    engine.telemetry.reset()
    t0 = time.perf_counter()
    small_cls = con.execute(f"""
        SELECT ticket_id, AI_CLASSIFY_SMALL(ticket_text, '{CATS_CSV}') AS pred
        FROM service_tickets WHERE ticket_id <= 500
    """).fetchall()
    small_cls_ms = (time.perf_counter() - t0) * 1000.0
    small_snap = engine.telemetry.snapshot()
    small_acc = sum(1 for tid, p in small_cls if p == truth500[tid]) / len(truth500)

    # 3c. Large LLM on 100% of rows
    engine.telemetry.reset()
    t0 = time.perf_counter()
    large_cls = con.execute(f"""
        SELECT ticket_id, AI_CLASSIFY(ticket_text, '{CATS_CSV}') AS pred
        FROM service_tickets WHERE ticket_id <= 500
    """).fetchall()
    large_cls_ms = (time.perf_counter() - t0) * 1000.0
    large_snap = engine.telemetry.snapshot()
    large_acc = sum(1 for tid, p in large_cls if p == truth500[tid]) / len(truth500)

    # 3d. Confidence-Gated Cascade (Small first; escalate to Large only if margin < 0.045)
    MARGIN_TAU = 0.045
    engine.telemetry.reset()
    t0 = time.perf_counter()
    cascade_cls = con.execute(f"""
        WITH first_pass AS (
            SELECT
                ticket_id,
                ticket_text,
                AI_CLASSIFY_CONF(ticket_text, '{CATS_CSV}') AS cjson
            FROM service_tickets
            WHERE ticket_id <= 500
        )
        SELECT
            ticket_id,
            CASE
                WHEN CAST(json_extract(cjson, '$.margin') AS DOUBLE) < {MARGIN_TAU}
                THEN AI_CLASSIFY(ticket_text, '{CATS_CSV}')
                ELSE json_extract_string(cjson, '$.label')
            END AS pred,
            CAST(json_extract(cjson, '$.margin') AS DOUBLE) < {MARGIN_TAU} AS escalated
        FROM first_pass
    """).fetchall()
    cascade_cls_ms = (time.perf_counter() - t0) * 1000.0
    cascade_snap = engine.telemetry.snapshot()
    cascade_acc = sum(1 for tid, p, _ in cascade_cls if p == truth500[tid]) / len(truth500)
    escalated_cnt = sum(1 for _, _, esc in cascade_cls if esc)
    cascade_savings_pct = (1.0 - cascade_snap["estimated_usd"] / large_snap["estimated_usd"]) * 100.0

    results["exp3_model_cascade"] = {
        "rows": 500,
        "margin_threshold": MARGIN_TAU,
        "pure_sql_like": {"accuracy_pct": round(sql_acc * 100, 2), "estimated_usd": 0.0, "wall_ms": round(sql_cls_ms, 2), "large_calls": 0, "small_calls": 0},
        "small_model_only": {"accuracy_pct": round(small_acc * 100, 2), "estimated_usd": small_snap["estimated_usd"], "wall_ms": round(small_cls_ms, 2), "large_calls": 0, "small_calls": small_snap["calls"]["AI_CLASSIFY_SMALL"]},
        "large_llm_only": {"accuracy_pct": round(large_acc * 100, 2), "estimated_usd": large_snap["estimated_usd"], "wall_ms": round(large_cls_ms, 2), "large_calls": large_snap["calls"]["AI_CLASSIFY"], "small_calls": 0},
        "cascade": {
            "accuracy_pct": round(cascade_acc * 100, 2),
            "estimated_usd": cascade_snap["estimated_usd"],
            "wall_ms": round(cascade_cls_ms, 2),
            "small_calls": cascade_snap["calls"]["AI_CLASSIFY_SMALL"],
            "large_calls": escalated_cnt,
            "escalation_rate_pct": round(escalated_cnt / 500.0 * 100, 2),
            "cost_savings_vs_large_pct": round(cascade_savings_pct, 2),
        },
    }

    # =========================================================================
    # EXPERIMENT 4: AI_REDACT PII Scrubbing Before AI_COMPLETE on 300 tickets
    # =========================================================================
    rows300 = con.execute("""
        SELECT ticket_id, ticket_text, has_pii
        FROM service_tickets WHERE ticket_id <= 300
    """).fetchall()
    pii_rows_total = sum(1 for _, _, hp in rows300 if hp)

    # Unredacted
    engine.telemetry.reset()
    t0 = time.perf_counter()
    unredacted = con.execute("""
        SELECT ticket_id, ticket_text, AI_COMPLETE(ticket_text, 'large') AS summary
        FROM service_tickets WHERE ticket_id <= 300
    """).fetchall()
    unred_ms = (time.perf_counter() - t0) * 1000.0
    unred_snap = engine.telemetry.snapshot()
    unred_leaks = sum(1 for _, txt, _ in unredacted if has_any_pii(txt))

    # Redacted before AI_COMPLETE
    engine.telemetry.reset()
    t0 = time.perf_counter()
    redacted = con.execute("""
        WITH scrubbed AS (
            SELECT ticket_id, AI_REDACT(ticket_text) AS safe_text
            FROM service_tickets WHERE ticket_id <= 300
        )
        SELECT ticket_id, safe_text, AI_COMPLETE(safe_text, 'large') AS summary
        FROM scrubbed
    """).fetchall()
    red_ms = (time.perf_counter() - t0) * 1000.0
    red_snap = engine.telemetry.snapshot()
    red_leaks = sum(1 for _, safe, _ in redacted if has_any_pii(safe))

    unred_tok = sum(est_tokens(t) for _, t, _ in unredacted)
    red_tok = sum(est_tokens(s) for _, s, _ in redacted)
    redact_overhead_ms_per_row = (red_snap["cpu_ms"] - unred_snap["cpu_ms"]) / 300.0

    results["exp4_ai_redact"] = {
        "rows": 300,
        "rows_with_synthetic_pii": pii_rows_total,
        "unredacted_pii_sent_to_llm": unred_leaks,
        "redacted_pii_sent_to_llm": red_leaks,
        "pii_removal_rate_pct": round((1.0 - red_leaks / max(1, pii_rows_total)) * 100.0, 2),
        "unredacted_input_tokens": unred_tok,
        "redacted_input_tokens": red_tok,
        "token_delta_pct": round((red_tok - unred_tok) / unred_tok * 100.0, 2),
        "unredacted_wall_ms": round(unred_ms, 2),
        "redacted_wall_ms": round(red_ms, 2),
        "redact_overhead_ms_per_row": round(max(0.01, redact_overhead_ms_per_row), 3),
    }

    # =========================================================================
    # COST-SCALING PROJECTION: 1k -> 100k -> 1M rows
    # =========================================================================
    # Per-row average USD from our measured queries
    usd_per_row_naive_filter = naive_snap["estimated_usd"] / 2000.0
    usd_per_row_opt_pushdown = opt_snap["estimated_usd"] / 2000.0
    usd_per_row_cascade = cascade_snap["estimated_usd"] / 500.0
    usd_per_row_naive_join = naive_join_snap["estimated_usd"] / 200.0     # 50-part Cartesian per ticket
    usd_per_row_blocked_join = blocked_join_snap["estimated_usd"] / 200.0 # Top-2 blocked per ticket

    scales = [1_000, 100_000, 1_000_000]
    scaling = []
    for n in scales:
        scaling.append({
            "rows": n,
            "pure_sql_usd": round(0.002 * (n / 1_000), 4),
            "optimized_pushdown_usd": round(usd_per_row_opt_pushdown * n, 2),
            "cascade_classify_usd": round(usd_per_row_cascade * n, 2),
            "naive_ai_filter_usd": round(usd_per_row_naive_filter * n, 2),
            "blocked_ai_join_usd": round(usd_per_row_blocked_join * n, 2),
            "naive_cartesian_ai_join_usd": round(usd_per_row_naive_join * n, 2),
        })
    results["cost_scaling"] = scaling

    OUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved benchmark results to {OUT_PATH}")
    print(json.dumps({
        "exp1_pushdown": {
            "naive_calls": results["exp1_predicate_pushdown"]["naive"]["total_llm_calls"],
            "opt_calls": results["exp1_predicate_pushdown"]["optimized"]["total_llm_calls"],
            "call_red_pct": results["exp1_predicate_pushdown"]["call_reduction_pct"],
            "parity": results["exp1_predicate_pushdown"]["exact_parity_naive_vs_optimized"],
            "opt_f1": results["exp1_predicate_pushdown"]["optimized"]["f1"],
            "sql_f1": results["exp1_predicate_pushdown"]["pure_sql_like"]["f1"],
        },
        "exp2_join": {
            "naive_calls": results["exp2_ai_join_blocking"]["naive_cartesian"]["total_llm_calls"],
            "blocked_calls": results["exp2_ai_join_blocking"]["vector_blocked_top2"]["total_llm_calls"],
            "call_red_pct": results["exp2_ai_join_blocking"]["llm_call_reduction_pct"],
            "naive_f1": results["exp2_ai_join_blocking"]["naive_cartesian"]["f1"],
            "blocked_f1": results["exp2_ai_join_blocking"]["vector_blocked_top2"]["f1"],
        },
        "exp3_cascade": {
            "sql_acc": results["exp3_model_cascade"]["pure_sql_like"]["accuracy_pct"],
            "small_acc": results["exp3_model_cascade"]["small_model_only"]["accuracy_pct"],
            "large_acc": results["exp3_model_cascade"]["large_llm_only"]["accuracy_pct"],
            "cascade_acc": results["exp3_model_cascade"]["cascade"]["accuracy_pct"],
            "esc_pct": results["exp3_model_cascade"]["cascade"]["escalation_rate_pct"],
            "savings_pct": results["exp3_model_cascade"]["cascade"]["cost_savings_vs_large_pct"],
        },
        "exp4_redact": {
            "pii_rows": results["exp4_ai_redact"]["rows_with_synthetic_pii"],
            "unred_leaks": results["exp4_ai_redact"]["unredacted_pii_sent_to_llm"],
            "red_leaks": results["exp4_ai_redact"]["redacted_pii_sent_to_llm"],
            "removal_pct": results["exp4_ai_redact"]["pii_removal_rate_pct"],
        },
        "scaling_100k": results["cost_scaling"][1],
        "scaling_1M": results["cost_scaling"][2],
    }, indent=2))
    con.close()
    return results


if __name__ == "__main__":
    run_benchmark()
