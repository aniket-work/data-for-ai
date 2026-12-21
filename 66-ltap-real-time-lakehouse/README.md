# Lesson 66 — LTAP and the Real-Time Lakehouse

> **Video:** Coming soon ([Data for AI on YouTube](https://www.youtube.com/@data-4-ai))

![Lesson 66 Thumbnail](thumbnail.jpg)

At 6:15 PM during a coastal heat wave, 24 autonomous dispatch agents at the fictional microgrid operator **Mariner Harbor Energy** raced to reserve battery capacity across 60 coastal substations. Their legacy two-copy ETL architecture lagged 14 minutes behind live OLTP, causing agents to double-book depleted substation `SUB-HARBOR-04` 21 times — driving real headroom to `-78.0 MWh`, triggering **$107,250** in peak-tariff penalties, and leaking **120** unmasked operator emails from a drifting side cache.

This hands-on lesson unpacks **LTAP (Lake Transactional/Analytical Processing)** and the **real-time lakehouse** (engines like **Reyden** serving millisecond queries directly on governed Delta Lake and Apache Iceberg tables), then implements and benchmarks the single-copy LTAP pattern locally with zero paid cloud keys:

1. **Single Governed Open-Format Store (Delta Lake via `deltalake` / delta-rs)** — 60 coastal substations, 24,000 live telemetry rows, and an ACID dispatch-orders ledger stored once with Iceberg-compatible unified catalog metadata.
2. **Legacy Two-Copy ETL Baseline (`02_benchmark_two_copy_etl.py`)** — 120 concurrent agent orders across 24 threads hitting a 14-minute stale serving copy + SQLite OLTP store, reproducing 21 double-bookings, $107,250 in penalties, and 120 governance-drift PII leaks.
3. **Unified LTAP Single-Copy Engine (`03_benchmark_ltap_unified.py`)** — Version-synchronized real-time serving index (Reyden pattern) + ACID Delta Lake commits + zero-copy DuckDB OLAP joins on the exact same Delta tables, all gated by one RBAC + PII masking governance engine.
4. **Live Unified LTAP Console (`mariner/dashboard.py`)** — FastAPI dashboard on `http://127.0.0.1:8566` displaying verified latencies, Delta Lake log versions, and live regional grid rollups.

## Architecture

![Lesson 66 Architecture](architecture.png)

## Verified Local Run Results

| Metric | Legacy Two-Copy ETL | Unified LTAP Single-Copy |
|---|---|---|
| Storage Copies | 2 copies + separate cache | **1 Delta Lake copy** |
| Data Freshness Lag | 14 min batch lag | **0 ms (live ACID log)** |
| Double-Bookings (120 orders, 24 threads) | 21 over-bookings | **0 over-bookings** |
| `SUB-HARBOR-04` Final Headroom | `-78.0 MWh` (depleted; OLAP still says `+12.0 MWh`) | **`+1.5 MWh` (protected)** |
| Emergency Peak-Tariff Penalty | `$107,250.00` | **`$0.00` ($107,250 saved)** |
| Governance Drift (Unmasked PII Reads) | 120 unmasked reads | **0 unmasked reads** (610 audited) |
| Concurrent Point Lookups (600 reads) | 7.28 ms p50 tx | **0.003 ms p50 / 0.008 ms p95 / 0.022 ms p99** |
| ACID Delta Lake Commit | N/A (separate OLTP + ETL) | **16.33 ms** (substations v1 + orders v1) |
| Live DuckDB OLAP Regional Join (24k rows) | 26.33 ms (on stale copy) | **30.95 ms p50** (on live single copy) |

## Quickstart (Runs Locally, Zero Cloud Keys)

```bash
# 1. Create a virtual environment and install dependencies
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Run all 4 steps (seed Delta Lake, Two-Copy ETL baseline, Unified LTAP benchmark, scorecard)
./run-local.sh

# 3. (Optional) Launch the live Unified LTAP Console on http://127.0.0.1:8566
python3 -m mariner.dashboard
```

## Folder Layout

- `mariner/seed.py` — Seeds 60 fictional Mariner Harbor Energy substations (RFC 2606 `@mariner-harbor.example.com`), 24,000 telemetry readings, and dispatch ledger in Delta Lake.
- `mariner/governance.py` — Single-point RBAC and SHA-256 email masking applied identically to transactional lookups and OLAP rollups.
- `mariner/two_copy_etl.py` — Legacy Two-Copy ETL + separate serving cache benchmark (24 concurrent agent threads).
- `mariner/ltap_engine.py` — Unified LTAP single-copy engine (version-synced real-time serving index + ACID Delta Lake commits + DuckDB zero-copy OLAP).
- `mariner/dashboard.py` — Live FastAPI console (`http://127.0.0.1:8566`).
- `scripts/` — Runnable scripts `01_seed_lakehouse.py` through `04_generate_report.py`.
- `reports/` — Verified JSON outputs from the local benchmark run.
