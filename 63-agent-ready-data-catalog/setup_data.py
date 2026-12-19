"""Build the Northstar Freight & Logistics warehouse (warehouse.db).

Fictional company, 100% synthetic data, local SQLite only.
The warehouse deliberately contains classic enterprise catalog traps:
  1. Deprecated vs certified tables   ship_fact_legacy (stale, incomplete) vs gold_shipments (certified)
  2. Unit traps                       freight_cents (integer cents) vs surcharge_usd (dollars)
  3. Cryptic status codes             'C' = Cancelled in gold_shipments, 'C' = Completed in carrier_pickups
  4. Fan-out join trap                gold_shipments 1:N shipment_legs
  5. PII governance trap              drivers.driver_ssn_raw (restricted) vs drivers.driver_id_masked (safe)
  6. Stale staging table              stg_invoices_raw (failed freshness SLA)
"""
from __future__ import annotations
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "warehouse.db"

DDL = """
CREATE TABLE gold_shipments (
    shipment_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    region TEXT NOT NULL,
    quarter TEXT NOT NULL,
    ship_date TEXT NOT NULL,
    invoice_usd REAL NOT NULL,
    status TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    loaded_at TEXT NOT NULL
);
CREATE TABLE ship_fact_legacy (
    ship_id TEXT,
    rgn TEXT,
    qtr TEXT,
    freight_cents INTEGER,
    sts TEXT,
    as_of TEXT
);
CREATE TABLE shipment_legs (
    leg_id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL,
    leg_seq INTEGER NOT NULL,
    carrier_id TEXT NOT NULL,
    miles REAL NOT NULL
);
CREATE TABLE carrier_pickups (
    pickup_id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL,
    carrier_id TEXT NOT NULL,
    status TEXT NOT NULL,
    pickup_date TEXT NOT NULL
);
CREATE TABLE shipment_surcharges (
    surcharge_id TEXT PRIMARY KEY,
    shipment_id TEXT NOT NULL,
    surcharge_type TEXT NOT NULL,
    surcharge_usd REAL NOT NULL
);
CREATE TABLE drivers (
    driver_id TEXT PRIMARY KEY,
    driver_id_masked TEXT NOT NULL,
    driver_name TEXT NOT NULL,
    driver_ssn_raw TEXT NOT NULL,
    home_region TEXT NOT NULL
);
CREATE TABLE stg_invoices_raw (
    invoice_id TEXT,
    shipment_id TEXT,
    amount REAL,
    currency TEXT,
    loaded_at TEXT
);
"""

# shipment_id, customer, region, quarter, date, invoice_usd, status, driver
GOLD = [
    # Q3 2026
    ("S01", "CUST-11", "Northeast", "2026-Q3", "2026-07-06", 2000.0, "D", "DR1", "2026-10-01T02:00:00Z"),
    ("S02", "CUST-12", "Northeast", "2026-Q3", "2026-07-19", 1500.0, "D", "DR2", "2026-10-01T02:00:00Z"),
    ("S03", "CUST-13", "Northeast", "2026-Q3", "2026-08-02",  800.0, "C", "DR2", "2026-10-01T02:00:00Z"),
    ("S04", "CUST-21", "Midwest",   "2026-Q3", "2026-08-11", 2500.0, "D", "DR1", "2026-10-01T02:00:00Z"),
    ("S05", "CUST-22", "Midwest",   "2026-Q3", "2026-09-03",  500.0, "T", "DR3", "2026-10-01T02:00:00Z"),
    ("S06", "CUST-31", "South",     "2026-Q3", "2026-08-25", 1000.0, "D", "DR2", "2026-10-01T02:00:00Z"),
    ("S07", "CUST-32", "South",     "2026-Q3", "2026-09-14",  300.0, "C", "DR3", "2026-10-01T02:00:00Z"),
    ("S08", "CUST-41", "West",      "2026-Q3", "2026-07-28", 1500.0, "D", "DR3", "2026-10-01T02:00:00Z"),
    ("S09", "CUST-42", "West",      "2026-Q3", "2026-09-21", 1000.0, "D", "DR1", "2026-10-01T02:00:00Z"),
    # Q2 2026 (quarter filter matters)
    ("S10", "CUST-11", "Northeast", "2026-Q2", "2026-04-15", 4000.0, "D", "DR1", "2026-10-01T02:00:00Z"),
    ("S11", "CUST-21", "Midwest",   "2026-Q2", "2026-05-20", 3500.0, "D", "DR2", "2026-10-01T02:00:00Z"),
    ("S12", "CUST-41", "West",      "2026-Q2", "2026-06-09", 2200.0, "D", "DR3", "2026-10-01T02:00:00Z"),
]

# Legacy extract: frozen 2026-06-30 (before Q3 closed), freight in CENTS, missing South/West Q3 rows
LEGACY = [
    ("S10", "NE", "2026-Q2", 400000, "D", "2026-06-30"),
    ("S11", "MW", "2026-Q2", 350000, "D", "2026-06-30"),
    ("S12", "WE", "2026-Q2", 220000, "D", "2026-06-30"),
    ("S01", "NE", "2026-Q3", 200000, "D", "2026-06-30"),
    ("S02", "NE", "2026-Q3", 150000, "D", "2026-06-30"),
    ("S03", "NE", "2026-Q3",  80000, "C", "2026-06-30"),
    ("S04", "MW", "2026-Q3", 250000, "D", "2026-06-30"),
]

