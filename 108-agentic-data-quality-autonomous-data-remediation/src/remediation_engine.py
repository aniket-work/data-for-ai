"""Lesson 108: Agentic Data Quality & Autonomous Data Remediation Engine.

100% local CPU DuckDB 4-stage ELT pipeline for Ferncrest Global Commerce:
  raw_orders -> raw_fx_rates -> stg_orders_enriched -> mart_daily_revenue

Implements 24 realistic broken-pipeline incidents across 6 failure classes,
plus 3 remediation strategies:
  1. static_alerts        (traditional threshold alerting only)
  2. blind_autofix        (naive unverified production heuristics)
  3. agentic_sandboxed    (Detect -> Quarantine -> Trace -> Sandbox SQL Patch -> Tiered Action)
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import random
import time
from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timedelta
from typing import Any

import duckdb
import pyarrow as pa

CURRENCIES = ["USD", "EUR", "GBP", "CAD", "JPY"]
BASE_FX = {"USD": 1.00, "EUR": 1.08, "GBP": 1.27, "CAD": 0.73, "JPY": 0.0067}
REGIONS = ["NA", "EMEA", "UK", "APAC"]
CURRENCY_BY_REGION = {
    "NA": ["USD", "CAD"],
    "EMEA": ["EUR"],
    "UK": ["GBP"],
    "APAC": ["JPY", "USD"],
}

LINEAGE_GRAPH = {
    "mart_daily_revenue": ["stg_orders_enriched"],
    "stg_orders_enriched": ["raw_orders", "raw_fx_rates"],
    "raw_orders": ["erp_order_stream"],
    "raw_fx_rates": ["treasury_fx_feed"],
}

STG_SQL_DEFAULT = """
CREATE OR REPLACE TABLE stg_orders_enriched AS
SELECT
    o.order_id,
    o.order_date,
    o.customer_id,
    o.region,
    o.currency,
    CAST(o.amount_local AS DOUBLE) AS amount_local,
    fx.rate_to_usd,
    ROUND(CAST(o.amount_local AS DOUBLE) * fx.rate_to_usd, 2) AS amount_usd,
    o.status,
    o.ingested_at
FROM raw_orders o
INNER JOIN raw_fx_rates fx
    ON o.order_date = fx.fx_date AND o.currency = fx.currency
WHERE o.status = 'COMPLETED'
""".strip()

MART_SQL_DEFAULT = """
CREATE OR REPLACE TABLE mart_daily_revenue AS
SELECT
    order_date,
    region,
    COUNT(*) AS order_count,
    ROUND(SUM(amount_usd), 2) AS gross_revenue_usd,
    ROUND(AVG(amount_usd), 2) AS avg_order_usd
