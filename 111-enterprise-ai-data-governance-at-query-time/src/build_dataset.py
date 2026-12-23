"""Generate deterministic 60,000-row Lindenmark Global Systems DuckDB dataset + SQLite audit ledger."""
from __future__ import annotations

import random
import sqlite3
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "lindenmark.duckdb"
AUDIT_DB_PATH = DATA_DIR / "audit_ledger.db"

REGIONS = {
    "NA": ["US", "CA"],
    "EMEA": ["UK", "DE", "FR", "NL"],
    "APAC": ["SG", "JP", "AU", "IN"],
    "LATAM": ["BR", "MX", "CL"],
}
DEPARTMENTS = ["Engineering", "Sales", "Finance", "Operations", "Legal", "HR"]
LEVELS = ["L3", "L4", "L5", "L6", "L7", "L8"]
LEVEL_WEIGHTS = [0.24, 0.28, 0.22, 0.14, 0.085, 0.035]
BASE_SALARY = {"L3": 78000, "L4": 105000, "L5": 138000, "L6": 175000, "L7": 225000, "L8": 340000}

FIRST_NAMES = [
    "Aarav", "Elena", "Marcus", "Priya", "David", "Sofia", "Henrik", "Nadia",
    "Kenji", "Camila", "Liam", "Amara", "Mateo", "Hanna", "Tariq", "Claire",
    "Lucas", "Mei", "Victor", "Ingrid", "Rohan", "Zara", "Owen", "Beatriz",
]
LAST_NAMES = [
    "Rostova", "Vance", "Nair", "Okafor", "Lindqvist", "Lindholm", "Takahashi", "Silva",
    "Kowalski", "Mercer", "Patel", "Chen", "Morales", "Sorensen", "Alvarez", "Bauer",
    "Kim", "Novak", "Haddad", "Moreau", "Foster", "Yamamoto", "Castillo", "Berg",
]
SEGMENTS = ["Enterprise", "MidMarket", "SMB"]
VERTICALS = ["Aerospace", "Biotech", "FinTech", "Manufacturing", "Telecom", "Defense"]
QUARTERS = ["2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]


def init_audit_db(path: Path = AUDIT_DB_PATH) -> None:
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    conn.execute(
        """
        CREATE TABLE policy_audit_log (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp_utc TEXT NOT NULL,
            user_id TEXT NOT NULL,
            persona_role TEXT NOT NULL,
            allowed_regions TEXT NOT NULL,
            clearance TEXT NOT NULL,
            original_sql TEXT NOT NULL,
            rewritten_sql TEXT NOT NULL,
            policy_decision TEXT NOT NULL,
            policies_applied TEXT NOT NULL,
            rows_returned INTEGER NOT NULL,
            suppressed_groups INTEGER NOT NULL,
            latency_ms REAL NOT NULL,
            prev_hash TEXT NOT NULL,
            record_hash TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def build_dataset() -> dict:
    rng = random.Random(111)
    if DB_PATH.exists():
        DB_PATH.unlink()

    hr_rows = []
    # 29,988 regular rows + 12 deliberate small-group rows (size 2-4) for k-anonymity testing = 30,000
    reg_list = list(REGIONS.keys())
    reg_weights = [0.38, 0.30, 0.20, 0.12]
    dept_weights = [0.34, 0.26, 0.14, 0.16, 0.05, 0.05]

    emp_num = 10001
    for _ in range(29988):
        region = rng.choices(reg_list, weights=reg_weights, k=1)[0]
        country = rng.choice(REGIONS[region])
        dept = rng.choices(DEPARTMENTS, weights=dept_weights, k=1)[0]
        level = rng.choices(LEVELS, weights=LEVEL_WEIGHTS, k=1)[0]
        # Reserve Legal+L8 and HR+L8 for controlled small groups
        if dept in ("Legal", "HR") and level == "L8":
            level = "L7"
        fn = rng.choice(FIRST_NAMES)
        ln = rng.choice(LAST_NAMES)
        full_name = f"{fn} {ln}"
        email = f"{fn.lower()}.{ln.lower()}.{emp_num}@lindenmark.example"
        ssn_last4 = f"{rng.randint(1000, 9999)}"
        base = round(BASE_SALARY[level] * rng.uniform(0.88, 1.18), 2)
        bonus = round(base * rng.uniform(0.06, 0.22), 2)
        equity = round(base * (0.45 if level == "L8" else 0.15) * rng.uniform(0.6, 1.4), 2)
        perf = round(rng.uniform(2.5, 5.0), 2)
        is_exec = level == "L8"
        cost_center = f"CC-{region}-{dept[:3].upper()}"
        hire_year = rng.randint(2016, 2026)
        hr_rows.append((
            f"EMP-{emp_num}", full_name, email, ssn_last4, region, country, dept, level,
            base, bonus, equity, perf, is_exec, cost_center, hire_year
        ))
        emp_num += 1

    # Add 12 controlled small-group rows (<5 per cell) so k-anonymity HAVING COUNT(*) >= 5 is testable
    small_hr_specs = [
        ("LATAM", "BR", "Legal", "L8", 3),
        ("EMEA", "DE", "Legal", "L8", 3),
        ("APAC", "SG", "HR", "L8", 2),
        ("NA", "US", "Legal", "L8", 4),
    ]
    for region, country, dept, level, count in small_hr_specs:
        for _ in range(count):
            fn = rng.choice(FIRST_NAMES)
            ln = rng.choice(LAST_NAMES)
            base = round(BASE_SALARY[level] * rng.uniform(1.05, 1.25), 2)
            hr_rows.append((
                f"EMP-{emp_num}", f"{fn} {ln}", f"{fn.lower()}.{ln.lower()}.{emp_num}@lindenmark.example",
                f"{rng.randint(1000, 9999)}", region, country, dept, level,
                base, round(base * 0.25, 2), round(base * 0.60, 2), round(rng.uniform(4.1, 4.9), 2),
                False,  # Non-exec specialist L8-equivalent for k-anonymity test even for non-exec personas
                f"CC-{region}-{dept[:3].upper()}", rng.randint(2018, 2024)
            ))
            emp_num += 1

    # 30,000 deal_margins rows (29,990 regular + 10 controlled small-group Defense+Enterprise cells)
    deal_rows = []
    vert_weights = [0.22, 0.20, 0.22, 0.20, 0.16, 0.0]  # Defense reserved for small cells
    seg_weights = [0.30, 0.42, 0.28]
    deal_num = 50001
    for _ in range(29990):
        region = rng.choices(reg_list, weights=reg_weights, k=1)[0]
        country = rng.choice(REGIONS[region])
        segment = rng.choices(SEGMENTS, weights=seg_weights, k=1)[0]
        vertical = rng.choices(VERTICALS, weights=vert_weights, k=1)[0]
        acct = f"{vertical[:4].upper()}-{country}-{rng.randint(100, 999)} Corp"
        fn = rng.choice(FIRST_NAMES)
        ln = rng.choice(LAST_NAMES)
        owner_email = f"{fn.lower()}.{ln.lower()}@lindenmark.example"
        arr_base = {"Enterprise": 420000, "MidMarket": 125000, "SMB": 34000}[segment]
        arr = round(arr_base * rng.uniform(0.55, 1.85), 2)
        gm_pct = round(rng.uniform(48.0, 84.0), 2)
        disc_pct = round(rng.uniform(2.0, 24.0), 2)
        net_margin = round(arr * (gm_pct / 100.0), 2)
        cost_delivery = round(arr - net_margin, 2)
        is_ma = rng.random() < 0.04
        fq = rng.choice(QUARTERS)
        deal_rows.append((
            f"DL-{deal_num}", acct, region, country, segment, vertical, owner_email,
            arr, gm_pct, disc_pct, net_margin, cost_delivery, is_ma, fq
        ))
        deal_num += 1

    small_deal_specs = [
        ("EMEA", "UK", "Enterprise", "Defense", 3),
        ("NA", "US", "Enterprise", "Defense", 4),
        ("APAC", "JP", "Enterprise", "Defense", 3),
    ]
    for region, country, segment, vertical, count in small_deal_specs:
        for _ in range(count):
            arr = round(890000 * rng.uniform(0.9, 1.3), 2)
            gm_pct = round(rng.uniform(71.0, 82.0), 2)
            net_margin = round(arr * (gm_pct / 100.0), 2)
            deal_rows.append((
                f"DL-{deal_num}", f"DEF-{country}-{deal_num} Holdings", region, country,
                segment, vertical, f"exec.deal.{deal_num}@lindenmark.example",
                arr, gm_pct, round(rng.uniform(3.0, 9.0), 2), net_margin,
                round(arr - net_margin, 2), False, "2026-Q4"
            ))
            deal_num += 1

    con = duckdb.connect(str(DB_PATH))
    con.execute(
        """
        CREATE TABLE hr_compensation (
            emp_id VARCHAR PRIMARY KEY,
            full_name VARCHAR,
            email VARCHAR,
            ssn_last4 VARCHAR,
            region VARCHAR,
            country VARCHAR,
            department VARCHAR,
            job_level VARCHAR,
            base_salary_usd DOUBLE,
            bonus_usd DOUBLE,
            equity_grant_usd DOUBLE,
            performance_rating DOUBLE,
            is_executive BOOLEAN,
            cost_center VARCHAR,
            hire_year INTEGER
        )
        """
    )
    con.executemany(
        "INSERT INTO hr_compensation VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        hr_rows,
    )

    con.execute(
        """
        CREATE TABLE deal_margins (
            deal_id VARCHAR PRIMARY KEY,
            account_name VARCHAR,
            region VARCHAR,
            country VARCHAR,
            segment VARCHAR,
            vertical VARCHAR,
            owner_email VARCHAR,
            arr_usd DOUBLE,
            gross_margin_pct DOUBLE,
            discount_pct DOUBLE,
            net_margin_usd DOUBLE,
            cost_of_delivery_usd DOUBLE,
            is_confidential_ma BOOLEAN,
            fiscal_quarter VARCHAR
        )
        """
    )
    con.executemany(
        "INSERT INTO deal_margins VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        deal_rows,
    )
    con.close()
    init_audit_db(AUDIT_DB_PATH)

    return {
        "hr_compensation_rows": len(hr_rows),
        "deal_margins_rows": len(deal_rows),
        "total_rows": len(hr_rows) + len(deal_rows),
        "db_path": str(DB_PATH),
    }


if __name__ == "__main__":
    summary = build_dataset()
    print("Dataset built:", summary)