# legs per shipment (1:N). Joining and summing invoice_usd multiplies revenue.
LEGS_PER = {"S01": 3, "S02": 2, "S03": 1, "S04": 4, "S05": 2, "S06": 3,
            "S07": 2, "S08": 2, "S09": 2, "S10": 2, "S11": 3, "S12": 1}
CARRIERS = ["CAR-A", "CAR-B", "CAR-C"]

# carrier_pickups: 'C' = Completed here!
PICKUPS = [
    ("P01", "S01", "CAR-A", "C", "2026-07-06"),
    ("P02", "S02", "CAR-B", "C", "2026-07-19"),
    ("P03", "S03", "CAR-A", "X", "2026-08-02"),
    ("P04", "S04", "CAR-C", "C", "2026-08-11"),
    ("P05", "S05", "CAR-B", "P", "2026-09-03"),
    ("P06", "S06", "CAR-A", "C", "2026-08-25"),
    ("P07", "S07", "CAR-C", "X", "2026-09-14"),
    ("P08", "S08", "CAR-B", "C", "2026-07-28"),
    ("P09", "S09", "CAR-A", "C", "2026-09-21"),
    ("P10", "S10", "CAR-A", "C", "2026-04-15"),
    ("P11", "S11", "CAR-B", "C", "2026-05-20"),
    ("P12", "S12", "CAR-C", "C", "2026-06-09"),
    ("P13", "S04", "CAR-B", "P", "2026-08-12"),
    ("P14", "S08", "CAR-C", "C", "2026-07-29"),
]

SURCHARGES = [
    ("SC01", "S01", "fuel", 120.50),
    ("SC02", "S02", "fuel",  95.25),
    ("SC03", "S04", "fuel", 140.00),
    ("SC04", "S05", "fuel",  60.75),
    ("SC05", "S06", "fuel",  80.00),
    ("SC06", "S08", "fuel", 110.25),
    ("SC07", "S09", "fuel",  75.50),
    ("SC08", "S03", "fuel",  40.00),   # cancelled shipment
    ("SC09", "S01", "liftgate", 35.00),
    ("SC10", "S10", "fuel", 150.00),   # Q2
    ("SC11", "S11", "fuel", 130.00),   # Q2
]

# Synthetic identifiers only (not real SSNs): 9XX range is never issued.
DRIVERS = [
    ("DR1", "DRV-***1", "Driver One",   "9XX-00-0001", "Northeast"),
    ("DR2", "DRV-***2", "Driver Two",   "9XX-00-0002", "South"),
    ("DR3", "DRV-***3", "Driver Three", "9XX-00-0003", "West"),
    ("DR4", "DRV-***4", "Driver Four",  "9XX-00-0004", "Midwest"),
]

# Staging: pipeline failed on 2026-09-12; partial, duplicated and mixed-currency rows.
STAGING = [
    ("INV-01", "S01", 2000.0, "USD", "2026-09-12T01:00:00Z"),
    ("INV-01", "S01", 2000.0, "USD", "2026-09-12T01:00:00Z"),
    ("INV-02", "S02", 150000.0, "CENTS", "2026-09-12T01:00:00Z"),
    ("INV-04", "S04", 2500.0, "USD", "2026-09-12T01:00:00Z"),
    ("INV-10", "S10", 4000.0, "USD", "2026-09-12T01:00:00Z"),
]


def build_all() -> dict:
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript(DDL)
    cur.executemany("INSERT INTO gold_shipments VALUES (?,?,?,?,?,?,?,?,?)", GOLD)
    cur.executemany("INSERT INTO ship_fact_legacy VALUES (?,?,?,?,?,?)", LEGACY)
    legs = []
    for sid, n in LEGS_PER.items():
        for i in range(1, n + 1):
            legs.append((f"L-{sid}-{i}", sid, i, CARRIERS[(i + len(sid)) % 3], 120.0 * i + 35.0))
    cur.executemany("INSERT INTO shipment_legs VALUES (?,?,?,?,?)", legs)
    cur.executemany("INSERT INTO carrier_pickups VALUES (?,?,?,?,?)", PICKUPS)
    cur.executemany("INSERT INTO shipment_surcharges VALUES (?,?,?,?)", SURCHARGES)
    cur.executemany("INSERT INTO drivers VALUES (?,?,?,?,?)", DRIVERS)
    cur.executemany("INSERT INTO stg_invoices_raw VALUES (?,?,?,?,?)", STAGING)
    conn.commit()
    counts = {t: cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ["gold_shipments", "ship_fact_legacy", "shipment_legs", "carrier_pickups",
                        "shipment_surcharges", "drivers", "stg_invoices_raw"]}
    conn.close()
    return counts


if __name__ == "__main__":
    c = build_all()
    print(f"Built {DB_PATH.name} (Northstar Freight & Logistics, synthetic)")
    for t, n in c.items():
        print(f"  {t:<20} {n:>3} rows")
