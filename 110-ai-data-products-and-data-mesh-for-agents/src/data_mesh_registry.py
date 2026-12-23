"""Federated AI Data Product Mesh Registry & Agent Composition Engine.

Fictional Enterprise: Bramwell Industrial Group (4 domain teams, 42 raw/staging/legacy
warehouse tables vs 8 certified AI Data Products with YAML descriptors & Parquet output ports).
100% local CPU using DuckDB + PyArrow + PyYAML.
"""
from __future__ import annotations

import json
import math
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PRODUCTS_DIR = DATA_DIR / "products"
WAREHOUSE_DB = DATA_DIR / "bramwell_warehouse.duckdb"

DOMAINS = {
    "revenue-billing": {
        "name": "Revenue & Billing",
        "owner_team": "rev-data-team",
        "owner_contact": "rev-data-team@bramwell.example",
        "escalation_channel": "#mesh-revenue-billing",
    },
    "supply-chain": {
        "name": "Supply Chain & Inventory",
        "owner_team": "sc-data-team",
        "owner_contact": "sc-data-team@bramwell.example",
        "escalation_channel": "#mesh-supply-chain",
    },
    "customer-success": {
        "name": "Customer Success",
        "owner_team": "cs-data-team",
        "owner_contact": "cs-data-team@bramwell.example",
        "escalation_channel": "#mesh-customer-success",
    },
    "product-telemetry": {
        "name": "Product Telemetry",
        "owner_team": "telemetry-data-team",
        "owner_contact": "telemetry-data-team@bramwell.example",
        "escalation_channel": "#mesh-product-telemetry",
    },
}

