"""Generate the 2,000,000-row Hive-partitioned local Parquet lake + CSV/SQLite/JSON baselines
for Ironbark Cold-Chain Logistics (100% local CPU, deterministic seed)."""
from __future__ import annotations

import csv
import json
import os
import sqlite3
import time
from pathlib import Path
import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LAKE_DIR = DATA_DIR / "parquet_lake"
CSV_PATH = DATA_DIR / "shipments.csv"
SQLITE_PATH = DATA_DIR / "shipments.sqlite"
DEPOTS_CSV = DATA_DIR / "depots.csv"
CONTRACTS_JSON = DATA_DIR / "carrier_contracts.json"
POLICIES_JSON = DATA_DIR / "sku_policies.json"
MANIFEST_JSON = DATA_DIR / "lake_manifest.json"

YEARS = [2024, 2025, 2026]
REGIONS = ["midwest", "northeast", "pacific", "south"]
CARRIERS = ["CR-ALPINE", "CR-FROSTLINE", "CR-NORTHSTAR", "CR-POLARIS", "CR-GLACIER", "CR-SUMMIT"]
SKU_CATS = ["biologics", "vaccines", "seafood", "dairy", "produce", "reagents"]
PRIORITIES = ["critical", "standard", "economy"]

SKU_SLA_TEMP = {
    "biologics": 4.0,
    "vaccines": -15.0,
    "seafood": 1.0,
    "dairy": 4.5,
    "produce": 6.0,
    "reagents": 2.0,
}

TOTAL_ROWS = 2_000_000


