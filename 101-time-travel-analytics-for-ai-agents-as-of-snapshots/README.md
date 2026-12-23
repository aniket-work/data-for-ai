# Lesson 101: Time-Travel Analytics for AI Agents (Immutable Parquet Snapshots & DuckDB AS OF SQL)

> **Video:** *Link TBD (queued for publishing on [Data for AI](https://github.com/aniket-work/data-for-ai))*
> **Stack:** 100% Local CPU — Python, **DuckDB**, **PyArrow Parquet**, **FastAPI** (zero paid APIs, zero external database servers)

## Why `WHERE event_date <= date` Fails Historical Audits

When an executive asks an AI analytics agent to reproduce a past board report (for example, Q1 revenue as of March 31), almost every text-to-SQL agent writes:

```sql
SELECT ROUND(SUM(net_revenue_usd), 2)
FROM freight_revenue_ledger
WHERE event_date <= '2026-03-31';
```

On a mutable warehouse table, that query is **silently wrong**: retroactive FX restatements, late-arriving customs refunds, customer rebate true-ups, and ETL backfills already overwrote those March rows in place.

**Immutable Snapshot Time-Travel** (the Apache Iceberg / Delta Lake / DuckDB manifest pattern) solves this by never overwriting historical Parquet files. Every ETL commit writes an immutable ZSTD Parquet snapshot and appends an atomic entry to `manifest.json`.

### How Lesson 101 Differs from Lesson 100
- **Lesson 100 (Bi-Temporal Knowledge Graphs):** Tracks entity & relationship edges (valid time + transaction time) in SQLite + NetworkX.
- **Lesson 101 (Lakehouse Table Time-Travel):** Tracks analytical fact tables (**120,000 rows** across **12 immutable Parquet snapshots**) using DuckDB `AS OF VERSION` / `AS OF TIMESTAMP`, snapshot-pinned multi-step agent sessions, and millisecond `DIFF(v_from, v_to)` + zero-copy rollbacks.

---

## Architecture

![Immutable Snapshot Lakehouse Time-Travel Architecture](diagrams/time_travel_architecture.png)

---

## Local CPU Benchmark Results (Vespera Maritime Logistics, 120k Rows, 12 Snapshots)

### Experiment 1: 30 Historical Agent Analytics Queries (Q1–Q3 Closes)
| Strategy | Exact Reproducibility (within $0.01) | Mean Silent Error ($) | Mean % Error | p95 DuckDB Latency |
| --- | ---: | ---: | ---: | ---: |
| Mutable Latest Table (no filter) | **0.0%** (0/30) | $298,019,609.68 | 90.00% | 26.57 ms |
| Naive `WHERE event_date <= date` | **0.0%** (0/30) | $2,483,113.82 | 0.65% | 28.42 ms |
| **True `AS OF SNAPSHOT` Time-Travel** | **100.0%** (30/30) | **$0.00** | **0.00%** | **23.71 ms** |

- **Q1 Board Close Example (2026-03-31):** True `AS OF v03` = **$1,172,059,414.21** vs Naive `WHERE event_date <= '2026-03-31'` = **$1,165,487,231.00** — a silent **-$6,572,183.21 (-0.56%)** audit discrepancy!

![Experiment 1 Reproducibility](charts/exp1_reproducibility.png)

### Experiment 2: 20 Multi-Step Agent Investigations Under Concurrent ETL Writes
| Agent Session Mode | Cross-Step Consistency (Step 1 == Step 2 == Step 3) | Mean Cross-Step Drift | Max Cross-Step Drift | 3-Step Total Latency (p95) |
| --- | ---: | ---: | ---: | ---: |
| Unpinned Agent (reads latest per step) | **0.0%** (0/20) | $269,830,861.34 | $332,401,183.80 | — |
| **Snapshot-Pinned Time-Travel Session** | **100.0%** (20/20) | **$0.00** | **$0.00** | **72.08 ms** |

![Experiment 2 Multi-Step Agent Consistency](charts/exp2_agent_consistency.png)

### Experiment 3: Bad ETL Isolation (`v8 -> v9`) & Zero-Copy Rollback (`v10 == v8`)
- **Incident (`v9`):** Broken FX ETL push inflated revenue by **+$28,301,640.39** across 3,420 Asia-Europe rows and wiped **-$4,053,611.11** in margin across 680 Trans-Pacific rows (**4,100 corrupted rows total**).
- **DuckDB `DIFF(v8, v9)`:** Isolated **4,100 / 4,100** corrupted rows (**100.0% recall**) in **163.51 ms p95**.
- **Zero-Copy Rollback (`v10 -> v8`):** Appended a manifest pointer to `snapshots/v008/part.parquet` — **0 bytes copied**, **0 residual diff rows**, **100.0% SHA-256 checksum match**.

![Experiment 3 Snapshot Timeline & Rollback](charts/exp3_snapshot_diff_rollback.png)

![DuckDB Local CPU Latency Breakdown](charts/latency_breakdown.png)

---

## Interactive FastAPI Time-Travel Analytics Workbench

![Workbench AS OF v03 vs Naive SQL](screenshots/workbench_as_of_v3.png)

![Workbench Snapshot Diff v08 vs v09](screenshots/workbench_diff_v8_v9.png)

---

## Quick Start (100% Local CPU)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Generate the 12-snapshot immutable Parquet lakehouse (120,000 rows)
python src/time_travel_lakehouse.py

# 2. Run all 3 local CPU benchmarks
python src/benchmark.py

# 3. Regenerate the 4 benchmark charts
python src/generate_charts.py

# 4. Launch the interactive FastAPI Time-Travel Workbench on port 8603
uvicorn src.app:app --host 127.0.0.1 --port 8603
```