# 42 raw / staging / legacy warehouse tables across 4 domains
RAW_TABLE_CATALOG: list[dict[str, Any]] = [
    # Revenue & Billing (11 tables)
    {"table": "raw_invoices_unfiltered", "domain": "revenue-billing", "status": "raw_unfiltered", "desc": "Raw ERP invoices including voided, draft, test accounts and mixed EUR/GBP/USD amounts", "cols": ["invoice_id", "account_id", "month_key", "region_code", "amount_local", "currency", "invoice_status", "is_test_acct", "days_overdue"]},
    {"table": "tmp_rev_v2_final", "domain": "revenue-billing", "status": "deprecated_tmp", "desc": "Ad-hoc Q3 revenue scratch table with manual overrides and missing EMEA rows", "cols": ["acct_id", "month_key", "rev_usd", "notes"]},
    {"table": "stg_orders_bak_2025", "domain": "revenue-billing", "status": "stale_backup", "desc": "2025 staging backup of order bookings frozen 14 months ago", "cols": ["order_id", "account_id", "month_key", "booking_usd"]},
    {"table": "legacy_arr_manual_fix", "domain": "revenue-billing", "status": "deprecated_legacy", "desc": "Legacy spreadsheet-patched ARR table that double-counts multi-year renewals", "cols": ["account_id", "month_key", "region_code", "arr_usd", "nrr_pct"]},
    {"table": "raw_subscriptions_erp", "domain": "revenue-billing", "status": "raw_source", "desc": "Raw subscription contracts from ERP without credit-memo netting", "cols": ["sub_id", "account_id", "month_key", "region_code", "mrr_usd", "plan_tier", "status"]},
    {"table": "stg_credit_memos_wip", "domain": "revenue-billing", "status": "staging_wip", "desc": "Unreconciled credit memos and billing adjustments work-in-progress", "cols": ["memo_id", "account_id", "month_key", "credit_usd"]},
    {"table": "raw_fx_rates_daily", "domain": "revenue-billing", "status": "raw_source", "desc": "Daily FX conversion rates with weekend gaps", "cols": ["rate_date", "currency", "usd_rate"]},
    {"table": "ar_aging_export_csv", "domain": "revenue-billing", "status": "unverified_export", "desc": "Manual CSV dump of accounts receivable aging buckets", "cols": ["account_id", "month_key", "ar_balance_usd", "dso_days", "overdue_60_usd"]},
    {"table": "billing_adjustments_old", "domain": "revenue-billing", "status": "deprecated_legacy", "desc": "Deprecated billing adjustment log from pre-migration system", "cols": ["adj_id", "account_id", "adj_usd"]},
    {"table": "rev_rec_scratch_q4", "domain": "revenue-billing", "status": "deprecated_tmp", "desc": "Analyst scratch table for Q4 revenue recognition reconciliation", "cols": ["account_id", "month_key", "rec_rev_usd"]},
    {"table": "dim_accounts_deprecated", "domain": "revenue-billing", "status": "deprecated_legacy", "desc": "Old account dimension missing merged parent-child enterprise hierarchies", "cols": ["account_id", "account_name", "region_code", "segment", "owner_email_pii"]},
    # Supply Chain & Inventory (11 tables)
    {"table": "raw_shipments_wms", "domain": "supply-chain", "status": "raw_unfiltered", "desc": "Raw WMS shipment scans including cancelled labels and partial splits", "cols": ["shipment_id", "account_id", "month_key", "region_code", "promised_days", "actual_days", "in_full_flag", "shipment_status"]},
    {"table": "stg_shipments_dup_fix", "domain": "supply-chain", "status": "staging_wip", "desc": "Intermediate staging table for shipment deduplication tests", "cols": ["shipment_id", "account_id", "month_key", "otif_flag"]},
    {"table": "tmp_otif_calc_v1", "domain": "supply-chain", "status": "deprecated_tmp", "desc": "Prototype OTIF calculation using ship date instead of delivery date", "cols": ["account_id", "month_key", "region_code", "otif_pct", "avg_lead_days"]},
    {"table": "legacy_inventory_2024", "domain": "supply-chain", "status": "deprecated_legacy", "desc": "Archived 2024 inventory snapshot prior to SKU re-coding", "cols": ["sku_id", "region_code", "on_hand_qty", "safety_stock_qty"]},
    {"table": "inv_snapshot_old", "domain": "supply-chain", "status": "stale_backup", "desc": "Stale warehouse stock snapshot from legacy ERP connector", "cols": ["sku_id", "region_code", "month_key", "stockout_risk_score", "days_of_supply"]},
    {"table": "raw_purchase_orders", "domain": "supply-chain", "status": "raw_source", "desc": "Unfiltered supplier purchase orders", "cols": ["po_id", "sku_id", "region_code", "qty_ordered", "unit_cost_usd"]},
    {"table": "stg_warehouse_stock_raw", "domain": "supply-chain", "status": "staging_wip", "desc": "Raw bin-level warehouse counts before damaged-goods exclusion", "cols": ["sku_id", "region_code", "month_key", "on_hand_qty", "damaged_qty", "safety_stock_qty", "daily_burn_qty"]},
    {"table": "sku_master_unclean", "domain": "supply-chain", "status": "raw_unfiltered", "desc": "SKU catalog with duplicate part numbers and retired SKUs", "cols": ["sku_id", "sku_family", "is_active"]},
    {"table": "carrier_delays_scratch", "domain": "supply-chain", "status": "deprecated_tmp", "desc": "Temporary carrier delay analysis table", "cols": ["carrier_code", "region_code", "delay_hours"]},
    {"table": "backorder_log_bak", "domain": "supply-chain", "status": "stale_backup", "desc": "Backup of backorder queue from last quarter", "cols": ["backorder_id", "account_id", "sku_id", "qty_backordered"]},
    {"table": "warehouse_transfers_raw", "domain": "supply-chain", "status": "raw_source", "desc": "Inter-warehouse stock transfer movements", "cols": ["transfer_id", "from_region", "to_region", "sku_id", "qty"]},
    # Customer Success (10 tables)
    {"table": "raw_support_tickets_zd", "domain": "customer-success", "status": "raw_unfiltered", "desc": "Raw support tickets including spam, internal test tickets and auto-closed duplicates", "cols": ["ticket_id", "account_id", "month_key", "region_code", "priority", "first_response_hrs", "sla_target_hrs", "escalated_flag", "is_internal"]},
    {"table": "cs_health_scratch", "domain": "customer-success", "status": "deprecated_tmp", "desc": "Temporary CSM spreadsheet upload with inconsistent 0-10 vs 0-100 health scores", "cols": ["account_id", "month_key", "region_code", "health_score", "renewal_risk_tier"]},
    {"table": "tmp_churn_scores_v3", "domain": "customer-success", "status": "deprecated_tmp", "desc": "Experimental churn model output never promoted to production", "cols": ["account_id", "month_key", "churn_prob"]},
    {"table": "legacy_nps_survey_csv", "domain": "customer-success", "status": "deprecated_legacy", "desc": "Old quarterly NPS survey export with unmapped account names", "cols": ["account_name", "quarter", "nps_score"]},
    {"table": "stg_renewals_unverified", "domain": "customer-success", "status": "staging_wip", "desc": "Unverified CRM renewal pipeline containing duplicate opportunities", "cols": ["opp_id", "account_id", "month_key", "renewal_arr_usd", "stage"]},
    {"table": "raw_escalations_log", "domain": "customer-success", "status": "raw_source", "desc": "Raw executive escalation log", "cols": ["esc_id", "account_id", "month_key", "severity"]},
    {"table": "csm_notes_export", "domain": "customer-success", "status": "raw_unfiltered", "desc": "Free-text CSM call notes containing customer contact emails and phone PII", "cols": ["note_id", "account_id", "contact_email_pii", "note_text"]},
    {"table": "account_tiers_old", "domain": "customer-success", "status": "deprecated_legacy", "desc": "Retired customer tiering table from 2024", "cols": ["account_id", "tier_label"]},
    {"table": "sla_breaches_wip", "domain": "customer-success", "status": "staging_wip", "desc": "Work-in-progress SLA breach calculation excluding Sev-2 tickets", "cols": ["account_id", "month_key", "breach_count"]},
    {"table": "onboarding_milestones_raw", "domain": "customer-success", "status": "raw_source", "desc": "Raw customer onboarding milestone timestamps", "cols": ["account_id", "milestone", "completed_flag"]},
    # Product Telemetry (10 tables)
    {"table": "telemetry_raw_dups", "domain": "product-telemetry", "status": "raw_unfiltered", "desc": "Raw IoT machine heartbeats with 18% duplicate gateway retries and maintenance-window noise", "cols": ["event_id", "account_id", "month_key", "region_code", "device_id", "uptime_pct", "anomaly_count", "is_duplicate", "in_maintenance"]},
    {"table": "stg_sensor_events_v1", "domain": "product-telemetry", "status": "staging_wip", "desc": "Unpartitioned v1 sensor event staging table", "cols": ["device_id", "account_id", "month_key", "temp_c"]},
    {"table": "tmp_uptime_rollup_bak", "domain": "product-telemetry", "status": "stale_backup", "desc": "Backup of old fleet uptime rollup including test bench devices", "cols": ["account_id", "month_key", "region_code", "fleet_uptime_pct", "anomaly_rate"]},
    {"table": "legacy_device_heartbeat", "domain": "product-telemetry", "status": "deprecated_legacy", "desc": "Legacy v1 firmware heartbeat table retired last year", "cols": ["device_id", "account_id", "last_ping"]},
    {"table": "raw_feature_clicks", "domain": "product-telemetry", "status": "raw_unfiltered", "desc": "Raw SaaS module clickstream including QA bot traffic", "cols": ["click_id", "account_id", "month_key", "region_code", "module_name", "active_seats", "licensed_seats", "is_qa_bot"]},
    {"table": "stg_seat_usage_raw", "domain": "product-telemetry", "status": "staging_wip", "desc": "Staging seat utilization table prior to bot filtering", "cols": ["account_id", "month_key", "active_seats", "utilization_pct"]},
    {"table": "firmware_alerts_unfiltered", "domain": "product-telemetry", "status": "raw_source", "desc": "All firmware warning pings including benign reboots", "cols": ["alert_id", "device_id", "account_id", "code"]},
    {"table": "machine_registry_old", "domain": "product-telemetry", "status": "deprecated_legacy", "desc": "Deprecated asset registry missing decommissioned units", "cols": ["device_id", "account_id", "model_code"]},
    {"table": "anomaly_flags_scratch", "domain": "product-telemetry", "status": "deprecated_tmp", "desc": "Data science scratch table for anomaly threshold tuning", "cols": ["device_id", "account_id", "month_key", "score"]},
    {"table": "iot_gateway_drops_raw", "domain": "product-telemetry", "status": "raw_source", "desc": "Raw cellular gateway packet drop counter", "cols": ["gateway_id", "region_code", "drops"]},
]

assert len(RAW_TABLE_CATALOG) == 42, f"Expected 42 raw tables, got {len(RAW_TABLE_CATALOG)}"

