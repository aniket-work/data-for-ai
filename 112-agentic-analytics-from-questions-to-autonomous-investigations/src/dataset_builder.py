"""Generate Strathmore Cloud Systems 5-dataset DuckDB warehouse (~120,000 rows, 12 scenarios).

Each scenario models a quarterly revenue decline driven by 2-3 compounding cross-domain
root causes PLUS 2 plausible red herrings that appear correlated on surface metrics
but fail controlled statistical falsification and revenue linkage checks.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "strathmore_analytics.duckdb"
MANIFEST_PATH = DATA_DIR / "scenarios_manifest.json"

REGIONS = ["NA", "EMEA", "APAC", "LATAM"]
TIERS = ["Enterprise", "Mid-Market", "SMB"]
PRODUCTS = ["CoreCompute", "DataStream", "SecureVault", "InsightAI"]

SCENARIOS = [
    {
        "scenario_id": "SC-01",
        "title": "Q4 EMEA API Outage, Enterprise Deal Slippage & Promo Cannibalization",
        "quarter": "2026-Q4",
        "true_drivers": [
            {"driver": "telemetry_outage", "region": "EMEA", "tier": "Enterprise", "product": "DataStream", "severity": 0.42},
            {"driver": "crm_slippage", "region": "NA", "tier": "Enterprise", "product": "CoreCompute", "severity": 0.38},
            {"driver": "promo_cannibalization", "region": "NA", "tier": "Mid-Market", "product": "InsightAI", "severity": 0.34},
        ],
        "red_herrings": [
            {"driver": "support_sla_churn", "region": "APAC", "tier": "SMB", "product": "SecureVault", "noise_note": "Minor SMB password-reset ticket surge with flat CSAT and zero churn delta"},
            {"driver": "billing_contraction", "region": "LATAM", "tier": "SMB", "product": "CoreCompute", "noise_note": "Routine billing cycle date shift with unchanged net MRR"},
        ],
    },
    {
        "scenario_id": "SC-02",
        "title": "NA Support SLA Crisis & Mid-Market Seat Contraction",
        "quarter": "2026-Q3",
        "true_drivers": [
            {"driver": "support_sla_churn", "region": "NA", "tier": "Mid-Market", "product": "SecureVault", "severity": 0.44},
            {"driver": "billing_contraction", "region": "EMEA", "tier": "Mid-Market", "product": "CoreCompute", "severity": 0.35},
        ],
        "red_herrings": [
            {"driver": "promo_cannibalization", "region": "APAC", "tier": "SMB", "product": "InsightAI", "noise_note": "Marketing spend reallocated from display to search; net revenue flat"},
            {"driver": "telemetry_outage", "region": "LATAM", "tier": "Enterprise", "product": "DataStream", "noise_note": "Brief non-billable sandbox latency blip with zero usage MRR drop"},
        ],
    },
    {
        "scenario_id": "SC-03",
        "title": "APAC DataStream Outage, Support Escalations & CRM Slippage",
        "quarter": "2026-Q2",
        "true_drivers": [
            {"driver": "telemetry_outage", "region": "APAC", "tier": "Enterprise", "product": "DataStream", "severity": 0.46},
            {"driver": "support_sla_churn", "region": "APAC", "tier": "Mid-Market", "product": "DataStream", "severity": 0.36},
            {"driver": "crm_slippage", "region": "EMEA", "tier": "Enterprise", "product": "SecureVault", "severity": 0.32},
        ],
        "red_herrings": [
            {"driver": "promo_cannibalization", "region": "NA", "tier": "SMB", "product": "CoreCompute", "noise_note": "Brand awareness campaign spend dip with zero discount erosion"},
            {"driver": "billing_contraction", "region": "LATAM", "tier": "Mid-Market", "product": "InsightAI", "noise_note": "Small FX rounding variance within normal noise band"},
        ],
    },
    {
        "scenario_id": "SC-04",
        "title": "Global InsightAI Promo Cannibalization & Enterprise CRM Slippage",
        "quarter": "2026-Q1",
        "true_drivers": [
            {"driver": "promo_cannibalization", "region": "EMEA", "tier": "Enterprise", "product": "InsightAI", "severity": 0.41},
            {"driver": "crm_slippage", "region": "NA", "tier": "Enterprise", "product": "InsightAI", "severity": 0.39},
        ],
        "red_herrings": [
            {"driver": "telemetry_outage", "region": "APAC", "tier": "SMB", "product": "CoreCompute", "noise_note": "Scheduled maintenance window on flat-rate SMB plans"},
            {"driver": "support_sla_churn", "region": "LATAM", "tier": "SMB", "product": "SecureVault", "noise_note": "Onboarding ticket volume grew with new signups; CSAT stayed 4.6"},
        ],
    },
    {
        "scenario_id": "SC-05",
        "title": "NA CoreCompute Billing Failures, Outage & Support Churn",
        "quarter": "2025-Q4",
        "true_drivers": [
            {"driver": "billing_contraction", "region": "NA", "tier": "Enterprise", "product": "CoreCompute", "severity": 0.37},
            {"driver": "telemetry_outage", "region": "NA", "tier": "Mid-Market", "product": "CoreCompute", "severity": 0.40},
            {"driver": "support_sla_churn", "region": "EMEA", "tier": "Enterprise", "product": "SecureVault", "severity": 0.35},
        ],
        "red_herrings": [
            {"driver": "crm_slippage", "region": "APAC", "tier": "SMB", "product": "InsightAI", "noise_note": "More early-stage leads added; closed ARR unchanged"},
            {"driver": "promo_cannibalization", "region": "LATAM", "tier": "Mid-Market", "product": "DataStream", "noise_note": "Partner referral code used strictly by net-new logos"},
        ],
    },
    {
        "scenario_id": "SC-06",
        "title": "EMEA Enterprise Renewal Discount Leakage & Deal Slippage",
        "quarter": "2025-Q3",
        "true_drivers": [
            {"driver": "promo_cannibalization", "region": "EMEA", "tier": "Mid-Market", "product": "CoreCompute", "severity": 0.43},
            {"driver": "crm_slippage", "region": "EMEA", "tier": "Enterprise", "product": "DataStream", "severity": 0.40},
            {"driver": "billing_contraction", "region": "APAC", "tier": "Mid-Market", "product": "SecureVault", "severity": 0.33},
        ],
        "red_herrings": [
            {"driver": "support_sla_churn", "region": "NA", "tier": "SMB", "product": "InsightAI", "noise_note": "Self-serve docs migration briefly raised low-priority tickets"},
            {"driver": "telemetry_outage", "region": "LATAM", "tier": "Mid-Market", "product": "CoreCompute", "noise_note": "Retry noise on non-metered health-check endpoint"},
        ],
    },
    {
        "scenario_id": "SC-07",
        "title": "LATAM & NA SecureVault Outage Plus Support SLA Breaches",
        "quarter": "2025-Q2",
        "true_drivers": [
            {"driver": "telemetry_outage", "region": "LATAM", "tier": "Enterprise", "product": "SecureVault", "severity": 0.45},
            {"driver": "support_sla_churn", "region": "NA", "tier": "Enterprise", "product": "SecureVault", "severity": 0.39},
        ],
        "red_herrings": [
            {"driver": "crm_slippage", "region": "EMEA", "tier": "SMB", "product": "CoreCompute", "noise_note": "Pipeline hygiene cleanup removed stale disqualified opps"},
            {"driver": "billing_contraction", "region": "APAC", "tier": "SMB", "product": "DataStream", "noise_note": "Normal seasonal SMB monthly-to-annual billing mix shift"},
        ],
    },
    {
        "scenario_id": "SC-08",
        "title": "Mid-Market Seat Contraction, Promo Abuse & Telemetry Degradation",
        "quarter": "2025-Q1",
        "true_drivers": [
            {"driver": "billing_contraction", "region": "NA", "tier": "Mid-Market", "product": "InsightAI", "severity": 0.38},
            {"driver": "promo_cannibalization", "region": "APAC", "tier": "Mid-Market", "product": "DataStream", "severity": 0.36},
            {"driver": "telemetry_outage", "region": "EMEA", "tier": "Mid-Market", "product": "CoreCompute", "severity": 0.39},
        ],
        "red_herrings": [
            {"driver": "support_sla_churn", "region": "LATAM", "tier": "Enterprise", "product": "SecureVault", "noise_note": "New enterprise TAM check-in tickets logged as Sev-3"},
            {"driver": "crm_slippage", "region": "NA", "tier": "SMB", "product": "SecureVault", "noise_note": "Short 2-day holiday close shift within same quarter"},
        ],
    },
    {
        "scenario_id": "SC-09",
        "title": "Enterprise CRM Procurement Freeze & Support-Induced Churn",
        "quarter": "2024-Q4",
        "true_drivers": [
            {"driver": "crm_slippage", "region": "APAC", "tier": "Enterprise", "product": "CoreCompute", "severity": 0.44},
            {"driver": "support_sla_churn", "region": "EMEA", "tier": "Mid-Market", "product": "InsightAI", "severity": 0.41},
        ],
        "red_herrings": [
            {"driver": "telemetry_outage", "region": "NA", "tier": "SMB", "product": "SecureVault", "noise_note": "Synthetic probe alert misfired; customer API error rate normal"},
            {"driver": "promo_cannibalization", "region": "LATAM", "tier": "Enterprise", "product": "DataStream", "noise_note": "Webinar budget cut had zero effect on renewal pricing"},
        ],
    },
    {
        "scenario_id": "SC-10",
        "title": "DataStream Outage, Billing Contraction & Promo Erosion",
        "quarter": "2024-Q3",
        "true_drivers": [
            {"driver": "telemetry_outage", "region": "NA", "tier": "Enterprise", "product": "DataStream", "severity": 0.43},
            {"driver": "billing_contraction", "region": "EMEA", "tier": "Enterprise", "product": "DataStream", "severity": 0.34},
            {"driver": "promo_cannibalization", "region": "NA", "tier": "Mid-Market", "product": "CoreCompute", "severity": 0.35},
        ],
        "red_herrings": [
            {"driver": "support_sla_churn", "region": "APAC", "tier": "SMB", "product": "InsightAI", "noise_note": "Feature request volume up 28% with 4.7 CSAT"},
            {"driver": "crm_slippage", "region": "LATAM", "tier": "Mid-Market", "product": "SecureVault", "noise_note": "Rep territory reassignment shifted stage timestamps without delaying close"},
        ],
    },
    {
        "scenario_id": "SC-11",
        "title": "EMEA Support Escalation Wave & LATAM Enterprise CRM Slippage",
        "quarter": "2024-Q2",
        "true_drivers": [
            {"driver": "support_sla_churn", "region": "EMEA", "tier": "Enterprise", "product": "CoreCompute", "severity": 0.42},
            {"driver": "crm_slippage", "region": "LATAM", "tier": "Enterprise", "product": "DataStream", "severity": 0.39},
        ],
        "red_herrings": [
            {"driver": "billing_contraction", "region": "NA", "tier": "SMB", "product": "InsightAI", "noise_note": "Auto-retry cleared transient card declines within 48 hours"},
            {"driver": "telemetry_outage", "region": "APAC", "tier": "Mid-Market", "product": "SecureVault", "noise_note": "Single-zone failover kept p99 within SLA and usage steady"},
        ],
    },
    {
        "scenario_id": "SC-12",
        "title": "Multi-Region Compounding Decline: Outage, Contraction & CRM Slippage",
        "quarter": "2024-Q1",
        "true_drivers": [
            {"driver": "telemetry_outage", "region": "EMEA", "tier": "Enterprise", "product": "InsightAI", "severity": 0.41},
            {"driver": "billing_contraction", "region": "NA", "tier": "Enterprise", "product": "SecureVault", "severity": 0.36},
            {"driver": "crm_slippage", "region": "APAC", "tier": "Enterprise", "product": "InsightAI", "severity": 0.38},
        ],
        "red_herrings": [
            {"driver": "promo_cannibalization", "region": "LATAM", "tier": "SMB", "product": "CoreCompute", "noise_note": "Seasonal newsletter CTR dipped with zero discount or revenue impact"},
            {"driver": "support_sla_churn", "region": "NA", "tier": "SMB", "product": "DataStream", "noise_note": "Minor billing FAQ spike with 0% churn change"},
        ],
    },
]

TIER_BASE_MRR = {"Enterprise": 5200.0, "Mid-Market": 2100.0, "SMB": 480.0}
TIER_USAGE_MRR = {"Enterprise": 3400.0, "Mid-Market": 1150.0, "SMB": 190.0}


def build_database() -> dict:
    rng = np.random.default_rng(112)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))
    con.execute("""
        CREATE TABLE billing_invoices (
            invoice_id VARCHAR, scenario_id VARCHAR, period VARCHAR, account_id VARCHAR,
            region VARCHAR, tier VARCHAR, product_line VARCHAR,
            plan_mrr_usd DOUBLE, usage_mrr_usd DOUBLE, discount_usd DOUBLE, net_revenue_usd DOUBLE,
            churn_flag INTEGER, contraction_flag INTEGER, invoice_status VARCHAR
        );
        CREATE TABLE crm_pipeline (
            opp_id VARCHAR, scenario_id VARCHAR, period VARCHAR, account_id VARCHAR,
            region VARCHAR, tier VARCHAR, product_line VARCHAR,
            stage VARCHAR, expected_arr_usd DOUBLE, closed_arr_usd DOUBLE, slipped_days INTEGER, loss_reason VARCHAR
        );
        CREATE TABLE product_usage_telemetry (
            event_id VARCHAR, scenario_id VARCHAR, period VARCHAR, account_id VARCHAR,
            region VARCHAR, tier VARCHAR, product_line VARCHAR,
            api_calls INTEGER, error_rate_pct DOUBLE, p99_latency_ms DOUBLE, outage_minutes INTEGER, active_seats INTEGER
        );
        CREATE TABLE support_incidents (
            ticket_id VARCHAR, scenario_id VARCHAR, period VARCHAR, account_id VARCHAR,
            region VARCHAR, tier VARCHAR, product_line VARCHAR,
            severity VARCHAR, sla_breach INTEGER, resolution_hours DOUBLE, csat_score DOUBLE, escalation_flag INTEGER
        );
        CREATE TABLE marketing_campaigns (
            campaign_id VARCHAR, scenario_id VARCHAR, period VARCHAR, account_id VARCHAR,
            region VARCHAR, tier VARCHAR, product_line VARCHAR,
            channel VARCHAR, promo_code VARCHAR, discount_rate_pct DOUBLE, spend_usd DOUBLE,
            attributed_rev_usd DOUBLE, cannibalized_existing_flag INTEGER
        );
    """)

    billing_rows, crm_rows, telem_rows, support_rows, mkt_rows = [], [], [], [], []
    manifest = []
    accounts_per_combo = 28
    inv_seq = opp_seq = ev_seq = tkt_seq = cmp_seq = 1

    for sc in SCENARIOS:
        sc_id = sc["scenario_id"]
        true_map = {(d["region"], d["tier"], d["product"]): d for d in sc["true_drivers"]}
        herring_map = {(d["region"], d["tier"], d["product"]): d for d in sc["red_herrings"]}
        driver_impacts = {d["driver"]: 0.0 for d in sc["true_drivers"]}
        baseline_total_rev = 0.0
        current_total_rev = 0.0

        for region in REGIONS:
            for tier in TIERS:
                for prod in PRODUCTS:
                    key = (region, tier, prod)
                    td = true_map.get(key)
                    rh = herring_map.get(key)

                    for a_idx in range(accounts_per_combo):
                        acct_id = f"{sc_id}-{region[:2]}-{tier[:2]}-{prod[:2]}-{a_idx:03d}"
                        base_plan = float(round(TIER_BASE_MRR[tier] * rng.uniform(0.92, 1.08), 2))
                        base_usage = float(round(TIER_USAGE_MRR[tier] * rng.uniform(0.90, 1.10), 2))
                        base_disc = float(round((base_plan + base_usage) * rng.uniform(0.03, 0.05), 2))
                        base_net = round(base_plan + base_usage - base_disc, 2)

                        billing_rows.append((
                            f"INV-{inv_seq:06d}", sc_id, "baseline", acct_id, region, tier, prod,
                            base_plan, base_usage, base_disc, base_net, 0, 0, "paid"
                        ))
                        inv_seq += 1

                        cur_plan = round(base_plan * float(rng.uniform(0.999, 1.001)), 2)
                        cur_usage = round(base_usage * float(rng.uniform(0.999, 1.001)), 2)
                        cur_disc = round(base_disc * float(rng.uniform(0.998, 1.002)), 2)
                        churn_flag = 0
                        contraction_flag = 0
                        inv_status = "paid"

                        if td:
                            sev = td["severity"]
                            drv = td["driver"]
                            if drv == "telemetry_outage" and a_idx < int(accounts_per_combo * 0.85):
                                drop = round(cur_usage * sev * float(rng.uniform(0.88, 1.12)), 2)
                                cur_usage = max(0.0, round(cur_usage - drop, 2))
                                driver_impacts[drv] -= drop
                            elif drv == "billing_contraction" and a_idx < int(accounts_per_combo * 0.80):
                                drop = round(cur_plan * sev * float(rng.uniform(0.88, 1.12)), 2)
                                cur_plan = max(0.0, round(cur_plan - drop, 2))
                                contraction_flag = 1
                                inv_status = "downgraded" if a_idx % 3 != 0 else "payment_failed"
                                driver_impacts[drv] -= drop
                            elif drv == "support_sla_churn" and a_idx < int(accounts_per_combo * 0.45):
                                lost = round(cur_plan + cur_usage - cur_disc, 2)
                                cur_plan, cur_usage, cur_disc = 0.0, 0.0, 0.0
                                churn_flag = 1
                                inv_status = "churned"
                                driver_impacts[drv] -= lost
                            elif drv == "promo_cannibalization" and a_idx < int(accounts_per_combo * 0.85):
                                extra_disc = round((cur_plan + cur_usage) * sev * 0.65 * float(rng.uniform(0.90, 1.10)), 2)
                                cur_disc = round(cur_disc + extra_disc, 2)
                                driver_impacts[drv] -= extra_disc

                        cur_net = round(cur_plan + cur_usage - cur_disc, 2)
                        billing_rows.append((
                            f"INV-{inv_seq:06d}", sc_id, "current", acct_id, region, tier, prod,
                            cur_plan, cur_usage, cur_disc, cur_net, churn_flag, contraction_flag, inv_status
                        ))
                        inv_seq += 1
                        baseline_total_rev += base_net
                        current_total_rev += cur_net

                        if a_idx < 18:
                            exp_arr = round(TIER_BASE_MRR[tier] * 3.0 * float(rng.uniform(0.85, 1.15)), 2)
                            base_closed = exp_arr if a_idx < 14 else 0.0
                            base_stage = "Closed-Won" if base_closed > 0 else "Closed-Lost"
                            crm_rows.append((
                                f"OPP-{opp_seq:06d}", sc_id, "baseline", acct_id, region, tier, prod,
                                base_stage, exp_arr, base_closed, int(rng.integers(0, 6)),
                                "none" if base_closed > 0 else "budget"
                            ))
                            opp_seq += 1
                            baseline_total_rev += base_closed

                            cur_closed = base_closed
                            cur_stage = base_stage
                            slipped = int(rng.integers(0, 6))
                            loss_r = "none" if cur_closed > 0 else "budget"

                            if td and td["driver"] == "crm_slippage" and a_idx < 10:
                                driver_impacts["crm_slippage"] -= cur_closed
                                cur_closed = 0.0
                                cur_stage = "Slipped-NextQ"
                                slipped = int(rng.integers(32, 68))
                                loss_r = "procurement_delay"
                            elif rh and rh["driver"] == "crm_slippage" and a_idx >= 14:
                                slipped = int(rng.integers(14, 24))
                                cur_stage = "Stage-2-Qualified"

                            crm_rows.append((
                                f"OPP-{opp_seq:06d}", sc_id, "current", acct_id, region, tier, prod,
                                cur_stage, exp_arr, cur_closed, slipped, loss_r
                            ))
                            opp_seq += 1
                            current_total_rev += cur_closed

                        n_t = 2 if tier == "Enterprise" else 1
                        for _t in range(n_t):
                            b_calls = int(rng.integers(45000, 95000) if tier == "Enterprise" else rng.integers(8000, 28000))
                            b_err = round(float(rng.uniform(0.15, 0.45)), 3)
                            b_lat = round(float(rng.uniform(95.0, 145.0)), 1)
                            b_out = int(rng.integers(0, 4))
                            b_seats = int(rng.integers(40, 140) if tier == "Enterprise" else rng.integers(10, 45))
                            telem_rows.append((
                                f"EV-{ev_seq:06d}", sc_id, "baseline", acct_id, region, tier, prod,
                                b_calls, b_err, b_lat, b_out, b_seats
                            ))
                            ev_seq += 1

                            c_calls = int(b_calls * float(rng.uniform(0.97, 1.03)))
                            c_err = round(float(rng.uniform(0.15, 0.48)), 3)
                            c_lat = round(float(rng.uniform(95.0, 148.0)), 1)
                            c_out = int(rng.integers(0, 5))
                            c_seats = b_seats
                            if td and td["driver"] == "telemetry_outage" and a_idx < int(accounts_per_combo * 0.85):
                                c_calls = int(b_calls * (1.0 - td["severity"] * 0.9))
                                c_err = round(float(rng.uniform(6.5, 14.2)), 3)
                                c_lat = round(float(rng.uniform(820.0, 1650.0)), 1)
                                c_out = int(rng.integers(180, 420))
                            elif rh and rh["driver"] == "telemetry_outage":
                                c_lat = round(float(rng.uniform(190.0, 240.0)), 1)
                                c_err = round(float(rng.uniform(0.55, 0.90)), 3)

                            telem_rows.append((
                                f"EV-{ev_seq:06d}", sc_id, "current", acct_id, region, tier, prod,
                                c_calls, c_err, c_lat, c_out, c_seats
                            ))
                            ev_seq += 1

                        if a_idx < 14:
                            b_sev = "Sev-3" if a_idx % 4 != 0 else "Sev-2"
                            b_hrs = round(float(rng.uniform(2.5, 7.5)), 2)
                            b_csat = round(float(rng.uniform(4.3, 4.9)), 2)
                            support_rows.append((
                                f"TKT-{tkt_seq:06d}", sc_id, "baseline", acct_id, region, tier, prod,
                                b_sev, 0, b_hrs, b_csat, 0
                            ))
                            tkt_seq += 1

                            c_sev, c_breach, c_hrs, c_csat, c_esc = b_sev, 0, round(float(rng.uniform(2.5, 7.8)), 2), round(float(rng.uniform(4.25, 4.9)), 2), 0
                            if td and td["driver"] == "support_sla_churn" and a_idx < int(accounts_per_combo * 0.45):
                                c_sev, c_breach, c_hrs, c_csat, c_esc = "Sev-1", 1, round(float(rng.uniform(28.0, 64.0)), 2), round(float(rng.uniform(1.4, 2.3)), 2), 1
                            elif rh and rh["driver"] == "support_sla_churn":
                                c_hrs = round(float(rng.uniform(8.5, 11.0)), 2)
                                c_csat = round(float(rng.uniform(4.2, 4.8)), 2)
                            support_rows.append((
                                f"TKT-{tkt_seq:06d}", sc_id, "current", acct_id, region, tier, prod,
                                c_sev, c_breach, c_hrs, c_csat, c_esc
                            ))
                            tkt_seq += 1

                        if a_idx < 14:
                            b_spend = round(float(rng.uniform(420.0, 880.0)), 2)
                            b_disc_rate = round(float(rng.uniform(3.0, 5.0)), 2)
                            b_attr = round(base_net * 0.35, 2)
                            ch = "Enterprise-Direct" if tier == "Enterprise" else "Digital-Inbound"
                            mkt_rows.append((
                                f"CMP-{cmp_seq:06d}", sc_id, "baseline", acct_id, region, tier, prod,
                                ch, "STD-BASE", b_disc_rate, b_spend, b_attr, 0
                            ))
                            cmp_seq += 1

                            c_spend = round(b_spend * float(rng.uniform(0.95, 1.05)), 2)
                            c_disc_rate = round(float(rng.uniform(3.0, 5.2)), 2)
                            c_promo, c_cann, c_attr = "STD-BASE", 0, b_attr
                            if td and td["driver"] == "promo_cannibalization":
                                c_promo = "RENEW-SAVE30"
                                c_disc_rate = round(td["severity"] * 65.0 * float(rng.uniform(0.92, 1.08)), 2)
                                c_cann = 1
                                c_attr = round(cur_net * 0.35, 2)
                            elif rh and rh["driver"] == "promo_cannibalization":
                                c_spend = round(b_spend * 0.72, 2)
                                c_promo = "BRAND-AWARENESS"
                            mkt_rows.append((
                                f"CMP-{cmp_seq:06d}", sc_id, "current", acct_id, region, tier, prod,
                                ch, c_promo, c_disc_rate, c_spend, c_attr, c_cann
                            ))
                            cmp_seq += 1

        total_delta = round(current_total_rev - baseline_total_rev, 2)
        pct_delta = round(100.0 * total_delta / baseline_total_rev, 2)
        manifest.append({
            "scenario_id": sc_id,
            "title": sc["title"],
            "quarter": sc["quarter"],
            "baseline_revenue_usd": round(baseline_total_rev, 2),
            "current_revenue_usd": round(current_total_rev, 2),
            "total_delta_usd": total_delta,
            "pct_delta": pct_delta,
            "true_drivers": [
                {**d, "ground_truth_impact_usd": round(driver_impacts[d["driver"]], 2)}
                for d in sc["true_drivers"]
            ],
            "red_herrings": sc["red_herrings"],
        })

    con.executemany("INSERT INTO billing_invoices VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", billing_rows)
    con.executemany("INSERT INTO crm_pipeline VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", crm_rows)
    con.executemany("INSERT INTO product_usage_telemetry VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", telem_rows)
    con.executemany("INSERT INTO support_incidents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", support_rows)
    con.executemany("INSERT INTO marketing_campaigns VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", mkt_rows)

    counts = {}
    for tbl in ["billing_invoices", "crm_pipeline", "product_usage_telemetry", "support_incidents", "marketing_campaigns"]:
        counts[tbl] = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    counts["total_rows"] = sum(counts.values())
    con.close()

    MANIFEST_PATH.write_text(json.dumps({"table_counts": counts, "scenarios": manifest}, indent=2), encoding="utf-8")
    return {"table_counts": counts, "scenarios": manifest}


if __name__ == "__main__":
    res = build_database()
    print("Built Strathmore Cloud Systems DuckDB warehouse:")
    print(json.dumps(res["table_counts"], indent=2))
    for sc in res["scenarios"][:4]:
        print(f"  {sc['scenario_id']}: {sc['pct_delta']}% ({sc['total_delta_usd']:,.0f} USD) | drivers={[d['driver'] for d in sc['true_drivers']]}")