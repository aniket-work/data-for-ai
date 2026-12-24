"""
Agentic BI Dashboard Compiler, Semantic Layer, Chart-Grammar Validator & Persistent Registry
Fictional Enterprise: Crestline Commerce (100% local CPU: DuckDB + SQLite)
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
WAREHOUSE_PATH = DATA_DIR / "warehouse.duckdb"
REGISTRY_PATH = DATA_DIR / "dashboard_registry.db"

# ---------------------------------------------------------------------------
# 1. Governed Semantic Layer: 12 Metrics + 5 Drill-Down Hierarchies
# ---------------------------------------------------------------------------

SEMANTIC_METRICS: dict[str, dict[str, Any]] = {
    "net_revenue": {
        "label": "Net Revenue",
        "table": "orders",
        "alias": "o",
        "sql_expr": "ROUND(SUM(o.net_revenue), 2)",
        "required_filter": "o.status = 'completed'",
        "format": "currency",
        "unit": "USD",
        "description": "Completed order net revenue after discounts, excluding refunded and pending orders.",
        "keywords": ["net revenue", "revenue", "sales", "bookings", "top line", "topline"],
        "default_hierarchy": "geo",
    },
    "gross_margin_pct": {
        "label": "Gross Margin %",
        "table": "orders",
        "alias": "o",
        "sql_expr": "ROUND(100.0 * SUM(o.net_revenue - o.cogs) / NULLIF(SUM(o.net_revenue), 0), 2)",
        "required_filter": "o.status = 'completed'",
        "format": "percent",
        "unit": "%",
        "description": "Gross profit divided by net revenue across completed orders.",
        "keywords": ["gross margin", "margin", "profitability", "profit margin"],
        "default_hierarchy": "product",
    },
    "order_count": {
        "label": "Completed Orders",
        "table": "orders",
        "alias": "o",
        "sql_expr": "COUNT(DISTINCT o.order_id)",
        "required_filter": "o.status = 'completed'",
        "format": "integer",
        "unit": "orders",
        "description": "Distinct completed order count excluding refunded and pending orders.",
        "keywords": ["order count", "orders", "order volume", "transactions", "deals closed"],
        "default_hierarchy": "geo",
    },
    "avg_order_value": {
        "label": "Average Order Value",
        "table": "orders",
        "alias": "o",
        "sql_expr": "ROUND(SUM(o.net_revenue) / NULLIF(COUNT(DISTINCT o.order_id), 0), 2)",
        "required_filter": "o.status = 'completed'",
        "format": "currency",
        "unit": "USD",
        "description": "Net revenue per completed order.",
        "keywords": ["average order value", "aov", "deal size", "order value"],
        "default_hierarchy": "segment",
    },
    "refund_rate_pct": {
        "label": "Refund Rate %",
        "table": "orders",
        "alias": "o",
        "sql_expr": "ROUND(100.0 * SUM(CASE WHEN o.status = 'refunded' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)",
        "required_filter": "1 = 1",
        "format": "percent",
        "unit": "%",
        "description": "Percentage of all orders that were refunded.",
        "keywords": ["refund rate", "refunds", "returns", "chargeback"],
        "default_hierarchy": "product",
    },
    "discount_rate_pct": {
        "label": "Discount Rate %",
        "table": "orders",
        "alias": "o",
        "sql_expr": "ROUND(100.0 * SUM(o.discount_amount) / NULLIF(SUM(o.gross_amount), 0), 2)",
        "required_filter": "o.status = 'completed'",
        "format": "percent",
        "unit": "%",
        "description": "Total discount dollars as a percentage of gross order amount on completed orders.",
        "keywords": ["discount rate", "discounts", "discounting", "price concession"],
        "default_hierarchy": "segment",
    },
    "active_arr": {
        "label": "Active ARR",
        "table": "subscriptions",
        "alias": "s",
        "sql_expr": "ROUND(SUM(s.arr), 2)",
        "required_filter": "s.status IN ('active', 'expansion')",
        "format": "currency",
        "unit": "USD",
        "description": "Annual Recurring Revenue across active and expansion subscriptions (excludes churned).",
        "keywords": ["active arr", "arr", "annual recurring revenue", "recurring revenue"],
        "default_hierarchy": "plan",
    },
    "net_mrr": {
        "label": "Net MRR",
        "table": "subscriptions",
        "alias": "s",
        "sql_expr": "ROUND(SUM(s.mrr), 2)",
        "required_filter": "s.status IN ('active', 'expansion')",
        "format": "currency",
        "unit": "USD",
        "description": "Monthly Recurring Revenue across active and expansion subscriptions.",
        "keywords": ["net mrr", "mrr", "monthly recurring revenue"],
        "default_hierarchy": "plan",
    },
    "churn_rate_pct": {
        "label": "Subscription Churn %",
        "table": "subscriptions",
        "alias": "s",
        "sql_expr": "ROUND(100.0 * SUM(CASE WHEN s.status = 'churned' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)",
        "required_filter": "1 = 1",
        "format": "percent",
        "unit": "%",
        "description": "Percentage of subscription records with churned status.",
        "keywords": ["churn rate", "churn", "cancellation", "attrition"],
        "default_hierarchy": "plan",
    },
    "expansion_rate_pct": {
        "label": "Expansion Rate %",
        "table": "subscriptions",
        "alias": "s",
        "sql_expr": "ROUND(100.0 * SUM(CASE WHEN s.status = 'expansion' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2)",
        "required_filter": "1 = 1",
        "format": "percent",
        "unit": "%",
        "description": "Percentage of subscription records in expansion status.",
        "keywords": ["expansion rate", "expansion", "upsell", "upgrade rate"],
        "default_hierarchy": "segment",
    },
    "sla_compliance_pct": {
        "label": "Support SLA %",
        "table": "support_tickets",
        "alias": "t",
        "sql_expr": "ROUND(100.0 * AVG(CASE WHEN t.sla_met THEN 1.0 ELSE 0.0 END), 2)",
        "required_filter": "1 = 1",
        "format": "percent",
        "unit": "%",
        "description": "Percentage of support tickets resolved within SLA target.",
        "keywords": ["sla compliance", "sla", "service level", "support sla"],
        "default_hierarchy": "support",
    },
    "avg_resolution_hours": {
        "label": "Avg Resolution Hours",
        "table": "support_tickets",
        "alias": "t",
        "sql_expr": "ROUND(AVG(t.resolution_hours), 2)",
        "required_filter": "1 = 1",
        "format": "hours",
        "unit": "hrs",
        "description": "Mean time to resolve support tickets in hours.",
        "keywords": ["resolution hours", "resolution time", "mttr", "ticket time", "support speed"],
        "default_hierarchy": "support",
    },
}

DRILL_HIERARCHIES: dict[str, list[dict[str, Any]]] = {
    "geo": [
        {"dim": "region", "label": "Region", "col": "c.region", "cardinality": 4, "chart": "bar"},
        {"dim": "country", "label": "Country", "col": "c.country", "cardinality": 12, "chart": "bar"},
        {"dim": "account_name", "label": "Account", "col": "c.account_name", "cardinality": 100, "chart": "table"},
    ],
    "product": [
        {"dim": "category", "label": "Product Category", "col": "p.category", "cardinality": 4, "chart": "bar"},
        {"dim": "sub_category", "label": "Sub-Category", "col": "p.sub_category", "cardinality": 12, "chart": "bar"},
        {"dim": "product_name", "label": "Product", "col": "p.product_name", "cardinality": 40, "chart": "table"},
    ],
    "segment": [
        {"dim": "segment", "label": "Customer Segment", "col": "c.segment", "cardinality": 3, "chart": "bar"},
        {"dim": "industry", "label": "Industry", "col": "c.industry", "cardinality": 8, "chart": "bar"},
        {"dim": "account_name", "label": "Account", "col": "c.account_name", "cardinality": 100, "chart": "table"},
    ],
    "plan": [
        {"dim": "plan_tier", "label": "Plan Tier", "col": "s.plan_tier", "cardinality": 3, "chart": "bar"},
        {"dim": "region", "label": "Region", "col": "c.region", "cardinality": 4, "chart": "bar"},
        {"dim": "account_name", "label": "Account", "col": "c.account_name", "cardinality": 100, "chart": "table"},
    ],
    "support": [
        {"dim": "priority", "label": "Ticket Priority", "col": "t.priority", "cardinality": 3, "chart": "bar"},
        {"dim": "ticket_category", "label": "Issue Category", "col": "t.category", "cardinality": 5, "chart": "bar"},
        {"dim": "account_name", "label": "Account", "col": "c.account_name", "cardinality": 100, "chart": "table"},
    ],
}

DIMENSION_COLUMNS: dict[str, dict[str, Any]] = {
    "region": {"col": "c.region", "kind": "categorical", "max_card": 4, "needs_customers": True},
    "country": {"col": "c.country", "kind": "categorical", "max_card": 12, "needs_customers": True},
    "segment": {"col": "c.segment", "kind": "categorical", "max_card": 3, "needs_customers": True},
    "industry": {"col": "c.industry", "kind": "categorical", "max_card": 8, "needs_customers": True},
    "account_name": {"col": "c.account_name", "kind": "high_card", "max_card": 5000, "needs_customers": True},
    "category": {"col": "p.category", "kind": "categorical", "max_card": 4, "needs_products": True},
    "sub_category": {"col": "p.sub_category", "kind": "categorical", "max_card": 12, "needs_products": True},
    "product_name": {"col": "p.product_name", "kind": "high_card", "max_card": 40, "needs_products": True},
    "plan_tier": {"col": "s.plan_tier", "kind": "categorical", "max_card": 3, "table_only": "subscriptions"},
    "priority": {"col": "t.priority", "kind": "categorical", "max_card": 3, "table_only": "support_tickets"},
    "ticket_category": {"col": "t.category", "kind": "categorical", "max_card": 5, "table_only": "support_tickets"},
    "month": {"col": "__MONTH__", "kind": "temporal", "max_card": 24},
}

TIME_COL_BY_TABLE = {
    "orders": "o.order_month",
    "subscriptions": "s.month",
    "support_tickets": "t.ticket_month",
}

# ---------------------------------------------------------------------------
# 2. 100,000-Row DuckDB Analytics Warehouse Generator (Crestline Commerce)
# ---------------------------------------------------------------------------

REGIONS = {
    "North America": ["United States", "Canada", "Mexico"],
    "EMEA": ["United Kingdom", "Germany", "France"],
    "APAC": ["Japan", "Singapore", "Australia"],
    "LATAM": ["Brazil", "Chile", "Colombia"],
}
SEGMENTS = ["Enterprise", "Mid-Market", "SMB"]
INDUSTRIES = ["FinTech", "Healthcare", "Retail", "Logistics", "Manufacturing", "Media", "Energy", "Telecom"]
CATEGORIES = {
    "Analytics": ["BI Studio", "Query Engine", "Semantic Hub"],
    "Security": ["Access Guard", "Audit Vault", "Masking Proxy"],
    "DataOps": ["Pipeline Sync", "Schema Watch", "Quality Gate"],
    "AI_Copilot": ["Agent Runner", "Prompt Router", "Eval Bench"],
}
PLAN_TIERS = ["Starter", "Pro", "Enterprise"]
TICKET_PRIORITIES = ["P1", "P2", "P3"]
TICKET_CATEGORIES = ["Query Latency", "Billing", "SSO Auth", "Connector Sync", "Dashboard Export"]


def build_warehouse(db_path: Path = WAREHOUSE_PATH, seed: int = 42) -> dict[str, int]:
    """Build exact 100,000-row Crestline Commerce DuckDB warehouse."""
    if db_path.exists():
        db_path.unlink()
    rng = random.Random(seed)
    con = duckdb.connect(str(db_path))

    con.execute("""
        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY,
            account_name VARCHAR,
            segment VARCHAR,
            region VARCHAR,
            country VARCHAR,
            industry VARCHAR,
            signup_date DATE
        );
        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            product_name VARCHAR,
            category VARCHAR,
            sub_category VARCHAR,
            unit_price DOUBLE,
            unit_cost DOUBLE
        );
        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            product_id INTEGER,
            order_date DATE,
            order_month VARCHAR,
            quantity INTEGER,
            gross_amount DOUBLE,
            discount_amount DOUBLE,
            net_revenue DOUBLE,
            cogs DOUBLE,
            status VARCHAR
        );
        CREATE TABLE subscriptions (
            sub_id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            plan_tier VARCHAR,
            mrr DOUBLE,
            arr DOUBLE,
            start_date DATE,
            month VARCHAR,
            status VARCHAR
        );
        CREATE TABLE support_tickets (
            ticket_id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            product_id INTEGER,
            created_date DATE,
            ticket_month VARCHAR,
            priority VARCHAR,
            category VARCHAR,
            resolution_hours DOUBLE,
            sla_met BOOLEAN,
            csat_score DOUBLE
        );
    """)

    # 4,960 customers
    prefixes = ["Apex", "Vertex", "BluePeak", "Summit", "ClearPath", "Bridge", "Nova", "Core", "Prime", "Atlas",
                "Vector", "Pulse", "Orbit", "Lumina", "Beacon", "Stratos", "Nexa", "Vantage", "Cedar", "Granite"]
    suffixes = ["Labs", "Systems", "Corp", "Holdings", "Digital", "Group", "Cloud", "Technologies", "Partners", "Works"]
    region_names = list(REGIONS.keys())
    region_weights = [0.42, 0.28, 0.20, 0.10]
    seg_weights = [0.22, 0.38, 0.40]

    customers = []
    base_signup = date(2023, 1, 1)
    for cid in range(1, 4961):
        reg = rng.choices(region_names, weights=region_weights, k=1)[0]
        ctry = rng.choice(REGIONS[reg])
        seg = rng.choices(SEGMENTS, weights=seg_weights, k=1)[0]
        ind = rng.choice(INDUSTRIES)
        acct = f"{prefixes[cid % len(prefixes)]} {suffixes[(cid // len(prefixes)) % len(suffixes)]} {cid:04d}"
        sdate = base_signup + timedelta(days=rng.randint(0, 1050))
        customers.append((cid, acct, seg, reg, ctry, ind, sdate))
    con.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", customers)

    # 40 products (10 per category)
    products = []
    pid = 1
    cat_price = {"Analytics": 1800.0, "Security": 2400.0, "DataOps": 1500.0, "AI_Copilot": 3100.0}
    cat_margin = {"Analytics": 0.76, "Security": 0.81, "DataOps": 0.71, "AI_Copilot": 0.67}
    for cat, subs in CATEGORIES.items():
        for i in range(10):
            sub = subs[i % len(subs)]
            price = round(cat_price[cat] * rng.uniform(0.75, 1.45), 2)
            cost = round(price * (1.0 - cat_margin[cat] * rng.uniform(0.92, 1.06)), 2)
            pname = f"Crestline {sub} v{1 + (i % 4)}.{i}"
            products.append((pid, pname, cat, sub, price, cost))
            pid += 1
    con.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)", products)
    prod_lookup = {p[0]: p for p in products}
    cust_seg = {c[0]: c[2] for c in customers}

    # 55,000 orders across 2026-01 .. 2026-12
    orders = []
    months_2026 = [f"2026-{m:02d}" for m in range(1, 13)]
    month_weights = [0.068, 0.071, 0.078, 0.076, 0.080, 0.085, 0.082, 0.084, 0.090, 0.092, 0.095, 0.099]
    for oid in range(1, 55001):
        cid = rng.randint(1, 4960)
        p_id = rng.randint(1, 40)
        m_str = rng.choices(months_2026, weights=month_weights, k=1)[0]
        yr, mo = int(m_str[:4]), int(m_str[5:7])
        odate = date(yr, mo, rng.randint(1, 28))
        seg = cust_seg[cid]
        qty = rng.randint(3, 12) if seg == "Enterprise" else (rng.randint(2, 6) if seg == "Mid-Market" else rng.randint(1, 3))
        unit_p, unit_c = prod_lookup[p_id][4], prod_lookup[p_id][5]
        gross = round(qty * unit_p, 2)
        disc_pct = rng.uniform(0.08, 0.22) if seg == "Enterprise" else (rng.uniform(0.04, 0.14) if seg == "Mid-Market" else rng.uniform(0.0, 0.08))
        disc = round(gross * disc_pct, 2)
        net = round(gross - disc, 2)
        cogs = round(qty * unit_c, 2)
        # EMEA & AI_Copilot have slightly higher refund rate for realistic executive insights
        r_prob = 0.075 if prod_lookup[p_id][2] == "AI_Copilot" else 0.045
        roll = rng.random()
        status = "refunded" if roll < r_prob else ("pending" if roll < r_prob + 0.035 else "completed")
        orders.append((oid, cid, p_id, odate, m_str, qty, gross, disc, net, cogs, status))
    con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", orders)

    # 20,000 subscriptions across 2026-01 .. 2026-12
    subs_rows = []
    tier_mrr = {"Starter": 450.0, "Pro": 1850.0, "Enterprise": 7200.0}
    for sid in range(1, 20001):
        cid = rng.randint(1, 4960)
        seg = cust_seg[cid]
        tier = "Enterprise" if seg == "Enterprise" else ("Pro" if seg == "Mid-Market" else rng.choices(["Starter", "Pro"], weights=[0.75, 0.25], k=1)[0])
        m_str = rng.choices(months_2026, weights=month_weights, k=1)[0]
        yr, mo = int(m_str[:4]), int(m_str[5:7])
        sdate = date(yr, mo, rng.randint(1, 28))
        mrr = round(tier_mrr[tier] * rng.uniform(0.85, 1.35), 2)
        arr = round(mrr * 12.0, 2)
        c_prob = 0.085 if tier == "Starter" else (0.052 if tier == "Pro" else 0.028)
        e_prob = 0.16 if tier == "Enterprise" else (0.12 if tier == "Pro" else 0.06)
        roll = rng.random()
        status = "churned" if roll < c_prob else ("expansion" if roll < c_prob + e_prob else "active")
        subs_rows.append((sid, cid, tier, mrr, arr, sdate, m_str, status))
    con.executemany("INSERT INTO subscriptions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", subs_rows)

    # 20,000 support tickets across 2026-01 .. 2026-12
    tickets = []
    prio_weights = [0.15, 0.35, 0.50]
    sla_target = {"P1": 4.0, "P2": 12.0, "P3": 36.0}
    for tid in range(1, 20001):
        cid = rng.randint(1, 4960)
        p_id = rng.randint(1, 40)
        m_str = rng.choices(months_2026, weights=month_weights, k=1)[0]
        yr, mo = int(m_str[:4]), int(m_str[5:7])
        cdate = date(yr, mo, rng.randint(1, 28))
        prio = rng.choices(TICKET_PRIORITIES, weights=prio_weights, k=1)[0]
        tcat = rng.choice(TICKET_CATEGORIES)
        base_hr = {"P1": 3.1, "P2": 9.4, "P3": 24.0}[prio]
        if tcat == "Query Latency":
            base_hr *= 1.28
        res_hr = round(max(0.4, rng.gauss(base_hr, base_hr * 0.35)), 2)
        sla_met = res_hr <= sla_target[prio]
        csat = round(min(5.0, max(1.0, (4.6 if sla_met else 3.1) + rng.uniform(-0.5, 0.4))), 2)
        tickets.append((tid, cid, p_id, cdate, m_str, prio, tcat, res_hr, sla_met, csat))
    con.executemany("INSERT INTO support_tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", tickets)

    counts = get_warehouse_counts(con)
    con.close()
    return counts


def ingest_refresh_month(db_path: Path = WAREHOUSE_PATH, seed: int = 2027) -> dict[str, int]:
    """Ingest fresh month 2027-01 (+10,000 rows: 5,500 orders + 2,500 subs + 2,000 tickets)."""
    rng = random.Random(seed)
    con = duckdb.connect(str(db_path))
    existing = con.execute("SELECT COUNT(*) FROM orders WHERE order_month = '2027-01'").fetchone()[0]
    if existing > 0:
        counts = get_warehouse_counts(con)
        con.close()
        return counts

    products = con.execute("SELECT product_id, product_name, category, sub_category, unit_price, unit_cost FROM products").fetchall()
    prod_lookup = {p[0]: p for p in products}
    cust_seg = dict(con.execute("SELECT customer_id, segment FROM customers").fetchall())

    # +5,500 orders
    max_oid = con.execute("SELECT MAX(order_id) FROM orders").fetchone()[0]
    orders = []
    for i in range(1, 5501):
        oid = max_oid + i
        cid = rng.randint(1, 4960)
        p_id = rng.randint(1, 40)
        odate = date(2027, 1, rng.randint(1, 28))
        seg = cust_seg[cid]
        qty = rng.randint(3, 13) if seg == "Enterprise" else (rng.randint(2, 6) if seg == "Mid-Market" else rng.randint(1, 3))
        unit_p, unit_c = prod_lookup[p_id][4], prod_lookup[p_id][5]
        gross = round(qty * unit_p * 1.04, 2)
        disc_pct = rng.uniform(0.07, 0.20) if seg == "Enterprise" else rng.uniform(0.02, 0.12)
        disc = round(gross * disc_pct, 2)
        net = round(gross - disc, 2)
        cogs = round(qty * unit_c, 2)
        roll = rng.random()
        status = "refunded" if roll < 0.05 else ("pending" if roll < 0.08 else "completed")
        orders.append((oid, cid, p_id, odate, "2027-01", qty, gross, disc, net, cogs, status))
    con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", orders)

    # +2,500 subscriptions
    max_sid = con.execute("SELECT MAX(sub_id) FROM subscriptions").fetchone()[0]
    tier_mrr = {"Starter": 465.0, "Pro": 1920.0, "Enterprise": 7500.0}
    subs_rows = []
    for i in range(1, 2501):
        sid = max_sid + i
        cid = rng.randint(1, 4960)
        seg = cust_seg[cid]
        tier = "Enterprise" if seg == "Enterprise" else ("Pro" if seg == "Mid-Market" else "Starter")
        sdate = date(2027, 1, rng.randint(1, 28))
        mrr = round(tier_mrr[tier] * rng.uniform(0.88, 1.32), 2)
        arr = round(mrr * 12.0, 2)
        roll = rng.random()
        status = "churned" if roll < 0.05 else ("expansion" if roll < 0.18 else "active")
        subs_rows.append((sid, cid, tier, mrr, arr, sdate, "2027-01", status))
    con.executemany("INSERT INTO subscriptions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", subs_rows)

    # +2,000 support tickets
    max_tid = con.execute("SELECT MAX(ticket_id) FROM support_tickets").fetchone()[0]
    sla_target = {"P1": 4.0, "P2": 12.0, "P3": 36.0}
    tickets = []
    for i in range(1, 2001):
        tid = max_tid + i
        cid = rng.randint(1, 4960)
        p_id = rng.randint(1, 40)
        cdate = date(2027, 1, rng.randint(1, 28))
        prio = rng.choices(TICKET_PRIORITIES, weights=[0.14, 0.36, 0.50], k=1)[0]
        tcat = rng.choice(TICKET_CATEGORIES)
        base_hr = {"P1": 2.9, "P2": 8.9, "P3": 22.5}[prio]
        res_hr = round(max(0.4, rng.gauss(base_hr, base_hr * 0.32)), 2)
        sla_met = res_hr <= sla_target[prio]
        csat = round(min(5.0, max(1.0, (4.7 if sla_met else 3.2) + rng.uniform(-0.4, 0.3))), 2)
        tickets.append((tid, cid, p_id, cdate, "2027-01", prio, tcat, res_hr, sla_met, csat))
    con.executemany("INSERT INTO support_tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", tickets)

    counts = get_warehouse_counts(con)
    con.close()
    return counts


def get_warehouse_counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    tables = ["customers", "products", "orders", "subscriptions", "support_tickets"]
    counts = {t: int(con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}
    counts["total_rows"] = sum(counts.values())
    return counts


# ---------------------------------------------------------------------------
# 3. Declarative Dashboard Spec Compiler + Formal Chart-Grammar Validator
# ---------------------------------------------------------------------------

def _detect_metrics(question: str) -> list[str]:
    q = question.lower()
    matched: list[tuple[int, str]] = []
    for m_id, m in SEMANTIC_METRICS.items():
        best_pos = None
        for kw in m["keywords"]:
            idx = q.find(kw)
            if idx != -1 and (best_pos is None or idx < best_pos):
                best_pos = idx
        if best_pos is not None:
            matched.append((best_pos, m_id))
    matched.sort(key=lambda x: x[0])
    ids = [m_id for _, m_id in matched]
    if not ids:
        ids = ["net_revenue", "gross_margin_pct", "active_arr"]
    return ids[:3]


def _detect_hierarchy(question: str, primary_metric: str) -> str:
    q = question.lower()
    table = SEMANTIC_METRICS[primary_metric]["table"]
    if any(k in q for k in ["region", "country", "geo", "territory", "north america", "emea", "apac", "latam"]):
        return "geo"
    if table in ("orders", "support_tickets") and any(k in q for k in ["product", "category", "sub-category", "sku", "analytics", "security", "dataops", "copilot"]):
        return "product"
    if any(k in q for k in ["segment", "industry", "enterprise", "mid-market", "smb"]):
        return "segment"
    if table == "subscriptions" and any(k in q for k in ["plan", "tier", "starter", "pro"]):
        return "plan"
    if table == "support_tickets" and any(k in q for k in ["priority", "p1", "p2", "p3", "issue", "ticket"]):
        return "support"
    return SEMANTIC_METRICS[primary_metric]["default_hierarchy"]


def _detect_default_filters(question: str, primary_table: str) -> dict[str, str]:
    q = question.lower()
    filters: dict[str, str] = {}
    for reg in REGIONS:
        if reg.lower() in q:
            filters["region"] = reg
            break
    for seg in SEGMENTS:
        if seg.lower() in q:
            filters["segment"] = seg
            break
    if primary_table in ("orders", "support_tickets"):
        for cat in CATEGORIES:
            if cat.lower().replace("_", " ") in q or cat.lower() in q:
                filters["category"] = cat
                break
    if primary_table == "subscriptions":
        for tier in PLAN_TIERS:
            if f"{tier.lower()} tier" in q or f"{tier.lower()} plan" in q:
                filters["plan_tier"] = tier
                break
    if primary_table == "support_tickets":
        for prio in TICKET_PRIORITIES:
            if re.search(rf"\b{prio.lower()}\b", q):
                filters["priority"] = prio
                break
    return filters


def compile_dashboard_spec(question: str, owner_role: str = "VP Analytics") -> dict[str, Any]:
    """Compile a natural-language business question into a validated Declarative Dashboard Spec (JSON)."""
    metrics = _detect_metrics(question)
    primary = metrics[0]
    primary_meta = SEMANTIC_METRICS[primary]
    hierarchy_key = _detect_hierarchy(question, primary)
    hierarchy_levels = DRILL_HIERARCHIES[hierarchy_key]
    default_filters = _detect_default_filters(question, primary_meta["table"])

    # Choose secondary KPI cards from same domain or executive triad
    kpi_metrics = list(metrics)
    domain_defaults = {
        "orders": ["net_revenue", "gross_margin_pct", "order_count", "avg_order_value"],
        "subscriptions": ["active_arr", "net_mrr", "churn_rate_pct", "expansion_rate_pct"],
        "support_tickets": ["sla_compliance_pct", "avg_resolution_hours", "net_revenue"],
    }
    for dm in domain_defaults[primary_meta["table"]]:
        if dm not in kpi_metrics and len(kpi_metrics) < 3:
            kpi_metrics.append(dm)

    slug_base = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")[:48]
    title = f"{primary_meta['label']} by {hierarchy_levels[0]['label']} & Monthly Trend"
    if default_filters:
        flt_txt = ", ".join(f"{k}={v}" for k, v in default_filters.items())
        title = f"{primary_meta['label']} ({flt_txt})"

    spec: dict[str, Any] = {
        "spec_version": "agentic-bi/v1",
        "slug": slug_base,
        "title": title,
        "question": question,
        "owner_role": owner_role,
        "semantic_layer_version": "crestline-metrics-1.0",
        "primary_metric": primary,
        "drill_hierarchy": hierarchy_key,
        "drill_levels": [lvl["dim"] for lvl in hierarchy_levels],
        "default_filters": default_filters,
        "panels": [
            {
                "panel_id": "kpi_strip",
                "title": "Executive KPI Summary",
                "chart_type": "kpi_card",
                "metrics": kpi_metrics,
                "dimension": None,
                "zero_baseline": True,
                "interactive_drill": False,
            },
            {
                "panel_id": "trend_line",
                "title": f"{primary_meta['label']} Monthly Trend",
                "chart_type": "line",
                "metrics": [primary],
                "dimension": "month",
                "x_type": "temporal",
                "y_type": "quantitative",
                "zero_baseline": False,
                "interactive_drill": False,
            },
            {
                "panel_id": "breakdown_drill",
                "title": f"{primary_meta['label']} Breakdown (Click to Drill Down)",
                "chart_type": hierarchy_levels[0]["chart"],
                "metrics": [primary],
                "dimension": hierarchy_levels[0]["dim"],
                "x_type": "categorical",
                "y_type": "quantitative",
                "zero_baseline": True,
                "interactive_drill": True,
                "drill_hierarchy": hierarchy_key,
            },
        ],
    }

    errors = validate_dashboard_spec(spec)
    if errors:
        raise ValueError(f"Compiled spec failed chart-grammar validation: {errors}")
    return spec


def validate_dashboard_spec(spec: dict[str, Any]) -> list[str]:
    """Formal Chart-Grammar & Semantic Validator."""
    errors: list[str] = []
    if not spec.get("panels"):
        errors.append("Spec has no panels.")
        return errors

    h_key = spec.get("drill_hierarchy")
    if h_key not in DRILL_HIERARCHIES:
        errors.append(f"Unknown drill hierarchy: {h_key}")

    for panel in spec["panels"]:
        ctype = panel.get("chart_type")
        dim = panel.get("dimension")
        metrics = panel.get("metrics", [])

        if not metrics:
            errors.append(f"Panel {panel.get('panel_id')} missing metrics.")
        for m in metrics:
            if m not in SEMANTIC_METRICS:
                errors.append(f"Ungoverned metric: {m}")

        if ctype == "kpi_card":
            if dim is not None:
                errors.append("kpi_card must not specify a dimension.")
        elif ctype == "line":
            if dim != "month":
                errors.append(f"Line chart requires temporal dimension 'month', got '{dim}'.")
        elif ctype in ("bar", "stacked_bar"):
            if dim not in DIMENSION_COLUMNS:
                errors.append(f"Unknown bar dimension: {dim}")
            else:
                dmeta = DIMENSION_COLUMNS[dim]
                if dmeta["kind"] == "high_card" or dmeta["max_card"] > 12:
                    errors.append(f"Bar chart dimension '{dim}' exceeds max cardinality 12.")
                if not panel.get("zero_baseline", False):
                    errors.append(f"Bar chart '{panel.get('panel_id')}' must enforce zero_baseline=True.")
        elif ctype == "table":
            if dim not in DIMENSION_COLUMNS:
                errors.append(f"Unknown table dimension: {dim}")
        else:
            errors.append(f"Unsupported chart_type: {ctype}")

        # Verify dimension compatibility with metric's base table
        if dim and dim in DIMENSION_COLUMNS and metrics and metrics[0] in SEMANTIC_METRICS:
            base_table = SEMANTIC_METRICS[metrics[0]]["table"]
            dmeta = DIMENSION_COLUMNS[dim]
            if dmeta.get("table_only") and dmeta["table_only"] != base_table:
                errors.append(f"Dimension '{dim}' incompatible with metric table '{base_table}'.")
            if dmeta.get("needs_products") and base_table == "subscriptions":
                errors.append(f"Product dimension '{dim}' cannot join to subscriptions.")

    return errors


# ---------------------------------------------------------------------------
# 4. Parameterized DuckDB SQL Execution + Live Click-Through Drill-Downs
# ---------------------------------------------------------------------------

def _build_query(
    metric_id: str,
    dimension: str | None,
    filters: dict[str, str],
    limit: int = 15,
) -> tuple[str, list[Any]]:
    m = SEMANTIC_METRICS[metric_id]
    table = m["table"]
    alias = m["alias"]

    joins: list[str] = []
    need_cust = False
    need_prod = False

    dims_used = set(filters.keys())
    if dimension:
        dims_used.add(dimension)

    for d in dims_used:
        if d in DIMENSION_COLUMNS:
            if DIMENSION_COLUMNS[d].get("needs_customers"):
                need_cust = True
            if DIMENSION_COLUMNS[d].get("needs_products"):
                need_prod = True

    if need_cust:
        joins.append(f"JOIN customers c ON {alias}.customer_id = c.customer_id")
    if need_prod and table in ("orders", "support_tickets"):
        joins.append(f"JOIN products p ON {alias}.product_id = p.product_id")

    where_clauses = [m["required_filter"]]
    params: list[Any] = []
    for fdim, fval in sorted(filters.items()):
        if fdim not in DIMENSION_COLUMNS:
            continue
        dmeta = DIMENSION_COLUMNS[fdim]
        if dmeta.get("table_only") and dmeta["table_only"] != table:
            continue
        if dmeta.get("needs_products") and table == "subscriptions":
            continue
        col = TIME_COL_BY_TABLE[table] if fdim == "month" else dmeta["col"]
        where_clauses.append(f"{col} = ?")
        params.append(fval)

    join_sql = " ".join(joins)
    where_sql = " AND ".join(where_clauses)

    if dimension is None:
        sql = f"SELECT {m['sql_expr']} AS value FROM {table} {alias} {join_sql} WHERE {where_sql}"
        return sql, params

    dim_col = TIME_COL_BY_TABLE[table] if dimension == "month" else DIMENSION_COLUMNS[dimension]["col"]
    order_sql = "ORDER BY dim ASC" if dimension == "month" else "ORDER BY value DESC"
    sql = (
        f"SELECT {dim_col} AS dim, {m['sql_expr']} AS value "
        f"FROM {table} {alias} {join_sql} "
        f"WHERE {where_sql} "
        f"GROUP BY {dim_col} {order_sql} LIMIT {int(limit)}"
    )
    return sql, params


def execute_dashboard_spec(
    spec: dict[str, Any],
    drill_filters: dict[str, str] | None = None,
    db_path: Path = WAREHOUSE_PATH,
) -> dict[str, Any]:
    """Execute a Declarative Dashboard Spec against DuckDB with live drill-down resolution."""
    t0 = time.perf_counter()
    merged_filters = dict(spec.get("default_filters", {}))
    if drill_filters:
        merged_filters.update({k: v for k, v in drill_filters.items() if v})

    h_key = spec["drill_hierarchy"]
    levels = DRILL_HIERARCHIES[h_key]

    # Determine active drill level based on applied drill_filters
    active_level_idx = 0
    breadcrumbs: list[dict[str, str]] = [{"level": "All", "dim": "", "value": ""}]
    for idx, lvl in enumerate(levels[:-1]):
        dim_name = lvl["dim"]
        if dim_name in merged_filters:
            breadcrumbs.append({"level": lvl["label"], "dim": dim_name, "value": merged_filters[dim_name]})
            active_level_idx = idx + 1
        else:
            break
    active_level = levels[active_level_idx]

    con = duckdb.connect(str(db_path), read_only=True)
    panel_outputs: list[dict[str, Any]] = []
    executed_sql: list[str] = []

    for panel in spec["panels"]:
        pid = panel["panel_id"]
        if panel["chart_type"] == "kpi_card":
            kpis = []
            for m_id in panel["metrics"]:
                sql, params = _build_query(m_id, None, merged_filters)
                val = con.execute(sql, params).fetchone()[0]
                executed_sql.append(sql)
                kpis.append({
                    "metric_id": m_id,
                    "label": SEMANTIC_METRICS[m_id]["label"],
                    "format": SEMANTIC_METRICS[m_id]["format"],
                    "value": 0.0 if val is None else float(val),
                })
            panel_outputs.append({
                "panel_id": pid,
                "title": panel["title"],
                "chart_type": "kpi_card",
                "kpis": kpis,
            })
        elif panel.get("interactive_drill"):
            m_id = panel["metrics"][0]
            dim_name = active_level["dim"]
            chart_type = active_level["chart"]
            sql, params = _build_query(m_id, dim_name, merged_filters, limit=12)
            rows = con.execute(sql, params).fetchall()
            executed_sql.append(sql)
            can_drill = active_level_idx < len(levels) - 1
            panel_outputs.append({
                "panel_id": pid,
                "title": f"{SEMANTIC_METRICS[m_id]['label']} by {active_level['label']}",
                "chart_type": chart_type,
                "metric_id": m_id,
                "format": SEMANTIC_METRICS[m_id]["format"],
                "dimension": dim_name,
                "dimension_label": active_level["label"],
                "can_drill": can_drill,
                "next_level_label": levels[active_level_idx + 1]["label"] if can_drill else None,
                "rows": [{"dim": str(r[0]), "value": 0.0 if r[1] is None else float(r[1])} for r in rows],
            })
        else:
            m_id = panel["metrics"][0]
            dim_name = panel["dimension"]
            sql, params = _build_query(m_id, dim_name, merged_filters, limit=24)
            rows = con.execute(sql, params).fetchall()
            executed_sql.append(sql)
            panel_outputs.append({
                "panel_id": pid,
                "title": panel["title"],
                "chart_type": panel["chart_type"],
                "metric_id": m_id,
                "format": SEMANTIC_METRICS[m_id]["format"],
                "dimension": dim_name,
                "rows": [{"dim": str(r[0]), "value": 0.0 if r[1] is None else float(r[1])} for r in rows],
            })

    wh_counts = get_warehouse_counts(con)
    con.close()
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "title": spec["title"],
        "slug": spec["slug"],
        "question": spec["question"],
        "drill_hierarchy": h_key,
        "active_filters": merged_filters,
        "breadcrumbs": breadcrumbs,
        "active_level": active_level["label"],
        "panels": panel_outputs,
        "executed_sql": executed_sql,
        "warehouse_rows": wh_counts["total_rows"],
        "latency_ms": latency_ms,
    }


# ---------------------------------------------------------------------------
# 5. Persistent Dashboard Registry & Version History (SQLite)
# ---------------------------------------------------------------------------

class DashboardRegistry:
    def __init__(self, db_path: Path = REGISTRY_PATH) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path))
        con.row_factory = sqlite3.Row
        return con

    def _init_db(self) -> None:
        con = self._connect()
        con.executescript("""
            CREATE TABLE IF NOT EXISTS dashboards (
                dashboard_id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                owner_role TEXT NOT NULL,
                current_version INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS dashboard_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dashboard_id INTEGER NOT NULL,
                version INTEGER NOT NULL,
                spec_json TEXT NOT NULL,
                spec_sha256 TEXT NOT NULL,
                change_note TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(dashboard_id, version),
                FOREIGN KEY(dashboard_id) REFERENCES dashboards(dashboard_id)
            );
            CREATE TABLE IF NOT EXISTS execution_log (
                exec_id INTEGER PRIMARY KEY AUTOINCREMENT,
                dashboard_id INTEGER NOT NULL,
                version INTEGER NOT NULL,
                drill_path TEXT NOT NULL,
                warehouse_rows INTEGER NOT NULL,
                latency_ms REAL NOT NULL,
                executed_at TEXT NOT NULL
            );
        """)
        con.commit()
        con.close()

    def reset(self) -> None:
        if self.db_path.exists():
            self.db_path.unlink()
        self._init_db()

    def save_dashboard(self, spec: dict[str, Any], change_note: str = "Initial v1 spec") -> dict[str, Any]:
        errors = validate_dashboard_spec(spec)
        if errors:
            raise ValueError(f"Cannot persist invalid spec: {errors}")

        now = datetime.now().isoformat(timespec="seconds")
        canonical = json.dumps(spec, sort_keys=True)
        sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

        con = self._connect()
        row = con.execute("SELECT dashboard_id, current_version FROM dashboards WHERE slug = ?", (spec["slug"],)).fetchone()
        if row is None:
            cur = con.execute(
                "INSERT INTO dashboards (slug, title, owner_role, current_version, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?)",
                (spec["slug"], spec["title"], spec.get("owner_role", "VP Analytics"), now, now),
            )
            did = cur.lastrowid
            ver = 1
        else:
            did = int(row["dashboard_id"])
            ver = int(row["current_version"]) + 1
            con.execute(
                "UPDATE dashboards SET title = ?, current_version = ?, updated_at = ? WHERE dashboard_id = ?",
                (spec["title"], ver, now, did),
            )

        con.execute(
            "INSERT INTO dashboard_versions (dashboard_id, version, spec_json, spec_sha256, change_note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (did, ver, canonical, sha, change_note, now),
        )
        con.commit()
        con.close()
        return {"dashboard_id": did, "slug": spec["slug"], "version": ver, "spec_sha256": sha}

    def list_dashboards(self) -> list[dict[str, Any]]:
        con = self._connect()
        rows = con.execute(
            "SELECT dashboard_id, slug, title, owner_role, current_version, created_at, updated_at FROM dashboards ORDER BY dashboard_id ASC"
        ).fetchall()
        con.close()
        return [dict(r) for r in rows]

    def get_dashboard(self, slug: str, version: int | None = None) -> dict[str, Any] | None:
        con = self._connect()
        drow = con.execute("SELECT * FROM dashboards WHERE slug = ?", (slug,)).fetchone()
        if not drow:
            con.close()
            return None
        target_v = version or int(drow["current_version"])
        vrow = con.execute(
            "SELECT version, spec_json, spec_sha256, change_note, created_at FROM dashboard_versions WHERE dashboard_id = ? AND version = ?",
            (drow["dashboard_id"], target_v),
        ).fetchone()
        versions = con.execute(
            "SELECT version, spec_sha256, change_note, created_at FROM dashboard_versions WHERE dashboard_id = ? ORDER BY version DESC",
            (drow["dashboard_id"],),
        ).fetchall()
        con.close()
        if not vrow:
            return None
        return {
            "dashboard_id": int(drow["dashboard_id"]),
            "slug": drow["slug"],
            "title": drow["title"],
            "owner_role": drow["owner_role"],
            "current_version": int(drow["current_version"]),
            "loaded_version": int(vrow["version"]),
            "spec_sha256": vrow["spec_sha256"],
            "change_note": vrow["change_note"],
            "spec": json.loads(vrow["spec_json"]),
            "versions": [dict(v) for v in versions],
        }

    def log_execution(self, dashboard_id: int, version: int, drill_path: str, warehouse_rows: int, latency_ms: float) -> None:
        con = self._connect()
        con.execute(
            "INSERT INTO execution_log (dashboard_id, version, drill_path, warehouse_rows, latency_ms, executed_at) VALUES (?, ?, ?, ?, ?, ?)",
            (dashboard_id, version, drill_path, warehouse_rows, latency_ms, datetime.now().isoformat(timespec="seconds")),
        )
        con.commit()
        con.close()


if __name__ == "__main__":
    counts = build_warehouse()
    print("Built Crestline Commerce warehouse:", counts)
    spec = compile_dashboard_spec("Show net revenue and gross margin by region with monthly trend")
    reg = DashboardRegistry()
    reg.reset()
    saved = reg.save_dashboard(spec, "Initial executive dashboard")
    result = execute_dashboard_spec(spec)
    print("Compiled & executed:", saved["slug"], "v" + str(saved["version"]), "rows:", result["warehouse_rows"], "latency_ms:", result["latency_ms"])