def write_sidecar_files() -> None:
    """Write depots.csv, carrier_contracts.json, and sku_policies.json for Exp 3 federation."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cities = {
        "midwest": [("Chicago", "IL"), ("Minneapolis", "MN"), ("Detroit", "MI"), ("Columbus", "OH")],
        "northeast": [("Newark", "NJ"), ("Boston", "MA"), ("Philadelphia", "PA"), ("Albany", "NY")],
        "pacific": [("Seattle", "WA"), ("Portland", "OR"), ("Oakland", "CA"), ("San Diego", "CA")],
        "south": [("Dallas", "TX"), ("Atlanta", "GA"), ("Houston", "TX"), ("Charlotte", "NC")],
    }
    tiers = ["Hub-Tier1", "Regional-Tier2", "Spoke-Tier3"]
    certs = ["GDP-Pharma", "ISO-ColdChain", "HACCP-Food"]

    with open(DEPOTS_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["depot_id", "depot_name", "region", "city", "state", "cold_capacity_pallets", "depot_tier", "cert_level"])
        idx = 1
        for reg in REGIONS:
            for c_idx in range(12):
                city, st = cities[reg][c_idx % 4]
                depot_id = f"DEP-{idx:03d}"
                w.writerow([
                    depot_id,
                    f"Ironbark {city} Cold Depot #{(c_idx % 3) + 1}",
                    reg,
                    city,
                    st,
                    1200 + (idx * 175) % 4800,
                    tiers[idx % 3],
                    certs[idx % 3],
                ])
                idx += 1

    contracts = [
        {"carrier_code": "CR-ALPINE", "contract_tier": "Platinum", "penalty_per_excursion_usd": 1850.0, "max_transit_hours": 36.0, "active_since": "2023-01-01"},
        {"carrier_code": "CR-FROSTLINE", "contract_tier": "Gold", "penalty_per_excursion_usd": 1400.0, "max_transit_hours": 42.0, "active_since": "2023-04-15"},
        {"carrier_code": "CR-NORTHSTAR", "contract_tier": "Platinum", "penalty_per_excursion_usd": 2100.0, "max_transit_hours": 32.0, "active_since": "2022-09-01"},
        {"carrier_code": "CR-POLARIS", "contract_tier": "Silver", "penalty_per_excursion_usd": 950.0, "max_transit_hours": 48.0, "active_since": "2024-01-10"},
        {"carrier_code": "CR-GLACIER", "contract_tier": "Gold", "penalty_per_excursion_usd": 1550.0, "max_transit_hours": 40.0, "active_since": "2023-07-01"},
        {"carrier_code": "CR-SUMMIT", "contract_tier": "Silver", "penalty_per_excursion_usd": 1100.0, "max_transit_hours": 50.0, "active_since": "2024-03-01"},
    ]
    CONTRACTS_JSON.write_text(json.dumps(contracts, indent=2), encoding="utf-8")

    policies = [
        {"sku_category": "biologics", "temp_band": "2C_to_4C", "insurance_multiplier": 1.35, "audit_required": True},
        {"sku_category": "vaccines", "temp_band": "-20C_to_-15C", "insurance_multiplier": 1.50, "audit_required": True},
        {"sku_category": "seafood", "temp_band": "-1C_to_1C", "insurance_multiplier": 1.15, "audit_required": False},
        {"sku_category": "dairy", "temp_band": "1C_to_4.5C", "insurance_multiplier": 1.05, "audit_required": False},
        {"sku_category": "produce", "temp_band": "2C_to_6C", "insurance_multiplier": 1.00, "audit_required": False},
        {"sku_category": "reagents", "temp_band": "0C_to_2C", "insurance_multiplier": 1.25, "audit_required": True},
    ]
    POLICIES_JSON.write_text(json.dumps(policies, indent=2), encoding="utf-8")


def generate_all() -> dict:
    t0 = time.perf_counter()
    write_sidecar_files()

    # Clean old parquet lake if present
    if LAKE_DIR.exists():
        import shutil
        shutil.rmtree(LAKE_DIR)
    LAKE_DIR.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(107_2026)
    n_parts = len(YEARS) * len(REGIONS)
    base_rows = TOTAL_ROWS // n_parts
    rem_rows = TOTAL_ROWS % n_parts

    # Region-specific depot slices (12 depots per region)
    region_depots = {
        reg: [f"DEP-{r_idx * 12 + d + 1:03d}" for d in range(12)]
        for r_idx, reg in enumerate(REGIONS)
    }

    shipment_id_cursor = 1_000_001
    part_idx = 0
    partition_stats = []

    for y in YEARS:
        days_in_year = 366 if (y % 4 == 0) else 365
        base_date = np.datetime64(f"{y}-01-01", "D")
        for r_idx, reg in enumerate(REGIONS):
            n = base_rows + (1 if part_idx < rem_rows else 0)
            part_idx += 1

            # Generate sorted event dates so Parquet row-group min/max stats prune aggressively
            day_offsets = rng.integers(0, days_in_year, size=n)
            day_offsets.sort()
            event_dates = base_date + day_offsets.astype("timedelta64[D]")

            shipment_ids = np.arange(shipment_id_cursor, shipment_id_cursor + n, dtype=np.int64)
            shipment_id_cursor += n

            depots = rng.choice(region_depots[reg], size=n)
            # Slightly varied carrier distribution by region for realistic analytics
            carrier_probs = np.array([0.22, 0.18, 0.19, 0.15, 0.14, 0.12])
            carrier_probs = np.roll(carrier_probs, r_idx)
            carriers = rng.choice(CARRIERS, size=n, p=carrier_probs)

            sku_idx = rng.choice(len(SKU_CATS), size=n, p=[0.14, 0.12, 0.18, 0.22, 0.22, 0.12])
            skus = np.array(SKU_CATS)[sku_idx]
            sla_temps = np.array([SKU_SLA_TEMP[c] for c in SKU_CATS])[sku_idx]

            priorities = rng.choice(PRIORITIES, size=n, p=[0.20, 0.55, 0.25])

            # Realistic excursion rate (~4.1% to ~5.6% depending on region & year)
            base_exc_prob = 0.040 + 0.004 * r_idx + (0.003 if y == 2026 else 0.0)
            exc_flags = (rng.random(n) < base_exc_prob).astype(np.int8)

            # Temperatures: normal slightly below SLA, excursion 1.5C to 6.5C above SLA
            normal_delta = rng.uniform(-3.2, -0.3, size=n)
            exc_delta = rng.uniform(1.5, 6.8, size=n)
            temp_c = np.round(sla_temps + np.where(exc_flags == 1, exc_delta, normal_delta), 2)

            transit_hours = np.round(rng.gamma(shape=4.5, scale=6.2, size=n) + np.where(exc_flags == 1, 8.5, 0.0), 1)
            base_val = np.where(
                np.isin(sku_idx, [0, 1]),
                rng.uniform(18000, 65000, size=n),
                rng.uniform(3500, 28000, size=n),
            )
            cargo_value = np.round(base_val, 2)
            freight_cost = np.round(cargo_value * rng.uniform(0.035, 0.085, size=n) + transit_hours * 14.5, 2)

            table = pa.table({
                "shipment_id": pa.array(shipment_ids, type=pa.int64()),
                "event_date": pa.array(event_dates, type=pa.date32()),
                "depot_id": pa.array(depots, type=pa.string()),
                "carrier_code": pa.array(carriers, type=pa.string()),
                "sku_category": pa.array(skus, type=pa.string()),
                "temp_c": pa.array(temp_c, type=pa.float64()),
                "sla_max_temp_c": pa.array(sla_temps, type=pa.float64()),
                "transit_hours": pa.array(transit_hours, type=pa.float64()),
                "cargo_value_usd": pa.array(cargo_value, type=pa.float64()),
                "freight_cost_usd": pa.array(freight_cost, type=pa.float64()),
                "excursion_flag": pa.array(exc_flags, type=pa.int8()),
                "priority_tier": pa.array(priorities, type=pa.string()),
            })

            part_dir = LAKE_DIR / f"year={y}" / f"region={reg}"
            part_dir.mkdir(parents=True, exist_ok=True)
            out_pq = part_dir / "part-000.parquet"
            # 25,000 rows per row group (~7 row groups per partition, ~84 total) for crisp min/max row-group pruning
            pq.write_table(table, out_pq, compression="snappy", row_group_size=25_000)

            pf = pq.ParquetFile(out_pq)
            partition_stats.append({
                "year": y,
                "region": reg,
                "rows": n,
                "row_groups": pf.num_row_groups,
                "size_mb": round(out_pq.stat().st_size / (1024 * 1024), 3),
                "path": str(out_pq.relative_to(ROOT)),
            })

    t_pq = time.perf_counter() - t0

    # Export flat CSV via DuckDB (fast, exact same 2M rows including year & region)
    t_csv0 = time.perf_counter()
    con = duckdb.connect(":memory:")
    pq_glob = str(LAKE_DIR / "year=*" / "region=*" / "*.parquet")
    con.execute(f"""
        COPY (
            SELECT shipment_id, year, region, event_date, depot_id, carrier_code,
                   sku_category, temp_c, sla_max_temp_c, transit_hours,
                   cargo_value_usd, freight_cost_usd, excursion_flag, priority_tier
            FROM read_parquet('{pq_glob}', hive_partitioning=true)
        ) TO '{CSV_PATH}' (HEADER, DELIMITER ',')
    """)
    t_csv = time.perf_counter() - t_csv0

    # Build comparable SQLite row-store baseline with realistic composite index on (year, region, event_date)
    t_sq0 = time.perf_counter()
    if SQLITE_PATH.exists():
        SQLITE_PATH.unlink()
    scon = sqlite3.connect(SQLITE_PATH)
    scon.execute("PRAGMA journal_mode=OFF;")
    scon.execute("PRAGMA synchronous=OFF;")
    scon.execute("PRAGMA temp_store=MEMORY;")
    scon.execute("""
        CREATE TABLE shipments (
            shipment_id INTEGER PRIMARY KEY,
            year INTEGER,
            region TEXT,
            event_date TEXT,
            depot_id TEXT,
            carrier_code TEXT,
            sku_category TEXT,
            temp_c REAL,
            sla_max_temp_c REAL,
            transit_hours REAL,
            cargo_value_usd REAL,
            freight_cost_usd REAL,
            excursion_flag INTEGER,
            priority_tier TEXT
        )
    """)
    # Stream batches from DuckDB into SQLite
    rel = con.execute(f"""
        SELECT shipment_id, CAST(year AS INTEGER), region, CAST(event_date AS VARCHAR),
               depot_id, carrier_code, sku_category, temp_c, sla_max_temp_c,
               transit_hours, cargo_value_usd, freight_cost_usd, excursion_flag, priority_tier
        FROM read_parquet('{pq_glob}', hive_partitioning=true)
    """)
    while True:
        batch = rel.fetchmany(50_000)
        if not batch:
            break
        scon.executemany(
            "INSERT INTO shipments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            batch,
        )
    scon.execute("CREATE INDEX idx_shipments_yr_reg_dt ON shipments(year, region, event_date);")
    scon.execute("CREATE INDEX idx_shipments_sku_exc ON shipments(sku_category, excursion_flag);")
    scon.commit()
    scon.close()
    con.close()
    t_sq = time.perf_counter() - t_sq0

    pq_total_mb = round(sum(p["size_mb"] for p in partition_stats), 2)
    csv_mb = round(CSV_PATH.stat().st_size / (1024 * 1024), 2)
    sqlite_mb = round(SQLITE_PATH.stat().st_size / (1024 * 1024), 2)
    total_rgs = sum(p["row_groups"] for p in partition_stats)

    manifest = {
        "company": "Ironbark Cold-Chain Logistics",
        "total_rows": TOTAL_ROWS,
        "partitions": len(partition_stats),
        "total_row_groups": total_rgs,
        "row_group_size": 25_000,
        "storage_mb": {
            "parquet_lake": pq_total_mb,
            "csv_flat": csv_mb,
            "sqlite_indexed": sqlite_mb,
        },
        "compression_ratio": {
            "parquet_vs_csv": round(csv_mb / pq_total_mb, 2),
            "parquet_vs_sqlite": round(sqlite_mb / pq_total_mb, 2),
        },
        "build_sec": {
            "parquet_lake": round(t_pq, 2),
            "csv_export": round(t_csv, 2),
            "sqlite_build": round(t_sq, 2),
        },
        "partition_stats": partition_stats,
    }
    MANIFEST_JSON.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    m = generate_all()
    print(json.dumps({k: v for k, v in m.items() if k != "partition_stats"}, indent=2))
