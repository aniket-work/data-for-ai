"""Run Lesson 86 3-Part ODCS Data Contracts Benchmark on Vespera Grid Mobility."""
from __future__ import annotations
import json
from pathlib import Path
import time
import duckdb
from generate_warehouse import ANCHOR_UTC, DB_PATH, build_warehouse
from odcs_engine import (
    generate_semantic_view_sql,
    load_contracts,
    validate_contract_against_duckdb,
)
from text2sql_eval import run_text2sql_benchmark

BASE = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = BASE / "contracts"
OUT_JSON = BASE / "data" / "benchmark_results.json"
GEN_SQL = BASE / "data" / "generated_semantic_views.sql"


def run_exp1_ci_breaking_changes(con: duckdb.DuckDBPyConnection, contracts: dict) -> dict:
    """Inject 6 realistic upstream producer failures into staging copies and compare No Contract vs ODCS Gate."""
    sessions_contract = contracts["fct_chg_02"]

    baseline = validate_contract_against_duckdb(con, sessions_contract, ANCHOR_UTC, "fct_chg_02")
    clean_rev_usd = con.execute("SELECT ROUND(SUM(amt_c)/100.0, 2) FROM fct_chg_02 WHERE st_cd = 1").fetchone()[0]
    clean_kwh = con.execute("SELECT ROUND(SUM(e_wh)/1000.0, 2) FROM fct_chg_02 WHERE st_cd = 1").fetchone()[0]

    scenarios = []

    def test_scenario(code: str, name: str, setup_sql: str, raw_impact: str):
        tbl = f"stg_{code}"
        con.execute(f"DROP TABLE IF EXISTS {tbl}")
        con.execute(f"CREATE TABLE {tbl} AS SELECT * FROM fct_chg_02")
        con.execute(setup_sql.format(tbl=tbl))
        res = validate_contract_against_duckdb(con, sessions_contract, ANCHOR_UTC, tbl)
        failed_ids = [c["check_id"] for c in res["checks"] if not c["passed"]]
        first_fail = next((c["detail"] for c in res["checks"] if not c["passed"]), "Passed")
        con.execute(f"DROP TABLE IF EXISTS {tbl}")
        scenarios.append({
            "code": code,
            "name": name,
            "no_contract_caught": False,
            "odcs_gate_caught": not res["passed"],
            "failed_rules": failed_ids,
            "first_error": first_fail,
            "elapsed_ms": res["elapsed_ms"],
            "downstream_impact_if_uncaught": raw_impact,
        })

    test_scenario(
        "col_rename",
        "Silent Column Rename (amt_c to gross_amt_c)",
        "ALTER TABLE {tbl} RENAME COLUMN amt_c TO gross_amt_c",
        f"Billing dashboards crash or report USD 0.00 instead of USD {clean_rev_usd:,.2f}",
    )

    test_scenario(
        "unit_drift",
        "Silent Unit Drift (e_wh Wh to kWh, 1000x drop)",
        "UPDATE {tbl} SET e_wh = CAST(ROUND(e_wh / 1000.0) AS INTEGER)",
        f"Total energy silently collapses 99.9% ({clean_kwh:,.1f} kWh to {clean_kwh/1000.0:,.2f} kWh)",
    )

    test_scenario(
        "enum_drift",
        "Undocumented Enum Drift (st_cd = 9 in 14% rows)",
        "UPDATE {tbl} SET st_cd = 9 WHERE hash(s_id) % 100 < 14",
        "840+ sessions silently vanish from completed/aborted/faulted KPIs",
    )

    test_scenario(
        "null_spike",
        "Foreign Key Null-Rate Spike (h_id NULL in 11.4% rows)",
        "UPDATE {tbl} SET h_id = NULL WHERE hash(s_id) % 1000 < 114",
        "11.4% of sessions silently dropped on INNER JOIN to dim_hub_01",
    )

    test_scenario(
        "sla_breach",
        "SLA Freshness Breach (185 min stale vs 30 min SLA)",
        "UPDATE {tbl} SET ts_utc = ts_utc - INTERVAL 180 MINUTE",
        "AI operations agent answers live grid questions on 3-hour-old data",
    )

    test_scenario(
        "pii_leak",
        "Unmasked PII Leak (raw email & phone in analytics zone)",
        "UPDATE {tbl} SET drv_em = 'driver042@example.invalid', drv_ph = '555-0199' WHERE hash(s_id) % 100 < 5",
        "~300 raw driver emails & phone numbers exposed to AI & BI tools",
    )

    caught = sum(1 for s in scenarios if s["odcs_gate_caught"])
    avg_ms = round(sum(s["elapsed_ms"] for s in scenarios) / len(scenarios), 2)
    return {
        "baseline_clean_passed": baseline["passed"],
        "baseline_checks": baseline["total_checks"],
        "baseline_elapsed_ms": baseline["elapsed_ms"],
        "total_failures_injected": len(scenarios),
        "no_contract_caught": 0,
        "odcs_gate_caught": caught,
        "odcs_catch_rate_pct": round(100.0 * caught / len(scenarios), 1),
        "avg_gate_latency_ms": avg_ms,
        "scenarios": scenarios,
    }


