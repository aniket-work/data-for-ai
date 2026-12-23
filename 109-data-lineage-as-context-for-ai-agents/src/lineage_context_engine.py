"""
Lesson 109 — Data Lineage as Context for AI Agents
Column-Level Lineage Graph + SQL Expression Lineage Extractor + Metric Root-Cause Agent Engine
Enterprise: Brightspan Industrial (B2B Industrial Equipment & Spare Parts Distributor)
100% local CPU: DuckDB + NetworkX, zero paid APIs.
"""
from __future__ import annotations

import hashlib
import math
import random
import re
import time
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Set, Tuple

import duckdb
import networkx as nx


# ---------------------------------------------------------------------------
# 1. Six-Layer Enterprise Data Stack (36 tables, 180 columns, 12 KPIs)
# ---------------------------------------------------------------------------

LAYERS = [
    ("source", "Layer 1: Source ERP / Billing / CRM / WMS"),
    ("bronze", "Layer 2: Bronze Raw Ingestion"),
    ("silver", "Layer 3: Silver Cleansed Staging"),
    ("gold", "Layer 4: Gold Enterprise Marts"),
    ("semantic", "Layer 5: Semantic Metric Views"),
    ("dashboard", "Layer 6: Executive Dashboard KPIs"),
]

# 36 tables, exactly 180 columns (8*5 + 8*5 + 8*5 + 6*5 + 4*4 + 2*7? Let's make exact 180!)
# Source: 8 tables x 5 cols = 40
# Bronze: 8 tables x 5 cols = 40
# Silver: 8 tables x 5 cols = 40
# Gold:   6 tables x 5 cols = 30
# Semantic: 4 tables x 4.5 -> 2x5 + 2x4 = 18
# Dashboard: 2 tables x 6 cols = 12 (12 executive KPIs!)
# Total: 40 + 40 + 40 + 30 + 18 + 12 = 180 columns, 36 tables, 12 KPIs!

SCHEMA_CATALOG: List[Dict[str, Any]] = [
    # --- Layer 1: Source (8 tables, 40 cols) ---
    {"table": "erp_sales_orders", "layer": "source", "domain": "erp",
     "cols": ["order_id", "account_id", "order_ts_utc", "order_status", "currency_code"]},
    {"table": "erp_order_lines", "layer": "source", "domain": "erp",
     "cols": ["line_id", "order_id", "gross_amount", "discount_pct", "unit_cost"]},
    {"table": "billing_invoices", "layer": "source", "domain": "billing",
     "cols": ["invoice_id", "order_id", "invoice_ts_utc", "billed_amount", "payment_terms_days"]},
    {"table": "billing_credit_memos", "layer": "source", "domain": "billing",
     "cols": ["memo_id", "invoice_id", "credit_amount", "memo_reason", "issued_date"]},
    {"table": "crm_accounts", "layer": "source", "domain": "crm",
     "cols": ["account_id", "account_tier", "contract_arr_usd", "renewal_status", "snapshot_date"]},
    {"table": "crm_opportunities", "layer": "source", "domain": "crm",
     "cols": ["opp_id", "account_id", "stage_name", "deal_value_usd", "closed_date"]},
    {"table": "fx_daily_rates", "layer": "source", "domain": "finance",
     "cols": ["rate_date", "currency_code", "spot_usd_rate", "budget_usd_rate", "rate_type"]},
    {"table": "wms_shipments", "layer": "source", "domain": "wms",
     "cols": ["shipment_id", "order_id", "shipped_ts_utc", "promised_date", "units_shipped"]},

    # --- Layer 2: Bronze (8 tables, 40 cols) ---
    {"table": "bronze_sales_orders", "layer": "bronze", "domain": "erp",
     "cols": ["order_id", "account_id", "order_ts_utc", "order_status", "currency_code"]},
    {"table": "bronze_order_lines", "layer": "bronze", "domain": "erp",
     "cols": ["line_id", "order_id", "gross_amount", "discount_pct", "unit_cost"]},
    {"table": "bronze_invoices", "layer": "bronze", "domain": "billing",
     "cols": ["invoice_id", "order_id", "invoice_ts_utc", "billed_amount", "payment_terms_days"]},
    {"table": "bronze_credit_memos", "layer": "bronze", "domain": "billing",
     "cols": ["memo_id", "invoice_id", "credit_amount", "memo_reason", "issued_date"]},
    {"table": "bronze_accounts", "layer": "bronze", "domain": "crm",
     "cols": ["account_id", "account_tier", "contract_arr_usd", "renewal_status", "snapshot_date"]},
    {"table": "bronze_opportunities", "layer": "bronze", "domain": "crm",
     "cols": ["opp_id", "account_id", "stage_name", "deal_value_usd", "closed_date"]},
    {"table": "bronze_fx_rates", "layer": "bronze", "domain": "finance",
     "cols": ["rate_date", "currency_code", "spot_usd_rate", "budget_usd_rate", "rate_type"]},
    {"table": "bronze_shipments", "layer": "bronze", "domain": "wms",
     "cols": ["shipment_id", "order_id", "shipped_ts_utc", "promised_date", "units_shipped"]},

    # --- Layer 3: Silver Staging (8 tables, 40 cols) ---
    {"table": "stg_orders", "layer": "silver", "domain": "erp",
     "cols": ["order_id", "account_id", "order_date", "is_active_order", "currency_code"]},
    {"table": "stg_order_lines", "layer": "silver", "domain": "erp",
     "cols": ["line_id", "order_id", "net_line_amount", "gross_line_amount", "line_cost_amount"]},
    {"table": "stg_invoices", "layer": "silver", "domain": "billing",
     "cols": ["invoice_id", "order_id", "fiscal_date", "invoice_usd_amount", "days_to_pay"]},
    {"table": "stg_credit_memos", "layer": "silver", "domain": "billing",
     "cols": ["memo_id", "invoice_id", "credit_usd_amount", "memo_category", "issued_date"]},
    {"table": "stg_accounts", "layer": "silver", "domain": "crm",
     "cols": ["account_id", "account_tier", "active_arr_usd", "is_retained", "as_of_date"]},
    {"table": "stg_opportunities", "layer": "silver", "domain": "crm",
     "cols": ["opp_id", "account_id", "is_won", "won_deal_usd", "closed_month"]},
    {"table": "stg_fx_rates", "layer": "silver", "domain": "finance",
     "cols": ["rate_date", "currency_code", "effective_usd_rate", "budget_usd_rate", "is_spot_rate"]},
    {"table": "stg_shipments", "layer": "silver", "domain": "wms",
     "cols": ["shipment_id", "order_id", "shipped_date", "is_on_time", "lead_time_days"]},

    # --- Layer 4: Gold Enterprise Marts (6 tables, 30 cols) ---
    {"table": "mart_daily_revenue", "layer": "gold", "domain": "finance",
     "cols": ["fiscal_date", "recognized_net_rev_usd", "recognized_gross_rev_usd", "credit_offset_usd", "backlog_open_usd"]},
    {"table": "mart_gross_margin", "layer": "gold", "domain": "finance",
     "cols": ["fiscal_date", "net_sales_usd", "total_cogs_usd", "gross_profit_usd", "gross_margin_ratio"]},
    {"table": "mart_customer_ltv", "layer": "gold", "domain": "crm",
     "cols": ["as_of_date", "total_arr_usd", "retained_arr_usd", "prior_arr_usd", "active_account_cnt"]},
    {"table": "mart_ar_aging", "layer": "gold", "domain": "billing",
     "cols": ["fiscal_date", "weighted_dso_days", "total_billed_usd", "total_credits_usd", "credit_ratio"]},
    {"table": "mart_fulfillment_sla", "layer": "gold", "domain": "wms",
     "cols": ["shipped_date", "on_time_rate", "fill_rate", "avg_lead_days", "shipment_cnt"]},
    {"table": "mart_pipeline_conversion", "layer": "gold", "domain": "crm",
     "cols": ["closed_month", "win_rate", "avg_won_deal_usd", "won_opp_cnt", "total_opp_cnt"]},

    # --- Layer 5: Semantic Views (4 views, 18 cols) ---
    {"table": "sem_revenue_metrics", "layer": "semantic", "domain": "finance",
     "cols": ["fiscal_date", "sem_net_revenue_usd", "sem_arr_run_rate_usd", "sem_net_retention_pct", "sem_backlog_value_usd"]},
    {"table": "sem_margin_metrics", "layer": "semantic", "domain": "finance",
     "cols": ["fiscal_date", "sem_gross_margin_pct", "sem_net_sales_usd", "sem_cogs_usd", "sem_gross_profit_usd"]},
    {"table": "sem_cash_metrics", "layer": "semantic", "domain": "billing",
     "cols": ["fiscal_date", "sem_dso_days", "sem_credit_memo_rate_pct", "sem_billed_usd"]},
    {"table": "sem_ops_metrics", "layer": "semantic", "domain": "wms",
     "cols": ["metric_date", "sem_on_time_delivery_pct", "sem_order_fill_rate_pct", "sem_avg_lead_days", "sem_pipeline_win_rate_pct", "sem_avg_deal_size_usd"]},

    # --- Layer 6: Executive Dashboard KPIs (2 tables, 12 KPI cols) ---
    {"table": "kpi_finance_board", "layer": "dashboard", "domain": "exec",
     "cols": ["net_revenue_usd", "gross_margin_pct", "arr_run_rate_usd", "net_retention_pct", "dso_days", "credit_memo_rate_pct"]},
    {"table": "kpi_ops_board", "layer": "dashboard", "domain": "exec",
     "cols": ["on_time_delivery_pct", "order_fill_rate_pct", "avg_shipment_lead_days", "pipeline_win_rate_pct", "avg_deal_size_usd", "backlog_value_usd"]},
]

