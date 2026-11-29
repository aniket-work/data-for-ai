#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Load insurance CSVs into DuckDB and expose OSSIE field-name views.

Physical CSV columns stay as-is in base tables (*_raw / file leaf names).
Views named after OSSIE datasets alias columns to the OSSIE field names so
MetricFlow measures compiled from OSSIE metric SQL resolve without inventing KPIs.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

try:
    import duckdb
except ImportError:  # pragma: no cover
    print("error: duckdb required (see requirements.txt)", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]

# OSSIE dataset name → (csv stem, list of (ossie_field, physical_column))
DATASET_VIEWS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "adjuster": (
        "adjusters",
        [
            ("adjuster_id", "adjuster_id"),
            ("adjuster_name", "name"),
            ("geographic_region", "region"),
            ("professional_level", "level"),
        ],
    ),
    "claim": (
        "claims",
        [
            ("claim_id", "claim_id"),
            ("policy_id", "policy_id"),
            ("incident_id", "incident_id"),
            ("adjuster_id", "adjuster_id"),
            ("claim_status", "status"),
            ("filed_date", "filed_on"),
            ("settlement_date", "settled_on"),
            ("days_to_settlement", "settlement_days"),
            ("reserve_amount", "reserve_amount"),
            ("service_level_agreement_breached", "sla_breached"),
        ],
    ),
    "customer": (
        "customers",
        [
            ("customer_id", "customer_id"),
            ("full_name", "name"),
            ("business_segment", "segment"),
            ("customer_status", "status"),
        ],
    ),
    "incident": (
        "incidents",
        [
            ("incident_id", "incident_id"),
            ("customer_id", "customer_id"),
            ("incident_type", "incident_type"),
            ("occurrence_date", "occurred_on"),
            ("city", "city"),
        ],
    ),
    "insurance_policy": (
        "policies",
        [
            ("policy_id", "policy_id"),
            ("customer_id", "customer_id"),
            ("product_type", "product_type"),
            ("policy_status", "status"),
            ("annual_premium", "annual_premium"),
            ("effective_date", "effective_date"),
        ],
    ),
}


def load(data_dir: Path, db_path: Path) -> None:
    data_dir = data_dir.resolve()
    db_path = db_path.resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    try:
        for dataset, (csv_stem, columns) in DATASET_VIEWS.items():
            csv_path = data_dir / f"{csv_stem}.csv"
            if not csv_path.is_file():
                raise FileNotFoundError(f"missing CSV: {csv_path}")
            base = f"_{csv_stem}_raw"
            con.execute(
                f"CREATE TABLE {base} AS SELECT * FROM read_csv_auto(?, header=true)",
                [str(csv_path)],
            )
            # Also keep the physical table name for debugging / raw SQL.
            con.execute(f"CREATE OR REPLACE VIEW {csv_stem} AS SELECT * FROM {base}")
            selects = ", ".join(f'{phys} AS "{ossie}"' for ossie, phys in columns)
            con.execute(f'CREATE OR REPLACE VIEW "{dataset}" AS SELECT {selects} FROM {base}')
            n = con.execute(f"SELECT COUNT(*) FROM \"{dataset}\"").fetchone()[0]
            print(f"  view {dataset}: {n} rows ← {csv_path.name}")

        # MetricFlow requires a configured time spine (runtime infra, not a KPI).
        con.execute(
            """
            CREATE OR REPLACE TABLE mf_time_spine AS
            SELECT date_day
            FROM generate_series(
                DATE '2020-01-01',
                DATE '2030-12-31',
                INTERVAL 1 DAY
            ) AS t(date_day)
            """
        )
        n_spine = con.execute("SELECT COUNT(*) FROM mf_time_spine").fetchone()[0]
        print(f"  table mf_time_spine: {n_spine} days (MetricFlow time spine)")
    finally:
        con.close()
    print(f"ok  duckdb → {os.path.relpath(db_path)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=ROOT / "data",
        help="Directory of insurance CSVs",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=ROOT / "insurance.duckdb",
        help="Output DuckDB path",
    )
    args = parser.parse_args()
    load(args.data_dir, args.db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
