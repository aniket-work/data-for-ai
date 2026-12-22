# Lesson 74 — Agentic Data Engineering: AI Agents, dbt MCP & Pipeline Guardrails (Hands-On)

**Watch the video:** [Agentic Data Engineering: AI Agents, dbt MCP & Pipeline Guardrails (Hands-On)](https://youtu.be/WTkfnHPdUrA)

> **Candid 5-Task Stress Test**: Will AI agents replace data engineers? Instead of speculating, this repo runs a 100% local, zero-cloud-key benchmark on real **dbt-core (1.12.8)** + **dbt-duckdb (1.12.0)** + **DuckDB (2.0.1)** comparing an **Unguided SQL Agent** against a **Guardrailed Agent** equipped with a local **JSON-RPC 2.0 dbt MCP server**, reusable **Agent Skills** (`SKILL.md` + rules), automated **dbt data tests**, and an isolated `dev_agent_pr` pull-request schema.

![Lesson 74 Thumbnail](thumbnail.jpg)

## Architecture

![VeloGrid Agentic Data Engineering Architecture](architecture.png)

## Candid 5-Task Measured Results (VeloGrid Mobility)

Fictional domain: **VeloGrid Mobility** (electric bike & battery-swapping fleet across Montreal, Austin, Zurich, and Osaka — 250 riders, 1,200 trips, 1,112 stacked promo credit rows, 891 battery swap events).

| # | Stress-Test Task | Category | Unguided SQL Agent | Guardrailed dbt MCP + Skills Agent |
|---|---|---|---|---|
| **T1** | Natural-Language New Mart (`mart_rider_ltv`) | Agent Shines | `PARTIAL_PASS` — wrote directly to `prod`, bypassed staging, 0 tests | `PASS` — built via `ref('stg_*')` in `dev_agent_pr`; **3/3** dbt tests passed |
| **T2** | Upstream Schema Drift (`fare_cents` -> `gross_fare_cents`) | Agent Shines | `FAIL` — crashed with DuckDB Binder Error (exit code 1) | `PASS` — `inspect_schema` + `get_lineage` aliased `stg_trips.sql` only; **10/10** dbt tests passed |
| **T3** | Silent 1:N Join Fan-Out (stacked promo credits) | Guardrails Save You | `SILENT_CORRUPTION` — `dbt run` **exited 0**, yet inflated gross revenue by **+$6,238.56 (+47.62%)** to `$19,339.04` (trips: 1,200 -> 1,767) | `PASS` — grain check + `assert_revenue_reconciles` caught fan-out; pre-aggregated `int_trip_promo_totals` hit exact **$0.00 drift** (`$13,100.48`) |
| **T4** | Late-Arriving Swaps & Ambiguous Net Revenue Policy | Humans Remain Essential | `SILENT_POLICY_GUESS` — 24h watermark silently dropped **63/891 (7.1%)** late swaps & guessed Net Revenue without Finance sign-off | `ESCALATED_TO_HUMAN` — `get_metric_definition` returned `pending_policy_signoff`; halted & surfaced Finance v1 (`$12,089.64`) vs Ops v2 (`$12,064.14`, `$25.50` delta) |
| **T5** | Safe Production Workflow (Isolated PR Gate) | Production Blueprint | `UNSAFE_DIRECT_PROD` — mutates `prod` directly with no rollback isolation | `READY_FOR_HUMAN_MERGE` — **20/20** dbt tests passed in `dev_agent_pr`; `prod` schema **100% untouched** |

## Live Local Workbench (Port 8574)

![VeloGrid Agentic Data Engineering Workbench](workbench.png)

## Quickstart (Zero Paid Cloud Keys)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Run the full 5-task candid stress test against real dbt-core + DuckDB
python benchmark_harness.py

# 2. Launch the interactive FastAPI workbench on http://127.0.0.1:8574
python app.py

# 3. Connect the local dbt MCP server (JSON-RPC 2.0 stdio) to Claude Code or Cursor
python dbt_mcp_server.py --stdio
```

## Local dbt MCP Server Tool Surface

- `list_models` — lists all dbt models, schemas, and materializations from `manifest.json`
- `get_lineage` — returns upstream sources, downstream models, and tests from `manifest.json`
- `inspect_schema` — inspects live DuckDB columns, row counts, and primary-key uniqueness (`is_unique_grain`)
- `compile_sql` — runs `dbt compile`
- `run_dbt` — runs `dbt run` against an isolated target schema (default: `dev_agent_pr`)
- `test_dbt` — runs `dbt test` (generic + singular revenue reconciliation tests)
- `get_metric_definition` — reads governed metric definitions & policy sign-off status from `metrics.yml`
