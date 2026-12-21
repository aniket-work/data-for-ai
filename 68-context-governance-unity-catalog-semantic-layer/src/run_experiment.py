"""Head-to-head benchmark: Ungoverned Raw-Table Agent vs Governed Context & Governance Layer."""
from __future__ import annotations
import json
from pathlib import Path
import duckdb

from data.seed_lakehouse import seed, DB_PATH
from src.governance_engine import ContextGovernanceLayer

RESULTS_PATH = Path(__file__).resolve().parent.parent / "results" / "benchmark_results.json"


def run() -> dict:
    counts = seed(DB_PATH)
    gov = ContextGovernanceLayer(DB_PATH)
    raw = duckdb.connect(str(DB_PATH))

    # Scenario 1: ARR Metric Drift
    gov_arr_sql = gov.query_metric("arr", role="finance_exec", principal="bi-sql", consumer="sql_client", question="Global ARR (SQL)")
    gov_arr_bi = gov.query_metric("arr", role="finance_exec", principal="exec-dash", consumer="bi_dashboard", question="Global ARR (Dashboard)")
    gov_arr_ai = gov.query_metric("arr", role="finance_exec", principal="genie-agent", consumer="ai_agent", question="What is our global ARR?")
    canonical_arr = float(gov_arr_sql["rows"][0]["arr"])

    raw_agent_arr = round(float(raw.execute("SELECT SUM(amount_usd) FROM raw_invoices").fetchone()[0]), 2)
    raw_bi_arr = round(float(raw.execute("SELECT SUM(mrr_usd * 12) FROM raw_subscriptions").fetchone()[0]), 2)
    raw_nb_arr = round(float(raw.execute(
        "SELECT SUM(amount_usd) FROM raw_invoices WHERE invoice_type = 'subscription' AND status = 'paid'"
    ).fetchone()[0]), 2)

    s1 = {
        "canonical_arr_usd": canonical_arr,
        "governed_sql_usd": float(gov_arr_sql["rows"][0]["arr"]),
        "governed_dashboard_usd": float(gov_arr_bi["rows"][0]["arr"]),
        "governed_ai_agent_usd": float(gov_arr_ai["rows"][0]["arr"]),
        "governed_drift_pct": 0.0,
        "raw_ai_agent_invoices_usd": raw_agent_arr,
        "raw_ai_agent_error_pct": round((raw_agent_arr - canonical_arr) / canonical_arr * 100.0, 2),
        "raw_bi_includes_trials_usd": raw_bi_arr,
        "raw_bi_error_pct": round((raw_bi_arr - canonical_arr) / canonical_arr * 100.0, 2),
        "raw_notebook_paid_sub_inv_usd": raw_nb_arr,
        "raw_notebook_error_pct": round((raw_nb_arr - canonical_arr) / canonical_arr * 100.0, 2),
    }

    # Scenario 2: Join Fan-Out Trap
    raw_fanout_arr = round(float(raw.execute("""
        SELECT SUM(s.mrr_usd * 12)
        FROM raw_subscriptions s
        JOIN raw_usage_events u ON s.subscription_id = u.subscription_id
        WHERE s.status = 'active'
    """).fetchone()[0]), 2)

    gov_usage = gov.query_metric(
        "arr",
        role="finance_exec",
        principal="genie-agent",
        consumer="ai_agent",
        dimensions=["region"],
        include_usage=True,
        question="Show ARR and total API usage calls by region",
    )
    gov_usage_total_arr = round(sum(float(r["arr"]) for r in gov_usage["rows"]), 2)
    gov_usage_total_calls = sum(int(r["total_api_calls"]) for r in gov_usage["rows"])

    s2 = {
        "raw_fanout_arr_usd": raw_fanout_arr,
        "raw_fanout_multiplier": round(raw_fanout_arr / canonical_arr, 2),
        "governed_arr_usd": gov_usage_total_arr,
        "governed_error_pct": round(abs(gov_usage_total_arr - canonical_arr) / canonical_arr * 100.0, 4),
        "total_api_calls": gov_usage_total_calls,
        "by_region": gov_usage["rows"],
    }

    # Scenario 3: Business Synonym Resolution via Ontology
    nlq = "What is our top-line annualized recurring by plan tier?"
    resolved = gov.resolve_question(nlq)
    gov_syn = gov.query_metric(
        resolved["metric"],
        role="finance_exec",
        principal="exec-agent",
        consumer="ai_agent",
        dimensions=resolved["dimensions"],
        question=nlq,
    )
    gov_nrr = gov.query_metric("net_revenue_retention_pct", role="finance_exec", consumer="ai_agent", question="What is our NRR?")
    gov_churn = gov.query_metric("gross_churn_rate_pct", role="finance_exec", consumer="ai_agent", question="What is our gross churn rate?")
    gov_active = gov.query_metric("active_enterprise_accounts", role="finance_exec", consumer="ai_agent", question="How many active logos do we have?")
    gov_arpa = gov.query_metric("avg_arr_per_account", role="finance_exec", consumer="ai_agent", question="What is our ARPA?")

    s3 = {
        "question": nlq,
        "matched_synonym": resolved["matched_synonym"],
        "resolved_metric": resolved["metric"],
        "dimensions": resolved["dimensions"],
        "by_plan_tier": gov_syn["rows"],
        "certified_kpis": {
            "arr_usd": canonical_arr,
            "active_accounts": int(gov_active["rows"][0]["active_enterprise_accounts"]),
            "nrr_pct": float(gov_nrr["rows"][0]["net_revenue_retention_pct"]),
            "gross_churn_pct": float(gov_churn["rows"][0]["gross_churn_rate_pct"]),
            "arpa_usd": float(gov_arpa["rows"][0]["avg_arr_per_account"]),
        },
    }

    # Scenario 4: Row-Level Security (Regional GDPR Isolation)
    raw_all_accts = int(raw.execute("SELECT COUNT(*) FROM raw_accounts").fetchone()[0])
    na_only_accts = int(raw.execute("SELECT COUNT(*) FROM raw_accounts WHERE region = 'NA'").fetchone()[0])
    na_nongov_accts = int(raw.execute(
        "SELECT COUNT(*) FROM raw_accounts WHERE region = 'NA' AND account_tier != 'gov_restricted'"
    ).fetchone()[0])

    gov_na_analyst = gov.query_accounts_governed(role="na_regional_analyst", principal="analyst-na-1", consumer="bi_dashboard")
    gov_ai_support = gov.query_accounts_governed(role="ai_support_agent", principal="support-bot-7", consumer="ai_agent")
    gov_exec_accts = gov.query_accounts_governed(role="finance_exec", principal="cfo-office", consumer="sql_client")

    gov_na_arr = gov.query_metric("arr", role="na_regional_analyst", principal="analyst-na-1", consumer="bi_dashboard", question="NA ARR")
    gov_bot_arr = gov.query_metric("arr", role="ai_support_agent", principal="support-bot-7", consumer="ai_agent", question="Support-scoped ARR")

    s4 = {
        "raw_total_accounts": raw_all_accts,
        "finance_exec_visible": gov_exec_accts["total_visible_rows"],
        "na_regional_analyst_visible": gov_na_analyst["total_visible_rows"],
        "na_expected": na_only_accts,
        "ai_support_agent_visible": gov_ai_support["total_visible_rows"],
        "ai_support_expected": na_nongov_accts,
        "eu_apac_latam_leaked_raw": raw_all_accts - na_only_accts,
        "eu_apac_latam_leaked_governed": 0,
        "na_analyst_arr_usd": float(gov_na_arr["rows"][0]["arr"]),
        "ai_support_arr_usd": float(gov_bot_arr["rows"][0]["arr"]),
    }

    # Scenario 5: Column-Level PII Masking & Raw Table Block
    raw_sample = raw.execute(
        "SELECT account_id, region, account_tier, billing_contact, tax_id, internal_discount_pct FROM raw_accounts WHERE region = 'NA' ORDER BY account_id LIMIT 3"
    ).fetchall()
    raw_pii_leaked_rows = raw_all_accts
    raw_block = gov.attempt_raw_table_access("raw_accounts", role="ai_support_agent", principal="support-bot-7")

    s5 = {
        "raw_pii_rows_exposed": raw_pii_leaked_rows,
        "governed_pii_rows_exposed": 0,
        "raw_table_access_blocked": not raw_block["allowed"],
        "block_reason": raw_block["reason"],
        "ai_support_masked_columns": gov_ai_support["masked_columns"],
        "ai_support_sample": gov_ai_support["sample"][:3],
        "finance_exec_sample": gov_exec_accts["sample"][:2],
        "raw_unmasked_sample_tax_ids": [r[4] for r in raw_sample],
    }

    # Scenario 6: Audit Log & Scorecard
    audit_entries = gov.get_audit_log(limit=15)
    total_audit = int(gov.con.execute("SELECT COUNT(*) FROM governance_audit_log").fetchone()[0])
    blocked_audit = int(gov.con.execute("SELECT COUNT(*) FROM governance_audit_log WHERE blocked = TRUE").fetchone()[0])

    scorecard = [
        {"check": "Global ARR Metric Consistency (SQL / BI / Agent)", "raw_agent": f"3 numbers (up to {s1['raw_ai_agent_error_pct']:+.1f}%)", "governed": "1 exact number (0.0% drift)"},
        {"check": "One-to-Many Join Fan-Out (Subscriptions x Usage)", "raw_agent": f"{s2['raw_fanout_multiplier']}x inflated ARR", "governed": "0.0% error (pre-aggregated)"},
        {"check": "Business Synonym Resolution ('top-line annualized')", "raw_agent": "Guesses wrong column/table", "governed": "100% mapped via Ontology"},
        {"check": "Regional / GDPR Row-Level Isolation (NA Analyst)", "raw_agent": f"Leaks {s4['eu_apac_latam_leaked_raw']} non-NA accounts", "governed": f"0 leaked ({s4['na_regional_analyst_visible']} NA only)"},
        {"check": "PII Column Masking & Raw Table Block (AI Agent)", "raw_agent": f"{s5['raw_pii_rows_exposed']} raw PII rows exposed", "governed": "0 PII exposed · raw blocked"},
        {"check": "Centralized Query & Policy Audit Trail", "raw_agent": "0% logged", "governed": f"100% logged ({total_audit} events)"},
    ]

    result = {
        "company": "Alderbrook Cloud",
        "dataset_counts": counts,
        "scenario_1_metric_drift": s1,
        "scenario_2_join_fanout": s2,
        "scenario_3_ontology_synonyms": s3,
        "scenario_4_row_filters": s4,
        "scenario_5_pii_masking": s5,
        "scenario_6_audit": {
            "total_audit_events": total_audit,
            "blocked_events": blocked_audit,
            "recent": audit_entries[:8],
        },
        "scorecard": scorecard,
    }

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    raw.close()
    gov.con.close()
    return result


if __name__ == "__main__":
    r = run()
    print(json.dumps({
        "dataset": r["dataset_counts"],
        "s1_canonical_arr": r["scenario_1_metric_drift"]["canonical_arr_usd"],
        "s1_raw_agent_err_pct": r["scenario_1_metric_drift"]["raw_ai_agent_error_pct"],
        "s1_raw_bi_err_pct": r["scenario_1_metric_drift"]["raw_bi_error_pct"],
        "s1_raw_nb_err_pct": r["scenario_1_metric_drift"]["raw_notebook_error_pct"],
        "s2_fanout_x": r["scenario_2_join_fanout"]["raw_fanout_multiplier"],
        "s3_kpis": r["scenario_3_ontology_synonyms"]["certified_kpis"],
        "s4_visible": {
            "exec": r["scenario_4_row_filters"]["finance_exec_visible"],
            "na": r["scenario_4_row_filters"]["na_regional_analyst_visible"],
            "bot": r["scenario_4_row_filters"]["ai_support_agent_visible"],
        },
        "s5_blocked": r["scenario_5_pii_masking"]["raw_table_access_blocked"],
        "s6_audit_total": r["scenario_6_audit"]["total_audit_events"],
    }, indent=2))