def run_exp3_pipeline_codegen(con: duckdb.DuckDBPyConnection, contracts: dict) -> dict:
    """Auto-generate semantic SQL views & execute full contract validation suite across all 4 tables."""
    t0 = time.perf_counter()
    sql_blocks = []
    view_summaries = []
    validation_reports = []

    for tbl_name, contract in contracts.items():
        view_sql = generate_semantic_view_sql(contract, role="analytics_ai_agent")
        sql_blocks.append(view_sql)
        con.execute(view_sql)

        view_name = f"v_{contract.table.name}"
        cols = [r[0] for r in con.execute(f"DESCRIBE {view_name}").fetchall()]
        row_cnt = con.execute(f"SELECT COUNT(*) FROM {view_name}").fetchone()[0]
        pii_redacted = [c for c in cols if c.endswith("_masked")]

        rep = validate_contract_against_duckdb(con, contract, ANCHOR_UTC)
        validation_reports.append(rep)
        view_summaries.append({
            "contract_id": contract.id,
            "source_table": tbl_name,
            "generated_view": view_name,
            "columns": cols,
            "row_count": row_cnt,
            "pii_columns_redacted": pii_redacted,
            "checks_passed": rep["total_checks"] - rep["failed_checks"],
            "checks_total": rep["total_checks"],
        })

    GEN_SQL.write_text("\n\n".join(sql_blocks), encoding="utf-8")
    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    total_checks = sum(r["total_checks"] for r in validation_reports)
    passed_checks = sum(r["total_checks"] - r["failed_checks"] for r in validation_reports)
    total_pii_masked = sum(len(v["pii_columns_redacted"]) for v in view_summaries)

    sem_kpi = con.execute("""
        SELECT
            ROUND(SUM(revenue_usd), 2) AS total_rev_usd,
            ROUND(SUM(energy_kwh), 2) AS total_kwh,
            ROUND(AVG(duration_min), 2) AS avg_dur_min
        FROM v_charging_sessions
        WHERE session_status = 'completed'
    """).fetchone()

    return {
        "contracts_compiled": len(contracts),
        "views_generated": len(view_summaries),
        "total_quality_and_sla_checks": total_checks,
        "checks_passed": passed_checks,
        "pii_columns_auto_redacted": total_pii_masked,
        "total_codegen_and_verify_ms": total_ms,
        "semantic_view_sample_kpi": {
            "completed_revenue_usd": float(sem_kpi[0]),
            "completed_energy_kwh": float(sem_kpi[1]),
            "completed_avg_duration_min": float(sem_kpi[2]),
        },
        "views": view_summaries,
    }


def main():
    if not DB_PATH.exists():
        build_warehouse(DB_PATH)
    contracts = load_contracts(CONTRACTS_DIR)
    con = duckdb.connect(str(DB_PATH))

    exp1 = run_exp1_ci_breaking_changes(con, contracts)
    exp2 = run_text2sql_benchmark(con, contracts)
    exp3 = run_exp3_pipeline_codegen(con, contracts)
    con.close()

    results = {
        "company": "Vespera Grid Mobility",
        "odcs_version": "v3.0.2",
        "warehouse_tables": 4,
        "exp1_ci_gate": exp1,
        "exp2_text2sql": exp2,
        "exp3_pipeline_codegen": exp3,
    }
    OUT_JSON.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")

    print("=== EXP 1: CI BREAKING-CHANGE GATE ===")
    print(f"Baseline clean: passed={exp1['baseline_clean_passed']} ({exp1['baseline_checks']} checks in {exp1['baseline_elapsed_ms']} ms)")
    print(f"No Contract caught: {exp1['no_contract_caught']}/{exp1['total_failures_injected']} (0.0%)")
    print(f"ODCS Gate caught:   {exp1['odcs_gate_caught']}/{exp1['total_failures_injected']} ({exp1['odcs_catch_rate_pct']}%) | avg {exp1['avg_gate_latency_ms']} ms")
    for s in exp1["scenarios"]:
        print(f"  - [{s['code']}] caught={s['odcs_gate_caught']} rules={s['failed_rules']} ({s['elapsed_ms']} ms)")

    print("\n=== EXP 2: BARE DDL vs ODCS TEXT-TO-SQL (36 QUERIES) ===")
    print(f"Bare DDL accuracy: {exp2['bare_ddl_correct']}/{exp2['total_queries']} ({exp2['bare_ddl_accuracy_pct']}%) | unit_err={exp2['bare_unit_errors']} enum_err={exp2['bare_enum_errors']} pii_leaks={exp2['bare_pii_violations']}")
    print(f"ODCS accuracy:     {exp2['odcs_correct']}/{exp2['total_queries']} ({exp2['odcs_accuracy_pct']}%) | pii_leaks={exp2['odcs_pii_violations']}")
    for cat, st in exp2["by_category"].items():
        print(f"  - {cat:18s}: Bare {st['bare_ok']}/{st['total']} -> ODCS {st['odcs_ok']}/{st['total']}")

    print("\n=== EXP 3: CONTRACT-DRIVEN PIPELINE CODEGEN ===")
    print(f"Compiled {exp3['contracts_compiled']} ODCS contracts -> {exp3['views_generated']} views, {exp3['checks_passed']}/{exp3['total_quality_and_sla_checks']} checks passed, {exp3['pii_columns_auto_redacted']} PII cols auto-redacted in {exp3['total_codegen_and_verify_ms']} ms")
    print(f"Sample KPI from v_charging_sessions: {exp3['semantic_view_sample_kpi']}")


if __name__ == "__main__":
    main()
