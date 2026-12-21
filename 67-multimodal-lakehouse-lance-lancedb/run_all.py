"""Run the complete Lesson 67 Multimodal Lakehouse pipeline end-to-end."""
from __future__ import annotations

from pathlib import Path

from solstice.dataset_gen import generate_datasets
from solstice.benchmark import run_benchmark


def main() -> None:
    root = Path(__file__).resolve().parent
    print("=== [1/2] Generating 2,000 Multimodal Reef Surveys (PNG + WAV + Text + 128-d Embeddings) ===")
    gen = generate_datasets(root, n_rows=2000, seed=67)
    print(
        f"Rows: {gen['n_rows']} | Raw PNG: {gen['total_png_mb']} MB | Raw WAV: {gen['total_wav_mb']} MB | "
        f"Parquet: {gen['parquet_size_mb']} MB | LanceDB: {gen['lance_size_mb']} MB | Time: {gen['total_gen_sec']}s"
    )

    print("\n=== [2/2] Running Lance vs Parquet, Hybrid Search, DuckDB/Polars/Pandas, & Time Travel ===")
    res = run_benchmark(root)
    ra = res["random_access"]
    sr = res["search"]
    an = res["analytics"]
    vr = res["versioning"]

    print(
        f"Point Lookup (1 multimodal row):  Lance {ra['lance_point_p50_ms']} ms p50  vs  Parquet {ra['parquet_point_p50_ms']} ms p50  ({ra['point_speedup_x']}x faster)"
    )
    print(
        f"Training Batch (64 random rows):  Lance {ra['lance_batch_p50_ms']} ms p50  vs  Parquet {ra['parquet_batch_p50_ms']} ms p50  ({ra['batch_speedup_x']}x faster)"
    )
    print(f"Projection Pushdown (metadata):   Lance {ra['lance_projection_only_ms']} ms for {ra['projection_rows']} rows (zero PNG/WAV read)")
    print(
        f"Search Latencies:                 Vector {sr['vector_only_ms']} ms | BM25 FTS {sr['fts_only_ms']} ms | Hybrid+Filter+RRF {sr['hybrid_ms']} ms"
    )
    print(
        f"Zero-Copy Analytics:              DuckDB SQL {an['duckdb_ms']} ms | Polars {an['polars_ms']} ms | Pandas {an['pandas_ms']} ms"
    )
    print(
        f"ACID Time Travel (REEF-SOUTH-03): v{vr['clean_version']} ({vr['high_risk_clean']} HIGH) -> "
        f"v{vr['corrupt_version']} ({vr['high_risk_corrupt']} HIGH) -> restored v{vr['restored_version']} ({vr['high_risk_restored']} HIGH)"
    )
    print("\nSaved full results to results/benchmark_results.json")


if __name__ == "__main__":
    main()