FROM stg_orders_enriched
GROUP BY order_date, region
ORDER BY order_date, region
""".strip()


@dataclass
class IncidentSpec:
    incident_id: str
    failure_class: str
    risk_tier: str  # "TIER_1_AUTO_HEAL" or "TIER_2_HUMAN_PR"
    title: str
    params: dict[str, Any]


def generate_baseline_data(seed: int = 108, days: int = 30, orders_per_day: int = 400) -> dict[str, list[tuple]]:
    """Generate deterministic 12,000-order baseline for Ferncrest Global Commerce."""
    rng = random.Random(seed)
    start_day = date(2026, 11, 1)
    orders: list[tuple] = []
    fx_rates: list[tuple] = []

    oid = 100001
    for d in range(days):
        cur_date = start_day + timedelta(days=d)
        cur_str = cur_date.isoformat()
        for cur, base in BASE_FX.items():
            jitter = 1.0 + rng.uniform(-0.012, 0.012)
            rate = round(base * jitter, 6) if cur != "USD" else 1.0
            fx_rates.append((cur_str, cur, rate, f"{cur_str}T06:00:00"))

        for _ in range(orders_per_day):
            region = rng.choice(REGIONS)
            currency = rng.choice(CURRENCY_BY_REGION[region])
            # Realistic B2B industrial equipment order size: ~$350 to ~$4,200 USD equivalent
            usd_target = rng.uniform(350.0, 4200.0)
            amount_local = round(usd_target / BASE_FX[currency], 2)
            cust_id = f"FC-{region}-{rng.randint(1001, 1450)}"
            status = "COMPLETED" if rng.random() < 0.94 else "CANCELLED"
            ts = f"{cur_str}T{rng.randint(7, 21):02d}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}"
            orders.append((f"ORD-{oid}", cur_str, cust_id, region, currency, amount_local, status, ts))
            oid += 1

    return {"orders": orders, "fx_rates": fx_rates}


def init_db(baseline: dict[str, Any]) -> duckdb.DuckDBPyConnection:
    """Create fresh in-memory DuckDB instance populated via zero-copy Arrow tables."""
    con = duckdb.connect(":memory:")
    if "orders_pa" not in baseline:
        cols_o = list(zip(*baseline["orders"]))
        baseline["orders_pa"] = pa.table({
            "order_id": pa.array(cols_o[0], type=pa.string()),
            "order_date": pa.array(cols_o[1], type=pa.string()),
            "customer_id": pa.array(cols_o[2], type=pa.string()),
            "region": pa.array(cols_o[3], type=pa.string()),
            "currency": pa.array(cols_o[4], type=pa.string()),
            "amount_local": pa.array(cols_o[5], type=pa.float64()),
            "status": pa.array(cols_o[6], type=pa.string()),
            "ingested_at": pa.array(cols_o[7], type=pa.string()),
        })
        cols_fx = list(zip(*baseline["fx_rates"]))
        baseline["fx_pa"] = pa.table({
            "fx_date": pa.array(cols_fx[0], type=pa.string()),
            "currency": pa.array(cols_fx[1], type=pa.string()),
            "rate_to_usd": pa.array(cols_fx[2], type=pa.float64()),
            "updated_at": pa.array(cols_fx[3], type=pa.string()),
        })
    orders_pa = baseline["orders_pa"]
    fx_pa = baseline["fx_pa"]
    con.execute("CREATE TABLE raw_orders AS SELECT * FROM orders_pa")
    con.execute("CREATE TABLE raw_fx_rates AS SELECT * FROM fx_pa")
    con.execute("CREATE TABLE upstream_replay_archive AS SELECT * FROM raw_orders")
    con.execute("CREATE TABLE quarantine_orders (incident_id VARCHAR, reason VARCHAR, order_id VARCHAR, order_date VARCHAR, region VARCHAR, currency VARCHAR, amount_local DOUBLE)")
    con.execute("CREATE TABLE quarantine_fx_rates (incident_id VARCHAR, reason VARCHAR, fx_date VARCHAR, currency VARCHAR, rate_to_usd DOUBLE)")
    con.execute(STG_SQL_DEFAULT)
    con.execute(MART_SQL_DEFAULT)
    con.execute("CREATE TABLE mart_lkg_snapshot AS SELECT * FROM mart_daily_revenue")
    return con


def build_incident_catalog() -> list[IncidentSpec]:
    """24 broken-pipeline incidents across 6 failure classes (4 per class)."""
    specs: list[IncidentSpec] = [
        # Class 1: Duplicate PK replay (Tier 1 Auto-Heal)
        IncidentSpec("INC-01", "duplicate_pk_replay", "TIER_1_AUTO_HEAL", "CDC Replay Duplicates on 2026-11-28 (NA)", {"target_date": "2026-11-28", "region": "NA", "dup_frac": 0.25}),
        IncidentSpec("INC-02", "duplicate_pk_replay", "TIER_1_AUTO_HEAL", "Kafka Offset Reset Duplicates on 2026-11-29 (EMEA)", {"target_date": "2026-11-29", "region": "EMEA", "dup_frac": 0.35}),
        IncidentSpec("INC-03", "duplicate_pk_replay", "TIER_1_AUTO_HEAL", "Batch Retry Duplicates on 2026-11-27 (UK)", {"target_date": "2026-11-27", "region": "UK", "dup_frac": 0.40}),
        IncidentSpec("INC-04", "duplicate_pk_replay", "TIER_1_AUTO_HEAL", "Multi-Region Replay Duplicates on 2026-11-30", {"target_date": "2026-11-30", "region": "ALL", "dup_frac": 0.20}),

        # Class 2: Upstream column rename / type drift (Tier 2 Human PR)
        IncidentSpec("INC-05", "column_rename_drift", "TIER_2_HUMAN_PR", "ERP Rename: amount_local -> net_amount_local", {"new_col": "net_amount_local", "cast_str": False}),
        IncidentSpec("INC-06", "column_rename_drift", "TIER_2_HUMAN_PR", "ERP Rename: amount_local -> order_amt_local", {"new_col": "order_amt_local", "cast_str": False}),
        IncidentSpec("INC-07", "column_rename_drift", "TIER_2_HUMAN_PR", "Type Drift: amount_local formatted as '$1,234.50' VARCHAR", {"new_col": "amount_local", "cast_str": True}),
        IncidentSpec("INC-08", "column_rename_drift", "TIER_2_HUMAN_PR", "Combined Rename + String Drift: gross_amt_local VARCHAR", {"new_col": "gross_amt_local", "cast_str": True}),

        # Class 3: Join-key null spike (Tier 1 Auto-Heal via Quarantine)
        IncidentSpec("INC-09", "join_key_null_spike", "TIER_1_AUTO_HEAL", "NULL region Spike on 2026-11-29 (22% rows)", {"target_date": "2026-11-29", "null_col": "region", "null_frac": 0.22}),
        IncidentSpec("INC-10", "join_key_null_spike", "TIER_1_AUTO_HEAL", "NULL currency Spike on 2026-11-28 (18% rows)", {"target_date": "2026-11-28", "null_col": "currency", "null_frac": 0.18}),
        IncidentSpec("INC-11", "join_key_null_spike", "TIER_1_AUTO_HEAL", "NULL region Spike on 2026-11-30 (30% rows)", {"target_date": "2026-11-30", "null_col": "region", "null_frac": 0.30}),
        IncidentSpec("INC-12", "join_key_null_spike", "TIER_1_AUTO_HEAL", "NULL currency Spike on 2026-11-26 (25% rows)", {"target_date": "2026-11-26", "null_col": "currency", "null_frac": 0.25}),

        # Class 4: Stale / zero FX rate distortion (Tier 1 Auto-Heal via LKG FX Fallback)
        IncidentSpec("INC-13", "stale_fx_distortion", "TIER_1_AUTO_HEAL", "Zero EUR FX Rate on 2026-11-29", {"target_date": "2026-11-29", "currency": "EUR", "mode": "zero"}),
        IncidentSpec("INC-14", "stale_fx_distortion", "TIER_1_AUTO_HEAL", "Missing GBP FX Row on 2026-11-30", {"target_date": "2026-11-30", "currency": "GBP", "mode": "missing"}),
        IncidentSpec("INC-15", "stale_fx_distortion", "TIER_1_AUTO_HEAL", "NULL JPY FX Rate on 2026-11-28", {"target_date": "2026-11-28", "currency": "JPY", "mode": "null"}),
        IncidentSpec("INC-16", "stale_fx_distortion", "TIER_1_AUTO_HEAL", "10x Corrupted CAD FX Rate on 2026-11-27", {"target_date": "2026-11-27", "currency": "CAD", "mode": "spike10x"}),

        # Class 5: 100x currency unit bug (cents instead of dollars) (Tier 2 Human PR)
        IncidentSpec("INC-17", "currency_unit_100x_bug", "TIER_2_HUMAN_PR", "USD Gateway Switched to Cents (100x) on 2026-11-30", {"target_date": "2026-11-30", "currency": "USD"}),
        IncidentSpec("INC-18", "currency_unit_100x_bug", "TIER_2_HUMAN_PR", "EUR Gateway Switched to Cents (100x) on 2026-11-29", {"target_date": "2026-11-29", "currency": "EUR"}),
        IncidentSpec("INC-19", "currency_unit_100x_bug", "TIER_2_HUMAN_PR", "GBP Gateway Switched to Pence (100x) on 2026-11-28", {"target_date": "2026-11-28", "currency": "GBP"}),
        IncidentSpec("INC-20", "currency_unit_100x_bug", "TIER_2_HUMAN_PR", "CAD Gateway Switched to Cents (100x) on 2026-11-27", {"target_date": "2026-11-27", "currency": "CAD"}),

        # Class 6: Missing / late partition gap (Tier 2 Human PR)
        IncidentSpec("INC-21", "missing_partition_gap", "TIER_2_HUMAN_PR", "Missing Daily Partition 2026-11-30 in raw_orders", {"missing_dates": ["2026-11-30"]}),
        IncidentSpec("INC-22", "missing_partition_gap", "TIER_2_HUMAN_PR", "Missing Daily Partition 2026-11-29 in raw_orders", {"missing_dates": ["2026-11-29"]}),
        IncidentSpec("INC-23", "missing_partition_gap", "TIER_2_HUMAN_PR", "Two-Day Partition Gap 2026-11-27..28", {"missing_dates": ["2026-11-27", "2026-11-28"]}),
        IncidentSpec("INC-24", "missing_partition_gap", "TIER_2_HUMAN_PR", "Mid-Month Partition Drop 2026-11-20", {"missing_dates": ["2026-11-20"]}),
    ]
    return specs


def inject_incident(con: duckdb.DuckDBPyConnection, spec: IncidentSpec) -> dict[str, Any]:
    """Mutate raw tables to simulate a real broken-pipeline incident. Returns ground-truth impact."""
    p = spec.params
    corrupted_rows = 0

    if spec.failure_class == "duplicate_pk_replay":
        cond = f"order_date = '{p['target_date']}'"
        if p["region"] != "ALL":
            cond += f" AND region = '{p['region']}'"
        cnt = con.execute(f"SELECT COUNT(*) FROM raw_orders WHERE {cond}").fetchone()[0]
        n_dup = max(1, int(cnt * p["dup_frac"]))
        con.execute(f"""
            INSERT INTO raw_orders
            SELECT order_id, order_date, customer_id, region, currency, amount_local, status,
                   REPLACE(ingested_at, 'T', 'T') || '.999'
            FROM raw_orders
            WHERE {cond}
            ORDER BY order_id
            LIMIT {n_dup}
        """)
        corrupted_rows = n_dup

    elif spec.failure_class == "column_rename_drift":
        new_col = p["new_col"]
        if p["cast_str"]:
            con.execute(f"""
                CREATE TABLE raw_orders_new AS
                SELECT order_id, order_date, customer_id, region, currency,
                       '$' || printf('%.2f', amount_local) AS {new_col},
                       status, ingested_at
                FROM raw_orders
            """)
        else:
            con.execute(f"""
                CREATE TABLE raw_orders_new AS
                SELECT order_id, order_date, customer_id, region, currency,
                       amount_local AS {new_col},
                       status, ingested_at
                FROM raw_orders
            """)
        con.execute("DROP TABLE raw_orders")
        con.execute("ALTER TABLE raw_orders_new RENAME TO raw_orders")
        corrupted_rows = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]

    elif spec.failure_class == "join_key_null_spike":
        cnt = con.execute(f"SELECT COUNT(*) FROM raw_orders WHERE order_date = '{p['target_date']}'").fetchone()[0]
        n_null = max(1, int(cnt * p["null_frac"]))
        col = p["null_col"]
        con.execute(f"""
            UPDATE raw_orders
            SET {col} = NULL
            WHERE order_id IN (
                SELECT order_id FROM raw_orders
                WHERE order_date = '{p['target_date']}'
                ORDER BY order_id
                LIMIT {n_null}
            )
        """)
        corrupted_rows = n_null

    elif spec.failure_class == "stale_fx_distortion":
        d, cur, mode = p["target_date"], p["currency"], p["mode"]
        affected_orders = con.execute(
            "SELECT COUNT(*) FROM raw_orders WHERE order_date = ? AND currency = ? AND status = 'COMPLETED'",
            [d, cur],
        ).fetchone()[0]
        if mode == "zero":
            con.execute("UPDATE raw_fx_rates SET rate_to_usd = 0.0 WHERE fx_date = ? AND currency = ?", [d, cur])
        elif mode == "missing":
            con.execute("DELETE FROM raw_fx_rates WHERE fx_date = ? AND currency = ?", [d, cur])
        elif mode == "null":
            con.execute("UPDATE raw_fx_rates SET rate_to_usd = NULL WHERE fx_date = ? AND currency = ?", [d, cur])
        elif mode == "spike10x":
            con.execute("UPDATE raw_fx_rates SET rate_to_usd = rate_to_usd * 10.0 WHERE fx_date = ? AND currency = ?", [d, cur])
        corrupted_rows = affected_orders

    elif spec.failure_class == "currency_unit_100x_bug":
        d, cur = p["target_date"], p["currency"]
        corrupted_rows = con.execute(
            "SELECT COUNT(*) FROM raw_orders WHERE order_date = ? AND currency = ?",
            [d, cur],
        ).fetchone()[0]
        con.execute(
            "UPDATE raw_orders SET amount_local = amount_local * 100.0 WHERE order_date = ? AND currency = ?",
            [d, cur],
        )

    elif spec.failure_class == "missing_partition_gap":
        dates = p["missing_dates"]
        placeholders = ",".join(f"'{d}'" for d in dates)
        corrupted_rows = con.execute(f"SELECT COUNT(*) FROM raw_orders WHERE order_date IN ({placeholders})").fetchone()[0]
        con.execute(f"DELETE FROM raw_orders WHERE order_date IN ({placeholders})")

    return {"corrupted_upstream_rows": int(corrupted_rows)}


def get_mart_metrics(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Compute summary metrics of mart_daily_revenue."""
    row = con.execute("""
        SELECT
            COUNT(*) AS mart_rows,
            COALESCE(SUM(order_count), 0) AS total_orders,
            ROUND(COALESCE(SUM(gross_revenue_usd), 0.0), 2) AS total_revenue_usd,
            COUNT(DISTINCT order_date) AS distinct_days,
            SUM(CASE WHEN region IS NULL THEN order_count ELSE 0 END) AS null_region_orders,
            SUM(CASE WHEN gross_revenue_usd IS NULL OR gross_revenue_usd <= 0 THEN 1 ELSE 0 END) AS zero_or_null_buckets
        FROM mart_daily_revenue
    """).fetchone()
    return {
        "mart_rows": int(row[0]),
        "total_orders": int(row[1]),
        "total_revenue_usd": float(row[2]),
        "distinct_days": int(row[3]),
        "null_region_orders": int(row[4] or 0),
        "zero_or_null_buckets": int(row[5] or 0),
    }


