#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the Northvane lakehouse on local disk with two open table formats.

- Apache Iceberg (PyIceberg, SQLite catalog): reference tables, shipments and
  warranty claims. Claims are committed month by month, so every month is an
  Iceberg snapshot. In July the service team starts recording the pump lot,
  so the claims schema evolves (a new column, no rewrite of old files).
- Delta Lake (delta-rs): connected-appliance fault events, written as one
  micro-batch per month by scripts/stream_telemetry.py.

Everything lives under lakehouse/ as Parquet files plus open metadata.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.csv as pacsv
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.transforms import MonthTransform
from pyiceberg.types import DateType, DoubleType, IntegerType, NestedField, StringType

ROOT = Path(__file__).resolve().parents[1]
LAKE = ROOT / "lakehouse"
WAREHOUSE = LAKE / "warehouse"
NS = "northvane"


def catalog() -> SqlCatalog:
    return SqlCatalog(
        "northvane",
        uri=f"sqlite:///{LAKE / 'catalog.db'}",
        warehouse=WAREHOUSE.as_uri(),
    )


def read_csv(name: str, types: dict | None = None) -> pa.Table:
    opts = pacsv.ConvertOptions(column_types=types or {}, strings_can_be_null=True)
    return pacsv.read_csv(ROOT / "data" / name, convert_options=opts)


def main() -> int:
    if LAKE.exists():
        shutil.rmtree(LAKE)
    WAREHOUSE.mkdir(parents=True)
    cat = catalog()
    cat.create_namespace(NS)

    for name in ("suppliers", "components", "products", "product_components", "failure_modes"):
        t = read_csv(f"{name}.csv")
        tbl = cat.create_table(f"{NS}.{name}", schema=t.schema)
        tbl.append(t)
        print(f"iceberg  {NS}.{name:<20} {t.num_rows:>5} rows   1 snapshot")

    ship = read_csv("shipments.csv", {"ship_month": pa.date32(), "units_shipped": pa.int32()})
    ship_schema = Schema(
        NestedField(1, "ship_month", DateType(), required=False),
        NestedField(2, "product_id", StringType(), required=False),
        NestedField(3, "region", StringType(), required=False),
        NestedField(4, "units_shipped", IntegerType(), required=False),
    )
    tbl = cat.create_table(f"{NS}.shipments", schema=ship_schema)
    months = sorted(set(ship.column("ship_month").to_pylist()))
    for m in months:
        mask = pa.compute.equal(ship.column("ship_month"), pa.scalar(m, pa.date32()))
        tbl.append(ship.filter(mask))
    print(f"iceberg  {NS}.shipments            {ship.num_rows:>5} rows   {len(months)} snapshots (one per month)")

    claims = read_csv("warranty_claims.csv", {"claim_date": pa.date32(), "claim_cost": pa.float64()})
    base_schema = Schema(
        NestedField(1, "claim_id", StringType(), required=False),
        NestedField(2, "claim_date", DateType(), required=False),
        NestedField(3, "product_id", StringType(), required=False),
        NestedField(4, "region", StringType(), required=False),
        NestedField(5, "failure_code", StringType(), required=False),
        NestedField(6, "component_id", StringType(), required=False),
        NestedField(7, "claim_cost", DoubleType(), required=False),
    )
    spec = PartitionSpec(PartitionField(source_id=2, field_id=1000, transform=MonthTransform(), name="claim_month"))
    tbl = cat.create_table(f"{NS}.warranty_claims", schema=base_schema, partition_spec=spec)
    month_key = pa.compute.strftime(claims.column("claim_date"), format="%Y-%m")
    evolved = False
    for m in sorted(set(month_key.to_pylist())):
        batch = claims.filter(pa.compute.equal(month_key, m))
        if m >= "2026-07" and not evolved:
            with tbl.update_schema() as upd:
                upd.add_column("pump_lot", StringType(), doc="Drain pump production lot, recorded from July 2026")
            evolved = True
            print("iceberg  schema evolution: warranty_claims + pump_lot (old files untouched)")
        if evolved:
            tbl = cat.load_table(f"{NS}.warranty_claims")
            tbl.append(batch.select([f.name for f in tbl.schema().fields]))
        else:
            tbl.append(batch.drop_columns(["pump_lot"]))
    snaps = len(cat.load_table(f"{NS}.warranty_claims").snapshots())
    print(f"iceberg  {NS}.warranty_claims      {claims.num_rows:>5} rows   {snaps} snapshots (one per month)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