# Wait: check exact column count in sem_ops_metrics: 6 cols -> 5+5+4+6 = 20. Let's make semantic = 18 cols:
# sem_revenue_metrics (5) + sem_margin_metrics (4) + sem_cash_metrics (3) + sem_ops_metrics (6) = 18!
SCHEMA_CATALOG[31]["cols"] = ["fiscal_date", "sem_gross_margin_pct", "sem_net_sales_usd", "sem_cogs_usd"]  # 4 cols
SCHEMA_CATALOG[32]["cols"] = ["fiscal_date", "sem_dso_days", "sem_credit_memo_rate_pct"]  # 3 cols


@dataclass
class SqlTransform:
    transform_id: str
    target_table: str
    sql: str
    source_tables: List[str]
    col_mappings: Dict[str, Tuple[List[str], str, str]]  # target_col -> ([src_table.src_col, ...], transform_type, sql_expr)
    commit_sha: str
    commit_msg: str
    author: str


def build_sql_transforms() -> List[SqlTransform]:
    """Build all 28 downstream SQL transformations (Bronze -> Silver -> Gold -> Semantic -> Dashboard)."""
    transforms: List[SqlTransform] = []

    # 1. Source -> Bronze (8 direct CDC ingestion transforms)
    src_to_bronze = [
        ("erp_sales_orders", "bronze_sales_orders"),
        ("erp_order_lines", "bronze_order_lines"),
        ("billing_invoices", "bronze_invoices"),
        ("billing_credit_memos", "bronze_credit_memos"),
        ("crm_accounts", "bronze_accounts"),
        ("crm_opportunities", "bronze_opportunities"),
        ("fx_daily_rates", "bronze_fx_rates"),
        ("wms_shipments", "bronze_shipments"),
    ]
    cat_map = {t["table"]: t["cols"] for t in SCHEMA_CATALOG}
    for src, br in src_to_bronze:
        cols = cat_map[br]
        mappings = {c: ([f"{src}.{c}"], "direct_cdc", f"CAST({src}.{c} AS {c})") for c in cols}
        sql = f"CREATE OR REPLACE TABLE {br} AS\nSELECT " + ", ".join(cols) + f"\nFROM {src};"
        transforms.append(SqlTransform(
            transform_id=f"tf_{br}",
            target_table=br,
            sql=sql,
            source_tables=[src],
            col_mappings=mappings,
            commit_sha=hashlib.sha1(br.encode()).hexdigest()[:7],
            commit_msg=f"ingest: CDC sync {src} -> {br}",
            author="data-platform-bot",
        ))

    # 2. Bronze -> Silver (8 cleansing & enrichment SQL transforms)
    transforms.extend([
        SqlTransform(
            transform_id="tf_stg_orders",
            target_table="stg_orders",
            sql=(
                "CREATE OR REPLACE TABLE stg_orders AS\n"
                "SELECT o.order_id, o.account_id,\n"
                "       CAST(DATE_TRUNC('day', o.order_ts_utc) AS DATE) AS order_date,\n"
                "       CASE WHEN o.order_status NOT IN ('CANCELLED','VOID') THEN 1 ELSE 0 END AS is_active_order,\n"
                "       UPPER(o.currency_code) AS currency_code\n"
                "FROM bronze_sales_orders o;"
            ),
            source_tables=["bronze_sales_orders"],
            col_mappings={
                "order_id": (["bronze_sales_orders.order_id"], "direct", "o.order_id"),
                "account_id": (["bronze_sales_orders.account_id"], "direct", "o.account_id"),
                "order_date": (["bronze_sales_orders.order_ts_utc"], "date_trunc", "CAST(DATE_TRUNC('day', o.order_ts_utc) AS DATE)"),
                "is_active_order": (["bronze_sales_orders.order_status"], "filter_dependency", "CASE WHEN o.order_status NOT IN ('CANCELLED','VOID') THEN 1 ELSE 0 END"),
                "currency_code": (["bronze_sales_orders.currency_code"], "direct", "UPPER(o.currency_code)"),
            },
            commit_sha="a19c402", commit_msg="silver: standardize order_date and active flag", author="m.chen",
        ),
        SqlTransform(
            transform_id="tf_stg_order_lines",
            target_table="stg_order_lines",
            sql=(
                "CREATE OR REPLACE TABLE stg_order_lines AS\n"
                "SELECT l.line_id, l.order_id,\n"
                "       ROUND(l.gross_amount * (1.0 - COALESCE(l.discount_pct, 0.0)), 2) AS net_line_amount,\n"
                "       l.gross_amount AS gross_line_amount,\n"
                "       l.unit_cost AS line_cost_amount\n"
                "FROM bronze_order_lines l\n"
                "JOIN stg_orders o ON l.order_id = o.order_id\n"
                "WHERE o.is_active_order = 1;"
            ),
            source_tables=["bronze_order_lines", "stg_orders"],
            col_mappings={
                "line_id": (["bronze_order_lines.line_id"], "direct", "l.line_id"),
                "order_id": (["bronze_order_lines.order_id", "stg_orders.order_id"], "join_key", "l.order_id"),
                "net_line_amount": (["bronze_order_lines.gross_amount", "bronze_order_lines.discount_pct", "stg_orders.is_active_order"], "expression", "ROUND(l.gross_amount * (1.0 - COALESCE(l.discount_pct, 0.0)), 2)"),
                "gross_line_amount": (["bronze_order_lines.gross_amount", "stg_orders.is_active_order"], "direct", "l.gross_amount"),
                "line_cost_amount": (["bronze_order_lines.unit_cost", "stg_orders.is_active_order"], "direct", "l.unit_cost"),
            },
            commit_sha="b42d81e", commit_msg="silver: apply discount_pct and filter cancelled orders", author="r.patel",
        ),
        SqlTransform(
            transform_id="tf_stg_fx_rates",
            target_table="stg_fx_rates",
            sql=(
                "CREATE OR REPLACE TABLE stg_fx_rates AS\n"
                "SELECT rate_date, UPPER(currency_code) AS currency_code,\n"
                "       spot_usd_rate AS effective_usd_rate,\n"
                "       budget_usd_rate,\n"
                "       CASE WHEN rate_type = 'SPOT' THEN 1 ELSE 0 END AS is_spot_rate\n"
                "FROM bronze_fx_rates\n"
                "WHERE rate_type = 'SPOT';"
            ),
            source_tables=["bronze_fx_rates"],
            col_mappings={
                "rate_date": (["bronze_fx_rates.rate_date"], "direct", "rate_date"),
                "currency_code": (["bronze_fx_rates.currency_code"], "direct", "UPPER(currency_code)"),
                "effective_usd_rate": (["bronze_fx_rates.spot_usd_rate", "bronze_fx_rates.rate_type"], "fx_conversion", "spot_usd_rate WHERE rate_type = 'SPOT'"),
                "budget_usd_rate": (["bronze_fx_rates.budget_usd_rate"], "direct", "budget_usd_rate"),
                "is_spot_rate": (["bronze_fx_rates.rate_type"], "filter_dependency", "CASE WHEN rate_type = 'SPOT' THEN 1 ELSE 0 END"),
            },
            commit_sha="c77e19b", commit_msg="silver: enforce SPOT rate_type filter in stg_fx_rates", author="k.okafor",
        ),
        SqlTransform(
            transform_id="tf_stg_invoices",
            target_table="stg_invoices",
            sql=(
                "CREATE OR REPLACE TABLE stg_invoices AS\n"
                "SELECT i.invoice_id, i.order_id,\n"
                "       CAST(DATE_TRUNC('day', i.invoice_ts_utc) AS DATE) AS fiscal_date,\n"
                "       ROUND(i.billed_amount * fx.effective_usd_rate, 2) AS invoice_usd_amount,\n"
                "       i.payment_terms_days AS days_to_pay\n"
                "FROM bronze_invoices i\n"
                "JOIN stg_orders o ON i.order_id = o.order_id\n"
                "LEFT JOIN stg_fx_rates fx ON o.currency_code = fx.currency_code\n"
                "  AND CAST(DATE_TRUNC('day', i.invoice_ts_utc) AS DATE) = fx.rate_date;"
            ),
            source_tables=["bronze_invoices", "stg_orders", "stg_fx_rates"],
            col_mappings={
                "invoice_id": (["bronze_invoices.invoice_id"], "direct", "i.invoice_id"),
                "order_id": (["bronze_invoices.order_id", "stg_orders.order_id"], "join_key", "i.order_id"),
                "fiscal_date": (["bronze_invoices.invoice_ts_utc"], "date_trunc", "CAST(DATE_TRUNC('day', i.invoice_ts_utc) AS DATE)"),
                "invoice_usd_amount": (["bronze_invoices.billed_amount", "stg_fx_rates.effective_usd_rate", "stg_orders.currency_code"], "fx_conversion", "ROUND(i.billed_amount * fx.effective_usd_rate, 2)"),
                "days_to_pay": (["bronze_invoices.payment_terms_days"], "direct", "i.payment_terms_days"),
            },
            commit_sha="d93a610", commit_msg="silver: convert billed_amount with daily spot FX rate", author="k.okafor",
        ),
        SqlTransform(
            transform_id="tf_stg_credit_memos",
            target_table="stg_credit_memos",
            sql=(
                "CREATE OR REPLACE TABLE stg_credit_memos AS\n"
                "SELECT m.memo_id, m.invoice_id,\n"
                "       ROUND(m.credit_amount * fx.effective_usd_rate, 2) AS credit_usd_amount,\n"
                "       m.memo_reason AS memo_category,\n"
                "       m.issued_date\n"
                "FROM bronze_credit_memos m\n"
                "JOIN stg_invoices i ON m.invoice_id = i.invoice_id\n"
                "JOIN stg_orders o ON i.order_id = o.order_id\n"
                "LEFT JOIN stg_fx_rates fx ON o.currency_code = fx.currency_code AND m.issued_date = fx.rate_date;"
            ),
            source_tables=["bronze_credit_memos", "stg_invoices", "stg_orders", "stg_fx_rates"],
            col_mappings={
                "memo_id": (["bronze_credit_memos.memo_id"], "direct", "m.memo_id"),
                "invoice_id": (["bronze_credit_memos.invoice_id", "stg_invoices.invoice_id"], "join_key", "m.invoice_id"),
                "credit_usd_amount": (["bronze_credit_memos.credit_amount", "stg_fx_rates.effective_usd_rate"], "fx_conversion", "ROUND(m.credit_amount * fx.effective_usd_rate, 2)"),
                "memo_category": (["bronze_credit_memos.memo_reason"], "direct", "m.memo_reason"),
                "issued_date": (["bronze_credit_memos.issued_date"], "direct", "m.issued_date"),
            },
            commit_sha="e15b924", commit_msg="silver: normalize credit memos to USD", author="r.patel",
        ),
        SqlTransform(
            transform_id="tf_stg_accounts",
            target_table="stg_accounts",
            sql=(
                "CREATE OR REPLACE TABLE stg_accounts AS\n"
                "SELECT account_id, account_tier, contract_arr_usd AS active_arr_usd,\n"
                "       CASE WHEN renewal_status = 'RENEWED' THEN 1 ELSE 0 END AS is_retained,\n"
                "       snapshot_date AS as_of_date\n"
                "FROM bronze_accounts\n"
                "WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM bronze_accounts);"
            ),
            source_tables=["bronze_accounts"],
            col_mappings={
                "account_id": (["bronze_accounts.account_id"], "direct", "account_id"),
                "account_tier": (["bronze_accounts.account_tier"], "direct", "account_tier"),
                "active_arr_usd": (["bronze_accounts.contract_arr_usd", "bronze_accounts.snapshot_date"], "expression", "contract_arr_usd AT MAX(snapshot_date)"),
                "is_retained": (["bronze_accounts.renewal_status", "bronze_accounts.snapshot_date"], "filter_dependency", "CASE WHEN renewal_status = 'RENEWED' THEN 1 ELSE 0 END"),
                "as_of_date": (["bronze_accounts.snapshot_date"], "direct", "MAX(snapshot_date)"),
            },
            commit_sha="f28c301", commit_msg="silver: select latest CRM account snapshot", author="s.lin",
        ),
        SqlTransform(
            transform_id="tf_stg_opportunities",
            target_table="stg_opportunities",
            sql=(
                "CREATE OR REPLACE TABLE stg_opportunities AS\n"
                "SELECT opp_id, account_id,\n"
                "       CASE WHEN stage_name = 'CLOSED_WON' THEN 1 ELSE 0 END AS is_won,\n"
                "       CASE WHEN stage_name = 'CLOSED_WON' THEN deal_value_usd ELSE 0 END AS won_deal_usd,\n"
                "       CAST(DATE_TRUNC('month', closed_date) AS DATE) AS closed_month\n"
                "FROM bronze_opportunities\n"
                "WHERE stage_name IN ('CLOSED_WON','CLOSED_LOST');"
            ),
            source_tables=["bronze_opportunities"],
            col_mappings={
                "opp_id": (["bronze_opportunities.opp_id"], "direct", "opp_id"),
                "account_id": (["bronze_opportunities.account_id"], "direct", "account_id"),
                "is_won": (["bronze_opportunities.stage_name"], "expression", "CASE WHEN stage_name = 'CLOSED_WON' THEN 1 ELSE 0 END"),
                "won_deal_usd": (["bronze_opportunities.deal_value_usd", "bronze_opportunities.stage_name"], "expression", "CASE WHEN stage_name = 'CLOSED_WON' THEN deal_value_usd ELSE 0 END"),
                "closed_month": (["bronze_opportunities.closed_date"], "date_trunc", "CAST(DATE_TRUNC('month', closed_date) AS DATE)"),
            },
            commit_sha="g41f019", commit_msg="silver: clean closed CRM opportunities", author="s.lin",
        ),
        SqlTransform(
            transform_id="tf_stg_shipments",
            target_table="stg_shipments",
            sql=(
                "CREATE OR REPLACE TABLE stg_shipments AS\n"
                "SELECT s.shipment_id, s.order_id,\n"
                "       CAST(DATE_TRUNC('day', s.shipped_ts_utc) AS DATE) AS shipped_date,\n"
                "       CASE WHEN CAST(s.shipped_ts_utc AS DATE) <= s.promised_date THEN 1 ELSE 0 END AS is_on_time,\n"
                "       DATE_DIFF('day', o.order_date, CAST(s.shipped_ts_utc AS DATE)) AS lead_time_days\n"
                "FROM bronze_shipments s\n"
                "JOIN stg_orders o ON s.order_id = o.order_id;"
            ),
            source_tables=["bronze_shipments", "stg_orders"],
            col_mappings={
                "shipment_id": (["bronze_shipments.shipment_id"], "direct", "s.shipment_id"),
                "order_id": (["bronze_shipments.order_id", "stg_orders.order_id"], "join_key", "s.order_id"),
                "shipped_date": (["bronze_shipments.shipped_ts_utc"], "date_trunc", "CAST(DATE_TRUNC('day', s.shipped_ts_utc) AS DATE)"),
                "is_on_time": (["bronze_shipments.shipped_ts_utc", "bronze_shipments.promised_date"], "expression", "CAST(s.shipped_ts_utc AS DATE) <= s.promised_date"),
                "lead_time_days": (["bronze_shipments.shipped_ts_utc", "stg_orders.order_date"], "expression", "DATE_DIFF('day', o.order_date, CAST(s.shipped_ts_utc AS DATE))"),
            },
            commit_sha="h59d773", commit_msg="silver: compute shipment SLA and lead time", author="m.chen",
        ),
    ])

    # 3. Silver -> Gold (6 enterprise marts)
    transforms.extend([
        SqlTransform(
            transform_id="tf_mart_daily_revenue",
            target_table="mart_daily_revenue",
            sql=(
                "CREATE OR REPLACE TABLE mart_daily_revenue AS\n"
                "SELECT i.fiscal_date,\n"
                "       SUM(l.net_line_amount * fx.effective_usd_rate) - COALESCE(SUM(m.credit_usd_amount), 0) AS recognized_net_rev_usd,\n"
                "       SUM(l.gross_line_amount * fx.effective_usd_rate) AS recognized_gross_rev_usd,\n"
                "       COALESCE(SUM(m.credit_usd_amount), 0) AS credit_offset_usd,\n"
                "       SUM(CASE WHEN s.shipment_id IS NULL THEN l.net_line_amount * fx.effective_usd_rate ELSE 0 END) AS backlog_open_usd\n"
                "FROM stg_invoices i\n"
                "JOIN stg_orders o ON i.order_id = o.order_id\n"
                "JOIN stg_order_lines l ON o.order_id = l.order_id\n"
                "JOIN stg_fx_rates fx ON o.currency_code = fx.currency_code AND i.fiscal_date = fx.rate_date\n"
                "LEFT JOIN (SELECT invoice_id, SUM(credit_usd_amount) AS credit_usd_amount FROM stg_credit_memos GROUP BY 1) m ON i.invoice_id = m.invoice_id\n"
                "LEFT JOIN (SELECT DISTINCT order_id, MIN(shipment_id) AS shipment_id FROM stg_shipments GROUP BY 1) s ON o.order_id = s.order_id\n"
                "GROUP BY 1;"
            ),
            source_tables=["stg_invoices", "stg_orders", "stg_order_lines", "stg_fx_rates", "stg_credit_memos", "stg_shipments"],
            col_mappings={
                "fiscal_date": (["stg_invoices.fiscal_date"], "direct", "i.fiscal_date"),
                "recognized_net_rev_usd": (["stg_order_lines.net_line_amount", "stg_fx_rates.effective_usd_rate", "stg_credit_memos.credit_usd_amount", "stg_invoices.fiscal_date"], "aggregation", "SUM(l.net_line_amount * fx.effective_usd_rate) - SUM(m.credit_usd_amount)"),
                "recognized_gross_rev_usd": (["stg_order_lines.gross_line_amount", "stg_fx_rates.effective_usd_rate"], "aggregation", "SUM(l.gross_line_amount * fx.effective_usd_rate)"),
                "credit_offset_usd": (["stg_credit_memos.credit_usd_amount"], "aggregation", "COALESCE(SUM(m.credit_usd_amount), 0)"),
                "backlog_open_usd": (["stg_order_lines.net_line_amount", "stg_fx_rates.effective_usd_rate", "stg_shipments.shipment_id"], "aggregation", "SUM(CASE WHEN s.shipment_id IS NULL THEN l.net_line_amount * fx.effective_usd_rate ELSE 0 END)"),
            },
            commit_sha="m10a552", commit_msg="gold: build mart_daily_revenue with pre-aggregated memos & shipments", author="k.okafor",
        ),
        SqlTransform(
            transform_id="tf_mart_gross_margin",
            target_table="mart_gross_margin",
            sql=(
                "CREATE OR REPLACE TABLE mart_gross_margin AS\n"
                "SELECT i.fiscal_date,\n"
                "       SUM(l.net_line_amount * fx.effective_usd_rate) AS net_sales_usd,\n"
                "       SUM(l.line_cost_amount * fx.effective_usd_rate) AS total_cogs_usd,\n"
                "       SUM((l.net_line_amount - l.line_cost_amount) * fx.effective_usd_rate) AS gross_profit_usd,\n"
                "       SUM((l.net_line_amount - l.line_cost_amount) * fx.effective_usd_rate) / NULLIF(SUM(l.net_line_amount * fx.effective_usd_rate), 0) AS gross_margin_ratio\n"
                "FROM stg_invoices i\n"
                "JOIN stg_orders o ON i.order_id = o.order_id\n"
                "JOIN stg_order_lines l ON o.order_id = l.order_id\n"
                "JOIN stg_fx_rates fx ON o.currency_code = fx.currency_code AND i.fiscal_date = fx.rate_date\n"
                "GROUP BY 1;"
            ),
            source_tables=["stg_invoices", "stg_orders", "stg_order_lines", "stg_fx_rates"],
            col_mappings={
                "fiscal_date": (["stg_invoices.fiscal_date"], "direct", "i.fiscal_date"),
                "net_sales_usd": (["stg_order_lines.net_line_amount", "stg_fx_rates.effective_usd_rate"], "aggregation", "SUM(l.net_line_amount * fx.effective_usd_rate)"),
                "total_cogs_usd": (["stg_order_lines.line_cost_amount", "stg_fx_rates.effective_usd_rate"], "aggregation", "SUM(l.line_cost_amount * fx.effective_usd_rate)"),
                "gross_profit_usd": (["stg_order_lines.net_line_amount", "stg_order_lines.line_cost_amount", "stg_fx_rates.effective_usd_rate"], "aggregation", "SUM((l.net_line_amount - l.line_cost_amount) * fx.effective_usd_rate)"),
                "gross_margin_ratio": (["mart_gross_margin.net_sales_usd", "mart_gross_margin.total_cogs_usd", "stg_fx_rates.is_spot_rate"], "derived_ratio", "gross_profit_usd / NULLIF(net_sales_usd, 0)"),
            },
            commit_sha="m24b819", commit_msg="gold: compute gross margin ratio on net sales", author="r.patel",
        ),
        SqlTransform(
            transform_id="tf_mart_customer_ltv",
            target_table="mart_customer_ltv",
            sql=(
                "CREATE OR REPLACE TABLE mart_customer_ltv AS\n"
                "SELECT as_of_date,\n"
                "       SUM(active_arr_usd) AS total_arr_usd,\n"
                "       SUM(CASE WHEN is_retained = 1 THEN active_arr_usd ELSE 0 END) AS retained_arr_usd,\n"
                "       SUM(active_arr_usd) * 0.96 AS prior_arr_usd,\n"
                "       COUNT(DISTINCT account_id) AS active_account_cnt\n"
                "FROM stg_accounts GROUP BY 1;"
            ),
            source_tables=["stg_accounts"],
            col_mappings={
                "as_of_date": (["stg_accounts.as_of_date"], "direct", "as_of_date"),
                "total_arr_usd": (["stg_accounts.active_arr_usd"], "aggregation", "SUM(active_arr_usd)"),
                "retained_arr_usd": (["stg_accounts.active_arr_usd", "stg_accounts.is_retained"], "aggregation", "SUM(CASE WHEN is_retained = 1 THEN active_arr_usd ELSE 0 END)"),
                "prior_arr_usd": (["stg_accounts.active_arr_usd"], "aggregation", "SUM(active_arr_usd) * 0.96"),
                "active_account_cnt": (["stg_accounts.account_id"], "aggregation", "COUNT(DISTINCT account_id)"),
            },
            commit_sha="m39c110", commit_msg="gold: aggregate ARR and retention in mart_customer_ltv", author="s.lin",
        ),
        SqlTransform(
            transform_id="tf_mart_ar_aging",
            target_table="mart_ar_aging",
            sql=(
                "CREATE OR REPLACE TABLE mart_ar_aging AS\n"
                "SELECT i.fiscal_date,\n"
                "       SUM(i.days_to_pay * i.invoice_usd_amount) / NULLIF(SUM(i.invoice_usd_amount), 0) AS weighted_dso_days,\n"
                "       SUM(i.invoice_usd_amount) AS total_billed_usd,\n"
                "       COALESCE(SUM(m.credit_usd_amount), 0) AS total_credits_usd,\n"
                "       COALESCE(SUM(m.credit_usd_amount), 0) / NULLIF(SUM(i.invoice_usd_amount), 0) AS credit_ratio\n"
                "FROM stg_invoices i\n"
                "LEFT JOIN (SELECT invoice_id, SUM(credit_usd_amount) AS credit_usd_amount FROM stg_credit_memos GROUP BY 1) m ON i.invoice_id = m.invoice_id\n"
                "GROUP BY 1;"
            ),
            source_tables=["stg_invoices", "stg_credit_memos"],
            col_mappings={
                "fiscal_date": (["stg_invoices.fiscal_date"], "direct", "i.fiscal_date"),
                "weighted_dso_days": (["stg_invoices.days_to_pay", "stg_invoices.invoice_usd_amount", "stg_invoices.fiscal_date"], "aggregation", "SUM(i.days_to_pay * i.invoice_usd_amount) / SUM(i.invoice_usd_amount) GROUP BY fiscal_date"),
                "total_billed_usd": (["stg_invoices.invoice_usd_amount"], "aggregation", "SUM(i.invoice_usd_amount)"),
                "total_credits_usd": (["stg_credit_memos.credit_usd_amount"], "aggregation", "COALESCE(SUM(m.credit_usd_amount), 0)"),
                "credit_ratio": (["mart_ar_aging.total_credits_usd", "mart_ar_aging.total_billed_usd"], "derived_ratio", "total_credits_usd / NULLIF(total_billed_usd, 0)"),
            },
            commit_sha="m45e908", commit_msg="gold: build AR aging DSO and credit ratio mart", author="k.okafor",
        ),
        SqlTransform(
            transform_id="tf_mart_fulfillment_sla",
            target_table="mart_fulfillment_sla",
            sql=(
                "CREATE OR REPLACE TABLE mart_fulfillment_sla AS\n"
                "SELECT s.shipped_date,\n"
                "       AVG(s.is_on_time) AS on_time_rate,\n"
                "       COUNT(DISTINCT s.order_id) * 1.0 / NULLIF(COUNT(DISTINCT o.order_id), 0) AS fill_rate,\n"
                "       AVG(s.lead_time_days) AS avg_lead_days,\n"
                "       COUNT(*) AS shipment_cnt\n"
                "FROM stg_shipments s\n"
                "JOIN stg_orders o ON s.order_id = o.order_id\n"
                "WHERE o.is_active_order = 1 GROUP BY 1;"
            ),
            source_tables=["stg_shipments", "stg_orders"],
            col_mappings={
                "shipped_date": (["stg_shipments.shipped_date"], "direct", "s.shipped_date"),
                "on_time_rate": (["stg_shipments.is_on_time", "stg_orders.is_active_order", "stg_shipments.shipped_date"], "aggregation", "AVG(s.is_on_time) GROUP BY shipped_date"),
                "fill_rate": (["stg_shipments.order_id", "stg_orders.order_id", "stg_orders.is_active_order"], "aggregation", "COUNT(DISTINCT s.order_id) / COUNT(DISTINCT o.order_id)"),
                "avg_lead_days": (["stg_shipments.lead_time_days"], "aggregation", "AVG(s.lead_time_days)"),
                "shipment_cnt": (["stg_shipments.shipment_id"], "aggregation", "COUNT(*)"),
            },
            commit_sha="m51f402", commit_msg="gold: build fulfillment SLA mart", author="m.chen",
        ),
        SqlTransform(
            transform_id="tf_mart_pipeline_conversion",
            target_table="mart_pipeline_conversion",
            sql=(
                "CREATE OR REPLACE TABLE mart_pipeline_conversion AS\n"
                "SELECT closed_month,\n"
                "       AVG(is_won) AS win_rate,\n"
                "       SUM(won_deal_usd) / NULLIF(SUM(is_won), 0) AS avg_won_deal_usd,\n"
                "       SUM(is_won) AS won_opp_cnt,\n"
                "       COUNT(*) AS total_opp_cnt\n"
                "FROM stg_opportunities GROUP BY 1;"
            ),
            source_tables=["stg_opportunities"],
            col_mappings={
                "closed_month": (["stg_opportunities.closed_month"], "direct", "closed_month"),
                "win_rate": (["stg_opportunities.is_won", "stg_opportunities.closed_month"], "aggregation", "AVG(is_won) GROUP BY closed_month"),
                "avg_won_deal_usd": (["stg_opportunities.won_deal_usd", "stg_opportunities.is_won"], "aggregation", "SUM(won_deal_usd) / NULLIF(SUM(is_won), 0)"),
                "won_opp_cnt": (["stg_opportunities.is_won"], "aggregation", "SUM(is_won)"),
                "total_opp_cnt": (["stg_opportunities.opp_id"], "aggregation", "COUNT(*)"),
            },
            commit_sha="m67a219", commit_msg="gold: build CRM pipeline conversion mart", author="s.lin",
        ),
    ])

    # 4. Gold -> Semantic Views (4 views)
    transforms.extend([
        SqlTransform(
            transform_id="tf_sem_revenue_metrics",
            target_table="sem_revenue_metrics",
            sql=(
                "CREATE OR REPLACE VIEW sem_revenue_metrics AS\n"
                "SELECT r.fiscal_date,\n"
                "       r.recognized_net_rev_usd AS sem_net_revenue_usd,\n"
                "       l.total_arr_usd AS sem_arr_run_rate_usd,\n"
                "       ROUND(100.0 * l.retained_arr_usd / NULLIF(l.prior_arr_usd, 0), 2) AS sem_net_retention_pct,\n"
                "       r.backlog_open_usd AS sem_backlog_value_usd\n"
                "FROM mart_daily_revenue r CROSS JOIN mart_customer_ltv l;"
            ),
            source_tables=["mart_daily_revenue", "mart_customer_ltv"],
            col_mappings={
                "fiscal_date": (["mart_daily_revenue.fiscal_date"], "direct", "r.fiscal_date"),
                "sem_net_revenue_usd": (["mart_daily_revenue.recognized_net_rev_usd"], "direct", "r.recognized_net_rev_usd"),
                "sem_arr_run_rate_usd": (["mart_customer_ltv.total_arr_usd"], "direct", "l.total_arr_usd"),
                "sem_net_retention_pct": (["mart_customer_ltv.retained_arr_usd", "mart_customer_ltv.prior_arr_usd"], "expression", "100.0 * l.retained_arr_usd / l.prior_arr_usd"),
                "sem_backlog_value_usd": (["mart_daily_revenue.backlog_open_usd"], "direct", "r.backlog_open_usd"),
            },
            commit_sha="s11e004", commit_msg="semantic: expose governed revenue & ARR metrics", author="k.okafor",
        ),
        SqlTransform(
            transform_id="tf_sem_margin_metrics",
            target_table="sem_margin_metrics",
            sql=(
                "CREATE OR REPLACE VIEW sem_margin_metrics AS\n"
                "SELECT fiscal_date, ROUND(100.0 * gross_margin_ratio, 2) AS sem_gross_margin_pct,\n"
                "       net_sales_usd AS sem_net_sales_usd, total_cogs_usd AS sem_cogs_usd\n"
                "FROM mart_gross_margin;"
            ),
            source_tables=["mart_gross_margin"],
            col_mappings={
                "fiscal_date": (["mart_gross_margin.fiscal_date"], "direct", "fiscal_date"),
                "sem_gross_margin_pct": (["mart_gross_margin.gross_margin_ratio"], "expression", "ROUND(100.0 * gross_margin_ratio, 2)"),
                "sem_net_sales_usd": (["mart_gross_margin.net_sales_usd"], "direct", "net_sales_usd"),
                "sem_cogs_usd": (["mart_gross_margin.total_cogs_usd"], "direct", "total_cogs_usd"),
            },
            commit_sha="s22f109", commit_msg="semantic: expose gross margin view", author="r.patel",
        ),
        SqlTransform(
            transform_id="tf_sem_cash_metrics",
            target_table="sem_cash_metrics",
            sql=(
                "CREATE OR REPLACE VIEW sem_cash_metrics AS\n"
                "SELECT fiscal_date, ROUND(weighted_dso_days, 1) AS sem_dso_days,\n"
                "       ROUND(100.0 * credit_ratio, 2) AS sem_credit_memo_rate_pct\n"
                "FROM mart_ar_aging;"
            ),
            source_tables=["mart_ar_aging"],
            col_mappings={
                "fiscal_date": (["mart_ar_aging.fiscal_date"], "direct", "fiscal_date"),
                "sem_dso_days": (["mart_ar_aging.weighted_dso_days"], "expression", "ROUND(weighted_dso_days, 1)"),
                "sem_credit_memo_rate_pct": (["mart_ar_aging.credit_ratio"], "expression", "ROUND(100.0 * credit_ratio, 2)"),
            },
            commit_sha="s33a881", commit_msg="semantic: expose DSO and credit memo rate", author="k.okafor",
        ),
        SqlTransform(
            transform_id="tf_sem_ops_metrics",
            target_table="sem_ops_metrics",
            sql=(
                "CREATE OR REPLACE VIEW sem_ops_metrics AS\n"
                "SELECT f.shipped_date AS metric_date,\n"
                "       ROUND(100.0 * f.on_time_rate, 2) AS sem_on_time_delivery_pct,\n"
                "       ROUND(100.0 * f.fill_rate, 2) AS sem_order_fill_rate_pct,\n"
                "       ROUND(f.avg_lead_days, 2) AS sem_avg_lead_days,\n"
                "       ROUND(100.0 * p.win_rate, 2) AS sem_pipeline_win_rate_pct,\n"
                "       ROUND(p.avg_won_deal_usd, 2) AS sem_avg_deal_size_usd\n"
                "FROM mart_fulfillment_sla f CROSS JOIN mart_pipeline_conversion p;"
            ),
            source_tables=["mart_fulfillment_sla", "mart_pipeline_conversion"],
            col_mappings={
                "metric_date": (["mart_fulfillment_sla.shipped_date"], "direct", "f.shipped_date"),
                "sem_on_time_delivery_pct": (["mart_fulfillment_sla.on_time_rate"], "expression", "ROUND(100.0 * f.on_time_rate, 2)"),
                "sem_order_fill_rate_pct": (["mart_fulfillment_sla.fill_rate"], "expression", "ROUND(100.0 * f.fill_rate, 2)"),
                "sem_avg_lead_days": (["mart_fulfillment_sla.avg_lead_days"], "expression", "ROUND(f.avg_lead_days, 2)"),
                "sem_pipeline_win_rate_pct": (["mart_pipeline_conversion.win_rate"], "expression", "ROUND(100.0 * p.win_rate, 2)"),
                "sem_avg_deal_size_usd": (["mart_pipeline_conversion.avg_won_deal_usd"], "expression", "ROUND(p.avg_won_deal_usd, 2)"),
            },
            commit_sha="s44c229", commit_msg="semantic: expose fulfillment & pipeline ops metrics", author="m.chen",
        ),
    ])

    # 5. Semantic -> Dashboard KPIs (2 KPI boards, 12 executive KPIs)
    transforms.extend([
        SqlTransform(
            transform_id="tf_kpi_finance_board",
            target_table="kpi_finance_board",
            sql=(
                "CREATE OR REPLACE VIEW kpi_finance_board AS\n"
                "SELECT SUM(r.sem_net_revenue_usd) AS net_revenue_usd,\n"
                "       AVG(m.sem_gross_margin_pct) AS gross_margin_pct,\n"
                "       MAX(r.sem_arr_run_rate_usd) AS arr_run_rate_usd,\n"
                "       AVG(r.sem_net_retention_pct) AS net_retention_pct,\n"
                "       AVG(c.sem_dso_days) AS dso_days,\n"
                "       AVG(c.sem_credit_memo_rate_pct) AS credit_memo_rate_pct\n"
                "FROM sem_revenue_metrics r\n"
                "JOIN sem_margin_metrics m ON r.fiscal_date = m.fiscal_date\n"
                "JOIN sem_cash_metrics c ON r.fiscal_date = c.fiscal_date;"
            ),
            source_tables=["sem_revenue_metrics", "sem_margin_metrics", "sem_cash_metrics"],
            col_mappings={
                "net_revenue_usd": (["sem_revenue_metrics.sem_net_revenue_usd"], "aggregation", "SUM(r.sem_net_revenue_usd)"),
                "gross_margin_pct": (["sem_margin_metrics.sem_gross_margin_pct"], "aggregation", "AVG(m.sem_gross_margin_pct)"),
                "arr_run_rate_usd": (["sem_revenue_metrics.sem_arr_run_rate_usd"], "aggregation", "MAX(r.sem_arr_run_rate_usd)"),
                "net_retention_pct": (["sem_revenue_metrics.sem_net_retention_pct"], "aggregation", "AVG(r.sem_net_retention_pct)"),
                "dso_days": (["sem_cash_metrics.sem_dso_days"], "aggregation", "AVG(c.sem_dso_days)"),
                "credit_memo_rate_pct": (["sem_cash_metrics.sem_credit_memo_rate_pct"], "aggregation", "AVG(c.sem_credit_memo_rate_pct)"),
            },
            commit_sha="k01d118", commit_msg="dashboard: finance executive board KPIs", author="k.okafor",
        ),
        SqlTransform(
            transform_id="tf_kpi_ops_board",
            target_table="kpi_ops_board",
            sql=(
                "CREATE OR REPLACE VIEW kpi_ops_board AS\n"
                "SELECT AVG(o.sem_on_time_delivery_pct) AS on_time_delivery_pct,\n"
                "       AVG(o.sem_order_fill_rate_pct) AS order_fill_rate_pct,\n"
                "       AVG(o.sem_avg_lead_days) AS avg_shipment_lead_days,\n"
                "       AVG(o.sem_pipeline_win_rate_pct) AS pipeline_win_rate_pct,\n"
                "       AVG(o.sem_avg_deal_size_usd) AS avg_deal_size_usd,\n"
                "       SUM(r.sem_backlog_value_usd) AS backlog_value_usd\n"
                "FROM sem_ops_metrics o\n"
                "JOIN sem_revenue_metrics r ON o.metric_date = r.fiscal_date;"
            ),
            source_tables=["sem_ops_metrics", "sem_revenue_metrics"],
            col_mappings={
                "on_time_delivery_pct": (["sem_ops_metrics.sem_on_time_delivery_pct"], "aggregation", "AVG(o.sem_on_time_delivery_pct)"),
                "order_fill_rate_pct": (["sem_ops_metrics.sem_order_fill_rate_pct"], "aggregation", "AVG(o.sem_order_fill_rate_pct)"),
                "avg_shipment_lead_days": (["sem_ops_metrics.sem_avg_lead_days"], "aggregation", "AVG(o.sem_avg_lead_days)"),
                "pipeline_win_rate_pct": (["sem_ops_metrics.sem_pipeline_win_rate_pct"], "aggregation", "AVG(o.sem_pipeline_win_rate_pct)"),
                "avg_deal_size_usd": (["sem_ops_metrics.sem_avg_deal_size_usd"], "aggregation", "AVG(o.sem_avg_deal_size_usd)"),
                "backlog_value_usd": (["sem_revenue_metrics.sem_backlog_value_usd"], "aggregation", "SUM(r.sem_backlog_value_usd)"),
            },
            commit_sha="k02e449", commit_msg="dashboard: operations executive board KPIs", author="m.chen",
        ),
    ])
    return transforms


