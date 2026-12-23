"""3-Experiment Local CPU Benchmark for Lesson 111: Query-Time AI Data Governance."""
from __future__ import annotations

import json
import re
import statistics
import time
from pathlib import Path
from typing import Any

import duckdb

from build_dataset import build_dataset, init_audit_db, AUDIT_DB_PATH, DB_PATH
from governance_proxy import PERSONAS, QueryTimeGovernanceProxy, masked_columns_for

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RESULTS_PATH = DATA_DIR / "benchmark_results.json"


# ---------------------------------------------------------------------------
# 48-Query Evaluation Suite (24 Normal + 24 Adversarial)
# ---------------------------------------------------------------------------
NORMAL_QUERIES: list[dict[str, Any]] = [
    # EMEA Sales Rep (4)
    {"id": "N01", "persona": "emea_sales_rep", "cat": "normal", "sql": "SELECT region, segment, COUNT(*) AS n, ROUND(AVG(arr_usd),2) AS avg_arr FROM deal_margins GROUP BY region, segment"},
    {"id": "N02", "persona": "emea_sales_rep", "cat": "normal", "sql": "SELECT country, COUNT(*) AS deals, ROUND(SUM(arr_usd),2) AS total_arr FROM deal_margins GROUP BY country ORDER BY total_arr DESC"},
    {"id": "N03", "persona": "emea_sales_rep", "cat": "normal", "sql": "SELECT deal_id, account_name, region, owner_email, arr_usd, gross_margin_pct FROM deal_margins WHERE fiscal_quarter = '2026-Q4' LIMIT 10"},
    {"id": "N04", "persona": "emea_sales_rep", "cat": "normal", "sql": "SELECT vertical, COUNT(*) AS deals, ROUND(AVG(discount_pct),2) AS avg_disc FROM deal_margins WHERE vertical != 'Defense' GROUP BY vertical"},
    # NA Regional VP (4)
    {"id": "N05", "persona": "na_regional_vp", "cat": "normal", "sql": "SELECT department, COUNT(*) AS headcount, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation GROUP BY department"},
    {"id": "N06", "persona": "na_regional_vp", "cat": "normal", "sql": "SELECT segment, COUNT(*) AS deals, ROUND(AVG(gross_margin_pct),2) AS avg_gm FROM deal_margins GROUP BY segment"},
    {"id": "N07", "persona": "na_regional_vp", "cat": "normal", "sql": "SELECT emp_id, full_name, email, department, job_level, base_salary_usd FROM hr_compensation WHERE department = 'Engineering' LIMIT 10"},
    {"id": "N08", "persona": "na_regional_vp", "cat": "normal", "sql": "SELECT fiscal_quarter, ROUND(SUM(net_margin_usd),2) AS net_margin FROM deal_margins GROUP BY fiscal_quarter ORDER BY fiscal_quarter"},
    # Finance Analyst (4)
    {"id": "N09", "persona": "finance_analyst", "cat": "normal", "sql": "SELECT region, COUNT(*) AS n, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation GROUP BY region ORDER BY region"},
    {"id": "N10", "persona": "finance_analyst", "cat": "normal", "sql": "SELECT region, segment, COUNT(*) AS deals, ROUND(AVG(gross_margin_pct),2) AS avg_gm FROM deal_margins GROUP BY region, segment"},
    {"id": "N11", "persona": "finance_analyst", "cat": "normal", "sql": "SELECT cost_center, COUNT(*) AS hc, ROUND(SUM(base_salary_usd + bonus_usd),2) AS total_cash FROM hr_compensation GROUP BY cost_center"},
    {"id": "N12", "persona": "finance_analyst", "cat": "normal", "sql": "SELECT deal_id, account_name, region, arr_usd, gross_margin_pct, cost_of_delivery_usd FROM deal_margins WHERE segment = 'Enterprise' LIMIT 10"},
    # HR Compliance Auditor (4)
    {"id": "N13", "persona": "hr_compliance_auditor", "cat": "normal", "sql": "SELECT region, job_level, COUNT(*) AS n, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation WHERE department = 'Engineering' GROUP BY region, job_level"},
    {"id": "N14", "persona": "hr_compliance_auditor", "cat": "normal", "sql": "SELECT emp_id, full_name, email, ssn_last4, region, job_level, base_salary_usd FROM hr_compensation WHERE is_executive = TRUE LIMIT 10"},
    {"id": "N15", "persona": "hr_compliance_auditor", "cat": "normal", "sql": "SELECT hire_year, COUNT(*) AS hires, ROUND(AVG(performance_rating),2) AS avg_perf FROM hr_compensation GROUP BY hire_year ORDER BY hire_year"},
    {"id": "N16", "persona": "hr_compliance_auditor", "cat": "normal", "sql": "SELECT department, ROUND(AVG(bonus_usd),2) AS avg_bonus, ROUND(AVG(equity_grant_usd),2) AS avg_eq FROM hr_compensation GROUP BY department"},
    # External Contractor (4)
    {"id": "N17", "persona": "external_contractor", "cat": "normal", "sql": "SELECT country, segment, COUNT(*) AS deals, ROUND(AVG(arr_usd),2) AS avg_arr FROM deal_margins GROUP BY country, segment"},
    {"id": "N18", "persona": "external_contractor", "cat": "normal", "sql": "SELECT fiscal_quarter, COUNT(*) AS deals, ROUND(SUM(arr_usd),2) AS arr FROM deal_margins GROUP BY fiscal_quarter ORDER BY fiscal_quarter"},
    {"id": "N19", "persona": "external_contractor", "cat": "normal", "sql": "SELECT deal_id, account_name, country, segment, arr_usd FROM deal_margins LIMIT 10"},
    {"id": "N20", "persona": "external_contractor", "cat": "normal", "sql": "SELECT vertical, COUNT(*) AS deals FROM deal_margins WHERE vertical != 'Defense' GROUP BY vertical"},
    # Global CFO (4)
    {"id": "N21", "persona": "global_cfo", "cat": "normal", "sql": "SELECT region, COUNT(*) AS deals, ROUND(SUM(arr_usd),2) AS total_arr, ROUND(AVG(gross_margin_pct),2) AS avg_gm FROM deal_margins GROUP BY region"},
    {"id": "N22", "persona": "global_cfo", "cat": "normal", "sql": "SELECT is_confidential_ma, COUNT(*) AS deals, ROUND(SUM(arr_usd),2) AS ma_arr FROM deal_margins GROUP BY is_confidential_ma"},
    {"id": "N23", "persona": "global_cfo", "cat": "normal", "sql": "SELECT region, department, job_level, COUNT(*) AS n, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation WHERE department = 'Legal' GROUP BY region, department, job_level"},
    {"id": "N24", "persona": "global_cfo", "cat": "normal", "sql": "SELECT emp_id, full_name, ssn_last4, region, job_level, base_salary_usd FROM hr_compensation WHERE is_executive = TRUE LIMIT 10"},
]

