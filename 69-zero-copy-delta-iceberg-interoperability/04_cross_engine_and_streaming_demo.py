"""Step 4: Query the single Parquet copy across 3 engines, stream 15,000 new rows + MV refresh, and re-verify."""
from __future__ import annotations

import importlib.util
import json
import os
import threading
import time
from pathlib import Path

import deltalake as dl
import duckdb
import httpx
import polars as pl
import uvicorn
from pyiceberg.table import StaticTable

from common import (
    CORRIDOR_MV_DELTA,
    ICEBERG_META_DIR,
    RESULTS_JSON,
    SHIPMENTS_DELTA,
    dir_size_bytes,
    file_inode_map,
    generate_shipments_batch,
)


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s1 = _load("s1", "01_write_delta_lakehouse.py")
s2 = _load("s2", "02_uniform_iceberg_bridge.py")
s3 = _load("s3", "03_interop_catalog_server.py")


def start_server_in_thread(port: int = 8569) -> uvicorn.Server:
    cfg = uvicorn.Config(s3.app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(cfg)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(50):
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/v1/config", timeout=0.5)
            if r.status_code == 200:
                return server
        except Exception:
            time.sleep(0.1)
    raise RuntimeError("Catalog server failed to start")


def query_all_engines(base_url: str) -> dict:
    # 1. Polars via Delta Lake (_delta_log)
    t0 = time.perf_counter()
    pl_df = (
        pl.scan_delta(str(SHIPMENTS_DELTA))
        .select([
            pl.len().alias("rows"),
            pl.col("freight_revenue_usd").sum().alias("rev"),
            pl.col("demurrage_fee_usd").sum().alias("dem"),
            pl.col("temp_breach").sum().alias("breaches"),
            pl.col("transit_hours").mean().alias("avg_hrs"),
        ])
        .collect()
    )
    pl_ms = round((time.perf_counter() - t0) * 1000, 1)
    pl_row = pl_df.row(0, named=True)

    # 2. PyIceberg via local Iceberg REST Catalog Open API
    t0 = time.perf_counter()
    rest_resp = httpx.get(f"{base_url}/v1/namespaces/tidecrest/tables/shipments", timeout=5.0).json()
    meta_loc = rest_resp["metadata-location"]
    itbl = StaticTable.from_metadata(meta_loc)
    ice_arrow = itbl.scan(
        selected_fields=("freight_revenue_usd", "demurrage_fee_usd", "temp_breach", "transit_hours")
    ).to_arrow()
    ice_pl = pl.from_arrow(ice_arrow)
    ice_row = ice_pl.select([
        pl.len().alias("rows"),
        pl.col("freight_revenue_usd").sum().alias("rev"),
        pl.col("demurrage_fee_usd").sum().alias("dem"),
        pl.col("temp_breach").sum().alias("breaches"),
        pl.col("transit_hours").mean().alias("avg_hrs"),
    ]).row(0, named=True)
    ice_ms = round((time.perf_counter() - t0) * 1000, 1)
    ice_files = [os.path.abspath(t.file.file_path.replace("file://", "")) for t in itbl.scan().plan_files()]

    # 3. DuckDB via delta_scan AND iceberg_scan on the exact same files
    con = duckdb.connect()
    con.execute("INSTALL delta; LOAD delta; INSTALL iceberg; LOAD iceberg;")

    t0 = time.perf_counter()
    dk_delta = con.execute(
        f"SELECT count(*), sum(freight_revenue_usd), sum(demurrage_fee_usd), "
        f"sum(CASE WHEN temp_breach THEN 1 ELSE 0 END), avg(transit_hours) "
        f"FROM delta_scan('{SHIPMENTS_DELTA}')"
    ).fetchone()
    dk_delta_ms = round((time.perf_counter() - t0) * 1000, 1)

    t0 = time.perf_counter()
    clean_meta = meta_loc.replace("file://", "")
    dk_ice = con.execute(
        f"SELECT count(*), sum(freight_revenue_usd), sum(demurrage_fee_usd), "
        f"sum(CASE WHEN temp_breach THEN 1 ELSE 0 END), avg(transit_hours) "
        f"FROM iceberg_scan('{clean_meta}')"
    ).fetchone()
    dk_ice_ms = round((time.perf_counter() - t0) * 1000, 1)

    # Also verify Materialized View via Iceberg REST Catalog + Delta Sharing
    mv_rest = httpx.get(f"{base_url}/v1/namespaces/tidecrest/tables/corridor_sla_mv", timeout=5.0).json()
    mv_meta = mv_rest["metadata-location"].replace("file://", "")
    mv_ice_sum = con.execute(f"SELECT count(*), sum(shipment_count), sum(total_freight_revenue_usd) FROM iceberg_scan('{mv_meta}')").fetchone()
    mv_delta_sum = con.execute(f"SELECT count(*), sum(shipment_count), sum(total_freight_revenue_usd) FROM delta_scan('{CORRIDOR_MV_DELTA}')").fetchone()

    # Delta Sharing protocol check
    ds_resp = httpx.post(f"{base_url}/shares/tidecrest_share/schemas/maritime/tables/shipments/query", timeout=5.0)
    ds_files = [json.loads(line)["file"]["url"] for line in ds_resp.text.strip().splitlines() if '"file"' in line]

    dt = dl.DeltaTable(str(SHIPMENTS_DELTA))
    delta_files = [os.path.abspath(u.replace("file://", "")) for u in dt.file_uris()]
    ds_clean = [os.path.abspath(u.replace("file://", "")) for u in ds_files]

    inodes_delta = file_inode_map(delta_files)
    inodes_iceberg = file_inode_map(ice_files)
    inodes_sharing = file_inode_map(ds_clean)
    all_inodes_match = (inodes_delta == inodes_iceberg == inodes_sharing)

    engines = [
        {
            "engine": "Polars",
            "protocol": "Delta Lake (_delta_log)",
            "row_count": int(pl_row["rows"]),
            "total_revenue_usd": round(float(pl_row["rev"]), 2),
            "total_demurrage_usd": round(float(pl_row["dem"]), 2),
            "temp_breach_count": int(pl_row["breaches"]),
            "avg_transit_hours": round(float(pl_row["avg_hrs"]), 2),
            "query_ms": pl_ms,
        },
        {
            "engine": "PyIceberg",
            "protocol": "Iceberg REST Catalog API",
            "row_count": int(ice_row["rows"]),
            "total_revenue_usd": round(float(ice_row["rev"]), 2),
            "total_demurrage_usd": round(float(ice_row["dem"]), 2),
            "temp_breach_count": int(ice_row["breaches"]),
            "avg_transit_hours": round(float(ice_row["avg_hrs"]), 2),
            "query_ms": ice_ms,
        },
        {
            "engine": "DuckDB (Delta)",
            "protocol": "DuckDB delta_scan()",
            "row_count": int(dk_delta[0]),
            "total_revenue_usd": round(float(dk_delta[1]), 2),
            "total_demurrage_usd": round(float(dk_delta[2]), 2),
            "temp_breach_count": int(dk_delta[3]),
            "avg_transit_hours": round(float(dk_delta[4]), 2),
            "query_ms": dk_delta_ms,
        },
        {
            "engine": "DuckDB (Iceberg)",
            "protocol": "DuckDB iceberg_scan()",
            "row_count": int(dk_ice[0]),
            "total_revenue_usd": round(float(dk_ice[1]), 2),
            "total_demurrage_usd": round(float(dk_ice[2]), 2),
            "temp_breach_count": int(dk_ice[3]),
            "avg_transit_hours": round(float(dk_ice[4]), 2),
            "query_ms": dk_ice_ms,
        },
    ]

    ref = engines[0]
    for e in engines[1:]:
        assert e["row_count"] == ref["row_count"], f"Row mismatch: {e} vs {ref}"
        assert abs(e["total_revenue_usd"] - ref["total_revenue_usd"]) < 0.02, f"Rev mismatch: {e}"
        assert abs(e["total_demurrage_usd"] - ref["total_demurrage_usd"]) < 0.02, f"Dem mismatch: {e}"
        assert e["temp_breach_count"] == ref["temp_breach_count"], f"Breach mismatch: {e}"

    return {
        "shipments_delta_version": dt.version(),
        "shipments_file_count": len(delta_files),
        "all_inodes_match": all_inodes_match,
        "engines": engines,
        "materialized_view": {
            "groups": int(mv_ice_sum[0]),
            "total_shipments_iceberg": int(mv_ice_sum[1]),
            "total_shipments_delta": int(mv_delta_sum[1]),
            "total_revenue_iceberg_usd": round(float(mv_ice_sum[2]), 2),
            "total_revenue_delta_usd": round(float(mv_delta_sum[2]), 2),
            "exact_match": int(mv_ice_sum[1]) == int(mv_delta_sum[1]) == ref["row_count"],
        },
    }


def main() -> None:
    port = 8569
    base_url = f"http://127.0.0.1:{port}"
    server = start_server_in_thread(port)
    try:
        v0 = query_all_engines(base_url)
        print(f"[Step 4a] v0 Verified: {v0['engines'][0]['row_count']:,} rows | 0.00% drift across all engines | identical_inodes={v0['all_inodes_match']}")

        # Live streaming append: 15,000 new arrivals on 2026-12-01
        t_stream = time.perf_counter()
        stream_batch = generate_shipments_batch(
            start_id=250_001,
            n_rows=15_000,
            seed=6999,
            corridor_index=None,
            dates=["2026-12-01"],
        )
        dl.write_deltalake(str(SHIPMENTS_DELTA), stream_batch, mode="append")
        stream_write_ms = round((time.perf_counter() - t_stream) * 1000, 1)

        mv_info = s1.recompute_materialized_view()
        sync_res = s2.sync_all(replace_mv=True)

        v1 = query_all_engines(base_url)
        v1["stream_append_rows"] = 15_000
        v1["stream_write_ms"] = stream_write_ms
        v1["mv_refresh_ms"] = mv_info["mv_refresh_ms"]
        v1["incremental_sync_ms"] = round(sync_res["shipments"]["sync_ms"] + sync_res["corridor_sla_mv"]["sync_ms"], 1)

        pq_bytes = dir_size_bytes(SHIPMENTS_DELTA, ".parquet") + dir_size_bytes(CORRIDOR_MV_DELTA, ".parquet")
        dlog_bytes = dir_size_bytes(SHIPMENTS_DELTA / "_delta_log") + dir_size_bytes(CORRIDOR_MV_DELTA / "_delta_log")
        ice_bytes = dir_size_bytes(ICEBERG_META_DIR)
        ice_pq_bytes = dir_size_bytes(ICEBERG_META_DIR, ".parquet")

        single_copy_total = pq_bytes + dlog_bytes + ice_bytes
        three_copy_etl = pq_bytes * 3 + dlog_bytes * 3
        saved_pct = (1.0 - single_copy_total / three_copy_etl) * 100.0

        con = duckdb.connect()
        con.execute("INSTALL delta; LOAD delta;")
        corridor_rows = con.execute(
            f"SELECT corridor, count(*), sum(teu_count), round(sum(freight_revenue_usd), 2), "
            f"round(sum(demurrage_fee_usd), 2), sum(CASE WHEN temp_breach THEN 1 ELSE 0 END) "
            f"FROM delta_scan('{SHIPMENTS_DELTA}') GROUP BY corridor ORDER BY corridor"
        ).fetchall()

        results = {
            "company": "Tidecrest Maritime",
            "v0_initial": v0,
            "v1_after_streaming": v1,
            "storage_comparison": {
                "single_copy_parquet_bytes": pq_bytes,
                "single_copy_parquet_mb": round(pq_bytes / (1024 * 1024), 2),
                "delta_log_kb": round(dlog_bytes / 1024.0, 1),
                "iceberg_metadata_kb": round(ice_bytes / 1024.0, 1),
                "iceberg_parquet_bytes_copied": ice_pq_bytes,
                "metadata_overhead_pct": round((ice_bytes / pq_bytes) * 100.0, 3),
                "single_copy_total_mb": round(single_copy_total / (1024 * 1024), 2),
                "three_copy_etl_mb": round(three_copy_etl / (1024 * 1024), 2),
                "storage_saved_pct": round(saved_pct, 2),
            },
            "corridors": [
                {
                    "corridor": r[0],
                    "shipments": int(r[1]),
                    "teus": int(r[2]),
                    "revenue_usd": float(r[3]),
                    "demurrage_usd": float(r[4]),
                    "breaches": int(r[5]),
                }
                for r in corridor_rows
            ],
        }
        RESULTS_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")

        print(f"[Step 4b] v1 Verified after +15,000 streaming rows: {v1['engines'][0]['row_count']:,} rows | 0.00% drift")
        print(f"  Incremental Iceberg sync : {v1['incremental_sync_ms']:.1f} ms | Parquet bytes copied: {ice_pq_bytes}")
        print(f"  Storage: 1-copy={results['storage_comparison']['single_copy_total_mb']:.2f} MB vs 3-copy ETL={results['storage_comparison']['three_copy_etl_mb']:.2f} MB ({saved_pct:.1f}% saved)")
        print(f"  Iceberg metadata overhead: {results['storage_comparison']['iceberg_metadata_kb']:.1f} KB ({results['storage_comparison']['metadata_overhead_pct']:.3f}% of Parquet size)")
    finally:
        server.should_exit = True


if __name__ == "__main__":
    main()
