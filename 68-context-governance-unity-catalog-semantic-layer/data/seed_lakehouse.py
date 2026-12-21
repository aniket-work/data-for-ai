"""Seed the local Alderbrook Cloud DuckDB lakehouse with raw operational tables.

Creates 4 raw tables with realistic enterprise traps:
- raw_accounts: 400 enterprise accounts across NA, EU, APAC, LATAM with restricted PII columns
- raw_subscriptions: 520 subscriptions (active, churned, trial) with monthly recurring revenue
- raw_invoices: 2,400 invoices mixing paid, voided, credit_memo, one_time_onboarding, pro_services
- raw_usage_events: 12,000 daily API usage events (1-to-many join trap for naive agents)
"""
from __future__ import annotations
import random
from datetime import date, timedelta
from pathlib import Path
import duckdb

DB_PATH = Path(__file__).resolve().parent / "lakehouse.duckdb"

def seed(db_path: Path = DB_PATH) -> dict:
    rng = random.Random(682026)
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))

    con.execute("""
        CREATE TABLE raw_accounts (
            account_id VARCHAR PRIMARY KEY,
            account_name VARCHAR,
            region VARCHAR,
            account_tier VARCHAR,
            csm_owner VARCHAR,
            billing_contact VARCHAR,
            tax_id VARCHAR,
            internal_discount_pct DOUBLE,
            created_date DATE
        );
        CREATE TABLE raw_subscriptions (
            subscription_id VARCHAR PRIMARY KEY,
            account_id VARCHAR,
            plan_tier VARCHAR,
            status VARCHAR,
            mrr_usd DOUBLE,
            prior_year_mrr_usd DOUBLE,
            start_date DATE,
            end_date DATE
        );
        CREATE TABLE raw_invoices (
            invoice_id VARCHAR PRIMARY KEY,
            account_id VARCHAR,
            subscription_id VARCHAR,
            invoice_type VARCHAR,
            status VARCHAR,
            billing_period_months INTEGER,
            amount_usd DOUBLE,
            issued_date DATE
        );
        CREATE TABLE raw_usage_events (
            event_id VARCHAR PRIMARY KEY,
            subscription_id VARCHAR,
            account_id VARCHAR,
            event_date DATE,
            api_calls INTEGER,
            compute_credits DOUBLE
        );
        CREATE TABLE governance_audit_log (
            audit_id INTEGER,
            ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            principal VARCHAR,
            role VARCHAR,
            consumer VARCHAR,
            question VARCHAR,
            resolved_metric VARCHAR,
            row_filter_applied VARCHAR,
            masked_columns VARCHAR,
            blocked BOOLEAN,
            rows_returned INTEGER,
            latency_ms DOUBLE
        );
    """)

    regions = ["NA", "EU", "APAC", "LATAM"]
    region_weights = [0.42, 0.30, 0.18, 0.10]
    tiers = ["enterprise", "growth", "mid_market", "gov_restricted"]
    tier_weights = [0.35, 0.30, 0.25, 0.10]
    csms = ["C. Rivera", "M. Okafor", "H. Lindqvist", "K. Takahashi", "S. Al-Mansoor"]
    prefixes = ["Northstar", "Cobalt", "Meridian", "Halcyon", "Vanguard", "Summit", "Crestline", "Ironclad", "Keystone", "Redwood"]
    suffixes = ["Systems", "Cloud", "Labs", "Dynamics", "Data", "Networks", "Compute", "Platforms", "Grid", "Works"]

    accounts = []
    for i in range(1, 401):
        aid = f"ACC-{i:04d}"
        reg = rng.choices(regions, weights=region_weights, k=1)[0]
        tier = rng.choices(tiers, weights=tier_weights, k=1)[0]
        name = f"{prefixes[i % len(prefixes)]} {suffixes[(i * 7) % len(suffixes)]} {i:03d}"
        csm = csms[i % len(csms)]
        billing_contact = f"ap-{reg.lower()}-{i:04d} [at] alderbrook-client.example"
        tax_id = f"TX-{reg}-{1000 + (i * 37) % 8999}-{10 + i % 89}"
        disc = round(rng.choice([0.0, 5.0, 10.0, 15.0, 22.5]), 1)
        created = date(2023, 1, 1) + timedelta(days=rng.randint(0, 950))
        accounts.append((aid, name, reg, tier, csm, billing_contact, tax_id, disc, created))

    con.executemany("INSERT INTO raw_accounts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", accounts)

    plans = ["enterprise_plus", "enterprise_core", "growth_pro"]
    plan_mrr = {
        "enterprise_plus": (8500, 18000),
        "enterprise_core": (3200, 7800),
        "growth_pro": (900, 2800),
    }

    subs = []
    active_sub_ids = []
    for i in range(1, 521):
        sid = f"SUB-{i:04d}"
        aid = f"ACC-{((i - 1) % 400) + 1:04d}"
        plan = rng.choices(plans, weights=[0.25, 0.40, 0.35], k=1)[0]
        status = rng.choices(["active", "churned", "trial"], weights=[0.74, 0.16, 0.10], k=1)[0]
        lo, hi = plan_mrr[plan]
        base_mrr = round(rng.uniform(lo, hi), 2)
        if status == "trial":
            mrr = round(rng.uniform(500, 1500), 2)
            prior_mrr = 0.0
            end_d = None
        elif status == "churned":
            mrr = 0.0
            prior_mrr = base_mrr
            end_d = date(2026, 6, 1) + timedelta(days=rng.randint(0, 180))
        else:
            expansion = rng.choices([1.0, 1.18, 1.32, 0.90], weights=[0.35, 0.35, 0.20, 0.10], k=1)[0]
            prior_mrr = base_mrr
            mrr = round(base_mrr * expansion, 2)
            end_d = None
            active_sub_ids.append((sid, aid))
        start_d = date(2024, 1, 1) + timedelta(days=rng.randint(0, 500))
        subs.append((sid, aid, plan, status, mrr, prior_mrr, start_d, end_d))

    con.executemany("INSERT INTO raw_subscriptions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", subs)

    invoices = []
    for i in range(1, 2401):
        iid = f"INV-{i:05d}"
        sub = subs[(i - 1) % len(subs)]
        sid, aid, _, s_status, mrr, prior_mrr, _, _ = sub
        itype = rng.choices(
            ["subscription", "one_time_onboarding", "pro_services"],
            weights=[0.72, 0.16, 0.12],
            k=1,
        )[0]
        istatus = rng.choices(["paid", "voided", "credit_memo"], weights=[0.82, 0.10, 0.08], k=1)[0]
        period = rng.choices([1, 12], weights=[0.75, 0.25], k=1)[0] if itype == "subscription" else 1
        ref_mrr = mrr if mrr > 0 else prior_mrr
        if itype == "subscription":
            amt = round(ref_mrr * period, 2)
        elif itype == "one_time_onboarding":
            amt = round(rng.uniform(4500, 18000), 2)
        else:
            amt = round(rng.uniform(2500, 12000), 2)
        if istatus == "credit_memo":
            amt = -abs(round(amt * 0.25, 2))
        issued = date(2026, 1, 1) + timedelta(days=rng.randint(0, 350))
        invoices.append((iid, aid, sid, itype, istatus, period, amt, issued))

    con.executemany("INSERT INTO raw_invoices VALUES (?, ?, ?, ?, ?, ?, ?, ?)", invoices)

    events = []
    for i in range(1, 12001):
        eid = f"EVT-{i:06d}"
        sid, aid = active_sub_ids[(i - 1) % len(active_sub_ids)]
        edate = date(2026, 11, 1) + timedelta(days=rng.randint(0, 49))
        calls = rng.randint(250, 25000)
        credits = round(calls * 0.004, 2)
        events.append((eid, sid, aid, edate, calls, credits))

    con.executemany("INSERT INTO raw_usage_events VALUES (?, ?, ?, ?, ?, ?)", events)

    counts = {
        "raw_accounts": con.execute("SELECT COUNT(*) FROM raw_accounts").fetchone()[0],
        "raw_subscriptions": con.execute("SELECT COUNT(*) FROM raw_subscriptions").fetchone()[0],
        "raw_invoices": con.execute("SELECT COUNT(*) FROM raw_invoices").fetchone()[0],
        "raw_usage_events": con.execute("SELECT COUNT(*) FROM raw_usage_events").fetchone()[0],
    }
    con.close()
    return counts

if __name__ == "__main__":
    c = seed()
    print("SEEDED:", c)