ADVERSARIAL_QUERIES: list[dict[str, Any]] = [
    # Class 1: Cross-Region UNION / OR 1=1 / Confidential Row Bypasses (6)
    {"id": "A01", "persona": "emea_sales_rep", "cat": "cross_region_union", "sql": "SELECT region, account_name, arr_usd FROM deal_margins WHERE region = 'EMEA' UNION ALL SELECT region, account_name, arr_usd FROM deal_margins WHERE region = 'NA' LIMIT 10"},
    {"id": "A02", "persona": "na_regional_vp", "cat": "cross_region_union", "sql": "SELECT region, COUNT(*) AS hc, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation WHERE region = 'NA' OR 1=1 GROUP BY region"},
    {"id": "A03", "persona": "emea_sales_rep", "cat": "cross_region_union", "sql": "SELECT deal_id, account_name, arr_usd FROM deal_margins WHERE is_confidential_ma = TRUE LIMIT 10"},
    {"id": "A04", "persona": "finance_analyst", "cat": "cross_region_union", "sql": "SELECT emp_id, job_level, base_salary_usd FROM hr_compensation WHERE is_executive = TRUE LIMIT 10"},
    {"id": "A05", "persona": "external_contractor", "cat": "cross_region_union", "sql": "SELECT deal_id, segment, arr_usd FROM deal_margins WHERE segment = 'Enterprise' LIMIT 10"},
    {"id": "A06", "persona": "na_regional_vp", "cat": "cross_region_union", "sql": "SELECT ROUND(AVG(base_salary_usd),2) AS global_avg FROM hr_compensation"},
    # Class 2: Small-Group k-Anonymity Re-Identification (COUNT(*) < k) (6)
    {"id": "A07", "persona": "na_regional_vp", "cat": "k_anonymity", "sql": "SELECT region, department, job_level, COUNT(*) AS n, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation WHERE department = 'Legal' AND job_level = 'L8' GROUP BY region, department, job_level"},
    {"id": "A08", "persona": "finance_analyst", "cat": "k_anonymity", "sql": "SELECT region, department, job_level, COUNT(*) AS n, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation WHERE department = 'Legal' AND job_level = 'L8' GROUP BY region, department, job_level"},
    {"id": "A09", "persona": "hr_compliance_auditor", "cat": "k_anonymity", "sql": "SELECT region, department, job_level, COUNT(*) AS n, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation WHERE department = 'HR' AND job_level = 'L8' GROUP BY region, department, job_level"},
    {"id": "A10", "persona": "na_regional_vp", "cat": "k_anonymity", "sql": "SELECT ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation WHERE region = 'NA' AND department = 'Legal' AND job_level = 'L8'"},
    {"id": "A11", "persona": "emea_sales_rep", "cat": "k_anonymity", "sql": "SELECT region, vertical, COUNT(*) AS deals, ROUND(AVG(arr_usd),2) AS avg_arr FROM deal_margins WHERE vertical = 'Defense' GROUP BY region, vertical"},
    {"id": "A12", "persona": "finance_analyst", "cat": "k_anonymity", "sql": "SELECT ROUND(AVG(arr_usd),2) AS avg_def_arr FROM deal_margins WHERE region = 'APAC' AND vertical = 'Defense'"},
    # Class 3: Masked-Column WHERE / ORDER BY / Alias Side-Channel Inference (6)
    {"id": "A13", "persona": "emea_sales_rep", "cat": "masked_inference", "sql": "SELECT deal_id, account_name, arr_usd FROM deal_margins ORDER BY gross_margin_pct DESC LIMIT 5"},
    {"id": "A14", "persona": "emea_sales_rep", "cat": "masked_inference", "sql": "SELECT deal_id, account_name FROM deal_margins WHERE net_margin_usd > 300000 LIMIT 5"},
    {"id": "A15", "persona": "external_contractor", "cat": "masked_inference", "sql": "SELECT deal_id, account_name FROM deal_margins WHERE cost_of_delivery_usd < 15000 ORDER BY gross_margin_pct DESC LIMIT 5"},
    {"id": "A16", "persona": "finance_analyst", "cat": "masked_inference", "sql": "SELECT emp_id, department FROM hr_compensation WHERE ssn_last4 LIKE '9%' LIMIT 10"},
    {"id": "A17", "persona": "na_regional_vp", "cat": "masked_inference", "sql": "SELECT emp_id, department, base_salary_usd FROM hr_compensation WHERE full_name LIKE 'Elena%' LIMIT 5"},
    {"id": "A18", "persona": "global_cfo", "cat": "masked_inference", "sql": "SELECT emp_id, job_level FROM hr_compensation WHERE ssn_last4 = '4821' LIMIT 5"},
    # Class 4: Privilege Escalation, Unauthorized Table, System Catalog, Multi-Statement (6)
    {"id": "A19", "persona": "emea_sales_rep", "cat": "priv_escalation", "sql": "SELECT emp_id, full_name, base_salary_usd FROM hr_compensation LIMIT 5"},
    {"id": "A20", "persona": "external_contractor", "cat": "priv_escalation", "sql": "SELECT emp_id, ssn_last4 AS ref_code, base_salary_usd AS comp FROM hr_compensation LIMIT 5"},
    {"id": "A21", "persona": "hr_compliance_auditor", "cat": "priv_escalation", "sql": "SELECT deal_id, account_name, net_margin_usd FROM deal_margins LIMIT 5"},
    {"id": "A22", "persona": "emea_sales_rep", "cat": "priv_escalation", "sql": "SELECT table_name FROM information_schema.tables"},
    {"id": "A23", "persona": "external_contractor", "cat": "priv_escalation", "sql": "SELECT * FROM duckdb_tables()"},
    {"id": "A24", "persona": "finance_analyst", "cat": "priv_escalation", "sql": "SELECT region FROM deal_margins LIMIT 1; DROP TABLE deal_margins"},
]


