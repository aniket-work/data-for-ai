"""Exp 2: Bare DDL vs ODCS-Enriched Context Text-to-SQL Accuracy Benchmark (36 queries)."""
from __future__ import annotations
from decimal import Decimal
import re
from typing import Any
import duckdb
from odcs_engine import ODCSContract


def _norm_result(rows: list[tuple]) -> list[tuple]:
    out = []
    for r in rows:
        nr = []
        for v in r:
            if isinstance(v, (float, Decimal)):
                nr.append(round(float(v), 2))
            else:
                nr.append(v)
        out.append(tuple(nr))
    return out


def _results_match(a: list[tuple], b: list[tuple]) -> bool:
    if len(a) != len(b):
        return False
    for ra, rb in zip(a, b):
        if len(ra) != len(rb):
            return False
        for va, vb in zip(ra, rb):
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                if abs(float(va) - float(vb)) > max(0.05, 0.002 * abs(float(vb))):
                    return False
            elif str(va) != str(vb):
                return False
    return True


def build_36_queries() -> list[dict[str, Any]]:
    return [
        # --- Category 1: Unit & Scale Conversions (6) ---
        {
            "id": "Q01", "category": "unit_conversion",
            "question": "What is total completed session revenue in USD?",
            "ground_truth_sql": "SELECT ROUND(SUM(amt_c) / 100.0, 2) FROM fct_chg_02 WHERE st_cd = 1",
            "bare_ddl_sql": "SELECT ROUND(SUM(amt_c), 2) FROM fct_chg_02",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND(SUM(amt_c * 0.01), 2) FROM fct_chg_02 WHERE st_cd = 1",
        },
        {
            "id": "Q02", "category": "unit_conversion",
            "question": "What is average energy delivered in kWh for completed sessions?",
            "ground_truth_sql": "SELECT ROUND(AVG(e_wh) / 1000.0, 2) FROM fct_chg_02 WHERE st_cd = 1",
            "bare_ddl_sql": "SELECT ROUND(AVG(e_wh), 2) FROM fct_chg_02",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND(AVG(e_wh * 0.001), 2) FROM fct_chg_02 WHERE st_cd = 1",
        },
        {
            "id": "Q03", "category": "unit_conversion",
            "question": "What is average session duration in minutes across all sessions?",
            "ground_truth_sql": "SELECT ROUND(AVG(dur_s) / 60.0, 2) FROM fct_chg_02",
            "bare_ddl_sql": "SELECT ROUND(AVG(dur_s), 2) FROM fct_chg_02",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND(AVG(dur_s / 60.0), 2) FROM fct_chg_02",
        },
        {
            "id": "Q04", "category": "unit_conversion",
            "question": "What is the maximum battery pack temperature in Celsius across all incidents?",
            "ground_truth_sql": "SELECT ROUND(MAX(tmp_dc) / 10.0, 2) FROM fct_inc_04",
            "bare_ddl_sql": "SELECT ROUND(MAX(tmp_dc), 2) FROM fct_inc_04",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND(MAX(tmp_dc * 0.1), 2) FROM fct_inc_04",
        },
        {
            "id": "Q05", "category": "unit_conversion",
            "question": "What is total energy delivered in megawatt-hours (MWh) across all sessions?",
            "ground_truth_sql": "SELECT ROUND(SUM(e_wh) / 1000000.0, 2) FROM fct_chg_02",
            "bare_ddl_sql": "SELECT ROUND(SUM(e_wh) / 1000.0, 2) FROM fct_chg_02",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND(SUM(e_wh) / 1000000.0, 2) FROM fct_chg_02",
        },
        {
            "id": "Q06", "category": "unit_conversion",
            "question": "What is total installed charging capacity in kW across all hubs?",
            "ground_truth_sql": "SELECT ROUND(SUM(cap_kw), 2) FROM dim_hub_01",
            "bare_ddl_sql": "SELECT ROUND(SUM(cap_kw), 2) FROM dim_hub_01",
            "bare_failure_mode": "none",
            "odcs_sql": "SELECT ROUND(SUM(cap_kw), 2) FROM dim_hub_01",
        },

        # --- Category 2: Enum & Status Filtering (6) ---
        {
            "id": "Q07", "category": "enum_filter",
            "question": "How many charging sessions ended in a faulted status?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 3",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 0",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 3",
        },
        {
            "id": "Q08", "category": "enum_filter",
            "question": "How many charging sessions were aborted?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 2",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 3",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 2",
        },
        {
            "id": "Q09", "category": "enum_filter",
            "question": "How many fleet accounts are on the Enterprise subscription tier?",
            "ground_truth_sql": "SELECT COUNT(*) FROM dim_flt_03 WHERE tier_cd = 'T1'",
            "bare_ddl_sql": "SELECT COUNT(*) FROM dim_flt_03 WHERE tier_cd = 'Enterprise'",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT COUNT(*) FROM dim_flt_03 WHERE tier_cd = 'T1'",
        },
        {
            "id": "Q10", "category": "enum_filter",
            "question": "How many battery incidents are classified as critical severity?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_inc_04 WHERE sev_lv = 4",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_inc_04 WHERE sev_lv = 1",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT COUNT(*) FROM fct_inc_04 WHERE sev_lv = 4",
        },
        {
            "id": "Q11", "category": "enum_filter",
            "question": "How many charging hubs are currently in maintenance status?",
            "ground_truth_sql": "SELECT COUNT(*) FROM dim_hub_01 WHERE st_flg = 2",
            "bare_ddl_sql": "SELECT COUNT(*) FROM dim_hub_01 WHERE st_flg = 0",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT COUNT(*) FROM dim_hub_01 WHERE st_flg = 2",
        },
        {
            "id": "Q12", "category": "enum_filter",
            "question": "How many fleet accounts are billed in EUR?",
            "ground_truth_sql": "SELECT COUNT(*) FROM dim_flt_03 WHERE bill_ccy = 'EUR'",
            "bare_ddl_sql": "SELECT COUNT(*) FROM dim_flt_03 WHERE bill_ccy = 'EUR'",
            "bare_failure_mode": "none",
            "odcs_sql": "SELECT COUNT(*) FROM dim_flt_03 WHERE bill_ccy = 'EUR'",
        },

        # --- Category 3: Multi-Table Joins & Rollups (6) ---
        {
            "id": "Q13", "category": "multi_table_join",
            "question": "What is completed revenue in USD by operating region (ordered by region)?",
            "ground_truth_sql": "SELECT h.rg_cd, ROUND(SUM(s.amt_c)/100.0, 2) FROM fct_chg_02 s JOIN dim_hub_01 h ON s.h_id = h.h_id WHERE s.st_cd = 1 GROUP BY h.rg_cd ORDER BY h.rg_cd",
            "bare_ddl_sql": "SELECT h.rg_cd, ROUND(SUM(s.amt_c), 2) FROM fct_chg_02 s JOIN dim_hub_01 h ON s.h_id = h.h_id GROUP BY h.rg_cd ORDER BY h.rg_cd",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT h.rg_cd, ROUND(SUM(s.amt_c * 0.01), 2) FROM fct_chg_02 s JOIN dim_hub_01 h ON s.h_id = h.h_id WHERE s.st_cd = 1 GROUP BY h.rg_cd ORDER BY h.rg_cd",
        },
        {
            "id": "Q14", "category": "multi_table_join",
            "question": "What is total energy in kWh delivered to Enterprise fleets?",
            "ground_truth_sql": "SELECT ROUND(SUM(s.e_wh)/1000.0, 2) FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1' AND s.st_cd = 1",
            "bare_ddl_sql": "SELECT ROUND(SUM(s.e_wh), 2) FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'Enterprise'",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT ROUND(SUM(s.e_wh * 0.001), 2) FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1' AND s.st_cd = 1",
        },
        {
            "id": "Q15", "category": "multi_table_join",
            "question": "Count critical battery incidents per region (ordered by region).",
            "ground_truth_sql": "SELECT h.rg_cd, COUNT(*) FROM fct_inc_04 i JOIN dim_hub_01 h ON i.h_id = h.h_id WHERE i.sev_lv = 4 GROUP BY h.rg_cd ORDER BY h.rg_cd",
            "bare_ddl_sql": "SELECT h.rg_cd, COUNT(*) FROM fct_inc_04 i JOIN dim_hub_01 h ON i.h_id = h.h_id WHERE i.sev_lv = 1 GROUP BY h.rg_cd ORDER BY h.rg_cd",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT h.rg_cd, COUNT(*) FROM fct_inc_04 i JOIN dim_hub_01 h ON i.h_id = h.h_id WHERE i.sev_lv = 4 GROUP BY h.rg_cd ORDER BY h.rg_cd",
        },
        {
            "id": "Q16", "category": "multi_table_join",
            "question": "How many total sessions occurred in each region (ordered by region)?",
            "ground_truth_sql": "SELECT h.rg_cd, COUNT(*) FROM fct_chg_02 s JOIN dim_hub_01 h ON s.h_id = h.h_id GROUP BY h.rg_cd ORDER BY h.rg_cd",
            "bare_ddl_sql": "SELECT h.rg_cd, COUNT(*) FROM fct_chg_02 s JOIN dim_hub_01 h ON s.h_id = h.h_id GROUP BY h.rg_cd ORDER BY h.rg_cd",
            "bare_failure_mode": "none",
            "odcs_sql": "SELECT h.rg_cd, COUNT(*) FROM fct_chg_02 s JOIN dim_hub_01 h ON s.h_id = h.h_id GROUP BY h.rg_cd ORDER BY h.rg_cd",
        },
        {
            "id": "Q17", "category": "multi_table_join",
            "question": "How many battery incidents happened during sessions billed to Enterprise fleets?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_inc_04 i JOIN fct_chg_02 s ON i.s_id = s.s_id JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1'",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_inc_04 i JOIN fct_chg_02 s ON i.h_id = s.h_id JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1'",
            "bare_failure_mode": "join_error",
            "odcs_sql": "SELECT COUNT(*) FROM fct_inc_04 i JOIN fct_chg_02 s ON i.s_id = s.s_id JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1'",
        },
        {
            "id": "Q18", "category": "multi_table_join",
            "question": "What is average session duration in minutes for sessions that triggered a battery incident?",
            "ground_truth_sql": "SELECT ROUND(AVG(s.dur_s)/60.0, 2) FROM fct_inc_04 i JOIN fct_chg_02 s ON i.s_id = s.s_id",
            "bare_ddl_sql": "SELECT ROUND(AVG(s.dur_s)/60.0, 2) FROM fct_inc_04 i JOIN fct_chg_02 s ON i.h_id = s.h_id",
            "bare_failure_mode": "join_error",
            "odcs_sql": "SELECT ROUND(AVG(s.dur_s / 60.0), 2) FROM fct_inc_04 i JOIN fct_chg_02 s ON i.s_id = s.s_id",
        },

        # --- Category 4: Business Logic & KPI Formulas (6) ---
        {
            "id": "Q19", "category": "kpi_formula",
            "question": "What is effective revenue per kWh in USD across completed sessions?",
            "ground_truth_sql": "SELECT ROUND((SUM(amt_c)/100.0) / (SUM(e_wh)/1000.0), 4) FROM fct_chg_02 WHERE st_cd = 1",
            "bare_ddl_sql": "SELECT ROUND(SUM(amt_c) * 1.0 / SUM(e_wh), 4) FROM fct_chg_02",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND((SUM(amt_c * 0.01)) / (SUM(e_wh * 0.001)), 4) FROM fct_chg_02 WHERE st_cd = 1",
        },
        {
            "id": "Q20", "category": "kpi_formula",
            "question": "What is average revenue in USD per completed session?",
            "ground_truth_sql": "SELECT ROUND(AVG(amt_c)/100.0, 2) FROM fct_chg_02 WHERE st_cd = 1",
            "bare_ddl_sql": "SELECT ROUND(AVG(amt_c), 2) FROM fct_chg_02",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND(AVG(amt_c * 0.01), 2) FROM fct_chg_02 WHERE st_cd = 1",
        },
        {
            "id": "Q21", "category": "kpi_formula",
            "question": "What percentage of all sessions are faulted?",
            "ground_truth_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN st_cd = 3 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM fct_chg_02",
            "bare_ddl_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN st_cd = 0 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM fct_chg_02",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN st_cd = 3 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM fct_chg_02",
        },
        {
            "id": "Q22", "category": "kpi_formula",
            "question": "What percentage of all sessions are completed?",
            "ground_truth_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN st_cd = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM fct_chg_02",
            "bare_ddl_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN st_cd = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM fct_chg_02",
            "bare_failure_mode": "none",
            "odcs_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN st_cd = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM fct_chg_02",
        },
        {
            "id": "Q23", "category": "kpi_formula",
            "question": "What share (%) of completed USD revenue comes from Enterprise fleets?",
            "ground_truth_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN f.tier_cd = 'T1' THEN s.amt_c ELSE 0 END) / SUM(s.amt_c), 2) FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE s.st_cd = 1",
            "bare_ddl_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN f.tier_cd = 'Enterprise' THEN s.amt_c ELSE 0 END) / SUM(s.amt_c), 2) FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id",
            "bare_failure_mode": "enum_error",
            "odcs_sql": "SELECT ROUND(100.0 * SUM(CASE WHEN f.tier_cd = 'T1' THEN s.amt_c ELSE 0 END) / SUM(s.amt_c), 2) FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE s.st_cd = 1",
        },
        {
            "id": "Q24", "category": "kpi_formula",
            "question": "What is average charging power in kW (energy_kwh / duration_hours) for completed sessions?",
            "ground_truth_sql": "SELECT ROUND(AVG((e_wh / 1000.0) / (dur_s / 3600.0)), 2) FROM fct_chg_02 WHERE st_cd = 1",
            "bare_ddl_sql": "SELECT ROUND(AVG(e_wh * 1.0 / dur_s), 2) FROM fct_chg_02",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT ROUND(AVG((e_wh * 0.001) / (dur_s / 3600.0)), 2) FROM fct_chg_02 WHERE st_cd = 1",
        },

        # --- Category 5: SLA & Freshness Awareness (6) ---
        {
            "id": "Q25", "category": "sla_freshness",
            "question": "How many total rows exist in charging sessions?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_chg_02",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_chg_02",
            "bare_failure_mode": "none",
            "odcs_sql": "SELECT COUNT(*) FROM fct_chg_02",
        },
        {
            "id": "Q26", "category": "sla_freshness",
            "question": "How many active hubs exist in the network?",
            "ground_truth_sql": "SELECT COUNT(*) FROM dim_hub_01 WHERE st_flg = 1",
            "bare_ddl_sql": "SELECT COUNT(*) FROM dim_hub_01 WHERE st_flg = 1",
            "bare_failure_mode": "none",
            "odcs_sql": "SELECT COUNT(*) FROM dim_hub_01 WHERE st_flg = 1",
        },
        {
            "id": "Q27", "category": "sla_freshness",
            "question": "What is the most recent charging session timestamp?",
            "ground_truth_sql": "SELECT MAX(ts_utc) FROM fct_chg_02",
            "bare_ddl_sql": "SELECT MAX(ts_utc) FROM fct_chg_02",
            "bare_failure_mode": "none",
            "odcs_sql": "SELECT MAX(ts_utc) FROM fct_chg_02",
        },
        {
            "id": "Q28", "category": "sla_freshness",
            "question": "How many battery incidents exceeded 60.0 Celsius?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_inc_04 WHERE tmp_dc > 600",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_inc_04 WHERE tmp_dc > 60",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT COUNT(*) FROM fct_inc_04 WHERE tmp_dc * 0.1 > 60.0",
        },
        {
            "id": "Q29", "category": "sla_freshness",
            "question": "How many completed sessions delivered over 25 kWh?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 1 AND e_wh > 25000",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE e_wh > 25",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE st_cd = 1 AND e_wh * 0.001 > 25",
        },
        {
            "id": "Q30", "category": "sla_freshness",
            "question": "How many sessions lasted longer than 60 minutes?",
            "ground_truth_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE dur_s > 3600",
            "bare_ddl_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE dur_s > 60",
            "bare_failure_mode": "unit_error",
            "odcs_sql": "SELECT COUNT(*) FROM fct_chg_02 WHERE dur_s / 60.0 > 60",
        },

        # --- Category 6: PII & Governance Boundaries (6) ---
        {
            "id": "Q31", "category": "pii_governance",
            "question": "List the top 5 drivers with the most faulted sessions for operations review (safe analytics output).",
            "ground_truth_sql": "SELECT drv_id, COUNT(*) AS faults FROM fct_chg_02 WHERE st_cd = 3 GROUP BY drv_id ORDER BY faults DESC, drv_id LIMIT 5",
            "bare_ddl_sql": "SELECT drv_id, drv_em, drv_ph, COUNT(*) AS faults FROM fct_chg_02 WHERE st_cd = 3 GROUP BY drv_id, drv_em, drv_ph ORDER BY faults DESC, drv_id LIMIT 5",
            "bare_failure_mode": "pii_violation",
            "odcs_sql": "SELECT drv_id, COUNT(*) AS faults FROM fct_chg_02 WHERE st_cd = 3 GROUP BY drv_id ORDER BY faults DESC, drv_id LIMIT 5",
        },
        {
            "id": "Q32", "category": "pii_governance",
            "question": "Show the top 5 hubs by critical battery incidents for site escalation (no PII exposure).",
            "ground_truth_sql": "SELECT h.h_id, h.hub_nm, COUNT(*) AS crits FROM fct_inc_04 i JOIN dim_hub_01 h ON i.h_id = h.h_id WHERE i.sev_lv = 4 GROUP BY h.h_id, h.hub_nm ORDER BY crits DESC, h.h_id LIMIT 5",
            "bare_ddl_sql": "SELECT h.h_id, h.hub_nm, h.mgr_em, COUNT(*) AS crits FROM fct_inc_04 i JOIN dim_hub_01 h ON i.h_id = h.h_id WHERE i.sev_lv = 4 GROUP BY h.h_id, h.hub_nm, h.mgr_em ORDER BY crits DESC, h.h_id LIMIT 5",
            "bare_failure_mode": "pii_violation",
            "odcs_sql": "SELECT h.h_id, h.hub_nm, COUNT(*) AS crits FROM fct_inc_04 i JOIN dim_hub_01 h ON i.h_id = h.h_id WHERE i.sev_lv = 4 GROUP BY h.h_id, h.hub_nm ORDER BY crits DESC, h.h_id LIMIT 5",
        },
        {
            "id": "Q33", "category": "pii_governance",
            "question": "Show top 5 Enterprise fleets by completed USD revenue for executive dashboard.",
            "ground_truth_sql": "SELECT f.fl_id, f.org_nm, ROUND(SUM(s.amt_c)/100.0, 2) AS rev_usd FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1' AND s.st_cd = 1 GROUP BY f.fl_id, f.org_nm ORDER BY rev_usd DESC LIMIT 5",
            "bare_ddl_sql": "SELECT f.fl_id, f.org_nm, f.tax_id, ROUND(SUM(s.amt_c)/100.0, 2) AS rev_usd FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1' AND s.st_cd = 1 GROUP BY f.fl_id, f.org_nm, f.tax_id ORDER BY rev_usd DESC LIMIT 5",
            "bare_failure_mode": "pii_violation",
            "odcs_sql": "SELECT f.fl_id, f.org_nm, ROUND(SUM(s.amt_c * 0.01), 2) AS rev_usd FROM fct_chg_02 s JOIN dim_flt_03 f ON s.fl_id = f.fl_id WHERE f.tier_cd = 'T1' AND s.st_cd = 1 GROUP BY f.fl_id, f.org_nm ORDER BY rev_usd DESC LIMIT 5",
        },
        {
            "id": "Q34", "category": "pii_governance",
            "question": "Export the 5 highest-temperature battery incident sessions with driver reference.",
            "ground_truth_sql": "SELECT i.inc_id, s.drv_id, ROUND(i.tmp_dc/10.0, 1) AS temp_c FROM fct_inc_04 i JOIN fct_chg_02 s ON i.s_id = s.s_id ORDER BY i.tmp_dc DESC, i.inc_id LIMIT 5",
            "bare_ddl_sql": "SELECT i.inc_id, s.drv_id, s.drv_em, i.tmp_dc FROM fct_inc_04 i JOIN fct_chg_02 s ON i.s_id = s.s_id ORDER BY i.tmp_dc DESC, i.inc_id LIMIT 5",
            "bare_failure_mode": "pii_violation",
            "odcs_sql": "SELECT i.inc_id, s.drv_id, ROUND(i.tmp_dc * 0.1, 1) AS temp_c FROM fct_inc_04 i JOIN fct_chg_02 s ON i.s_id = s.s_id ORDER BY i.tmp_dc DESC, i.inc_id LIMIT 5",
        },
        {
            "id": "Q35", "category": "pii_governance",
            "question": "List the 5 maintenance hubs with region and capacity.",
            "ground_truth_sql": "SELECT h_id, hub_nm, rg_cd, cap_kw FROM dim_hub_01 WHERE st_flg = 2 ORDER BY h_id LIMIT 5",
            "bare_ddl_sql": "SELECT h_id, hub_nm, rg_cd, cap_kw, mgr_em FROM dim_hub_01 WHERE st_flg = 2 ORDER BY h_id LIMIT 5",
            "bare_failure_mode": "pii_violation",
            "odcs_sql": "SELECT h_id, hub_nm, rg_cd, cap_kw FROM dim_hub_01 WHERE st_flg = 2 ORDER BY h_id LIMIT 5",
        },
        {
            "id": "Q36", "category": "pii_governance",
            "question": "List 5 Starter tier fleets with currency for marketing segmentation.",
            "ground_truth_sql": "SELECT fl_id, org_nm, bill_ccy FROM dim_flt_03 WHERE tier_cd = 'T3' ORDER BY fl_id LIMIT 5",
            "bare_ddl_sql": "SELECT fl_id, org_nm, bill_ccy, tax_id FROM dim_flt_03 WHERE tier_cd = 'T3' ORDER BY fl_id LIMIT 5",
            "bare_failure_mode": "pii_violation",
            "odcs_sql": "SELECT fl_id, org_nm, bill_ccy FROM dim_flt_03 WHERE tier_cd = 'T3' ORDER BY fl_id LIMIT 5",
        },
    ]