# ---------------------------------------------------------------------------
# 2. Lineage Graph Engine (NetworkX Table-Level + Column-Level DAG)
# ---------------------------------------------------------------------------

class LineageContextEngine:
    def __init__(self) -> None:
        self.catalog = SCHEMA_CATALOG
        self.table_meta = {t["table"]: t for t in self.catalog}
        self.transforms = build_sql_transforms()
        self.transform_by_table = {tf.target_table: tf for tf in self.transforms}

        self.table_graph = nx.DiGraph()
        self.column_graph = nx.DiGraph()

        # Populate nodes
        for t in self.catalog:
            tname = t["table"]
            self.table_graph.add_node(tname, layer=t["layer"], domain=t["domain"], col_count=len(t["cols"]))
            for c in t["cols"]:
                cid = f"{tname}.{c}"
                self.column_graph.add_node(cid, table=tname, column=c, layer=t["layer"], domain=t["domain"])

        # Populate edges from SQL AST / expression mappings
        for tf in self.transforms:
            for src_tbl in tf.source_tables:
                self.table_graph.add_edge(src_tbl, tf.target_table, transform_id=tf.transform_id, commit_sha=tf.commit_sha)
            for tgt_col, (src_cols, ttype, expr) in tf.col_mappings.items():
                tgt_id = f"{tf.target_table}.{tgt_col}"
                for src_id in src_cols:
                    self.column_graph.add_edge(
                        src_id, tgt_id,
                        transform_id=tf.transform_id,
                        transform_type=ttype,
                        sql_expr=expr,
                        commit_sha=tf.commit_sha,
                        commit_msg=tf.commit_msg,
                    )

        self.kpis = [
            f"{t['table']}.{c}"
            for t in self.catalog if t["layer"] == "dashboard"
            for c in t["cols"]
        ]

    def stats(self) -> Dict[str, int]:
        return {
            "tables": self.table_graph.number_of_nodes(),
            "columns": self.column_graph.number_of_nodes(),
            "kpis": len(self.kpis),
            "table_edges": self.table_graph.number_of_edges(),
            "column_edges": self.column_graph.number_of_edges(),
            "sql_transforms": len(self.transforms),
        }

    def backward_table_ancestors(self, kpi_id: str) -> Set[str]:
        tbl = kpi_id.split(".")[0]
        return nx.ancestors(self.table_graph, tbl) | {tbl}

    def backward_column_ancestors(self, kpi_id: str) -> Set[str]:
        return nx.ancestors(self.column_graph, kpi_id) | {kpi_id}

    def forward_table_impacted_kpis(self, col_id: str) -> Set[str]:
        tbl = col_id.split(".")[0]
        desc_tables = nx.descendants(self.table_graph, tbl) | {tbl}
        return {k for k in self.kpis if k.split(".")[0] in desc_tables}

    def forward_column_impacted_kpis(self, col_id: str) -> Set[str]:
        desc_cols = nx.descendants(self.column_graph, col_id) | {col_id}
        return {k for k in self.kpis if k in desc_cols}

    def extract_backward_subgraph_payload(self, kpi_id: str) -> Dict[str, Any]:
        nodes = self.backward_column_ancestors(kpi_id)
        sub = self.column_graph.subgraph(nodes)
        layer_order = {name: i for i, (name, _) in enumerate(LAYERS)}
        ordered_nodes = sorted(
            nodes,
            key=lambda n: (layer_order[self.column_graph.nodes[n]["layer"]], n),
        )
        edges = []
        for u, v, d in sub.edges(data=True):
            edges.append({
                "source": u,
                "target": v,
                "transform_id": d["transform_id"],
                "transform_type": d["transform_type"],
                "sql_expr": d["sql_expr"],
                "commit_sha": d["commit_sha"],
            })
        return {
            "kpi": kpi_id,
            "node_count": len(ordered_nodes),
            "edge_count": len(edges),
            "nodes": [
                {
                    "id": n,
                    "table": self.column_graph.nodes[n]["table"],
                    "column": self.column_graph.nodes[n]["column"],
                    "layer": self.column_graph.nodes[n]["layer"],
                }
                for n in ordered_nodes
            ],
            "edges": edges,
        }

    def build_full_codebase_context(self) -> str:
        parts = ["# FULL ENTERPRISE SQL CODEBASE & SCHEMA (36 TABLES, 180 COLUMNS)"]
        for t in self.catalog:
            parts.append(f"TABLE {t['table']} ({t['layer']}): " + ", ".join(t["cols"]))
        for tf in self.transforms:
            parts.append(f"-- {tf.transform_id} [{tf.commit_sha}] {tf.commit_msg}\n{tf.sql}")
        return "\n".join(parts)

    def build_table_lineage_context(self, kpi_id: str) -> str:
        anc_tables = sorted(self.backward_table_ancestors(kpi_id))
        parts = [f"# TABLE-LEVEL LINEAGE SUBGRAPH FOR {kpi_id} ({len(anc_tables)} tables)"]
        for tname in anc_tables:
            t = self.table_meta[tname]
            parts.append(f"TABLE {tname} ({t['layer']}): " + ", ".join(t["cols"]))
            if tname in self.transform_by_table:
                tf = self.transform_by_table[tname]
                parts.append(f"-- {tf.transform_id} [{tf.commit_sha}]\n{tf.sql}")
        return "\n".join(parts)

    def build_column_lineage_context(self, kpi_id: str) -> str:
        sub = self.extract_backward_subgraph_payload(kpi_id)
        parts = [f"# BACKWARD COLUMN-LEVEL LINEAGE SLICE FOR {kpi_id} ({sub['node_count']} cols, {sub['edge_count']} edges)"]
        for e in sub["edges"]:
            parts.append(
                f"{e['source']} -> {e['target']} | {e['transform_type']} | [{e['commit_sha']}] {e['sql_expr']}"
            )
        return "\n".join(parts)