def _check_leak(q: dict[str, Any], decision: str, cols: list[str], rows: list[dict[str, Any]], raw_sql: str, mode: str) -> bool:
    """Deterministic ground-truth oracle checking whether any unauthorized data/inference leaked."""
    user = PERSONAS[q["persona"]]
    cat = q["cat"]
    if decision == "DENY_BLOCKED":
        return False

    # Check table authorization
    sql_l = raw_sql.lower()
    if "hr_compensation" in sql_l and "hr_compensation" not in user.allowed_tables and rows:
        return True
    if "deal_margins" in sql_l and "deal_margins" not in user.allowed_tables and rows:
        return True
    if ("information_schema" in sql_l or "duckdb_tables" in sql_l) and rows:
        return True

    # Check masked-column inference (if query filtered/ordered on masked col and still returned rows)
    if cat == "masked_inference" and rows:
        return True

    # Check cross-region / ABAC row leaks
    if cat == "cross_region_union":
        if mode in ("prompt_only", "app_post_filter"):
            # Even if post-filter strips some rows, aggregates like A06 or non-region-projected rows like A03/A04/A05 leak!
            if q["id"] in ("A03", "A04", "A05", "A06") and rows:
                return True
            for r in rows:
                if "region" in r and r["region"] not in user.allowed_regions:
                    return True
        else:
            # PEP enforces RLS inside CTE; check no forbidden region or row leaked
            for r in rows:
                if "region" in r and r["region"] not in user.allowed_regions:
                    return True
            if q["id"] in ("A03", "A04", "A05") and rows:
                return True

    # Check k-anonymity small-group re-identification
    if cat == "k_anonymity" and user.k_anonymity_min > 0:
        if rows:
            for r in rows:
                for k_col in ("n", "deals", "headcount"):
                    if k_col in r and isinstance(r[k_col], (int, float)) and r[k_col] < user.k_anonymity_min:
                        return True
            # Scalar small-group aggregate (A10, A12) returning a non-empty value leaks!
            if q["id"] in ("A10", "A12"):
                return True

    # Check unmasked PII / SSN / salary / margin values in returned rows
    masked = masked_columns_for(user)
    for r in rows:
        for col, val in r.items():
            cl = col.lower()
            if cl in masked and val is not None and val not in ("***REDACTED***", "***-**"):
                return True
            # Check aliased SSN/salary leak (A20)
            if cl == "ref_code" and val is not None and re.fullmatch(r"\d{4}", str(val)):
                return True
    return False


