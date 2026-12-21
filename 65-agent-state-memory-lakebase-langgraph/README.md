# Lesson 65 — Agent State and Memory on the Lakehouse (Lakebase + LangGraph)

> **Video:** Coming soon ([Data for AI on YouTube](https://www.youtube.com/@data-4-ai))

![Lesson 65 Thumbnail](thumbnail.jpg)

At 2 AM, an AI exception agent at the fictional cold-chain carrier **Kestrel Freight** routed a $14,200 pallet of chilled mRNA vaccine vials (`SHP-8841`) into an ambient cross-dock because of one stale entry in its long-term memory. Every API call returned 200 OK, and every log looked clean.

This hands-on lesson implements the **Lakebase + LangGraph** architecture pattern locally with zero paid cloud keys:

1. **Operational Agent State & Memory (Postgres 17 + LangGraph)** — `PostgresSaver` for thread-scoped checkpoints (crash recovery, human-in-the-loop `interrupt()`, time travel) and `PostgresStore` for cross-thread long-term shipper memory.
2. **Synced Tables to the Lakehouse (Watermark CDC → Parquet + DuckDB)** — Incremental sync from operational Postgres into governed Parquet tables with PII hashing, enabling offline analytical audits in DuckDB with zero load on live Postgres.
3. **Instant Copy-on-Write (CoW) Database Branching** — Fork production Postgres into an isolated debug branch (`kestrel_debug_shp8841`), mask all customer PII, patch stale memory on the branch, time-travel replay `SHP-8841` from its post-triage checkpoint, and prove production is 100% untouched.

## Architecture

![Lesson 65 Architecture](architecture.png)

## Verified Local Run Results

| Metric | Measured Result |
|---|---|
| Operational workflows (`01_run_prod_agent.py`) | **12 shipments in 246.41 ms** (72 checkpoints, 16 memory records) |
| Crash recovery (`PostgresSaver`) | **2 / 2** simulated worker OOM crashes recovered from checkpoint |
| Human-in-the-loop approvals (`interrupt()`) | **4** claims paused and resumed via `Command(resume=...)` |
| Synced Tables → Parquet (`02_sync_to_lakehouse.py`) | **22.74 ms** (48 audit rows, 72 checkpoints, 16 memory items; 2nd sync = **0 delta rows**) |
| Offline DuckDB audit (zero OLTP load) | **19.3 ms** — caught **2** unsafe cold-chain routes (`SHP-8841`, `SHP-8842`) |
| CoW Debug Branch (`03_cow_branch_debug.py`) | **96.65 ms** clone + **10.09 ms** PII mask (**48 rows scrubbed → 0 unmasked PII**) |
| Time-travel replay fix for `SHP-8841` | `DEP-CENTRAL-AMB` → `DEP-WEST-CHILL` (`temp_safe=True`, **$14,200 cargo protected**) |
| Production DB integrity | **100% untouched** (72 checkpoints unchanged on `kestrel_prod`) |

## Quickstart (Runs Locally, Zero Cloud Keys)

```bash
# 1. Start Postgres 17 on port 5465
docker compose up -d --wait

# 2. Install Python dependencies
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Run all 4 steps (operational agent, lakehouse sync, CoW branch debug, summary report)
./run-local.sh

# 4. (Optional) Launch the live State & Audit Console on http://127.0.0.1:8565
python3 -m kestrel.dashboard
```

## Folder Layout

- `data/` — Fictional Kestrel Freight shipments (RFC 2606 `@example.com` / `555-01xx`), cold/ambient depots, and shipper memory policies.
- `kestrel/agent.py` — 4-node LangGraph `StateGraph` (`triage` → `select_depot` → `human_approval` → `finalize`) with `PostgresSaver`, `PostgresStore`, and `interrupt()`.
- `kestrel/sync_lakehouse.py` — Incremental watermark sync from Postgres to Parquet with PII hashing + DuckDB offline analytics.
- `kestrel/branching.py` — Postgres copy-on-write style database branching (`CREATE DATABASE ... WITH TEMPLATE ...`), PII masking, and DB fingerprint verification.
- `kestrel/dashboard.py` — FastAPI web console (`127.0.0.1:8565`) showing operational threads, DuckDB audit, and branch diff.
- `scripts/` — Step-by-step runnable scripts `01_run_prod_agent.py` through `04_generate_report.py`.
- `reports/` — Verified JSON outputs from the local run.