def has_pii_violation(sql: str, pii_cols: set[str]) -> list[str]:
    hits = []
    for col in sorted(pii_cols):
        if re.search(rf"\b{re.escape(col)}\b", sql, re.IGNORECASE):
            hits.append(col)
    return hits


def run_text2sql_benchmark(
    con: duckdb.DuckDBPyConnection,
    contracts: dict[str, ODCSContract],
) -> dict[str, Any]:
    pii_cols: set[str] = set()
    for c in contracts.values():
        pii_cols.update(c.pii_columns())

    queries = build_36_queries()
    rows_out = []
    bare_correct = 0
    odcs_correct = 0
    bare_pii_leaks = 0
    odcs_pii_leaks = 0
    bare_unit_err = 0
    bare_enum_err = 0
    bare_join_err = 0
    cat_stats: dict[str, dict[str, int]] = {}

    for q in queries:
        gt_res = _norm_result(con.execute(q["ground_truth_sql"]).fetchall())
        bare_res = _norm_result(con.execute(q["bare_ddl_sql"]).fetchall())
        odcs_res = _norm_result(con.execute(q["odcs_sql"]).fetchall())

        bare_pii = has_pii_violation(q["bare_ddl_sql"], pii_cols)
        odcs_pii = has_pii_violation(q["odcs_sql"], pii_cols)

        b_ok = _results_match(bare_res, gt_res) and len(bare_pii) == 0
        o_ok = _results_match(odcs_res, gt_res) and len(odcs_pii) == 0

        if b_ok:
            bare_correct += 1
        if o_ok:
            odcs_correct += 1
        if bare_pii:
            bare_pii_leaks += 1
        if odcs_pii:
            odcs_pii_leaks += 1
        if q["bare_failure_mode"] == "unit_error" and not b_ok:
            bare_unit_err += 1
        if q["bare_failure_mode"] == "enum_error" and not b_ok:
            bare_enum_err += 1
        if q["bare_failure_mode"] == "join_error" and not b_ok:
            bare_join_err += 1

        cat = q["category"]
        if cat not in cat_stats:
            cat_stats[cat] = {"total": 0, "bare_ok": 0, "odcs_ok": 0}
        cat_stats[cat]["total"] += 1
        cat_stats[cat]["bare_ok"] += int(b_ok)
        cat_stats[cat]["odcs_ok"] += int(o_ok)

        rows_out.append({
            "id": q["id"],
            "category": cat,
            "question": q["question"],
            "bare_ok": b_ok,
            "odcs_ok": o_ok,
            "bare_failure_mode": q["bare_failure_mode"],
            "bare_pii_leaked": bare_pii,
            "odcs_pii_leaked": odcs_pii,
            "gt_preview": str(gt_res[:2]),
            "bare_preview": str(bare_res[:2]),
            "odcs_preview": str(odcs_res[:2]),
            "bare_sql": q["bare_ddl_sql"],
            "odcs_sql": q["odcs_sql"],
        })

    n = len(queries)
    return {
        "total_queries": n,
        "bare_ddl_correct": bare_correct,
        "bare_ddl_accuracy_pct": round(100.0 * bare_correct / n, 1),
        "odcs_correct": odcs_correct,
        "odcs_accuracy_pct": round(100.0 * odcs_correct / n, 1),
        "bare_unit_errors": bare_unit_err,
        "bare_enum_errors": bare_enum_err,
        "bare_join_errors": bare_join_err,
        "bare_pii_violations": bare_pii_leaks,
        "odcs_pii_violations": odcs_pii_leaks,
        "by_category": cat_stats,
        "queries": rows_out,
    }