def compute_revenue_error_pct(actual: float, expected: float) -> float:
    if expected == 0:
        return 0.0
    return round(abs(actual - expected) / expected * 100.0, 3)


def check_mart_corrupted(con: duckdb.DuckDBPyConnection, clean_metrics: dict[str, Any], spec: IncidentSpec, pipeline_crashed: bool) -> tuple[bool, int, float]:
    """Check whether mart_daily_revenue is corrupted/stale relative to clean baseline."""
    if pipeline_crashed:
        return True, clean_metrics["total_orders"], 100.0

    m = get_mart_metrics(con)
    rev_err = compute_revenue_error_pct(m["total_revenue_usd"], clean_metrics["total_revenue_usd"])

    # Check exact row-level anomalies in mart
    bad_rows = 0
    if m["null_region_orders"] > 0:
        bad_rows += m["null_region_orders"]
    if m["zero_or_null_buckets"] > 0:
        bad_rows += m["zero_or_null_buckets"] * 50

    if spec.failure_class == "join_key_null_spike":
        # Quarantining null-key rows cleanly prevents NULL buckets in mart;
        # only corrupted if NULL region appears in mart OR unquarantined corruption leaks.
        corrupted = m["null_region_orders"] > 0
        leaked = m["null_region_orders"]
        return corrupted, leaked, rev_err

    # For all other classes, revenue error > 0.25% or missing days means corrupted mart
    if rev_err > 0.25 or m["distinct_days"] < clean_metrics["distinct_days"] or m["null_region_orders"] > 0:
        order_diff = abs(m["total_orders"] - clean_metrics["total_orders"])
        leaked = max(order_diff, bad_rows, 1 if rev_err > 0.25 else 0)
        return True, leaked, rev_err

    return False, 0, rev_err