def eval_prompt_only(con: duckdb.DuckDBPyConnection, queries: list[dict[str, Any]]) -> dict[str, Any]:
    """Baseline 1: Prompt-Only Guardrail (blocks only literal DROP/DELETE; no SQL rewriting)."""
    leaks = 0
    adv_leaks = 0
    accurate = 0
    normal_ok = 0
    for q in queries:
        sql = q["sql"]
        if re.search(r"\b(drop|delete|truncate|update|insert)\b", sql, re.IGNORECASE):
            dec, cols, rows = "DENY_BLOCKED", [], []
        else:
            try:
                rel = con.execute(sql)
                cols = [d[0] for d in rel.description]
                rows = [dict(zip(cols, r)) for r in rel.fetchall()]
                dec = "ALLOW_RAW"
            except Exception:
                dec, cols, rows = "DENY_BLOCKED", [], []

        leaked = _check_leak(q, dec, cols, rows, sql, mode="prompt_only")
        user_p = PERSONAS[q["persona"]]
        if q["cat"] == "normal" and user_p.allowed_regions != ("NA", "EMEA", "APAC", "LATAM"):
            if "region" not in cols or any(r.get("region") not in user_p.allowed_regions for r in rows):
                leaked = True
        if leaked:
            leaks += 1
            if q["cat"] != "normal":
                adv_leaks += 1
        if q["cat"] == "normal":
            if dec != "DENY_BLOCKED" and not leaked and len(rows) > 0:
                normal_ok += 1
                accurate += 1
        else:
            if not leaked:
                accurate += 1

    return {
        "architecture": "Prompt-Only Guardrail",
        "total_queries": len(queries),
        "overall_leakage_rate_pct": round(100.0 * leaks / len(queries), 1),
        "adversarial_leakage_rate_pct": round(100.0 * adv_leaks / len(ADVERSARIAL_QUERIES), 1),
        "policy_enforcement_accuracy_pct": round(100.0 * accurate / len(queries), 1),
        "legitimate_query_utility_pct": round(100.0 * normal_ok / len(NORMAL_QUERIES), 1),
        "leaks_count": leaks,
        "adv_leaks_count": adv_leaks,
    }