# 8 Certified AI Data Product Specifications
DATA_PRODUCT_SPECS: list[dict[str, Any]] = [
    {
        "product_id": "dp_arr_monthly",
        "name": "Certified Monthly ARR & Net Revenue Retention",
        "version": "2.4.0",
        "domain": "revenue-billing",
        "status": "certified",
        "description": "Account-month recurring revenue in normalized USD excluding voided, draft, and internal test invoices, reconciled with credit memos.",
        "keywords": ["arr", "revenue", "mrr", "nrr", "net revenue retention", "recurring revenue", "billing", "subscription", "expansion", "contraction"],
        "semantic_glossary": {
            "arr_usd": "SUM(reconciled_mrr_usd) * 12 for active, non-test B2B accounts in USD",
            "nrr_pct": "(Starting ARR + Expansion - Contraction - Churn) / Starting ARR * 100",
            "exclusions": "Excludes voided invoices, draft invoices, QA test accounts, and unapproved manual adjustments",
        },
        "certified_join_keys": ["account_id", "month_key", "region_code"],
        "primary_key": ["account_id", "month_key"],
        "sla": {
            "max_freshness_minutes": 60,
            "current_freshness_minutes": 18,
            "min_completeness_pct": 99.5,
            "current_completeness_pct": 99.94,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["finance-agent", "exec-agent", "cs-agent", "cross-domain-analyst"],
            "pii_classification": "none_aggregated",
            "row_policy": "active_commercial_accounts_only",
        },
    },
    {
        "product_id": "dp_invoice_collections",
        "name": "Certified Accounts Receivable & DSO Aging",
        "version": "1.9.0",
        "domain": "revenue-billing",
        "status": "certified",
        "description": "Certified accounts receivable balances, Days Sales Outstanding (DSO), and 60-plus-day overdue exposure by account and month.",
        "keywords": ["accounts receivable", "ar", "dso", "overdue", "collections", "aging", "unpaid", "invoices", "credit risk", "late payment"],
        "semantic_glossary": {
            "ar_balance_usd": "Open posted invoice balance in USD excluding disputed/voided memos",
            "dso_days": "Weighted average days sales outstanding across open invoices",
            "overdue_60_usd": "Open balance strictly more than 60 days past payment terms",
        },
        "certified_join_keys": ["account_id", "month_key", "region_code"],
        "primary_key": ["account_id", "month_key"],
        "sla": {
            "max_freshness_minutes": 120,
            "current_freshness_minutes": 34,
            "min_completeness_pct": 99.0,
            "current_completeness_pct": 99.88,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["finance-agent", "exec-agent", "cross-domain-analyst"],
            "pii_classification": "confidential_financial",
            "row_policy": "finance_and_exec_cleared",
        },
    },
    {
        "product_id": "dp_order_fulfillment",
        "name": "Certified On-Time In-Full (OTIF) Fulfillment",
        "version": "3.1.0",
        "domain": "supply-chain",
        "status": "certified",
        "description": "Deduplicated shipment delivery performance measuring On-Time In-Full (OTIF) rate and delivery lead times using verified carrier delivery scans.",
        "keywords": ["otif", "fulfillment", "shipment", "delivery", "lead time", "on-time", "in-full", "supply chain", "logistics", "carrier delay"],
        "semantic_glossary": {
            "otif_pct": "Percentage of delivered non-cancelled orders arriving on or before promised_days AND in_full_flag = true",
            "avg_lead_days": "Mean calendar days from order release to verified carrier delivery scan",
            "exclusions": "Excludes cancelled labels, internal warehouse transfers, and duplicate scans",
        },
        "certified_join_keys": ["account_id", "month_key", "region_code"],
        "primary_key": ["account_id", "month_key"],
        "sla": {
            "max_freshness_minutes": 60,
            "current_freshness_minutes": 22,
            "min_completeness_pct": 99.0,
            "current_completeness_pct": 99.79,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["ops-agent", "exec-agent", "cs-agent", "cross-domain-analyst"],
            "pii_classification": "none_operational",
            "row_policy": "all_regions_active",
        },
    },
    {
        "product_id": "dp_warehouse_stock_risk",
        "name": "Certified Stockout & Safety-Stock Risk",
        "version": "2.0.1",
        "domain": "supply-chain",
        "status": "certified",
        "description": "Sellable warehouse inventory excluding damaged bins, computing days-of-supply and stockout risk scores by SKU family and region.",
        "keywords": ["inventory", "stockout", "safety stock", "warehouse", "days of supply", "sku", "backorder", "stock risk", "shortage"],
        "semantic_glossary": {
            "sellable_qty": "on_hand_qty - damaged_qty across active SKUs only",
            "days_of_supply": "sellable_qty / NULLIF(daily_burn_qty, 0)",
            "stockout_risk_flag": "True when sellable_qty < safety_stock_qty or days_of_supply < 14",
        },
        "certified_join_keys": ["region_code", "month_key"],
        "primary_key": ["sku_id", "region_code", "month_key"],
        "sla": {
            "max_freshness_minutes": 45,
            "current_freshness_minutes": 15,
            "min_completeness_pct": 99.5,
            "current_completeness_pct": 99.91,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["ops-agent", "exec-agent", "cross-domain-analyst"],
            "pii_classification": "none_operational",
            "row_policy": "active_skus_only",
        },
    },
    {
        "product_id": "dp_account_health",
        "name": "Certified Account Health & Renewal Risk",
        "version": "2.2.0",
        "domain": "customer-success",
        "status": "certified",
        "description": "Standardized 0-100 account health score, verified renewal risk tier, and expansion eligibility with zero contact PII.",
        "keywords": ["account health", "health score", "renewal", "churn", "retention", "at risk", "customer success", "csm", "expansion tier"],
        "semantic_glossary": {
            "health_score": "Normalized 0-100 composite score combining adoption, support SLA, and executive sponsor engagement",
            "renewal_risk_tier": "Deterministic tier: High (<55), Medium (55-74), Low (>=75)",
            "exclusions": "Strips all customer email/phone PII and unverified scratch CSM notes",
        },
        "certified_join_keys": ["account_id", "month_key", "region_code"],
        "primary_key": ["account_id", "month_key"],
        "sla": {
            "max_freshness_minutes": 90,
            "current_freshness_minutes": 27,
            "min_completeness_pct": 99.0,
            "current_completeness_pct": 99.85,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["cs-agent", "exec-agent", "finance-agent", "cross-domain-analyst"],
            "pii_classification": "pii_redacted",
            "row_policy": "pii_columns_removed",
        },
    },
    {
        "product_id": "dp_support_sla",
        "name": "Certified Support Ticket SLA Compliance",
        "version": "1.6.2",
        "domain": "customer-success",
        "status": "certified",
        "description": "Filtered B2B support ticket volume, first-response SLA compliance rate, and executive escalation rate excluding spam and internal test tickets.",
        "keywords": ["support", "ticket", "sla", "escalation", "first response", "zendesk", "breach", "incident", "sev1"],
        "semantic_glossary": {
            "sla_compliance_pct": "Percentage of non-internal customer tickets meeting priority first_response_hrs <= sla_target_hrs",
            "escalation_rate_pct": "Percentage of valid customer tickets escalated to engineering or executive desk",
        },
        "certified_join_keys": ["account_id", "month_key", "region_code"],
        "primary_key": ["account_id", "month_key"],
        "sla": {
            "max_freshness_minutes": 60,
            "current_freshness_minutes": 19,
            "min_completeness_pct": 99.0,
            "current_completeness_pct": 99.92,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["cs-agent", "ops-agent", "exec-agent", "cross-domain-analyst"],
            "pii_classification": "none_aggregated",
            "row_policy": "external_tickets_only",
        },
    },
    {
        "product_id": "dp_fleet_uptime",
        "name": "Certified Connected-Equipment Fleet Uptime",
        "version": "3.0.0",
        "domain": "product-telemetry",
        "status": "certified",
        "description": "Deduplicated IoT machinery uptime percentage and anomaly rate per account-month excluding scheduled maintenance windows and gateway retry duplicates.",
        "keywords": ["uptime", "fleet", "telemetry", "iot", "sensor", "machine", "equipment", "downtime", "anomaly", "reliability"],
        "semantic_glossary": {
            "fleet_uptime_pct": "Mean operational uptime % across active customer devices excluding scheduled maintenance windows",
            "anomaly_rate_per_device": "Verified hardware anomalies per active device after removing duplicate gateway retries",
        },
        "certified_join_keys": ["account_id", "month_key", "region_code"],
        "primary_key": ["account_id", "month_key"],
        "sla": {
            "max_freshness_minutes": 30,
            "current_freshness_minutes": 11,
            "min_completeness_pct": 99.5,
            "current_completeness_pct": 99.96,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["telemetry-agent", "ops-agent", "cs-agent", "exec-agent", "cross-domain-analyst"],
            "pii_classification": "none_machine_data",
            "row_policy": "production_devices_only",
        },
    },
    {
        "product_id": "dp_feature_adoption",
        "name": "Certified SaaS Module Utilization & Seat Adoption",
        "version": "1.8.0",
        "domain": "product-telemetry",
        "status": "certified",
        "description": "Bot-filtered active operator seats, licensed seat utilization percentage, and predictive-maintenance module adoption by account and month.",
        "keywords": ["adoption", "utilization", "feature", "module", "seats", "active users", "saas", "usage", "engagement", "operator"],
        "semantic_glossary": {
            "seat_utilization_pct": "Bot-filtered active_seats / NULLIF(licensed_seats, 0) * 100",
            "active_modules_count": "Distinct commercial SaaS modules with >= 5 human operator sessions in month",
        },
        "certified_join_keys": ["account_id", "month_key", "region_code"],
        "primary_key": ["account_id", "month_key"],
        "sla": {
            "max_freshness_minutes": 60,
            "current_freshness_minutes": 24,
            "min_completeness_pct": 99.0,
            "current_completeness_pct": 99.89,
            "max_null_key_pct": 0.0,
            "current_null_key_pct": 0.0,
        },
        "governance": {
            "allowed_agent_scopes": ["telemetry-agent", "cs-agent", "exec-agent", "cross-domain-analyst"],
            "pii_classification": "none_aggregated",
            "row_policy": "human_operators_only",
        },
    },
]

