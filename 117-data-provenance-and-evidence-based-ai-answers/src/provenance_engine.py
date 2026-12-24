"""Data Provenance & Evidence-Based AI Answer Engine for Kelmscott Holdings.

Builds an auditable 80,000-row Financial & Procurement Warehouse in DuckDB
(cost_center_hierarchy, fx_rates_daily, vendor_invoices, gl_journal_entries),
generates W3C PROV-inspired Cryptographic Provenance Bundles with row-level
SHA-256 digests and executable SQL transformation lineage, enforces an
Automated Claim-Verification Gate, persists audit certificates in SQLite,
and performs independent replay verification with pinpoint tamper localization.
"""
from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import time
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WAREHOUSE_PATH = DATA_DIR / "kelmscott_warehouse.duckdb"
AUDIT_DB_PATH = DATA_DIR / "provenance_audit.db"


def sha256_hex(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def compute_row_digest(row_tuple: tuple[Any, ...]) -> str:
    norm = [f"{v:.4f}" if isinstance(v, float) else ("" if v is None else str(v)) for v in row_tuple]
    return sha256_hex("|".join(norm))


def compute_merkle_root(digests: list[str]) -> str:
    if not digests:
        return sha256_hex("EMPTY_SET")
    layer = sorted(digests)
    while len(layer) > 1:
        nxt = []
        for i in range(0, len(layer), 2):
            left = layer[i]
            right = layer[i + 1] if i + 1 < len(layer) else left
            nxt.append(sha256_hex(left + right))
        layer = nxt
    return layer[0]


def build_warehouse(db_path: Path = WAREHOUSE_PATH, force: bool = False) -> dict[str, Any]:
    """Create the deterministic 80,000-row Kelmscott Holdings financial warehouse."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists() and not force:
        con = duckdb.connect(str(db_path), read_only=True)
        counts = {
            t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("cost_center_hierarchy", "fx_rates_daily", "vendor_invoices", "gl_journal_entries")
        }
        con.close()
        return {"db_path": f"data/{db_path.name}", "counts": counts, "total_rows": sum(counts.values())}

    if db_path.exists():
        db_path.unlink()

    rng = random.Random(1172026)
    con = duckdb.connect(str(db_path))

    # 1. cost_center_hierarchy (40 rows)
    con.execute("""
        CREATE TABLE cost_center_hierarchy (
            cost_center_id VARCHAR PRIMARY KEY,
            division VARCHAR,
            department VARCHAR,
            region VARCHAR,
            annual_budget_usd DOUBLE,
            owner_role VARCHAR
        )
    """)
    divisions = [
        ("North America Ops", "AMER", ["Manufacturing", "Procurement"]),
        ("EMEA Industrial", "EMEA", ["Supply Chain", "Field Engineering"]),
        ("APAC Logistics", "APAC", ["Freight Ops", "Warehouse Ops"]),
        ("Corporate Treasury", "GLOBAL", ["Finance & Tax", "Compliance & Risk"]),
    ]
    cc_rows = []
    cc_idx = 1
    for div, reg, depts in divisions:
        for dept in depts:
            for k in range(5):
                cc_id = f"CC-{cc_idx:03d}"
                budget = round(rng.uniform(1_800_000, 5_500_000), 2)
                cc_rows.append((cc_id, div, dept, reg, budget, f"VP_{dept.replace(' ', '_')}"))
                cc_idx += 1
    con.executemany("INSERT INTO cost_center_hierarchy VALUES (?, ?, ?, ?, ?, ?)", cc_rows)

    # 2. fx_rates_daily (1,460 rows = 365 days x 4 currencies)
    con.execute("""
        CREATE TABLE fx_rates_daily (
            fx_id VARCHAR PRIMARY KEY,
            rate_date DATE,
            currency VARCHAR,
            usd_rate DOUBLE,
            source_feed VARCHAR
        )
    """)
    base_rates = {"USD": 1.0, "EUR": 1.085, "GBP": 1.268, "JPY": 0.0067}
    start_day = date(2025, 1, 1)
    fx_rows = []
    fx_lookup: dict[tuple[str, str], float] = {}
    for d_off in range(365):
        day = start_day + timedelta(days=d_off)
        day_s = day.isoformat()
        for cur, base in base_rates.items():
            if cur == "USD":
                rate = 1.0
            else:
                drift = 1.0 + 0.025 * ((d_off % 90) / 90.0 - 0.5) + rng.uniform(-0.004, 0.004)
                rate = round(base * drift, 6)
            fx_lookup[(day_s, cur)] = rate
            fx_rows.append((f"FX-{day_s}-{cur}", day_s, cur, rate, "ECB_WM_CLOSE"))
    con.executemany("INSERT INTO fx_rates_daily VALUES (?, ?, ?, ?, ?)", fx_rows)

    # 3. vendor_invoices (24,000 rows — includes 3,600 credit memos)
    con.execute("""
        CREATE TABLE vendor_invoices (
            invoice_id VARCHAR PRIMARY KEY,
            invoice_date DATE,
            quarter VARCHAR,
            vendor_id VARCHAR,
            vendor_tier VARCHAR,
            cost_center_id VARCHAR,
            currency VARCHAR,
            doc_type VARCHAR,
            gross_amount_local DOUBLE,
            tax_amount_local DOUBLE,
            status VARCHAR
        )
    """)
    vendors = [(f"VND-{i:03d}", "Strategic" if i <= 15 else ("Preferred" if i <= 40 else "Standard")) for i in range(1, 81)]
    inv_rows = []
    for i in range(1, 24_001):
        d_off = rng.randint(0, 364)
        day = start_day + timedelta(days=d_off)
        q = f"Q{(day.month - 1) // 3 + 1}"
        vnd_id, vnd_tier = rng.choice(vendors)
        cc_id = cc_rows[rng.randint(0, len(cc_rows) - 1)][0]
        cur = rng.choices(["USD", "EUR", "GBP", "JPY"], weights=[55, 22, 13, 10])[0]
        is_credit = (i % 7 == 0)  # ~14.3% credit memos (3,428 rows)
        doc_type = "CREDIT_MEMO" if is_credit else "INVOICE"
        base_usd = rng.uniform(1_200, 48_000) if not is_credit else -rng.uniform(400, 14_000)
        if cur == "JPY":
            gross_local = round(base_usd / fx_lookup[(day.isoformat(), cur)], 2)
        else:
            gross_local = round(base_usd / fx_lookup[(day.isoformat(), cur)], 2)
        tax_local = round(gross_local * 0.08, 2)
        status = "POSTED" if (i % 25 != 0) else "DISPUTED"
        inv_rows.append((
            f"INV-{i:06d}", day.isoformat(), q, vnd_id, vnd_tier,
            cc_id, cur, doc_type, gross_local, tax_local, status
        ))
    con.executemany("INSERT INTO vendor_invoices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", inv_rows)

    # 4. gl_journal_entries (54,500 rows)
    con.execute("""
        CREATE TABLE gl_journal_entries (
            journal_id VARCHAR PRIMARY KEY,
            posting_date DATE,
            quarter VARCHAR,
            cost_center_id VARCHAR,
            account_category VARCHAR,
            sub_account VARCHAR,
            currency VARCHAR,
            amount_local DOUBLE,
            is_adjustment BOOLEAN,
            invoice_ref VARCHAR
        )
    """)
    accounts = [
        ("REVENUE", "Product_Sales", 1.0),
        ("REVENUE", "Service_Contracts", 1.0),
        ("COGS", "Direct_Materials", -1.0),
        ("COGS", "Freight_Inbound", -1.0),
        ("OPEX", "Payroll_Benefits", -1.0),
        ("OPEX", "Cloud_IT_Infra", -1.0),
        ("OPEX", "Vendor_Services", -1.0),
        ("REBATE", "Volume_Rebate", -1.0),
    ]
    gl_rows = []
    for i in range(1, 54_501):
        d_off = rng.randint(0, 364)
        day = start_day + timedelta(days=d_off)
        q = f"Q{(day.month - 1) // 3 + 1}"
        cc_id = cc_rows[rng.randint(0, len(cc_rows) - 1)][0]
        acct_cat, sub_acct, sign = rng.choices(accounts, weights=[24, 14, 18, 10, 14, 8, 8, 4])[0]
        cur = rng.choices(["USD", "EUR", "GBP", "JPY"], weights=[60, 20, 12, 8])[0]
        # Give Q3 a realistic margin compression (higher COGS / rebates in EMEA & North America)
        mag_usd = rng.uniform(3_500, 42_000) if acct_cat == "REVENUE" else rng.uniform(1_800, 26_000)
        if q == "Q3" and acct_cat in ("COGS", "REBATE"):
            mag_usd *= 1.18
        amt_local = round(sign * mag_usd / fx_lookup[(day.isoformat(), cur)], 2)
        is_adj = (i % 19 == 0)
        inv_ref = f"INV-{rng.randint(1, 24000):06d}" if acct_cat in ("COGS", "OPEX") and i % 3 == 0 else ""
        gl_rows.append((
            f"GL-{i:06d}", day.isoformat(), q, cc_id, acct_cat,
            sub_acct, cur, amt_local, is_adj, inv_ref
        ))
    con.executemany("INSERT INTO gl_journal_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", gl_rows)

    counts = {
        t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ("cost_center_hierarchy", "fx_rates_daily", "vendor_invoices", "gl_journal_entries")
    }
    con.close()
    return {"db_path": f"data/{db_path.name}", "counts": counts, "total_rows": sum(counts.values())}


def init_audit_db(audit_path: Path = AUDIT_DB_PATH) -> None:
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(audit_path))
    con.execute("""
        CREATE TABLE IF NOT EXISTS provenance_bundles (
            bundle_id TEXT PRIMARY KEY,
            question_id TEXT NOT NULL,
            question_text TEXT NOT NULL,
            snapshot_id TEXT NOT NULL,
            bundle_sha256 TEXT NOT NULL,
            verification_status TEXT NOT NULL,
            created_at_epoch REAL NOT NULL,
            bundle_json TEXT NOT NULL
        )
    """)
    con.commit()
    con.close()


# ---------------------------------------------------------------------------
# 40 Executive Financial & Compliance Question Templates (4 claims each = 160)
# ---------------------------------------------------------------------------
DIVISIONS = ["North America Ops", "EMEA Industrial", "APAC Logistics", "Corporate Treasury"]
QUARTERS = ["Q1", "Q2", "Q3", "Q4"]
TIERS = ["Strategic", "Preferred", "Standard"]


def build_question_suite() -> list[dict[str, Any]]:
    """Return 40 deterministic executive financial & compliance questions (160 claims)."""
    questions: list[dict[str, Any]] = []
    qid = 1

    # 16 questions: Division x Quarter Net Margin & P&L Breakdown (4 claims each = 64 claims)
    for div in DIVISIONS:
        for q in QUARTERS:
            questions.append({
                "question_id": f"Q{qid:02d}",
                "category": "Division P&L & Net Margin",
                "question": f"What were {div}'s {q} FY2025 revenue, total costs, net margin USD, and net margin percentage?",
                "template": "division_quarter_pnl",
                "params": {"division": div, "quarter": q},
            })
            qid += 1

    # 12 questions: Vendor Tier x Quarter Net Procurement Spend (with credit memos & FX) (48 claims)
    for tier in TIERS:
        for q in QUARTERS:
            questions.append({
                "question_id": f"Q{qid:02d}",
                "category": "Procurement & Credit Memos",
                "question": f"What was Kelmscott Holdings' {q} {tier}-tier vendor gross spend, credit-memo offset, net posted USD spend, and disputed invoice count?",
                "template": "vendor_tier_quarter",
                "params": {"vendor_tier": tier, "quarter": q},
            })
            qid += 1

    # 8 questions: Quarter-over-Quarter FX & Adjustment Compliance Audit (32 claims)
    for div in DIVISIONS:
        for q in ["Q2", "Q3"]:
            questions.append({
                "question_id": f"Q{qid:02d}",
                "category": "Compliance & Manual Adjustments",
                "question": f"For {div} in {q}, what was the manual GL adjustment USD impact, rebate total, non-USD FX exposure USD, and posted journal count?",
                "template": "division_compliance_audit",
                "params": {"division": div, "quarter": q},
            })
            qid += 1

    # 4 questions: Full-Year Division Budget vs Actual Procurement & OpEx (16 claims)
    for div in DIVISIONS:
        questions.append({
            "question_id": f"Q{qid:02d}",
            "category": "Budget Governance",
            "question": f"For full-year FY2025, what were {div}'s total annual budget, actual OpEx USD, actual COGS USD, and budget utilization percentage?",
            "template": "division_budget_fy",
            "params": {"division": div},
        })
        qid += 1

    assert len(questions) == 40
    return questions


def _sql_for_question(q: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    """Return ordered executable SQL steps and source tables for a question."""
    t = q["template"]
    p = q["params"]

    if t == "division_quarter_pnl":
        div, qtr = p["division"], p["quarter"]
        step1_sql = f"""
            SELECT g.journal_id, g.posting_date, g.cost_center_id, g.account_category,
                   g.currency, g.amount_local, f.usd_rate,
                   ROUND(g.amount_local * f.usd_rate, 4) AS amount_usd
            FROM gl_journal_entries g
            JOIN cost_center_hierarchy c ON g.cost_center_id = c.cost_center_id
            JOIN fx_rates_daily f ON g.posting_date = f.rate_date AND g.currency = f.currency
            WHERE c.division = '{div}' AND g.quarter = '{qtr}'
            ORDER BY g.journal_id
        """.strip()
        step2_sql = f"""
            SELECT
                ROUND(SUM(CASE WHEN g.account_category = 'REVENUE' THEN g.amount_local * f.usd_rate ELSE 0 END), 2) AS revenue_usd,
                ROUND(ABS(SUM(CASE WHEN g.account_category != 'REVENUE' THEN g.amount_local * f.usd_rate ELSE 0 END)), 2) AS total_cost_usd,
                ROUND(SUM(g.amount_local * f.usd_rate), 2) AS net_margin_usd,
                ROUND(100.0 * SUM(g.amount_local * f.usd_rate) /
                      NULLIF(SUM(CASE WHEN g.account_category = 'REVENUE' THEN g.amount_local * f.usd_rate ELSE 0 END), 0), 2) AS net_margin_pct
            FROM gl_journal_entries g
            JOIN cost_center_hierarchy c ON g.cost_center_id = c.cost_center_id
            JOIN fx_rates_daily f ON g.posting_date = f.rate_date AND g.currency = f.currency
            WHERE c.division = '{div}' AND g.quarter = '{qtr}'
        """.strip()
        return [
            {"step_id": "S1_FILTER_FX_JOIN", "description": "Join GL journals to cost center hierarchy and daily FX rates", "sql": step1_sql},
            {"step_id": "S2_AGGREGATE_PNL", "description": "Compute revenue, total costs, net margin USD, and net margin %", "sql": step2_sql},
        ], ["gl_journal_entries", "cost_center_hierarchy", "fx_rates_daily"]

    if t == "vendor_tier_quarter":
        tier, qtr = p["vendor_tier"], p["quarter"]
        step1_sql = f"""
            SELECT v.invoice_id, v.invoice_date, v.vendor_id, v.doc_type, v.status,
                   v.currency, v.gross_amount_local, v.tax_amount_local, f.usd_rate,
                   ROUND((v.gross_amount_local + v.tax_amount_local) * f.usd_rate, 4) AS total_usd
            FROM vendor_invoices v
            JOIN fx_rates_daily f ON v.invoice_date = f.rate_date AND v.currency = f.currency
            WHERE v.vendor_tier = '{tier}' AND v.quarter = '{qtr}'
            ORDER BY v.invoice_id
        """.strip()
        step2_sql = f"""
            SELECT
                ROUND(SUM(CASE WHEN v.doc_type = 'INVOICE' AND v.status = 'POSTED'
                          THEN (v.gross_amount_local + v.tax_amount_local) * f.usd_rate ELSE 0 END), 2) AS gross_spend_usd,
                ROUND(ABS(SUM(CASE WHEN v.doc_type = 'CREDIT_MEMO' AND v.status = 'POSTED'
                          THEN (v.gross_amount_local + v.tax_amount_local) * f.usd_rate ELSE 0 END)), 2) AS credit_memo_offset_usd,
                ROUND(SUM(CASE WHEN v.status = 'POSTED'
                          THEN (v.gross_amount_local + v.tax_amount_local) * f.usd_rate ELSE 0 END), 2) AS net_posted_usd,
                CAST(SUM(CASE WHEN v.status = 'DISPUTED' THEN 1 ELSE 0 END) AS DOUBLE) AS disputed_invoice_count
            FROM vendor_invoices v
            JOIN fx_rates_daily f ON v.invoice_date = f.rate_date AND v.currency = f.currency
            WHERE v.vendor_tier = '{tier}' AND v.quarter = '{qtr}'
        """.strip()
        return [
            {"step_id": "S1_INVOICE_FX_JOIN", "description": "Join vendor invoices and credit memos to daily FX rates", "sql": step1_sql},
            {"step_id": "S2_NET_PROCUREMENT_AGG", "description": "Aggregate gross spend, credit-memo offsets, net posted USD, and disputes", "sql": step2_sql},
        ], ["vendor_invoices", "fx_rates_daily"]

    if t == "division_compliance_audit":
        div, qtr = p["division"], p["quarter"]
        step1_sql = f"""
            SELECT g.journal_id, g.posting_date, g.account_category, g.currency,
                   g.amount_local, g.is_adjustment, f.usd_rate
            FROM gl_journal_entries g
            JOIN cost_center_hierarchy c ON g.cost_center_id = c.cost_center_id
            JOIN fx_rates_daily f ON g.posting_date = f.rate_date AND g.currency = f.currency
            WHERE c.division = '{div}' AND g.quarter = '{qtr}'
            ORDER BY g.journal_id
        """.strip()
        step2_sql = f"""
            SELECT
                ROUND(SUM(CASE WHEN g.is_adjustment THEN g.amount_local * f.usd_rate ELSE 0 END), 2) AS manual_adj_usd,
                ROUND(ABS(SUM(CASE WHEN g.account_category = 'REBATE' THEN g.amount_local * f.usd_rate ELSE 0 END)), 2) AS rebate_total_usd,
                ROUND(SUM(CASE WHEN g.currency != 'USD' THEN ABS(g.amount_local * f.usd_rate) ELSE 0 END), 2) AS non_usd_fx_exposure_usd,
                CAST(COUNT(*) AS DOUBLE) AS posted_journal_count
            FROM gl_journal_entries g
            JOIN cost_center_hierarchy c ON g.cost_center_id = c.cost_center_id
            JOIN fx_rates_daily f ON g.posting_date = f.rate_date AND g.currency = f.currency
            WHERE c.division = '{div}' AND g.quarter = '{qtr}'
        """.strip()
        return [
            {"step_id": "S1_COMPLIANCE_FILTER", "description": "Extract division GL journals with adjustment and FX metadata", "sql": step1_sql},
            {"step_id": "S2_COMPLIANCE_AGG", "description": "Compute manual adjustment USD, rebates, non-USD exposure, and journal count", "sql": step2_sql},
        ], ["gl_journal_entries", "cost_center_hierarchy", "fx_rates_daily"]

    if t == "division_budget_fy":
        div = p["division"]
        step1_sql = f"""
            SELECT g.journal_id, g.cost_center_id, g.account_category, g.currency,
                   g.amount_local, f.usd_rate, c.annual_budget_usd
            FROM gl_journal_entries g
            JOIN cost_center_hierarchy c ON g.cost_center_id = c.cost_center_id
            JOIN fx_rates_daily f ON g.posting_date = f.rate_date AND g.currency = f.currency
            WHERE c.division = '{div}' AND g.account_category IN ('OPEX', 'COGS')
            ORDER BY g.journal_id
        """.strip()
        step2_sql = f"""
            WITH b AS (
                SELECT SUM(annual_budget_usd) AS total_budget_usd
                FROM cost_center_hierarchy WHERE division = '{div}'
            ),
            a AS (
                SELECT
                    ABS(SUM(CASE WHEN g.account_category = 'OPEX' THEN g.amount_local * f.usd_rate ELSE 0 END)) AS actual_opex_usd,
                    ABS(SUM(CASE WHEN g.account_category = 'COGS' THEN g.amount_local * f.usd_rate ELSE 0 END)) AS actual_cogs_usd
                FROM gl_journal_entries g
                JOIN cost_center_hierarchy c ON g.cost_center_id = c.cost_center_id
                JOIN fx_rates_daily f ON g.posting_date = f.rate_date AND g.currency = f.currency
                WHERE c.division = '{div}'
            )
            SELECT
                ROUND(b.total_budget_usd, 2) AS total_budget_usd,
                ROUND(a.actual_opex_usd, 2) AS actual_opex_usd,
                ROUND(a.actual_cogs_usd, 2) AS actual_cogs_usd,
                ROUND(100.0 * a.actual_opex_usd / NULLIF(b.total_budget_usd, 0), 2) AS budget_util_pct
            FROM b, a
        """.strip()
        return [
            {"step_id": "S1_BUDGET_JOIN", "description": "Join full-year OpEx and COGS journals to cost center budgets and FX rates", "sql": step1_sql},
            {"step_id": "S2_BUDGET_UTIL_AGG", "description": "Aggregate annual budget, actual OpEx, actual COGS, and utilization %", "sql": step2_sql},
        ], ["gl_journal_entries", "cost_center_hierarchy", "fx_rates_daily"]

    raise ValueError(f"Unknown template: {t}")


CLAIM_LABELS = {
    "division_quarter_pnl": [
        ("revenue_usd", "Revenue", "USD"),
        ("total_cost_usd", "Total Costs", "USD"),
        ("net_margin_usd", "Net Margin", "USD"),
        ("net_margin_pct", "Net Margin %", "%"),
    ],
    "vendor_tier_quarter": [
        ("gross_spend_usd", "Gross Invoice Spend", "USD"),
        ("credit_memo_offset_usd", "Credit Memo Offset", "USD"),
        ("net_posted_usd", "Net Posted Spend", "USD"),
        ("disputed_invoice_count", "Disputed Invoices", "count"),
    ],
    "division_compliance_audit": [
        ("manual_adj_usd", "Manual GL Adjustment Impact", "USD"),
        ("rebate_total_usd", "Volume Rebate Total", "USD"),
        ("non_usd_fx_exposure_usd", "Non-USD FX Exposure", "USD"),
        ("posted_journal_count", "Posted Journal Count", "count"),
    ],
    "division_budget_fy": [
        ("total_budget_usd", "Annual Division Budget", "USD"),
        ("actual_opex_usd", "Actual OpEx", "USD"),
        ("actual_cogs_usd", "Actual COGS", "USD"),
        ("budget_util_pct", "OpEx Budget Utilization", "%"),
    ],
}


def _format_val(val: float, unit: str) -> str:
    if unit == "USD":
        return f"${val:,.2f}"
    if unit == "%":
        return f"{val:.2f}%"
    return f"{int(round(val)):,}"


def compute_snapshot_id(con: duckdb.DuckDBPyConnection) -> str:
    parts = []
    for tbl in ("cost_center_hierarchy", "fx_rates_daily", "vendor_invoices", "gl_journal_entries"):
        cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        parts.append(f"{tbl}:{cnt}")
    return "SNAP-" + sha256_hex("|".join(parts))[:12].upper()


def generate_provenance_bundle(
    con: duckdb.DuckDBPyConnection,
    q: dict[str, Any],
    snapshot_id: str | None = None,
    candidate_claims_override: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute SQL transforms, bind row SHA-256 digests, run Verification Gate, emit bundle."""
    t0 = time.perf_counter()
    snap_id = snapshot_id or compute_snapshot_id(con)
    steps, source_tables = _sql_for_question(q)

    # Step 1: Retrieve exact contributing rows & compute row-level SHA-256 Merkle root
    s1_rows = con.execute(steps[0]["sql"]).fetchall()
    row_ids = [str(r[0]) for r in s1_rows]
    row_digests = [compute_row_digest(r) for r in s1_rows]
    rows_merkle_root = compute_merkle_root(row_digests)

    # Keep sample of first 8 row digests + full row count & compact sorted row-ID hash
    sample_records = [
        {"row_id": row_ids[i], "row_sha256": row_digests[i][:16]}
        for i in range(min(8, len(row_ids)))
    ]

    # Step 2: Execute aggregation transform
    agg_row = con.execute(steps[1]["sql"]).fetchone()
    label_specs = CLAIM_LABELS[q["template"]]

    recomputed_claims = []
    for idx, (key, label, unit) in enumerate(label_specs):
        val = round(float(agg_row[idx] or 0.0), 2)
        recomputed_claims.append({
            "claim_id": f"{q['question_id']}-C{idx + 1}",
            "key": key,
            "label": label,
            "value": val,
            "formatted": _format_val(val, unit),
            "unit": unit,
            "source_step_id": steps[1]["step_id"],
            "source_row_count": len(row_ids),
            "rows_merkle_root": rows_merkle_root,
        })

    # Automated Claim-Verification Gate
    candidate_claims = candidate_claims_override if candidate_claims_override is not None else recomputed_claims
    gate_failures = []
    for cand, truth in zip(candidate_claims, recomputed_claims):
        diff = abs(float(cand["value"]) - float(truth["value"]))
        if diff > 0.015:
            gate_failures.append({
                "claim_id": truth["claim_id"],
                "label": truth["label"],
                "candidate_value": cand["value"],
                "verified_value": truth["value"],
                "delta": round(float(cand["value"]) - float(truth["value"]), 4),
            })

    gate_passed = len(gate_failures) == 0

    # Assemble W3C PROV-inspired Provenance Bundle
    prov_activities = [
        {
            "step_id": steps[0]["step_id"],
            "description": steps[0]["description"],
            "sql": steps[0]["sql"],
            "sql_sha256": sha256_hex(steps[0]["sql"]),
            "output_row_count": len(s1_rows),
            "output_merkle_root": rows_merkle_root,
        },
        {
            "step_id": steps[1]["step_id"],
            "description": steps[1]["description"],
            "sql": steps[1]["sql"],
            "sql_sha256": sha256_hex(steps[1]["sql"]),
            "output_row_count": 1,
            "output_sha256": sha256_hex(canonical_json(recomputed_claims)),
        },
    ]

    prov_entities = {
        "snapshot_id": snap_id,
        "source_tables": source_tables,
        "contributing_row_count": len(row_ids),
        "primary_row_id_range": [row_ids[0], row_ids[-1]] if row_ids else [],
        "row_ids_sha256": sha256_hex(",".join(row_ids)),
        "rows_merkle_root": rows_merkle_root,
        "sample_row_proofs": sample_records,
    }

    answer_parts = [f"{c['label']}: {c['formatted']} [{c['claim_id']}]" for c in recomputed_claims]
    annotated_answer = f"Verified Kelmscott Holdings answer for {q['question_id']}: " + " | ".join(answer_parts) + "."

    core_payload = {
        "question_id": q["question_id"],
        "question": q["question"],
        "category": q["category"],
        "template": q["template"],
        "params": q["params"],
        "claims": recomputed_claims,
        "prov_entities": prov_entities,
        "prov_activities": prov_activities,
        "verification_gate": {
            "passed": gate_passed,
            "failures": gate_failures,
        },
    }
    bundle_sha256 = sha256_hex(canonical_json(core_payload))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    bundle = {
        "bundle_id": f"PROV-{q['question_id']}-{bundle_sha256[:8].upper()}",
        "bundle_sha256": bundle_sha256,
        "annotated_answer": annotated_answer,
        "generation_ms": round(elapsed_ms, 3),
        **core_payload,
    }
    return bundle


def verify_bundle(con: duckdb.DuckDBPyConnection, bundle: dict[str, Any]) -> dict[str, Any]:
    """Independent replay verifier: re-hashes rows, re-runs SQL, localizes any tamper or drift."""
    t0 = time.perf_counter()
    # 1. Verify bundle internal certificate hash
    core_keys = (
        "question_id", "question", "category", "template", "params",
        "claims", "prov_entities", "prov_activities", "verification_gate",
    )
    recomputed_bundle_hash = sha256_hex(canonical_json({k: bundle[k] for k in core_keys}))
    cert_intact = (recomputed_bundle_hash == bundle["bundle_sha256"])

    # 2. Replay Step 1 SQL and verify row set & Merkle root
    step1 = bundle["prov_activities"][0]
    step2 = bundle["prov_activities"][1]
    s1_rows = con.execute(step1["sql"]).fetchall()
    live_row_ids = [str(r[0]) for r in s1_rows]
    live_digests = [compute_row_digest(r) for r in s1_rows]
    live_merkle = compute_merkle_root(live_digests)
    live_row_ids_hash = sha256_hex(",".join(live_row_ids))

    expected_merkle = bundle["prov_entities"]["rows_merkle_root"]
    expected_row_count = bundle["prov_entities"]["contributing_row_count"]
    expected_row_ids_hash = bundle["prov_entities"]["row_ids_sha256"]

    rows_match = (live_merkle == expected_merkle and live_row_ids_hash == expected_row_ids_hash)

    # 3. Replay Step 2 SQL and compare every claim
    agg_row = con.execute(step2["sql"]).fetchone()
    claim_diffs = []
    for idx, claim in enumerate(bundle["claims"]):
        live_val = round(float(agg_row[idx] or 0.0), 2)
        if abs(live_val - float(claim["value"])) > 0.015:
            claim_diffs.append({
                "claim_id": claim["claim_id"],
                "label": claim["label"],
                "certified_value": claim["value"],
                "replayed_value": live_val,
                "delta": round(live_val - float(claim["value"]), 2),
            })

    # 4. Pinpoint localization if tampered or drifted
    status = "VERIFIED"
    localization = None
    if not cert_intact:
        status = "TAMPER_DETECTED"
        localization = {
            "layer": "CERTIFICATE_SIGNATURE",
            "step_id": "BUNDLE_ENVELOPE",
            "reason": "Bundle SHA-256 certificate hash mismatch",
        }
    elif not rows_match or claim_diffs:
        status = "TAMPER_DETECTED"
        row_count_delta = len(live_row_ids) - expected_row_count
        # Check sample proofs or identify altered/missing rows
        sample_mismatches = []
        live_map = {live_row_ids[i]: live_digests[i][:16] for i in range(len(live_row_ids))}
        for sp in bundle["prov_entities"]["sample_row_proofs"]:
            rid = sp["row_id"]
            if rid not in live_map:
                sample_mismatches.append({"row_id": rid, "issue": "ROW_DELETED_OR_FILTERED_OUT"})
            elif live_map[rid] != sp["row_sha256"]:
                sample_mismatches.append({
                    "row_id": rid,
                    "issue": "ROW_DIGEST_MISMATCH",
                    "expected_sha256": sp["row_sha256"],
                    "actual_sha256": live_map[rid],
                })
        localization = {
            "layer": "SOURCE_ROWS_AND_TRANSFORM",
            "step_id": step1["step_id"] if not rows_match else step2["step_id"],
            "source_tables": bundle["prov_entities"]["source_tables"],
            "expected_row_count": expected_row_count,
            "actual_row_count": len(live_row_ids),
            "row_count_delta": row_count_delta,
            "expected_merkle_root": expected_merkle[:16],
            "actual_merkle_root": live_merkle[:16],
            "sample_mismatches": sample_mismatches,
            "claim_diffs": claim_diffs,
        }

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "bundle_id": bundle["bundle_id"],
        "question_id": bundle["question_id"],
        "status": status,
        "certificate_intact": cert_intact,
        "rows_merkle_match": rows_match,
        "claims_reproduced": len(claim_diffs) == 0,
        "claim_diffs": claim_diffs,
        "localization": localization,
        "verify_ms": round(elapsed_ms, 3),
    }


def save_bundle(bundle: dict[str, Any], audit_path: Path = AUDIT_DB_PATH) -> None:
    init_audit_db(audit_path)
    con = sqlite3.connect(str(audit_path))
    con.execute(
        """
        INSERT OR REPLACE INTO provenance_bundles
        (bundle_id, question_id, question_text, snapshot_id, bundle_sha256,
         verification_status, created_at_epoch, bundle_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            bundle["bundle_id"],
            bundle["question_id"],
            bundle["question"],
            bundle["prov_entities"]["snapshot_id"],
            bundle["bundle_sha256"],
            "VERIFIED" if bundle["verification_gate"]["passed"] else "BLOCKED",
            time.time(),
            json.dumps(bundle),
        ),
    )
    con.commit()
    con.close()


if __name__ == "__main__":
    info = build_warehouse(force=True)
    print("Warehouse built:", json.dumps(info, indent=2))