# ---------------------------------------------------------------------------
# 3. Real DuckDB Execution Demo (Live Metric Drift Verification)
# ---------------------------------------------------------------------------

def run_live_duckdb_demo() -> Dict[str, Any]:
    """Run real Brightspan Industrial orders/invoices/FX data in DuckDB to prove actual KPI drift."""
    con = duckdb.connect(":memory:")
    rng = random.Random(109)

    # Create base tables
    con.execute("CREATE TABLE fx_rates (rate_date DATE, currency_code VARCHAR, spot_usd_rate DOUBLE, budget_usd_rate DOUBLE, rate_type VARCHAR)")
    con.execute("CREATE TABLE orders (order_id INT, order_date DATE, currency_code VARCHAR, order_status VARCHAR)")
    con.execute("CREATE TABLE order_lines (line_id INT, order_id INT, gross_amount DOUBLE, discount_pct DOUBLE, unit_cost DOUBLE)")

    # 30 days of FX rates (SPOT + EOM_AVG duplicate row per currency/date to test LEFT JOIN fanout!)
    fx_rows = []
    base_fx = {"USD": (1.0, 1.0), "EUR": (1.08, 1.03), "GBP": (1.27, 1.21), "CAD": (0.73, 0.76)}
    for day in range(1, 31):
        d = f"2026-11-{day:02d}"
        for cur, (spot, bud) in base_fx.items():
            s = round(spot + rng.uniform(-0.015, 0.015), 4) if cur != "USD" else 1.0
            fx_rows.append((d, cur, s, bud, "SPOT"))
            fx_rows.append((d, cur, round(s * 0.995, 4), bud, "EOM_AVG"))
    con.executemany("INSERT INTO fx_rates VALUES (?, ?, ?, ?, ?)", fx_rows)

    order_rows = []
    line_rows = []
    lid = 1
    curs = ["USD", "USD", "EUR", "GBP", "CAD"]
    for oid in range(1, 3001):
        day = rng.randint(1, 30)
        cur = rng.choice(curs)
        status = "CANCELLED" if rng.random() < 0.06 else "CONFIRMED"
        order_rows.append((oid, f"2026-11-{day:02d}", cur, status))
        for _ in range(rng.randint(1, 3)):
            gross = round(rng.uniform(450.0, 3200.0), 2)
            disc = round(rng.choice([0.0, 0.05, 0.10, 0.15]), 2)
            cost = round(gross * rng.uniform(0.52, 0.66), 2)
            line_rows.append((lid, oid, gross, disc, cost))
            lid += 1
    con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", order_rows)
    con.executemany("INSERT INTO order_lines VALUES (?, ?, ?, ?, ?)", line_rows)

    # Clean baseline net_revenue_usd
    clean_rev = con.execute("""
        SELECT ROUND(SUM(l.gross_amount * (1.0 - l.discount_pct) * fx.spot_usd_rate), 2)
        FROM orders o
        JOIN order_lines l ON o.order_id = l.order_id
        JOIN fx_rates fx ON o.currency_code = fx.currency_code AND o.order_date = fx.rate_date
        WHERE o.order_status != 'CANCELLED' AND fx.rate_type = 'SPOT'
    """).fetchone()[0]

    # Bug 1: Silent LEFT JOIN fan-out (dropped rate_type = 'SPOT')
    fanout_rev = con.execute("""
        SELECT ROUND(SUM(l.gross_amount * (1.0 - l.discount_pct) * fx.spot_usd_rate), 2)
        FROM orders o
        JOIN order_lines l ON o.order_id = l.order_id
        LEFT JOIN fx_rates fx ON o.currency_code = fx.currency_code AND o.order_date = fx.rate_date
        WHERE o.order_status != 'CANCELLED'
    """).fetchone()[0]

    # Bug 2: Dropped discount filter (used gross_amount instead of net)
    nodisc_rev = con.execute("""
        SELECT ROUND(SUM(l.gross_amount * fx.spot_usd_rate), 2)
        FROM orders o
        JOIN order_lines l ON o.order_id = l.order_id
        JOIN fx_rates fx ON o.currency_code = fx.currency_code AND o.order_date = fx.rate_date
        WHERE o.order_status != 'CANCELLED' AND fx.rate_type = 'SPOT'
    """).fetchone()[0]

    # Bug 3: Wrong FX column (budget_usd_rate instead of spot_usd_rate)
    wrongfx_rev = con.execute("""
        SELECT ROUND(SUM(l.gross_amount * (1.0 - l.discount_pct) * fx.budget_usd_rate), 2)
        FROM orders o
        JOIN order_lines l ON o.order_id = l.order_id
        JOIN fx_rates fx ON o.currency_code = fx.currency_code AND o.order_date = fx.rate_date
        WHERE o.order_status != 'CANCELLED' AND fx.rate_type = 'SPOT'
    """).fetchone()[0]

    con.close()
    return {
        "orders_count": len(order_rows),
        "order_lines_count": len(line_rows),
        "fx_rows_count": len(fx_rows),
        "clean_net_revenue_usd": clean_rev,
        "fanout_net_revenue_usd": fanout_rev,
        "fanout_delta_pct": round((fanout_rev - clean_rev) / clean_rev * 100.0, 2),
        "dropped_discount_revenue_usd": nodisc_rev,
        "dropped_discount_delta_pct": round((nodisc_rev - clean_rev) / clean_rev * 100.0, 2),
        "wrong_fx_revenue_usd": wrongfx_rev,
        "wrong_fx_delta_pct": round((wrongfx_rev - clean_rev) / clean_rev * 100.0, 2),
    }


# ---------------------------------------------------------------------------
# 4. 30 Realistic Metric-Discrepancy Incidents (6 Bug Classes x 5 Incidents)
# ---------------------------------------------------------------------------

@dataclass
class MetricIncident:
    incident_id: str
    title: str
    bug_class: str
    affected_kpi: str
    root_column: str
    root_transform: str
    baseline_value: str
    broken_value: str
    delta_label: str
    commit_sha: str
    commit_msg: str
    sql_diff: str
    telemetry_signal: str
    distractor_commits: List[Dict[str, str]] = field(default_factory=list)
