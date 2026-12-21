"""Benchmark & verify the Multimodal Lakehouse (Lance + LanceDB + DuckDB + Polars + Pandas).

Tests four core capabilities on the exact same 2,000-row multimodal dataset:
  1. Lance vs Parquet random row access (single point lookup + 64-sample training batch)
  2. Hybrid Search (Vector similarity + BM25 Full-Text Search + SQL metadata filter)
  3. Zero-Copy Analytics via DuckDB SQL, Polars, and Pandas on the same Lance table
  4. ACID Table Versioning & Time Travel (detect & roll back a corrupted labeling batch)
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import duckdb
import lance
import lancedb
import numpy as np
import pandas as pd
import polars as pl
import pyarrow.parquet as pq
from lancedb.rerankers import RRFReranker


def pct(vals: list[float], p: float) -> float:
    return round(float(np.percentile(vals, p)), 3)


def run_benchmark(root: Path) -> dict:
    data_dir = root / "data"
    results_dir = root / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    parquet_path = data_dir / "reef_surveys.parquet"
    lance_dir = data_dir / "solstice_lancedb"
    lance_table_uri = lance_dir / "reef_surveys.lance"

    db = lancedb.connect(str(lance_dir))
    tbl = db.open_table("reef_surveys")
    ds = lance.dataset(str(lance_table_uri))
    n_rows = ds.count_rows()

    rng = np.random.default_rng(6701)

    # ------------------------------------------------------------------
    # 1. Lance vs Parquet: Random Point Lookup (1 row with PNG + WAV)
    # ------------------------------------------------------------------
    point_ids = [int(x) for x in rng.integers(0, n_rows, size=60)]
    cols_mm = ["record_id", "site_id", "habitat_class", "water_temp_c", "image_png", "audio_wav"]

    # Warmup
    _ = ds.take([0], columns=cols_mm)
    _ = pq.read_table(parquet_path, columns=cols_mm).take([0])

    lance_point_ms = []
    for idx in point_ids:
        t0 = time.perf_counter()
        row = ds.take([idx], columns=cols_mm)
        assert row.num_rows == 1
        lance_point_ms.append((time.perf_counter() - t0) * 1000.0)

    pq_point_ms = []
    for idx in point_ids:
        t0 = time.perf_counter()
        pf = pq.ParquetFile(parquet_path)
        rg_size = pf.metadata.row_group(0).num_rows
        rg_idx = idx // rg_size
        local_idx = idx % rg_size
        rg_tbl = pf.read_row_group(rg_idx, columns=cols_mm)
        row = rg_tbl.take([local_idx])
        assert row.num_rows == 1
        pq_point_ms.append((time.perf_counter() - t0) * 1000.0)

    # ------------------------------------------------------------------
    # 2. Lance vs Parquet: Random 64-Sample Multimodal Training Batch
    # ------------------------------------------------------------------
    batch_iters = 20
    lance_batch_ms = []
    pq_batch_ms = []
    for _ in range(batch_iters):
        idxs = sorted(int(x) for x in rng.choice(n_rows, size=64, replace=False))

        t0 = time.perf_counter()
        b_la = ds.take(idxs, columns=cols_mm)
        assert b_la.num_rows == 64
        lance_batch_ms.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        b_pq = pq.read_table(parquet_path, columns=cols_mm).take(idxs)
        assert b_pq.num_rows == 64
        pq_batch_ms.append((time.perf_counter() - t0) * 1000.0)

    # Projection pushdown: metadata-only scan without reading PNG/WAV blobs
    t0 = time.perf_counter()
    meta_only = ds.to_table(columns=["record_id", "site_id", "water_temp_c", "bleaching_risk"])
    lance_proj_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    point_speedup = round(float(np.median(pq_point_ms)) / max(1e-6, float(np.median(lance_point_ms))), 1)
    batch_speedup = round(float(np.median(pq_batch_ms)) / max(1e-6, float(np.median(lance_batch_ms))), 1)

    # ------------------------------------------------------------------
    # 3. Hybrid Search: Vector + BM25 Full-Text + SQL Metadata Filter
    # ------------------------------------------------------------------
    # Pick a high-risk bleached coral embedding as query anchor
    bleached_sample = tbl.search().where("habitat_class = 'bleached_coral' AND bleaching_risk = 'HIGH'").limit(1).to_list()[0]
    query_vec = bleached_sample["embedding"]
    query_text = "bleaching thermal stress propeller"

    t0 = time.perf_counter()
    vec_hits = (
        tbl.search(query_vec, vector_column_name="embedding")
        .select(["record_id", "site_id", "habitat_class", "water_temp_c", "bleaching_risk", "acoustic_event"])
        .limit(5)
        .to_list()
    )
    vec_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    t0 = time.perf_counter()
    fts_hits = (
        tbl.search(query_text, query_type="fts")
        .select(["record_id", "site_id", "habitat_class", "water_temp_c", "bleaching_risk", "field_notes"])
        .limit(5)
        .to_list()
    )
    fts_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    t0 = time.perf_counter()
    hybrid_hits = (
        tbl.search(query_type="hybrid", vector_column_name="embedding")
        .vector(query_vec)
        .text(query_text)
        .where("water_temp_c >= 29.5 AND bleaching_risk = 'HIGH'", prefilter=True)
        .rerank(RRFReranker())
        .select(["record_id", "site_id", "region", "habitat_class", "water_temp_c", "bleaching_risk", "acoustic_event", "field_notes", "image_png", "audio_wav"])
        .limit(5)
        .to_list()
    )
    hybrid_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    hybrid_summary = [
        {
            "record_id": r["record_id"],
            "site_id": r["site_id"],
            "region": r["region"],
            "habitat_class": r["habitat_class"],
            "water_temp_c": round(float(r["water_temp_c"]), 2),
            "bleaching_risk": r["bleaching_risk"],
            "acoustic_event": r["acoustic_event"],
            "png_kb": round(len(r["image_png"]) / 1024.0, 1),
            "wav_kb": round(len(r["audio_wav"]) / 1024.0, 1),
            "rrf_score": round(float(r.get("_relevance_score", 0.0)), 4),
        }
        for r in hybrid_hits
    ]

    # ------------------------------------------------------------------
    # 4. Zero-Copy Analytics: DuckDB SQL + Polars + Pandas on Same Lance
    # ------------------------------------------------------------------
    # DuckDB queries Lance via Arrow zero-copy (metadata columns only, skipping PNG/WAV)
    t0 = time.perf_counter()
    lance_arrow = ds.to_table(
        columns=["record_id", "site_id", "region", "habitat_class", "water_temp_c", "depth_m", "bleaching_risk", "transect_km"]
    )
    con = duckdb.connect()
    con.register("reef_surveys", lance_arrow)
    duckdb_rows = con.execute("""
        SELECT
            region,
            habitat_class,
            COUNT(*) AS survey_count,
            ROUND(AVG(water_temp_c), 2) AS avg_temp_c,
            SUM(CASE WHEN bleaching_risk = 'HIGH' THEN 1 ELSE 0 END) AS high_risk_cnt
        FROM reef_surveys
        GROUP BY region, habitat_class
        ORDER BY high_risk_cnt DESC, avg_temp_c DESC
        LIMIT 8
    """).fetchall()
    duckdb_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # Polars zero-copy from Arrow
    t0 = time.perf_counter()
    pl_df = pl.from_arrow(lance_arrow)
    pl_agg = (
        pl_df.group_by("site_id")
        .agg([
            pl.len().alias("surveys"),
            pl.col("water_temp_c").mean().round(2).alias("mean_temp_c"),
            (pl.col("bleaching_risk") == "HIGH").sum().alias("high_risk"),
            pl.col("transect_km").sum().round(1).alias("total_km"),
        ])
        .sort("high_risk", descending=True)
    )
    polars_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # Pandas export for quick curation
    t0 = time.perf_counter()
    pd_df = lance_arrow.to_pandas()
    pd_high_pct = round(float((pd_df["bleaching_risk"] == "HIGH").mean() * 100.0), 1)
    pandas_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # ------------------------------------------------------------------
    # 5. ACID Versioning & Time Travel (Rollback a Bad Labeling Batch)
    # ------------------------------------------------------------------
    v_before = tbl.version
    high_v_before = tbl.count_rows("site_id = 'REEF-SOUTH-03' AND bleaching_risk = 'HIGH'")

    # Simulate faulty vision-labeling job overwriting REEF-SOUTH-03 risk to LOW
    tbl.update(where="site_id = 'REEF-SOUTH-03'", values={"bleaching_risk": "LOW"})
    v_corrupt = tbl.version
    high_v_corrupt = tbl.count_rows("site_id = 'REEF-SOUTH-03' AND bleaching_risk = 'HIGH'")

    # Time-travel read of v_before without mutating current table
    tbl.checkout(v_before)
    high_time_travel = tbl.count_rows("site_id = 'REEF-SOUTH-03' AND bleaching_risk = 'HIGH'")

    # Restore clean version as new latest version (ACID rollback)
    tbl.restore()
    v_restored = tbl.version
    high_v_restored = tbl.count_rows("site_id = 'REEF-SOUTH-03' AND bleaching_risk = 'HIGH'")

    versions_list = [
        {"version": v["version"], "timestamp": str(v["timestamp"])}
        for v in tbl.list_versions()
    ]

    result = {
        "dataset": {
            "n_rows": n_rows,
            "parquet_size_mb": round(parquet_path.stat().st_size / (1024 * 1024), 2),
            "lance_size_mb": round(sum(p.stat().st_size for p in lance_dir.rglob("*") if p.is_file()) / (1024 * 1024), 2),
        },
        "random_access": {
            "point_lookup_samples": len(point_ids),
            "lance_point_p50_ms": pct(lance_point_ms, 50),
            "lance_point_p95_ms": pct(lance_point_ms, 95),
            "parquet_point_p50_ms": pct(pq_point_ms, 50),
            "parquet_point_p95_ms": pct(pq_point_ms, 95),
            "point_speedup_x": point_speedup,
            "batch_size": 64,
            "batch_iters": batch_iters,
            "lance_batch_p50_ms": pct(lance_batch_ms, 50),
            "lance_batch_p95_ms": pct(lance_batch_ms, 95),
            "parquet_batch_p50_ms": pct(pq_batch_ms, 50),
            "parquet_batch_p95_ms": pct(pq_batch_ms, 95),
            "batch_speedup_x": batch_speedup,
            "lance_projection_only_ms": lance_proj_ms,
            "projection_rows": meta_only.num_rows,
        },
        "search": {
            "query_text": query_text,
            "vector_only_ms": vec_ms,
            "vector_top1_habitat": vec_hits[0]["habitat_class"],
            "fts_only_ms": fts_ms,
            "fts_top1_id": fts_hits[0]["record_id"],
            "hybrid_ms": hybrid_ms,
            "hybrid_top5": hybrid_summary,
        },
        "analytics": {
            "duckdb_ms": duckdb_ms,
            "duckdb_top_rows": [
                {
                    "region": r[0],
                    "habitat_class": r[1],
                    "survey_count": int(r[2]),
                    "avg_temp_c": float(r[3]),
                    "high_risk_cnt": int(r[4]),
                }
                for r in duckdb_rows
            ],
            "polars_ms": polars_ms,
            "polars_sites": pl_agg.to_dicts(),
            "pandas_ms": pandas_ms,
            "pandas_high_risk_pct": pd_high_pct,
        },
        "versioning": {
            "clean_version": v_before,
            "high_risk_clean": high_v_before,
            "corrupt_version": v_corrupt,
            "high_risk_corrupt": high_v_corrupt,
            "high_risk_time_travel": high_time_travel,
            "restored_version": v_restored,
            "high_risk_restored": high_v_restored,
            "total_versions": len(versions_list),
        },
    }

    (results_dir / "benchmark_results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    res = run_benchmark(Path(__file__).resolve().parent.parent)
    print(json.dumps(res, indent=2))
