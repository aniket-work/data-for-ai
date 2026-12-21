"""Step 2: UniForm-style zero-copy metadata translator (Delta _delta_log -> Iceberg v2 metadata)."""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Dict

import deltalake as dl
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.schema import Schema
from pyiceberg.types import BooleanType, DoubleType, LongType, NestedField, StringType

from common import (
    CATALOG_DB,
    CORRIDOR_MV_DELTA,
    ICEBERG_META_DIR,
    SHIPMENTS_DELTA,
    dir_size_bytes,
    file_inode_map,
)

SHIPMENTS_ICEBERG_SCHEMA = Schema(
    NestedField(1, "shipment_id", LongType(), required=False),
    NestedField(2, "corridor", StringType(), required=False),
    NestedField(3, "origin_port", StringType(), required=False),
    NestedField(4, "dest_port", StringType(), required=False),
    NestedField(5, "cargo_class", StringType(), required=False),
    NestedField(6, "teu_count", LongType(), required=False),
    NestedField(7, "freight_revenue_usd", DoubleType(), required=False),
    NestedField(8, "demurrage_fee_usd", DoubleType(), required=False),
    NestedField(9, "reefer_temp_c", DoubleType(), required=False),
    NestedField(10, "temp_breach", BooleanType(), required=False),
    NestedField(11, "transit_hours", DoubleType(), required=False),
    NestedField(12, "cleared_customs", BooleanType(), required=False),
    NestedField(13, "event_date", StringType(), required=False),
)

MV_ICEBERG_SCHEMA = Schema(
    NestedField(1, "corridor", StringType(), required=False),
    NestedField(2, "cargo_class", StringType(), required=False),
    NestedField(3, "shipment_count", LongType(), required=False),
    NestedField(4, "total_teus", LongType(), required=False),
    NestedField(5, "total_freight_revenue_usd", DoubleType(), required=False),
    NestedField(6, "total_demurrage_usd", DoubleType(), required=False),
    NestedField(7, "temp_breach_count", LongType(), required=False),
    NestedField(8, "avg_transit_hours", DoubleType(), required=False),
)


def get_catalog() -> SqlCatalog:
    ICEBERG_META_DIR.mkdir(parents=True, exist_ok=True)
    cat = SqlCatalog(
        "tidecrest_catalog",
        **{
            "uri": f"sqlite:///{CATALOG_DB}",
            "warehouse": f"file://{ICEBERG_META_DIR}",
        },
    )
    existing = {ns[0] for ns in cat.list_namespaces()}
    if "tidecrest" not in existing:
        cat.create_namespace("tidecrest")
    return cat


def sync_delta_to_iceberg(
    table_name: str,
    delta_path: Path,
    iceberg_schema: Schema,
    replace_existing: bool = False,
) -> Dict:
    """Register Delta's active Parquet files in Iceberg v2 metadata with ZERO bytes copied."""
    t0 = time.perf_counter()
    cat = get_catalog()
    ident = f"tidecrest.{table_name}"
    dt = dl.DeltaTable(str(delta_path))
    delta_files = [os.path.abspath(u.replace("file://", "")) for u in dt.file_uris()]

    existing_tables = {t[1] for t in cat.list_tables("tidecrest")}
    if table_name in existing_tables and replace_existing:
        cat.drop_table(ident)
        existing_tables.remove(table_name)

    if table_name not in existing_tables:
        itbl = cat.create_table(ident, schema=iceberg_schema)
        new_files = [f"file://{p}" for p in delta_files]
    else:
        itbl = cat.load_table(ident)
        already = {os.path.abspath(t.file.file_path.replace("file://", "")) for t in itbl.scan().plan_files()}
        new_files = [f"file://{p}" for p in delta_files if p not in already]

    if new_files:
        itbl.add_files(file_paths=new_files)
        itbl = cat.load_table(ident)

    iceberg_files = [os.path.abspath(t.file.file_path.replace("file://", "")) for t in itbl.scan().plan_files()]
    delta_inodes = file_inode_map(delta_files)
    iceberg_inodes = file_inode_map(iceberg_files)
    identical_inodes = delta_inodes == iceberg_inodes

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "table": table_name,
        "delta_version": dt.version(),
        "iceberg_snapshot_id": itbl.current_snapshot().snapshot_id if itbl.current_snapshot() else None,
        "metadata_location": itbl.metadata_location,
        "delta_file_count": len(delta_files),
        "iceberg_file_count": len(iceberg_files),
        "newly_registered_files": len(new_files),
        "identical_physical_inodes": identical_inodes,
        "parquet_bytes_duplicated": 0 if identical_inodes else -1,
        "sync_ms": elapsed_ms,
    }


def sync_all(replace_mv: bool = False) -> Dict:
    ship = sync_delta_to_iceberg("shipments", SHIPMENTS_DELTA, SHIPMENTS_ICEBERG_SCHEMA, replace_existing=False)
    mv = sync_delta_to_iceberg("corridor_sla_mv", CORRIDOR_MV_DELTA, MV_ICEBERG_SCHEMA, replace_existing=replace_mv)
    iceberg_meta_bytes = dir_size_bytes(ICEBERG_META_DIR)
    iceberg_parquet_bytes = dir_size_bytes(ICEBERG_META_DIR, ".parquet")
    return {
        "shipments": ship,
        "corridor_sla_mv": mv,
        "iceberg_metadata_bytes": iceberg_meta_bytes,
        "iceberg_parquet_bytes_copied": iceberg_parquet_bytes,
    }


def main() -> None:
    res = sync_all(replace_mv=True)
    print("[Step 2] UniForm Zero-Copy Metadata Translation complete:")
    for k in ("shipments", "corridor_sla_mv"):
        r = res[k]
        print(
            f"  {k:16s}: delta_v={r['delta_version']} -> iceberg_snap={r['iceberg_snapshot_id']} | "
            f"files={r['iceberg_file_count']} | identical_inodes={r['identical_physical_inodes']} | "
            f"sync={r['sync_ms']} ms"
        )
    print(f"  Iceberg metadata total : {res['iceberg_metadata_bytes']:,} bytes ({res['iceberg_metadata_bytes']/1024:.1f} KB)")
    print(f"  Parquet bytes copied   : {res['iceberg_parquet_bytes_copied']} bytes")


if __name__ == "__main__":
    main()
