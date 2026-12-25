# Lesson 99 · Data Contracts for AI Agents (Runtime Guards, Circuit Breakers & DuckDB)

> **Video:** [Watch Lesson 99 on YouTube](https://youtu.be/zx5gWMZiPJg)

> **Data for AI** · Consumer-side runtime enforcement that stops silent unit flips, stale partitions, null spikes, enum drift, and duplicate primary keys *before* broken rows ever enter an LLM prompt.

## Producer CI (Lesson 86) vs Consumer Runtime (Lesson 99)

| Dimension | Lesson 86 · Producer CI (ODCS YAML) | Lesson 99 · Consumer Runtime Gateway |
| --- | --- | --- |
| **When it runs** | Build / Pull-Request time | Every live AI agent tool call |
| **What it catches** | Planned schema breaks, ownership/SLA metadata regressions | Live operational drift: silent unit flips (cents→dollars, °C→°F), freshness SLA lag, 40% null spikes, unmapped enums, duplicate PKs |
| **How it responds** | Blocks PR merge in CI | Severity-tiered circuit breaker: `PASS`, `DEGRADE_FALLBACK` (certified LKG snapshot), or `HARD_BLOCK` with machine-readable JSON diagnostics |

## Architecture

![Runtime Agent Data Contract Gateway Architecture](diagrams/contract_gateway_architecture.png)

## Fictional Enterprise Scenario: Boreal Rail & Intermodal

8 live DuckDB operational datasets paired with 8 certified last-known-good (`*_lkg`) snapshots and 8 versioned consumer contracts (`contracts/*.yaml`):
1. `waybills_live` (`freight_charge_cents` in `USD_CENTS`, 15 min SLA, fallback `waybills_lkg`)
2. `yard_dwell_telemetry` (`dwell_minutes`, `capacity_pct`, 10 min SLA)
3. `corridor_tariff_rates` (`rate_usd_per_ton`, `fuel_surcharge_pct`, 60 min SLA)
4. `locomotive_fuel_burns` (`liters_per_km`, `region`, 15 min SLA)
5. `reefer_temp_alerts` (`temp_celsius` in `CELSIUS`, `severity`, 5 min SLA)
6. `customs_clearance_queue` (`port_code`, `hold_reason`, `wait_hours`, 20 min SLA)
7. `intermodal_sla_targets` (`customer_tier`, `max_transit_hours`, `penalty_usd`, 120 min SLA)
8. `railcar_maintenance_due` (`mileage_km`, `inspection_status`, 30 min SLA)

## 3-Experiment Local CPU Benchmark (Zero Paid APIs)

### Exp 1 · 40 Live Agent Queries (20 Healthy, 20 Fault-Injected)

| Mode | Bad-Decision / Poisoned-Prompt Rate | Silent Semantic-Drift Catch (17 Faults) | Safe Fallback Rate (5 Minor Lags) | p95 Gateway Overhead |
| --- | ---: | ---: | ---: | ---: |
| **Unprotected Agent Queries** | 50.0% (20/40) | 0.0% (0/17) | 0.0% (0/5) | 0.00 ms |
| **Schema-Only Check** | 42.5% (17/40) | 0.0% (0/17) | 0.0% (0/5) | 0.73 ms |
| **Full Runtime Contract Gateway** | **0.0% (0/40)** | **100.0% (17/17)** | **100.0% (5/5)** | **6.62 ms** |

![Experiment 1 Chart](charts/exp1_gateway_comparison.png)

### Exp 2 · Severity-Tiered Circuit Breaker (`PASS` / `DEGRADE_FALLBACK` / `HARD_BLOCK`)

| Policy | Safe Agent Uptime | Bad-Decision Rate | Hard-Blocked Queries |
| --- | ---: | ---: | ---: |
| **No Gate (Unprotected)** | 50.0% (20/40) | 50.0% (20/40) | 0 |
| **Fail-Closed Hard-Block Only** | 50.0% (20/40) | 0.0% (0/40) | 20 |
| **Severity-Tiered Circuit Breaker** | **62.5% (25/40)** | **0.0% (0/40)** | **15** |

![Experiment 2 Chart](charts/exp2_circuit_breaker.png)

### Exp 3 · Machine-Readable Violation Diagnostics & Automated Agent Rerouting (20 Faulted Queries)

| Rejection Format | Deterministic Recovery Rate | Wasted Agent Retries | Hallucinated-Answer Rate |
| --- | ---: | ---: | ---: |
| **Unstructured Error String** | 0.0% (0/20) | 60 retries | 55.0% (11/20) |
| **Structured JSON Contract Diagnostics** | **100.0% (20/20)** | **0 retries** | **0.0% (0/20)** |

![Experiment 3 Chart](charts/exp3_diagnostics_rerouting.png)

## Interactive Local FastAPI Gateway UI (Port 8601)

![Hard-Blocking a Silent Unit Flip](screenshots/ui_unit_flip.png)

![Graceful Certified LKG Fallback on Minor Freshness Lag](screenshots/ui_minor_lag_fallback.png)

## Quick Start (100% Local CPU)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Reproduce all 3 benchmark experiments & seed DuckDB warehouse
PYTHONPATH=src python src/benchmark.py

# 2. Launch the interactive Runtime Contract Gateway UI on port 8601
PYTHONPATH=src uvicorn app:app --host 127.0.0.1 --port 8601
```