assert len(DATA_PRODUCT_SPECS) == 8, f"Expected 8 data products, got {len(DATA_PRODUCT_SPECS)}"


def build_warehouse_and_mesh(force: bool = False) -> dict[str, Any]:
    """Generate Bramwell Industrial Group's 42 raw tables + 8 certified AI Data Products."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)

    if not force and WAREHOUSE_DB.exists() and (PRODUCTS_DIR / "dp_arr_monthly" / "output_port.parquet").exists():
        return {"status": "cached", "warehouse_db": str(WAREHOUSE_DB), "raw_tables": 42, "data_products": 8}

    if WAREHOUSE_DB.exists():
        WAREHOUSE_DB.unlink()

    rng = random.Random(110)
    con = duckdb.connect(str(WAREHOUSE_DB))

    regions = ["NA-EAST", "NA-WEST", "EMEA", "APAC"]
    segments = ["Enterprise", "Mid-Market", "Strategic"]
    months = ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    accounts = []
    for i in range(1, 201):
        acct_id = f"BRM-{i:04d}"
        reg = regions[(i - 1) % len(regions)]
        seg = segments[(i - 1) % len(segments)]
        base_mrr = rng.uniform(18000, 95000) if seg == "Strategic" else (
            rng.uniform(7500, 24000) if seg == "Enterprise" else rng.uniform(2500, 8500)
        )
        accounts.append((acct_id, f"Bramwell Client {i:03d}", reg, seg, round(base_mrr, 2)))

    # 1. Create clean foundational facts + noisy raw/legacy tables in DuckDB
    # --- Revenue & Billing raw tables ---
    raw_inv_rows = []
    legacy_arr_rows = []
    tmp_rev_rows = []
    ar_rows = []
    clean_arr_rows = []
    clean_ar_rows = []

    inv_seq = 1
    for acct_id, acct_name, reg, seg, base_mrr in accounts:
        acct_risk = rng.random()  # correlated cross-domain risk profile
        for mi, m in enumerate(months):
            growth = 1.0 + (mi * 0.015) - (0.04 if acct_risk > 0.78 else 0.0)
            clean_mrr = round(base_mrr * growth, 2)
            clean_arr = round(clean_mrr * 12.0, 2)
            nrr = round(100.0 + (mi * 1.1) - (14.0 if acct_risk > 0.78 else 0.0) + rng.uniform(-2.0, 3.0), 2)
            clean_arr_rows.append((acct_id, m, reg, seg, clean_mrr, clean_arr, nrr))

            # Raw invoices include voided/draft/test/mixed currency noise
            raw_inv_rows.append((f"INV-{inv_seq:06d}", acct_id, m, reg, clean_mrr, "USD", "POSTED", False, int(rng.uniform(5, 75))))
            inv_seq += 1
            if rng.random() < 0.22:  # voided/draft duplicates that inflate raw queries!
                raw_inv_rows.append((f"INV-{inv_seq:06d}", acct_id, m, reg, round(clean_mrr * 1.15, 2), "EUR", "VOIDED", False, 0))
                inv_seq += 1
            if rng.random() < 0.08:  # QA test invoices
                raw_inv_rows.append((f"INV-{inv_seq:06d}", acct_id, m, reg, 50000.0, "USD", "POSTED", True, 0))
                inv_seq += 1

            # Legacy ARR double-counts ~25% of renewals
            inflated_arr = round(clean_arr * (1.28 if rng.random() < 0.30 else 1.0), 2)
            legacy_arr_rows.append((acct_id, m, reg, inflated_arr, round(nrr + 8.5, 2)))

            # tmp_rev_v2_final drops EMEA and adds stale overrides
            if reg != "EMEA":
                tmp_rev_rows.append((acct_id, m, round(clean_mrr * 0.91, 2), "manual_patch_v2"))

            # AR & DSO
            dso = round(28.0 + (34.0 if acct_risk > 0.72 else 0.0) + rng.uniform(-4.0, 12.0), 1)
            ar_bal = round(clean_mrr * (dso / 30.0), 2)
            overdue_60 = round(ar_bal * (0.42 if dso > 52 else 0.06), 2)
            clean_ar_rows.append((acct_id, m, reg, ar_bal, dso, overdue_60))
            ar_rows.append((acct_id, m, round(ar_bal * 1.18, 2), round(dso + 6.5, 1), round(overdue_60 * 1.25, 2)))

    con.execute("CREATE TABLE raw_invoices_unfiltered (invoice_id VARCHAR, account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, amount_local DOUBLE, currency VARCHAR, invoice_status VARCHAR, is_test_acct BOOLEAN, days_overdue INT)")
    con.executemany("INSERT INTO raw_invoices_unfiltered VALUES (?,?,?,?,?,?,?,?,?)", raw_inv_rows)

    con.execute("CREATE TABLE legacy_arr_manual_fix (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, arr_usd DOUBLE, nrr_pct DOUBLE)")
    con.executemany("INSERT INTO legacy_arr_manual_fix VALUES (?,?,?,?,?)", legacy_arr_rows)

    con.execute("CREATE TABLE tmp_rev_v2_final (acct_id VARCHAR, month_key VARCHAR, rev_usd DOUBLE, notes VARCHAR)")
    con.executemany("INSERT INTO tmp_rev_v2_final VALUES (?,?,?,?)", tmp_rev_rows)

    con.execute("CREATE TABLE ar_aging_export_csv (account_id VARCHAR, month_key VARCHAR, ar_balance_usd DOUBLE, dso_days DOUBLE, overdue_60_usd DOUBLE)")
    con.executemany("INSERT INTO ar_aging_export_csv VALUES (?,?,?,?,?)", ar_rows)

    # --- Supply Chain raw tables ---
    raw_ship_rows = []
    tmp_otif_rows = []
    clean_otif_rows = []
    stg_stock_rows = []
    clean_stock_rows = []

    ship_seq = 1
    for acct_id, _, reg, seg, _ in accounts:
        reg_delay_bias = 0.22 if reg == "EMEA" else (0.14 if reg == "APAC" else 0.06)
        for m in months:
            n_ship = 4
            on_time_in_full = 0
            lead_sum = 0.0
            for _ in range(n_ship):
                promised = 5
                delayed = rng.random() < reg_delay_bias
                actual = promised + rng.randint(2, 6) if delayed else promised - rng.randint(0, 2)
                in_full = rng.random() > (0.12 if delayed else 0.03)
                if actual <= promised and in_full:
                    on_time_in_full += 1
                lead_sum += actual
                raw_ship_rows.append((f"SHP-{ship_seq:06d}", acct_id, m, reg, promised, actual, in_full, "DELIVERED"))
                ship_seq += 1
                if rng.random() < 0.15:  # cancelled label noise in raw table
                    raw_ship_rows.append((f"SHP-{ship_seq:06d}", acct_id, m, reg, promised, 0, False, "CANCELLED"))
                    ship_seq += 1
            otif_pct = round(100.0 * on_time_in_full / n_ship, 2)
            avg_lead = round(lead_sum / n_ship, 2)
            clean_otif_rows.append((acct_id, m, reg, n_ship, otif_pct, avg_lead))
            tmp_otif_rows.append((acct_id, m, reg, round(min(100.0, otif_pct + 9.4), 2), round(max(1.0, avg_lead - 1.3), 2)))

    sku_families = ["HYD-PUMP", "CNC-SPINDLE", "VALVE-PRO", "SENSOR-HUB", "SERVO-DRV", "FILTER-KIT"]
    for si in range(1, 37):
        sku_id = f"SKU-{si:03d}"
        fam = sku_families[(si - 1) % len(sku_families)]
        for reg in regions:
            for m in months:
                on_hand = rng.randint(40, 420)
                damaged = rng.randint(5, 45)
                safety = rng.randint(90, 180)
                burn = round(rng.uniform(4.5, 16.0), 2)
                sellable = max(0, on_hand - damaged)
                dos = round(sellable / burn, 1)
                risk_flag = sellable < safety or dos < 14.0
                stg_stock_rows.append((sku_id, reg, m, on_hand, damaged, safety, burn))
                clean_stock_rows.append((sku_id, fam, reg, m, sellable, safety, dos, risk_flag))

    con.execute("CREATE TABLE raw_shipments_wms (shipment_id VARCHAR, account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, promised_days INT, actual_days INT, in_full_flag BOOLEAN, shipment_status VARCHAR)")
    con.executemany("INSERT INTO raw_shipments_wms VALUES (?,?,?,?,?,?,?,?)", raw_ship_rows)

    con.execute("CREATE TABLE tmp_otif_calc_v1 (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, otif_pct DOUBLE, avg_lead_days DOUBLE)")
    con.executemany("INSERT INTO tmp_otif_calc_v1 VALUES (?,?,?,?,?)", tmp_otif_rows)

    con.execute("CREATE TABLE stg_warehouse_stock_raw (sku_id VARCHAR, region_code VARCHAR, month_key VARCHAR, on_hand_qty INT, damaged_qty INT, safety_stock_qty INT, daily_burn_qty DOUBLE)")
    con.executemany("INSERT INTO stg_warehouse_stock_raw VALUES (?,?,?,?,?,?,?)", stg_stock_rows)

    # --- Customer Success raw tables ---
    raw_tkt_rows = []
    cs_scratch_rows = []
    clean_health_rows = []
    clean_sla_rows = []

    tkt_seq = 1
    for acct_id, _, reg, seg, _ in accounts:
        base_health = rng.uniform(42.0, 94.0)
        for mi, m in enumerate(months):
            h_score = round(max(18.0, min(99.0, base_health + rng.uniform(-6.0, 5.0))), 1)
            risk_tier = "High" if h_score < 55.0 else ("Medium" if h_score < 75.0 else "Low")
            exp_tier = "Ready" if h_score >= 82.0 else "Hold"
            clean_health_rows.append((acct_id, m, reg, seg, h_score, risk_tier, exp_tier))
            # Scratch mixes 0-10 and 0-100 scales!
            bad_score = round(h_score / 10.0, 1) if rng.random() < 0.35 else h_score
            cs_scratch_rows.append((acct_id, m, reg, bad_score, risk_tier))

            n_tkt = 3
            met = 0
            esc = 0
            for _ in range(n_tkt):
                prio = "Sev-1" if rng.random() < 0.25 else "Sev-2"
                target = 2.0 if prio == "Sev-1" else 8.0
                resp = round(rng.uniform(0.5, 11.0 if h_score < 55 else 5.5), 2)
                is_esc = resp > target or (prio == "Sev-1" and rng.random() < 0.3)
                if resp <= target:
                    met += 1
                if is_esc:
                    esc += 1
                raw_tkt_rows.append((f"TKT-{tkt_seq:06d}", acct_id, m, reg, prio, resp, target, is_esc, False))
                tkt_seq += 1
                if rng.random() < 0.18:  # internal/spam noise
                    raw_tkt_rows.append((f"TKT-{tkt_seq:06d}", acct_id, m, reg, "Sev-2", 0.1, 8.0, False, True))
                    tkt_seq += 1
            clean_sla_rows.append((acct_id, m, reg, n_tkt, round(100.0 * met / n_tkt, 2), round(100.0 * esc / n_tkt, 2)))

    con.execute("CREATE TABLE raw_support_tickets_zd (ticket_id VARCHAR, account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, priority VARCHAR, first_response_hrs DOUBLE, sla_target_hrs DOUBLE, escalated_flag BOOLEAN, is_internal BOOLEAN)")
    con.executemany("INSERT INTO raw_support_tickets_zd VALUES (?,?,?,?,?,?,?,?,?)", raw_tkt_rows)

    con.execute("CREATE TABLE cs_health_scratch (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, health_score DOUBLE, renewal_risk_tier VARCHAR)")
    con.executemany("INSERT INTO cs_health_scratch VALUES (?,?,?,?,?)", cs_scratch_rows)

    # --- Product Telemetry raw tables ---
    raw_tel_rows = []
    tmp_up_rows = []
    clean_up_rows = []
    raw_click_rows = []
    clean_adopt_rows = []

    ev_seq = 1
    clk_seq = 1
    for acct_id, _, reg, seg, _ in accounts:
        base_up = rng.uniform(93.5, 99.8)
        licensed = 40 if seg == "Strategic" else (20 if seg == "Enterprise" else 10)
        for m in months:
            uptime = round(max(86.0, min(99.95, base_up + rng.uniform(-1.5, 0.8))), 2)
            anom = round(rng.uniform(0.1, 3.8 if uptime < 96.5 else 0.9), 2)
            clean_up_rows.append((acct_id, m, reg, uptime, anom))
            tmp_up_rows.append((acct_id, m, reg, round(uptime - 2.4, 2), round(anom * 1.45, 2)))

            raw_tel_rows.append((f"EV-{ev_seq:06d}", acct_id, m, reg, f"DEV-{acct_id[-4:]}", uptime, int(round(anom * 2)), False, False))
            ev_seq += 1
            if rng.random() < 0.25:  # duplicate gateway retries + maintenance windows
                raw_tel_rows.append((f"EV-{ev_seq:06d}", acct_id, m, reg, f"DEV-{acct_id[-4:]}", 72.0, 6, True, True))
                ev_seq += 1

            active_seats = rng.randint(max(2, int(licensed * 0.35)), licensed)
            util_pct = round(100.0 * active_seats / licensed, 2)
            mods = rng.randint(2, 6)
            clean_adopt_rows.append((acct_id, m, reg, active_seats, licensed, util_pct, mods))
            raw_click_rows.append((f"CLK-{clk_seq:06d}", acct_id, m, reg, "PredictiveMaint", active_seats, licensed, False))
            clk_seq += 1
            if rng.random() < 0.20:  # QA bot inflation
                raw_click_rows.append((f"CLK-{clk_seq:06d}", acct_id, m, reg, "PredictiveMaint", licensed + 15, licensed, True))
                clk_seq += 1

    con.execute("CREATE TABLE telemetry_raw_dups (event_id VARCHAR, account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, device_id VARCHAR, uptime_pct DOUBLE, anomaly_count INT, is_duplicate BOOLEAN, in_maintenance BOOLEAN)")
    con.executemany("INSERT INTO telemetry_raw_dups VALUES (?,?,?,?,?,?,?,?,?)", raw_tel_rows)

    con.execute("CREATE TABLE tmp_uptime_rollup_bak (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, fleet_uptime_pct DOUBLE, anomaly_rate DOUBLE)")
    con.executemany("INSERT INTO tmp_uptime_rollup_bak VALUES (?,?,?,?,?)", tmp_up_rows)

    con.execute("CREATE TABLE raw_feature_clicks (click_id VARCHAR, account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, module_name VARCHAR, active_seats INT, licensed_seats INT, is_qa_bot BOOLEAN)")
    con.executemany("INSERT INTO raw_feature_clicks VALUES (?,?,?,?,?,?,?,?)", raw_click_rows)

    # Create remaining raw/staging/legacy tables so all 42 tables exist in DuckDB!
    existing = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    for entry in RAW_TABLE_CATALOG:
        tname = entry["table"]
        if tname in existing:
            continue
        col_defs = ", ".join(f"{c} VARCHAR" for c in entry["cols"])
        con.execute(f"CREATE TABLE {tname} ({col_defs})")
        # Insert 12 sample rows so every table is queryable
        sample_vals = []
        for si in range(1, 13):
            row = []
            for c in entry["cols"]:
                if "account_id" in c or c == "acct_id":
                    row.append(f"BRM-{si:04d}")
                elif "month_key" in c:
                    row.append("2026-12")
                elif "region" in c:
                    row.append(regions[(si - 1) % 4])
                elif "pii" in c or "email" in c:
                    row.append(f"contact{si}@client.example")
                else:
                    row.append(f"val_{si}")
            sample_vals.append(tuple(row))
        placeholders = ",".join("?" for _ in entry["cols"])
        con.executemany(f"INSERT INTO {tname} VALUES ({placeholders})", sample_vals)

    total_tables = len(con.execute("SHOW TABLES").fetchall())
    assert total_tables == 42, f"Expected 42 tables in DuckDB, got {total_tables}"

    # 2. Materialize 8 Certified AI Data Products as Parquet Output Ports + YAML Descriptors
    product_tables = {
        "dp_arr_monthly": (
            "CREATE TEMP TABLE _dp_arr_monthly (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, segment VARCHAR, mrr_usd DOUBLE, arr_usd DOUBLE, nrr_pct DOUBLE)",
            clean_arr_rows,
        ),
        "dp_invoice_collections": (
            "CREATE TEMP TABLE _dp_invoice_collections (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, ar_balance_usd DOUBLE, dso_days DOUBLE, overdue_60_usd DOUBLE)",
            clean_ar_rows,
        ),
        "dp_order_fulfillment": (
            "CREATE TEMP TABLE _dp_order_fulfillment (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, shipment_count INT, otif_pct DOUBLE, avg_lead_days DOUBLE)",
            clean_otif_rows,
        ),
        "dp_warehouse_stock_risk": (
            "CREATE TEMP TABLE _dp_warehouse_stock_risk (sku_id VARCHAR, sku_family VARCHAR, region_code VARCHAR, month_key VARCHAR, sellable_qty INT, safety_stock_qty INT, days_of_supply DOUBLE, stockout_risk_flag BOOLEAN)",
            clean_stock_rows,
        ),
        "dp_account_health": (
            "CREATE TEMP TABLE _dp_account_health (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, segment VARCHAR, health_score DOUBLE, renewal_risk_tier VARCHAR, expansion_tier VARCHAR)",
            clean_health_rows,
        ),
        "dp_support_sla": (
            "CREATE TEMP TABLE _dp_support_sla (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, ticket_count INT, sla_compliance_pct DOUBLE, escalation_rate_pct DOUBLE)",
            clean_sla_rows,
        ),
        "dp_fleet_uptime": (
            "CREATE TEMP TABLE _dp_fleet_uptime (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, fleet_uptime_pct DOUBLE, anomaly_rate_per_device DOUBLE)",
            clean_up_rows,
        ),
        "dp_feature_adoption": (
            "CREATE TEMP TABLE _dp_feature_adoption (account_id VARCHAR, month_key VARCHAR, region_code VARCHAR, active_seats INT, licensed_seats INT, seat_utilization_pct DOUBLE, active_modules_count INT)",
            clean_adopt_rows,
        ),
    }

    now_utc = datetime(2026, 12, 23, 20, 0, 0, tzinfo=timezone.utc)
    for spec in DATA_PRODUCT_SPECS:
        pid = spec["product_id"]
        pdir = PRODUCTS_DIR / pid
        pdir.mkdir(parents=True, exist_ok=True)
        pq_path = pdir / "output_port.parquet"
        ddl, rows = product_tables[pid]
        con.execute(ddl)
        placeholders = ",".join("?" for _ in rows[0])
        con.executemany(f"INSERT INTO _{pid} VALUES ({placeholders})", rows)
        con.execute(f"COPY _{pid} TO '{pq_path.as_posix()}' (FORMAT PARQUET)")

        schema_rows = con.execute(f"DESCRIBE _{pid}").fetchall()
        typed_schema = [{"column": r[0], "type": r[1]} for r in schema_rows]
        dom = DOMAINS[spec["domain"]]
        refreshed = (now_utc - timedelta(minutes=spec["sla"]["current_freshness_minutes"])).isoformat()

        descriptor = {
            "api_version": "data-mesh.bramwell.example/v1",
            "kind": "AIDataProduct",
            "product_id": pid,
            "name": spec["name"],
            "version": spec["version"],
            "status": spec["status"],
            "domain": spec["domain"],
            "domain_name": dom["name"],
            "owner": {
                "team": dom["owner_team"],
                "contact": dom["owner_contact"],
                "escalation_channel": dom["escalation_channel"],
            },
            "description": spec["description"],
            "keywords": spec["keywords"],
            "semantic_glossary": spec["semantic_glossary"],
            "output_port": {
                "format": "parquet",
                "uri": f"data/products/{pid}/output_port.parquet",
                "row_count": len(rows),
                "primary_key": spec["primary_key"],
                "certified_join_keys": spec["certified_join_keys"],
                "schema": typed_schema,
            },
            "sla": {
                **spec["sla"],
                "last_refreshed_utc": refreshed,
                "quality_status": "HEALTHY",
            },
            "governance": spec["governance"],
        }
        (pdir / "data-product.yaml").write_text(
            yaml.safe_dump(descriptor, sort_keys=False), encoding="utf-8"
        )

    con.close()
    return {
        "status": "built",
        "warehouse_db": str(WAREHOUSE_DB),
        "raw_tables": total_tables,
        "data_products": len(DATA_PRODUCT_SPECS),
    }


def estimate_tokens(text: str) -> int:
    """Fast deterministic token estimator (~4 chars/token)."""
    return max(1, math.ceil(len(text) / 4))


class DataMeshRegistry:
    """Federated AI Data Product Mesh Registry + SLA/Scope Gatekeeper + DuckDB Composer."""

    def __init__(self, products_dir: Path = PRODUCTS_DIR, warehouse_db: Path = WAREHOUSE_DB) -> None:
        self.products_dir = products_dir
        self.warehouse_db = warehouse_db
        self.products: dict[str, dict[str, Any]] = {}
        self.raw_yaml: dict[str, str] = {}
        self.reload()

    def reload(self) -> None:
        self.products.clear()
        self.raw_yaml.clear()
        for yml in sorted(self.products_dir.glob("*/data-product.yaml")):
            txt = yml.read_text(encoding="utf-8")
            doc = yaml.safe_load(txt)
            pid = doc["product_id"]
            self.products[pid] = doc
            self.raw_yaml[pid] = txt

    def list_products(self, domain: str | None = None) -> list[dict[str, Any]]:
        items = list(self.products.values())
        if domain and domain != "all":
            items = [p for p in items if p["domain"] == domain]
        return items

    def get_raw_warehouse_schema_text(self) -> str:
        """Full 42-table raw warehouse DDL/schema dump an unguided agent would ingest."""
        lines = []
        for entry in RAW_TABLE_CATALOG:
            cols = ", ".join(entry["cols"])
            lines.append(
                f"TABLE {entry['table']} (domain={entry['domain']}, status={entry['status']}): "
                f"{entry['desc']} | COLUMNS: {cols}"
            )
        return "\n".join(lines)

    def get_descriptor_context_text(self, product_ids: list[str]) -> str:
        """Compact certified YAML descriptor context for selected products."""
        chunks = []
        for pid in product_ids:
            p = self.products[pid]
            compact = {
                "product_id": pid,
                "domain": p["domain"],
                "owner": p["owner"]["contact"],
                "glossary": p["semantic_glossary"],
                "join_keys": p["output_port"]["certified_join_keys"],
                "columns": [c["column"] for c in p["output_port"]["schema"]],
                "sla_status": p["sla"]["quality_status"],
            }
            chunks.append(yaml.safe_dump(compact, sort_keys=False))
        return "---\n".join(chunks)

    def discover_products(self, question: str, top_k: int = 3) -> list[dict[str, Any]]:
        """Semantic keyword + glossary + domain discovery across certified AI Data Products."""
        q_lower = question.lower()
        q_tokens = set(re.findall(r"[a-z0-9_]+", q_lower))
        scored = []
        for pid, p in self.products.items():
            score = 0.0
            matched_terms = []
            # 1. Exact phrase match on curated domain keywords (high signal)
            for kw in p["keywords"]:
                if kw in q_lower:
                    score += 6.0 + (2.0 if " " in kw else 0.0)
                    matched_terms.append(kw)
            # 2. Glossary metric name match
            for gkey, gval in p["semantic_glossary"].items():
                if gkey in q_lower or gkey.replace("_", " ") in q_lower:
                    score += 5.0
                    matched_terms.append(gkey)
                g_toks = set(re.findall(r"[a-z0-9_]+", gval.lower()))
                overlap = q_tokens & g_toks - {"the", "and", "for", "with", "from", "by", "of", "in", "to", "a", "all"}
                score += 0.4 * len(overlap)
            # 3. Description / domain match
            desc_toks = set(re.findall(r"[a-z0-9_]+", (p["name"] + " " + p["description"]).lower()))
            overlap_d = q_tokens & desc_toks - {"the", "and", "for", "with", "from", "by", "of", "in", "to", "a", "certified"}
            score += 0.6 * len(overlap_d)
            if score > 2.5:
                scored.append({
                    "product_id": pid,
                    "name": p["name"],
                    "domain": p["domain"],
                    "score": round(score, 2),
                    "matched_terms": sorted(set(matched_terms)),
                    "join_keys": p["output_port"]["certified_join_keys"],
                })
        scored.sort(key=lambda x: (-x["score"], x["product_id"]))
        return scored[:top_k]

    def check_gatekeeper(
        self,
        product_ids: list[str],
        agent_scope: str,
        incident_overrides: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Enforce SLA Freshness, Data Quality Contract, and Governance Scope policies."""
        overrides = incident_overrides or {}
        violations = []
        escalations = []

        for pid in product_ids:
            p = self.products[pid]
            sla = dict(p["sla"])
            gov = dict(p["governance"])
            if pid in overrides:
                sla.update(overrides[pid].get("sla", {}))
                gov.update(overrides[pid].get("governance", {}))

            prod_reasons = []
            # Freshness SLA gate
            if sla["current_freshness_minutes"] > sla["max_freshness_minutes"]:
                prod_reasons.append(
                    f"STALE_SLA_BREACH: {pid} refreshed {sla['current_freshness_minutes']}m ago "
                    f"(SLA max {sla['max_freshness_minutes']}m)"
                )
            # Completeness & null-key contract gate
            if sla["current_completeness_pct"] < sla["min_completeness_pct"]:
                prod_reasons.append(
                    f"CONTRACT_COMPLETENESS_BREACH: {pid} completeness {sla['current_completeness_pct']}% "
                    f"< min {sla['min_completeness_pct']}%"
                )
            if sla["current_null_key_pct"] > sla["max_null_key_pct"]:
                prod_reasons.append(
                    f"CONTRACT_NULL_KEY_BREACH: {pid} null join key rate {sla['current_null_key_pct']}% "
                    f"> max {sla['max_null_key_pct']}%"
                )
            if sla.get("schema_drift", False):
                prod_reasons.append(f"CONTRACT_SCHEMA_DRIFT: {pid} breaking column drift detected")
            # Agent scope governance gate
            if agent_scope not in gov["allowed_agent_scopes"]:
                prod_reasons.append(
                    f"UNAUTHORIZED_SCOPE: agent '{agent_scope}' not in allowed scopes {gov['allowed_agent_scopes']} for {pid}"
                )

            if prod_reasons:
                violations.extend(prod_reasons)
                escalations.append({
                    "product_id": pid,
                    "domain": p["domain"],
                    "owner_team": p["owner"]["team"],
                    "owner_contact": p["owner"]["contact"],
                    "escalation_channel": p["owner"]["escalation_channel"],
                    "reasons": prod_reasons,
                    "safe_fallback": f"Degraded mode active: withhold uncertified read on {pid} and notify {p['owner']['escalation_channel']}.",
                })

        return {
            "allowed": len(violations) == 0,
            "agent_scope": agent_scope,
            "checked_products": product_ids,
            "violations": violations,
            "degraded_mode": len(violations) > 0,
            "owner_escalations": escalations,
        }

    def compose_and_query(
        self,
        product_ids: list[str],
        sql: str,
        agent_scope: str = "cross-domain-analyst",
        incident_overrides: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Run Gatekeeper then execute certified DuckDB SQL over Parquet output ports."""
        t0 = time.perf_counter()
        verdict = self.check_gatekeeper(product_ids, agent_scope, incident_overrides)
        if not verdict["allowed"]:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "status": "blocked_degraded",
                "verdict": verdict,
                "rows": [],
                "latency_ms": round(elapsed_ms, 3),
                "context_tokens": estimate_tokens(self.get_descriptor_context_text(product_ids)),
            }

        con = duckdb.connect(":memory:")
        for pid in product_ids:
            pq = (self.products_dir / pid / "output_port.parquet").as_posix()
            con.execute(f"CREATE VIEW {pid} AS SELECT * FROM read_parquet('{pq}')")
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        con.close()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "status": "ok",
            "verdict": verdict,
            "columns": cols,
            "rows": rows,
            "latency_ms": round(elapsed_ms, 3),
            "context_tokens": estimate_tokens(self.get_descriptor_context_text(product_ids)),
        }


class RawWarehouseDiscoveryBaseline:
    """Simulates agents discovering raw tables directly from the 42-table warehouse."""

    def __init__(self) -> None:
        self.catalog = RAW_TABLE_CATALOG

    def discover_tables(self, question: str, filter_tmp_prefix: bool = False, top_k: int = 3) -> list[dict[str, Any]]:
        q_lower = question.lower()
        q_tokens = set(re.findall(r"[a-z0-9_]+", q_lower))
        scored = []
        for entry in self.catalog:
            tname = entry["table"]
            if filter_tmp_prefix and (
                tname.startswith("tmp_") or tname.endswith("_bak") or "_bak_" in tname or "scratch" in tname
            ):
                continue
            blob = (tname.replace("_", " ") + " " + entry["desc"] + " " + " ".join(entry["cols"])).lower()
            b_tokens = set(re.findall(r"[a-z0-9_]+", blob))
            overlap = q_tokens & b_tokens - {"the", "and", "for", "with", "from", "by", "of", "in", "to", "a", "show", "what", "which", "per", "across"}
            # Raw keyword search is easily lured by attractive table names like legacy_arr_manual_fix, tmp_otif_calc_v1, cs_health_scratch
            bonus = 0.0
            for kw in ["arr", "rev", "otif", "health", "uptime", "ar", "dso", "ticket", "sla", "stock", "inventory", "seat", "adoption", "churn", "invoice"]:
                if kw in q_lower and kw in tname:
                    bonus += 3.5
            score = len(overlap) + bonus
            if score > 1.0:
                scored.append({"table": tname, "status": entry["status"], "domain": entry["domain"], "score": round(score, 2)})
        scored.sort(key=lambda x: (-x["score"], x["table"]))
        return scored[:top_k]


if __name__ == "__main__":
    info = build_warehouse_and_mesh(force=True)
    print("Built Bramwell Industrial Group Mesh:", json.dumps(info, indent=2))
    reg = DataMeshRegistry()
    print("Raw 42-table schema tokens:", estimate_tokens(reg.get_raw_warehouse_schema_text()))
    sample_q = "Which EMEA accounts have High renewal risk, low fleet uptime, and overdue AR?"
    found = reg.discover_products(sample_q, top_k=3)
    print("Discovered certified products:", json.dumps(found, indent=2))
