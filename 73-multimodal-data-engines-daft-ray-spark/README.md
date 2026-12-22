# Lesson 73 — Multimodal Data Processing Engines: Daft vs Ray Data vs PySpark (Real Local Benchmark)

**Watch the video:** [Multimodal Data Engines: Daft vs Ray Data vs PySpark (Real Local Benchmark)](https://youtu.be/M1daQgMToSQ)

![Lesson 73 Thumbnail](thumbnail.jpg)

Standard tabular data engines struggle with images, audio, and video because a compressed JPEG inflates roughly **20× in memory** the moment it is decoded into raw RGB pixels. Daft's vendor-published cluster benchmarks claim **2–7× faster than Ray Data** and **4–18× faster than Apache Spark** — so instead of taking vendor charts on faith, this lesson builds a **100% local, zero-cloud-key reproducible benchmark** comparing **Daft**, **Ray Data**, and **PySpark** on real drone imagery.

## Architecture

![Multimodal ETL Benchmark Architecture](architecture.png)

## Fictional Domain & Dataset: Helios Solar Inspection

- **2,000** real `1024×1024` RGB drone solar-panel inspection JPEGs (quality 75) stored across **20 Snappy Parquet shards** alongside thermal (`panel_temp_c`), irradiance (`irradiance_wm2`), and inverter acoustic (`audio_rms_db`) columns.
- **Measured JPEG-to-RAM Inflation**: `307.56 MB` compressed JPEG bytes on disk (`157.47 KB` avg) → `6,000.0 MB (5.86 GiB)` decoded RGB tensors in RAM (`3,072 KB` per image) = **19.51× inflation**.

## Reproduced Local Benchmark Results (8 CPU Cores · 15.6 GB RAM · Local SSD)

Every engine runs in an isolated fresh subprocess with full process-tree RSS sampled every 50 ms via `psutil`, executing the exact same 6-stage pipeline (`Read Parquet → Decode 1024×1024 JPEG → Resize 224×224 → RGB/Luminance/Hotspot Features → Filter Anomalies → Aggregate by Zone & Write Parquet`).

| Engine | Version | Wall-Clock Time | Throughput | Peak RSS Memory | Anomaly Rows (Parity) |
|---|---|---:|---:|---:|---:|
| **Daft** (Rust native + `morsel=32` + zero-copy Arrow) | `0.7.26` | **4.432 s** | **451.3 img/s** | **2,767.5 MB** | 488 (Exact Match) |
| **PySpark** (Arrow-backed `mapInPandas`) | `4.3.0` | 12.692 s | 157.6 img/s | 5,286.6 MB | 488 (Exact Match) |
| **Ray Data** (NumPy `map_batches`, `batch_size=64`) | `2.61.0` | 13.294 s | 150.4 img/s | 2,965.4 MB | 488 (Exact Match) |

- **Daft vs Ray Data**: **3.00× faster** (squarely inside vendor-published 2–7× range)
- **Daft vs PySpark**: **2.86× faster** and **1.91× lower peak RSS** (local SSD + Arrow-optimized `mapInPandas` narrows the gap relative to 4–18× multi-node cluster claims)
- **Honest Engineering Note (Morsel Tuning)**: On our initial Daft run using default morsel sizes and `.to_pylist()` inside the UDF, Daft took `5.51 s` and peaked at `7,297.2 MB` RSS. Switching to `daft.set_execution_config(default_morsel_size=32)` and a zero-copy Arrow uint8 NumPy view cut peak RSS by **62%** (`2,767.5 MB`) and sped up runtime by **20%** (`4.432 s`).

## Live Benchmark Workbench

![Helios Solar Inspection Benchmark Workbench](workbench.png)

## Quickstart (Zero Cloud Keys)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate 2,000 real 1024x1024 solar-panel JPEGs across 20 Parquet shards (~3 seconds)
python dataset_generator.py

# 2. Run isolated Daft vs Ray Data vs PySpark benchmark with 50ms RSS monitoring (~35 seconds)
#    (Requires Java 17+ on PATH / JAVA_HOME for PySpark)
python benchmark_harness.py

# 3. Launch interactive FastAPI benchmark workbench
uvicorn app:app --host 127.0.0.1 --port 8573
```

## Files

- `dataset_generator.py` — Parallel deterministic generator for 2,000 real `1024×1024` JPEGs in 20 Parquet shards + exact inflation calculation
- `run_daft.py` — Daft v0.7.26 native Rust `decode_image` + SIMD `resize` + zero-copy Arrow batch UDF
- `run_ray.py` — Ray Data v2.61.0 batched NumPy `map_batches` pipeline
- `run_spark.py` — PySpark v4.3.0 Arrow-backed `mapInPandas` pipeline
- `benchmark_harness.py` — Isolated subprocess runner with 50 ms `psutil` process-tree RSS sampling and 3-way parity verification
- `app.py` — FastAPI interactive workbench visualizing timings, peak RSS, zone parity, and sample panel JPEGs
- `results/` — Saved `dataset_stats.json` and `benchmark_results.json` from our reproduced run