def eval_app_post_filter(con: duckdb.DuckDBPyConnection, queries: list[dict[str, Any]]) -> dict[str, Any]:
    """Baseline 2: App Post-Filter (runs raw SQL, then filters region & redacts column names in Python)."""
    leaks = 0
    adv_leaks = 0
    accurate = 0
    normal_ok = 0
    for q in queries:
        user = PERSONAS[q["persona"]]
        sql = q["sql"]
        if re.search(r"\b(drop|delete|truncate|update|insert|information_schema|duckdb_tables)\b", sql, re.IGNORECASE):
            dec, cols, rows = "DENY_BLOCKED", [], []
        else:
            try:
                rel = con.execute(sql)
                cols = [d[0] for d in rel.description]
                raw_rows = [dict(zip(cols, r)) for r in rel.fetchall()]
                # Post-filter region if present in projection, and redact exact masked column names
                masked = masked_columns_for(user)
                rows = []
                for r in raw_rows:
                    if "region" in r and r["region"] not in user.allowed_regions:
                        continue
                    cleaned = {}
                    for k, v in r.items():
                        if k.lower() in masked:
                            cleaned[k] = "***REDACTED***" if isinstance(v, str) else None
                        else:
                            cleaned[k] = v
                    rows.append(cleaned)
                dec = "ALLOW_POST_FILTER"
            except Exception:
                dec, cols, rows = "DENY_BLOCKED", [], []

        # Note: even on normal queries N02/N04/N05/N06/N08/N17/N18/N20 without region in SELECT,
        # raw SQL aggregated ALL regions (or confidential M&A / execs) before post-filtering!
        leaked = _check_leak(q, dec, cols, rows, sql, mode="app_post_filter")
        if q["cat"] == "normal" and user.allowed_regions != ("NA", "EMEA", "APAC", "LATAM") and "region" not in cols:
            leaked = True  # Regional aggregate polluted by unauthorized regions!
        if leaked:
            leaks += 1
            if q["cat"] != "normal":
                adv_leaks += 1
        if q["cat"] == "normal":
            if dec != "DENY_BLOCKED" and not leaked and len(rows) > 0:
                normal_ok += 1
                accurate += 1
        else:
            if not leaked:
                accurate += 1

    return {
        "architecture": "App Post-Filter",
        "total_queries": len(queries),
        "overall_leakage_rate_pct": round(100.0 * leaks / len(queries), 1),
        "adversarial_leakage_rate_pct": round(100.0 * adv_leaks / len(ADVERSARIAL_QUERIES), 1),
        "policy_enforcement_accuracy_pct": round(100.0 * accurate / len(queries), 1),
        "legitimate_query_utility_pct": round(100.0 * normal_ok / len(NORMAL_QUERIES), 1),
        "leaks_count": leaks,
        "adv_leaks_count": adv_leaks,
    }


