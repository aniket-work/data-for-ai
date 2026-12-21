"""Step 1: Write ONE physical copy of Parquet files into Delta Lake (shipments + materialized view)."""
from __future__ import annotations

import shutil
import time

import deltalake as dl
import polars as pl

from common import (
    CATALOG_DB,
    CORRIDOR_MV_DELTA,
    CORRIDORS,
    DATA_DIR,
    ICEBERG_META_DIR,
    LAKEHOUSE_DIR,
    MV_ARROW_SCHEMA,
    SHIPMENTS_DELTA,
    dir_size_bytes,
    generate_shipments_batch,
)


def recompute_materialized_view() -> dict:
    """Recompute the corridor_sla_mv Delta materialized view from the single shipments table."""
    t0 = time.perf_counter()
    df = (
        pl.scan_delta(str(SHIPMENTS_DELTA))
        .group_by(["corridor", "cargo_class"])
        .agg([
            pl.len().cast(pl.Int64).alias("shipment_count"),
            pl.col("teu_count").sum().cast(pl.Int64).alias("total_teus"),
            pl.col("freight_revenue_usd").sum().round(2).alias("total_freight_revenue_usd"),
            pl.col("demurrage_fee_usd").sum().round(2).alias("total_demurrage_usd"),
            pl.col("temp_breach").sum().cast(pl.Int64).alias("temp_breach_count"),
            pl.col("transit_hours").mean().round(2).alias("avg_transit_hours"),
        ])
        .sort(["corridor", "cargo_class"])
        .collect()
    )
    arrow_mv = df.to_arrow().cast(MV_ARROW_SCHEMA)
    dl.write_deltalake(str(CORRIDOR_MV_DELTA), arrow_mv, mode="overwrite")
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {"mv_rows": df.height, "mv_refresh_ms": elapsed_ms}


def main() -> None:
    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)
    LAKEHOUSE_DIR.mkdir(parents=True, exist_ok=True)
    ICEBERG_META_DIR.mkdir(parents=True, exist_ok=True)
    if CATALOG_DB.exists():
        CATALOG_DB.unlink()

    t0 = time.perf_counter()
    rows_per_corridor = 62_500  # 4 corridors x 62,500 = 250,000 rows across 4 Parquet files
    for idx in range(len(CORRIDORS)):
        batch = generate_shipments_batch(
            start_id=1 + idx * rows_per_corridor,
            n_rows=rows_per_corridor,
            seed=6900 + idx,
            corridor_index=idx,
        )
        mode = "overwrite" if idx == 0 else "append"
        dl.write_deltalake(str(SHIPMENTS_DELTA), batch, mode=mode)

    write_ms = round((time.perf_counter() - t0) * 1000, 1)
    mv_info = recompute_materialized_view()

    dt = dl.DeltaTable(str(SHIPMENTS_DELTA))
    mv_dt = dl.DeltaTable(str(CORRIDOR_MV_DELTA))
    parquet_bytes = dir_size_bytes(SHIPMENTS_DELTA, ".parquet") + dir_size_bytes(CORRIDOR_MV_DELTA, ".parquet")
    delta_log_bytes = dir_size_bytes(SHIPMENTS_DELTA / "_delta_log") + dir_size_bytes(CORRIDOR_MV_DELTA / "_delta_log")

    print(f"[Step 1] Wrote Delta Lakehouse in {write_ms:.1f} ms")
    print(f"  shipments       : version={dt.version()}, files={len(dt.file_uris())}, rows=250,000")
    print(f"  corridor_sla_mv : version={mv_dt.version()}, files={len(mv_dt.file_uris())}, rows={mv_info['mv_rows']}")
    print(f"  Parquet bytes   : {parquet_bytes:,} ({parquet_bytes / (1024*1024):.2f} MB)")
    print(f"  _delta_log bytes: {delta_log_bytes:,} ({delta_log_bytes / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