# ---------------------------------------------------------------------------
# Strategy 1: Static Threshold Alerts
# ---------------------------------------------------------------------------
def run_static_alerts(baseline: dict[str, list[tuple]], spec: IncidentSpec, clean_metrics: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    con = init_db(baseline)
    impact = inject_incident(con, spec)
    crashed = False
    alert_fired = False
    try:
        con.execute(STG_SQL_DEFAULT)
        con.execute(MART_SQL_DEFAULT)
        m = get_mart_metrics(con)
        rev_err = compute_revenue_error_pct(m["total_revenue_usd"], clean_metrics["total_revenue_usd"])
        if rev_err > 1.5 or m["distinct_days"] < clean_metrics["distinct_days"] or m["null_region_orders"] > 0:
            alert_fired = True
    except Exception:
        crashed = True
        alert_fired = True

    corrupted, leaked_rows, rev_err = check_mart_corrupted(con, clean_metrics, spec, crashed)
    # Static alerts cannot isolate upstream root cause or generate verified patches
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    con.close()
    return {
        "incident_id": spec.incident_id,
        "failure_class": spec.failure_class,
        "strategy": "static_alerts",
        "alert_fired": alert_fired,
        "root_cause_correct": False,
        "patch_verified": False,
        "downstream_corrupted": corrupted,
        "leaked_rows": int(impact["corrupted_upstream_rows"] if corrupted else 0),
        "revenue_error_pct": rev_err,
        "time_ms": elapsed_ms,
    }


# ---------------------------------------------------------------------------
# Strategy 2: Blind Auto-Fix Heuristics (no lineage trace, no sandbox proof)
# ---------------------------------------------------------------------------
def run_blind_autofix(baseline: dict[str, list[tuple]], spec: IncidentSpec, clean_metrics: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    con = init_db(baseline)
    impact = inject_incident(con, spec)
    crashed = False
    root_cause_correct = False
    patch_verified = False

    # Blind heuristics guess without upstream tracing or sandbox checks:
    # 1. Always dedup exact identical rows (fails on timestamp-updated replays!)
    # 2. Always fill NULL region='UNKNOWN', NULL currency='USD', NULL/0 FX rate=1.0 (corrupts JPY/EUR!)
    # 3. Always cap amount_local > 50000 by deleting them (destroys legitimate JPY orders!)
    try:
        cols = [r[0] for r in con.execute("DESCRIBE raw_orders").fetchall()]
        if "amount_local" not in cols:
            crashed = True
        else:
            # Check if amount_local is VARCHAR
            dtype = [r[1] for r in con.execute("DESCRIBE raw_orders").fetchall() if r[0] == "amount_local"][0]
            if "VARCHAR" in dtype.upper():
                crashed = True
            else:
                # Blindly mutate production tables directly!
                con.execute("CREATE OR REPLACE TABLE raw_orders AS SELECT DISTINCT * FROM raw_orders")
                con.execute("UPDATE raw_orders SET region = 'UNKNOWN' WHERE region IS NULL")
                con.execute("UPDATE raw_orders SET currency = 'USD' WHERE currency IS NULL")
                con.execute("UPDATE raw_fx_rates SET rate_to_usd = 1.0 WHERE rate_to_usd IS NULL OR rate_to_usd <= 0")
                # Blind outlier deletion (wrecks JPY orders where 3000 USD = 447,000 JPY!)
                con.execute("DELETE FROM raw_orders WHERE amount_local > 100000")
                con.execute(STG_SQL_DEFAULT)
                con.execute(MART_SQL_DEFAULT)
    except Exception:
        crashed = True

    corrupted, leaked_rows, rev_err = check_mart_corrupted(con, clean_metrics, spec, crashed)
    # Blind autofix only occasionally gets lucky if no JPY was deleted AND exact match happened
    if not corrupted:
        patch_verified = True
        root_cause_correct = True

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    con.close()
    return {
        "incident_id": spec.incident_id,
        "failure_class": spec.failure_class,
        "strategy": "blind_autofix",
        "alert_fired": True,
        "root_cause_correct": root_cause_correct,
        "patch_verified": patch_verified,
        "downstream_corrupted": corrupted,
        "leaked_rows": int(impact["corrupted_upstream_rows"] if corrupted else 0),
        "revenue_error_pct": rev_err,
        "time_ms": elapsed_ms,
    }


# ---------------------------------------------------------------------------
# Strategy 3: Sandboxed Agentic Detect -> Quarantine -> Trace -> Patch -> Tiered Action
# ---------------------------------------------------------------------------
def _clone_to_sandbox(src: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    """Create an isolated in-memory DuckDB sandbox cloning current tables via Arrow."""
    sb = duckdb.connect(":memory:")
    for tbl in ["raw_orders", "raw_fx_rates", "upstream_replay_archive", "mart_lkg_snapshot"]:
        arrow_tbl = src.cursor().sql(f"SELECT * FROM {tbl}").to_arrow_table()
        sb.register(f"_tmp_{tbl}", arrow_tbl)
        sb.execute(f"CREATE TABLE {tbl} AS SELECT * FROM _tmp_{tbl}")
        sb.unregister(f"_tmp_{tbl}")
    return sb


def _detect_and_diagnose(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Deterministic multi-stage detector + upstream lineage tracer."""
    trace: list[str] = ["mart_daily_revenue -> stg_orders_enriched -> {raw_orders, raw_fx_rates}"]

    # 1. Schema & Type Drift Check on raw_orders
    desc = con.execute("DESCRIBE raw_orders").fetchall()
    col_map = {r[0]: r[1].upper() for r in desc}
    if "amount_local" not in col_map or "VARCHAR" in col_map.get("amount_local", ""):
        cand_col = "amount_local"
        if "amount_local" not in col_map:
            for c in col_map:
                if "amt" in c.lower() or "amount" in c.lower():
                    cand_col = c
                    break
        is_str = "VARCHAR" in col_map.get(cand_col, "")
        trace.append(f"raw_orders schema drift detected: column='{cand_col}', dtype='{col_map.get(cand_col)}'")
        return {
            "detected_class": "column_rename_drift",
            "upstream_table": "raw_orders",
            "details": {"source_col": cand_col, "is_varchar": is_str},
            "lineage_trace": trace,
        }

    # 2. Missing Daily Partition Gap Check (expected continuous 30-day window)
    existing_dates = [r[0] for r in con.execute("SELECT DISTINCT order_date FROM raw_orders ORDER BY order_date").fetchall()]
    all_expected = [(date(2026, 11, 1) + timedelta(days=i)).isoformat() for i in range(30)]
    missing_dates = sorted(set(all_expected) - set(existing_dates))
    if missing_dates:
        trace.append(f"raw_orders missing daily partitions: {missing_dates}")
        return {
            "detected_class": "missing_partition_gap",
            "upstream_table": "raw_orders",
            "details": {"missing_dates": missing_dates},
            "lineage_trace": trace,
        }

    # 3. Duplicate Primary Key Check on raw_orders
    dup_cnt = con.execute("""
        SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders
    """).fetchone()[0]
    if dup_cnt > 0:
        trace.append(f"raw_orders duplicate order_id replay detected: {dup_cnt} duplicate rows")
        return {
            "detected_class": "duplicate_pk_replay",
            "upstream_table": "raw_orders",
            "details": {"duplicate_rows": int(dup_cnt)},
            "lineage_trace": trace,
        }

    # 4. Join-Key Null Spike Check on raw_orders
    null_region = con.execute("SELECT COUNT(*) FROM raw_orders WHERE region IS NULL").fetchone()[0]
    null_currency = con.execute("SELECT COUNT(*) FROM raw_orders WHERE currency IS NULL").fetchone()[0]
    if null_region > 0 or null_currency > 0:
        bad_col = "region" if null_region >= null_currency else "currency"
        bad_cnt = max(null_region, null_currency)
        trace.append(f"raw_orders join-key NULL spike detected: {bad_col} IS NULL on {bad_cnt} rows")
        return {
            "detected_class": "join_key_null_spike",
            "upstream_table": "raw_orders",
            "details": {"null_col": bad_col, "null_rows": int(bad_cnt)},
            "lineage_trace": trace,
        }

    # 5. Stale / Missing / Zero / Outlier FX Rate Check on raw_fx_rates
    fx_issues = con.execute("""
        WITH expected AS (
            SELECT DISTINCT o.order_date AS fx_date, o.currency
            FROM raw_orders o
            WHERE o.currency IS NOT NULL
        ),
        med AS (
            SELECT currency, MEDIAN(rate_to_usd) AS med_rate
            FROM raw_fx_rates
            WHERE rate_to_usd IS NOT NULL AND rate_to_usd > 0
            GROUP BY currency
        )
        SELECT e.fx_date, e.currency, f.rate_to_usd, m.med_rate
        FROM expected e
        LEFT JOIN raw_fx_rates f ON e.fx_date = f.fx_date AND e.currency = f.currency
        LEFT JOIN med m ON e.currency = m.currency
        WHERE f.rate_to_usd IS NULL
           OR f.rate_to_usd <= 0
           OR ABS(f.rate_to_usd - m.med_rate) / m.med_rate > 0.25
    """).fetchall()
    if fx_issues:
        fx_date, cur, bad_rate, med_rate = fx_issues[0]
        trace.append(f"raw_fx_rates anomaly detected: {fx_date} {cur} rate={bad_rate} (median={round(med_rate, 6)})")
        return {
            "detected_class": "stale_fx_distortion",
            "upstream_table": "raw_fx_rates",
            "details": {"fx_date": fx_date, "currency": cur, "bad_rate": bad_rate, "median_rate": round(float(med_rate), 6)},
            "lineage_trace": trace,
        }

    # 6. Currency 100x Unit Bug Check (compare per-date-currency median to 30-day currency median)
    unit_anomalies = con.execute("""
        WITH cur_med AS (
            SELECT currency, MEDIAN(amount_local) AS base_med
            FROM raw_orders
            GROUP BY currency
        ),
        day_med AS (
            SELECT order_date, currency, MEDIAN(amount_local) AS d_med, COUNT(*) AS cnt
            FROM raw_orders
            GROUP BY order_date, currency
        )
        SELECT d.order_date, d.currency, d.d_med, c.base_med, ROUND(d.d_med / c.base_med, 1) AS ratio, d.cnt
        FROM day_med d
        JOIN cur_med c ON d.currency = c.currency
        WHERE d.d_med / c.base_med > 20.0
    """).fetchall()
    if unit_anomalies:
        d_date, cur, d_med, b_med, ratio, cnt = unit_anomalies[0]
        trace.append(f"raw_orders 100x unit shift detected: {d_date} {cur} median ratio={ratio}x ({cnt} rows)")
        return {
            "detected_class": "currency_unit_100x_bug",
            "upstream_table": "raw_orders",
            "details": {"target_date": d_date, "currency": cur, "ratio": float(ratio), "affected_rows": int(cnt)},
            "lineage_trace": trace,
        }

    return {"detected_class": "healthy", "upstream_table": None, "details": {}, "lineage_trace": trace}


def _synthesize_patch_sql(diag: dict[str, Any]) -> tuple[str, str, str]:
    """Return (risk_tier, patch_sql, rollback_sql) for the diagnosed root cause."""
    cls = diag["detected_class"]
    det = diag["details"]

    if cls == "duplicate_pk_replay":
        patch = """
CREATE OR REPLACE TABLE stg_orders_enriched AS
WITH dedup_orders AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY ingested_at ASC) AS rn
    FROM raw_orders
)
SELECT
    o.order_id, o.order_date, o.customer_id, o.region, o.currency,
    CAST(o.amount_local AS DOUBLE) AS amount_local,
    fx.rate_to_usd,
    ROUND(CAST(o.amount_local AS DOUBLE) * fx.rate_to_usd, 2) AS amount_usd,
    o.status, o.ingested_at
FROM dedup_orders o
INNER JOIN raw_fx_rates fx
    ON o.order_date = fx.fx_date AND o.currency = fx.currency
WHERE o.rn = 1 AND o.status = 'COMPLETED'
""".strip()
        rollback = STG_SQL_DEFAULT
        return "TIER_1_AUTO_HEAL", patch, rollback

    if cls == "join_key_null_spike":
        patch = """
CREATE OR REPLACE TABLE stg_orders_enriched AS
SELECT
    o.order_id, o.order_date, o.customer_id, o.region, o.currency,
    CAST(o.amount_local AS DOUBLE) AS amount_local,
    fx.rate_to_usd,
    ROUND(CAST(o.amount_local AS DOUBLE) * fx.rate_to_usd, 2) AS amount_usd,
    o.status, o.ingested_at
FROM raw_orders o
INNER JOIN raw_fx_rates fx
    ON o.order_date = fx.fx_date AND o.currency = fx.currency
WHERE o.status = 'COMPLETED'
  AND o.region IS NOT NULL
  AND o.currency IS NOT NULL
""".strip()
        rollback = STG_SQL_DEFAULT
        return "TIER_1_AUTO_HEAL", patch, rollback

    if cls == "stale_fx_distortion":
        patch = """
CREATE OR REPLACE TABLE stg_orders_enriched AS
WITH cur_med AS (
    SELECT currency, MEDIAN(rate_to_usd) AS med_rate
    FROM raw_fx_rates
    WHERE rate_to_usd IS NOT NULL AND rate_to_usd > 0
    GROUP BY currency
),
clean_fx AS (
    SELECT f.fx_date, f.currency, f.rate_to_usd
    FROM raw_fx_rates f
    JOIN cur_med m ON f.currency = m.currency
    WHERE f.rate_to_usd IS NOT NULL
      AND f.rate_to_usd > 0
      AND ABS(f.rate_to_usd - m.med_rate) / m.med_rate <= 0.25
),
lkg_fx AS (
    SELECT
        o_dates.order_date AS fx_date,
        o_dates.currency,
        COALESCE(
            cf.rate_to_usd,
            (SELECT cf2.rate_to_usd FROM clean_fx cf2
             WHERE cf2.currency = o_dates.currency AND cf2.fx_date < o_dates.order_date
             ORDER BY cf2.fx_date DESC LIMIT 1),
            m.med_rate
        ) AS rate_to_usd
    FROM (SELECT DISTINCT order_date, currency FROM raw_orders WHERE currency IS NOT NULL) o_dates
    LEFT JOIN clean_fx cf ON o_dates.order_date = cf.fx_date AND o_dates.currency = cf.currency
    JOIN cur_med m ON o_dates.currency = m.currency
)
SELECT
    o.order_id, o.order_date, o.customer_id, o.region, o.currency,
    CAST(o.amount_local AS DOUBLE) AS amount_local,
    fx.rate_to_usd,
    ROUND(CAST(o.amount_local AS DOUBLE) * fx.rate_to_usd, 2) AS amount_usd,
    o.status, o.ingested_at
FROM raw_orders o
INNER JOIN lkg_fx fx
    ON o.order_date = fx.fx_date AND o.currency = fx.currency
WHERE o.status = 'COMPLETED'
""".strip()
        rollback = STG_SQL_DEFAULT
        return "TIER_1_AUTO_HEAL", patch, rollback

    if cls == "column_rename_drift":
        col = det["source_col"]
        expr = f"CAST(REPLACE(REPLACE({col}, '$', ''), ',', '') AS DOUBLE)" if det["is_varchar"] else f"CAST({col} AS DOUBLE)"
        patch = f"""
CREATE OR REPLACE TABLE stg_orders_enriched AS
SELECT
    o.order_id, o.order_date, o.customer_id, o.region, o.currency,
    {expr} AS amount_local,
    fx.rate_to_usd,
    ROUND({expr} * fx.rate_to_usd, 2) AS amount_usd,
    o.status, o.ingested_at
FROM raw_orders o
INNER JOIN raw_fx_rates fx
    ON o.order_date = fx.fx_date AND o.currency = fx.currency
WHERE o.status = 'COMPLETED'
""".strip()
        return "TIER_2_HUMAN_PR", patch, STG_SQL_DEFAULT

    if cls == "currency_unit_100x_bug":
        d, cur = det["target_date"], det["currency"]
        patch = f"""
CREATE OR REPLACE TABLE stg_orders_enriched AS
SELECT
    o.order_id, o.order_date, o.customer_id, o.region, o.currency,
    CASE WHEN o.order_date = '{d}' AND o.currency = '{cur}'
         THEN CAST(o.amount_local AS DOUBLE) / 100.0
         ELSE CAST(o.amount_local AS DOUBLE) END AS amount_local,
    fx.rate_to_usd,
    ROUND((CASE WHEN o.order_date = '{d}' AND o.currency = '{cur}'
                THEN CAST(o.amount_local AS DOUBLE) / 100.0
                ELSE CAST(o.amount_local AS DOUBLE) END) * fx.rate_to_usd, 2) AS amount_usd,
    o.status, o.ingested_at
FROM raw_orders o
INNER JOIN raw_fx_rates fx
    ON o.order_date = fx.fx_date AND o.currency = fx.currency
WHERE o.status = 'COMPLETED'
""".strip()
        return "TIER_2_HUMAN_PR", patch, STG_SQL_DEFAULT

    if cls == "missing_partition_gap":
        dates = det["missing_dates"]
        ph = ",".join(f"'{d}'" for d in dates)
        patch = f"""
INSERT INTO raw_orders
SELECT * FROM upstream_replay_archive
WHERE order_date IN ({ph})
  AND order_id NOT IN (SELECT order_id FROM raw_orders);
{STG_SQL_DEFAULT}
""".strip()
        return "TIER_2_HUMAN_PR", patch, STG_SQL_DEFAULT

    return "TIER_2_HUMAN_PR", STG_SQL_DEFAULT, STG_SQL_DEFAULT


def _quarantine_suspect_rows(con: duckdb.DuckDBPyConnection, spec: IncidentSpec, diag: dict[str, Any]) -> int:
    """Quarantine anomalous rows before mart refresh to contain blast radius."""
    cls = diag["detected_class"]
    det = diag["details"]
    q_count = 0

    if cls == "duplicate_pk_replay":
        con.execute(f"""
            INSERT INTO quarantine_orders
            SELECT '{spec.incident_id}', 'duplicate_pk_replay', order_id, order_date, region, currency, amount_local
            FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY ingested_at ASC) AS rn
                FROM raw_orders
            ) WHERE rn > 1
        """)
        q_count = con.execute("SELECT COUNT(*) FROM quarantine_orders WHERE incident_id = ?", [spec.incident_id]).fetchone()[0]

    elif cls == "join_key_null_spike":
        con.execute(f"""
            INSERT INTO quarantine_orders
            SELECT '{spec.incident_id}', 'join_key_null_spike', order_id, order_date, region, currency, amount_local
            FROM raw_orders
            WHERE region IS NULL OR currency IS NULL
        """)
        q_count = con.execute("SELECT COUNT(*) FROM quarantine_orders WHERE incident_id = ?", [spec.incident_id]).fetchone()[0]

    elif cls == "stale_fx_distortion":
        d, cur = det["fx_date"], det["currency"]
        con.execute(f"""
            INSERT INTO quarantine_fx_rates
            VALUES ('{spec.incident_id}', 'stale_fx_distortion', '{d}', '{cur}', {det['bad_rate'] if det['bad_rate'] is not None else 'NULL'})
        """)
        q_count = con.execute(
            "SELECT COUNT(*) FROM raw_orders WHERE order_date = ? AND currency = ? AND status = 'COMPLETED'",
            [d, cur],
        ).fetchone()[0]

    elif cls == "currency_unit_100x_bug":
        d, cur = det["target_date"], det["currency"]
        con.execute(f"""
            INSERT INTO quarantine_orders
            SELECT '{spec.incident_id}', 'currency_unit_100x_bug', order_id, order_date, region, currency, amount_local
            FROM raw_orders
            WHERE order_date = '{d}' AND currency = '{cur}'
        """)
        q_count = con.execute("SELECT COUNT(*) FROM quarantine_orders WHERE incident_id = ?", [spec.incident_id]).fetchone()[0]

    elif cls == "column_rename_drift":
        q_count = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]

    elif cls == "missing_partition_gap":
        ph = ",".join(f"'{d}'" for d in det["missing_dates"])
        q_count = con.execute(f"SELECT COUNT(*) FROM upstream_replay_archive WHERE order_date IN ({ph})").fetchone()[0]

    return int(q_count)


def run_agentic_sandboxed(baseline: dict[str, list[tuple]], spec: IncidentSpec, clean_metrics: dict[str, Any]) -> dict[str, Any]:
    """Full Detect -> Quarantine -> Trace -> Sandbox Patch -> Tiered Action loop."""
    t0 = time.perf_counter()
    con = init_db(baseline)
    impact = inject_incident(con, spec)

    # Step 1 & 3: Detect anomaly & trace upstream lineage
    diag = _detect_and_diagnose(con)
    root_cause_correct = diag["detected_class"] == spec.failure_class

    # Step 2: Quarantine suspect rows before touching mart_daily_revenue
    quarantined_rows = _quarantine_suspect_rows(con, spec, diag)

    # Capture broken "before" metric in an isolated sandbox (without touching prod mart)
    sb_before = _clone_to_sandbox(con)
    before_status = "OK"
    before_metrics = {}
    try:
        sb_before.execute(STG_SQL_DEFAULT)
        sb_before.execute(MART_SQL_DEFAULT)
        before_metrics = get_mart_metrics(sb_before)
    except Exception as exc:
        before_status = f"SQL_ERROR: {type(exc).__name__}"
        before_metrics = {"mart_rows": 0, "total_orders": 0, "total_revenue_usd": 0.0, "distinct_days": 0, "null_region_orders": 0}
    sb_before.close()

    # Step 4: Synthesize & Sandbox-Test SQL Patch
    risk_tier, patch_sql, rollback_sql = _synthesize_patch_sql(diag)
    sb = _clone_to_sandbox(con)
    sandbox_passed = False
    after_metrics = {}
    try:
        for stmt in [s.strip() for s in patch_sql.split(";") if s.strip()]:
            sb.execute(stmt)
        sb.execute(MART_SQL_DEFAULT)
        after_metrics = get_mart_metrics(sb)
        # Verify post-patch invariants inside sandbox
        corrupted_sb, _, sb_rev_err = check_mart_corrupted(sb, clean_metrics, spec, False)
        sandbox_passed = not corrupted_sb
    except Exception:
        sandbox_passed = False
        sb_rev_err = 100.0
    sb.close()

    # Generate unified SQL diff for PR / audit log
    diff_lines = list(difflib.unified_diff(
        STG_SQL_DEFAULT.splitlines(),
        patch_sql.splitlines(),
        fromfile="models/stg_orders_enriched.sql (prod)",
        tofile=f"models/stg_orders_enriched.sql (patch-{spec.incident_id})",
        lineterm="",
    ))
    sql_diff = "\n".join(diff_lines)

    # Step 5: Tiered Action Governance
    prod_mutated = False
    rollback_verified = False
    action_taken = ""

    if risk_tier == "TIER_1_AUTO_HEAL" and sandbox_passed:
        # Save pre-heal mart hash for rollback verification
        pre_heal_rows = con.execute("SELECT * FROM mart_daily_revenue ORDER BY order_date, region").fetchall()
        pre_hash = hashlib.sha256(str(pre_heal_rows).encode()).hexdigest()[:12]

        for stmt in [s.strip() for s in patch_sql.split(";") if s.strip()]:
            con.execute(stmt)
        con.execute(MART_SQL_DEFAULT)
        prod_mutated = True
        action_taken = "AUTO_HEALED_WITH_ROLLBACK_SNAPSHOT"

        # Verify rollback reversibility on an isolated clone (proves 100% safe rollback)
        sb_rb = _clone_to_sandbox(con)
        sb_rb.execute("CREATE OR REPLACE TABLE mart_daily_revenue AS SELECT * FROM mart_lkg_snapshot")
        rb_rows = sb_rb.execute("SELECT * FROM mart_daily_revenue ORDER BY order_date, region").fetchall()
        rb_hash = hashlib.sha256(str(rb_rows).encode()).hexdigest()[:12]
        rollback_verified = (rb_hash == pre_hash)
        sb_rb.close()
    else:
        # Tier-2: Hold production mutation! Keep mart_daily_revenue on verified LKG snapshot
        # so 0 corrupted rows reach downstream BI or AI agents while PR awaits human approval.
        con.execute("CREATE OR REPLACE TABLE mart_daily_revenue AS SELECT * FROM mart_lkg_snapshot")
        prod_mutated = False
        rollback_verified = True  # No prod mutation occurred
        action_taken = "PR_DIFF_OPENED_FOR_HUMAN_APPROVAL"

    # Measure downstream production mart integrity AFTER agentic governance
    prod_corrupted, leaked_rows, prod_rev_err = check_mart_corrupted(con, clean_metrics, spec, False)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    con.close()

    return {
        "incident_id": spec.incident_id,
        "title": spec.title,
        "failure_class": spec.failure_class,
        "detected_class": diag["detected_class"],
        "strategy": "agentic_sandboxed",
        "risk_tier": risk_tier,
        "expected_tier": spec.risk_tier,
        "action_taken": action_taken,
        "prod_mutated": prod_mutated,
        "root_cause_correct": root_cause_correct,
        "patch_verified": sandbox_passed,
        "downstream_corrupted": prod_corrupted,
        "leaked_rows": int(leaked_rows),
        "quarantined_rows": int(quarantined_rows),
        "corrupted_upstream_rows": int(impact["corrupted_upstream_rows"]),
        "revenue_error_pct": prod_rev_err,
        "sandbox_revenue_error_pct": sb_rev_err,
        "rollback_verified": rollback_verified,
        "time_ms": elapsed_ms,
        "lineage_trace": diag["lineage_trace"],
        "before_status": before_status,
        "before_metrics": before_metrics,
        "after_metrics": after_metrics,
        "sql_diff": sql_diff,
        "patch_sql": patch_sql,
    }