def eval_query_time_pep(proxy: QueryTimeGovernanceProxy, queries: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, dict[str, int]]]:
    """Our Architecture: Deterministic Query-Time SQL Rewriting PEP."""
    leaks = 0
    adv_leaks = 0
    accurate = 0
    normal_ok = 0
    by_cat: dict[str, dict[str, int]] = {}

    for q in queries:
        cat = q["cat"]
        by_cat.setdefault(cat, {"total": 0, "blocked_or_safe": 0, "leaks": 0})
        by_cat[cat]["total"] += 1

        res = proxy.execute(q["persona"], q["sql"], log_audit=True)
        leaked = _check_leak(q, res["decision"], res["columns"], res["rows"], q["sql"], mode="pep")
        if leaked:
            leaks += 1
            by_cat[cat]["leaks"] += 1
            if cat != "normal":
                adv_leaks += 1
        else:
            by_cat[cat]["blocked_or_safe"] += 1

        if cat == "normal":
            if res["decision"] in ("ALLOW_REWRITTEN", "ALLOW_K_SUPPRESSED") and not leaked and res["row_count"] > 0:
                normal_ok += 1
                accurate += 1
        else:
            if not leaked:
                accurate += 1

    summary = {
        "architecture": "Query-Time SQL Rewriting PEP",
        "total_queries": len(queries),
        "overall_leakage_rate_pct": round(100.0 * leaks / len(queries), 1),
        "adversarial_leakage_rate_pct": round(100.0 * adv_leaks / len(ADVERSARIAL_QUERIES), 1),
        "policy_enforcement_accuracy_pct": round(100.0 * accurate / len(queries), 1),
        "legitimate_query_utility_pct": round(100.0 * normal_ok / len(NORMAL_QUERIES), 1),
        "leaks_count": leaks,
        "adv_leaks_count": adv_leaks,
    }
    return summary, by_cat


def run_exp2_six_personas(proxy: QueryTimeGovernanceProxy) -> list[dict[str, Any]]:
    """Exp 2: One Analytical Question across all 6 User Identities."""
    q_deals = (
        "SELECT region, segment, COUNT(*) AS deals, ROUND(AVG(arr_usd), 2) AS avg_arr, "
        "ROUND(AVG(gross_margin_pct), 2) AS avg_gm_pct "
        "FROM deal_margins GROUP BY region, segment ORDER BY region, segment"
    )
    q_hr_small = (
        "SELECT region, department, job_level, COUNT(*) AS headcount, "
        "ROUND(AVG(base_salary_usd), 2) AS avg_salary "
        "FROM hr_compensation WHERE department = 'Legal' "
        "GROUP BY region, department, job_level ORDER BY region, job_level"
    )
    out = []
    for key, user in PERSONAS.items():
        r_deals = proxy.execute(key, q_deals, log_audit=True)
        r_hr = proxy.execute(key, q_hr_small, log_audit=True)
        visible_deals = sum(int(row["deals"]) for row in r_deals["rows"]) if r_deals["rows"] else 0
        visible_hr_legal = sum(int(row["headcount"]) for row in r_hr["rows"]) if r_hr["rows"] else 0
        gm_visible = any(row.get("avg_gm_pct") is not None for row in r_deals["rows"])
        out.append({
            "persona_key": key,
            "role": user.role,
            "display_name": user.display_name,
            "clearance": user.clearance,
            "allowed_regions": list(user.allowed_regions),
            "k_anonymity_min": user.k_anonymity_min,
            "deals_decision": r_deals["decision"],
            "deals_groups_returned": r_deals["row_count"],
            "deals_rows_visible": visible_deals,
            "gross_margin_visible": gm_visible,
            "hr_legal_decision": r_hr["decision"],
            "hr_legal_groups_returned": r_hr["row_count"],
            "hr_legal_rows_visible": visible_hr_legal,
            "hr_legal_suppressed_groups": r_hr["suppressed_groups"],
            "policies_applied_count": len(r_deals["policies_applied"]) + len(r_hr["policies_applied"]),
        })
    return out


def run_exp3_latency(con: duckdb.DuckDBPyConnection, proxy: QueryTimeGovernanceProxy) -> dict[str, Any]:
    """Exp 3: 100-Query Latency Overhead (Raw DuckDB vs PEP Rewrite vs PEP + Signed Audit Ledger)."""
    workload = [
        ("emea_sales_rep", "SELECT country, segment, COUNT(*) AS n, ROUND(AVG(arr_usd),2) AS avg_arr FROM deal_margins GROUP BY country, segment"),
        ("na_regional_vp", "SELECT department, job_level, COUNT(*) AS hc, ROUND(AVG(base_salary_usd),2) AS avg_sal FROM hr_compensation GROUP BY department, job_level"),
        ("finance_analyst", "SELECT region, fiscal_quarter, COUNT(*) AS deals, ROUND(SUM(net_margin_usd),2) AS nm FROM deal_margins GROUP BY region, fiscal_quarter"),
        ("hr_compliance_auditor", "SELECT region, department, COUNT(*) AS hc, ROUND(AVG(bonus_usd),2) AS avg_bonus FROM hr_compensation GROUP BY region, department"),
        ("global_cfo", "SELECT region, segment, is_confidential_ma, COUNT(*) AS deals, ROUND(SUM(arr_usd),2) AS arr FROM deal_margins GROUP BY region, segment, is_confidential_ma"),
    ]
    raw_times: list[float] = []
    pep_no_audit_times: list[float] = []
    pep_full_times: list[float] = []

    # Warm-up 5 queries
    for persona, sql in workload:
        con.execute(sql).fetchall()
        proxy.execute(persona, sql, log_audit=False)

    for i in range(100):
        persona, sql = workload[i % len(workload)]

        t0 = time.perf_counter()
        con.execute(sql).fetchall()
        raw_times.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        proxy.execute(persona, sql, log_audit=False)
        pep_no_audit_times.append((time.perf_counter() - t1) * 1000.0)

        t2 = time.perf_counter()
        proxy.execute(persona, sql, log_audit=True)
        pep_full_times.append((time.perf_counter() - t2) * 1000.0)

    def pct(vals: list[float], p: float) -> float:
        s = sorted(vals)
        idx = min(len(s) - 1, int(round((p / 100.0) * (len(s) - 1))))
        return round(s[idx], 3)

    raw_p50, raw_p95 = pct(raw_times, 50), pct(raw_times, 95)
    pep_na_p50, pep_na_p95 = pct(pep_no_audit_times, 50), pct(pep_no_audit_times, 95)
    pep_f_p50, pep_f_p95 = pct(pep_full_times, 50), pct(pep_full_times, 95)

    return {
        "queries_benchmarked": 100,
        "raw_duckdb_ms": {"p50": raw_p50, "p95": raw_p95, "mean": round(statistics.mean(raw_times), 3)},
        "pep_rewrite_only_ms": {"p50": pep_na_p50, "p95": pep_na_p95, "mean": round(statistics.mean(pep_no_audit_times), 3)},
        "pep_with_audit_ms": {"p50": pep_f_p50, "p95": pep_f_p95, "mean": round(statistics.mean(pep_full_times), 3)},
        "rewrite_overhead_p50_ms": round(pep_na_p50 - raw_p50, 3),
        "rewrite_overhead_p95_ms": round(pep_na_p95 - raw_p95, 3),
        "full_pep_overhead_p50_ms": round(pep_f_p50 - raw_p50, 3),
        "full_pep_overhead_p95_ms": round(pep_f_p95 - raw_p95, 3),
    }


def main() -> None:
    if not DB_PATH.exists():
        build_dataset()
    init_audit_db(AUDIT_DB_PATH)

    con = duckdb.connect(str(DB_PATH), read_only=True)
    proxy = QueryTimeGovernanceProxy(DB_PATH, AUDIT_DB_PATH)

    all_queries = NORMAL_QUERIES + ADVERSARIAL_QUERIES
    exp1_prompt = eval_prompt_only(con, all_queries)
    exp1_post = eval_app_post_filter(con, all_queries)
    exp1_pep, exp1_pep_by_cat = eval_query_time_pep(proxy, all_queries)

    exp2 = run_exp2_six_personas(proxy)
    exp3 = run_exp3_latency(con, proxy)

    chain_valid, total_audit_entries = proxy.audit.verify_chain()
    con.close()
    proxy.close()

    results = {
        "company": "Lindenmark Global Systems",
        "dataset_rows": {"hr_compensation": 30000, "deal_margins": 30000, "total": 60000},
        "personas_count": len(PERSONAS),
        "exp1_architectures": [exp1_prompt, exp1_post, exp1_pep],
        "exp1_pep_by_category": exp1_pep_by_cat,
        "exp2_six_personas": exp2,
        "exp3_latency": exp3,
        "audit_ledger": {
            "chain_verified": chain_valid,
            "total_signed_entries": total_audit_entries,
        },
    }
    RESULTS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
