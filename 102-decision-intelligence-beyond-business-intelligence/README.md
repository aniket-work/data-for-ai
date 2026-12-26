# Lesson 102 · Decision Intelligence: Beyond Business Intelligence (Hands-On)

> Move from passive descriptive BI dashboards to constrained, risk-aware, evidence-backed business decisions with a closed-loop Decision Ledger — running 100% locally on CPU.

- **YouTube Video:** [Watch Lesson 102 on YouTube](https://youtu.be/lXRlATgTLVU)
- **Fictional Enterprise:** Kestrel MedSupply Corp (regional cold-chain medical supplies distributor)
- **Stack:** Python 3, DuckDB, SQLite, NumPy, Matplotlib, FastAPI, Uvicorn (zero paid APIs)

## Architecture

![Decision Intelligence Architecture](diagrams/architecture.png)

## What We Built & Benchmarked

Across **50 operational & commercial decision scenarios** (inventory reallocation, emergency supplier failover, expedited cold-chain freight, and tiered contract discount overrides) governed by **4 hard enterprise constraints** (Gross Margin >= 18.0%, Hospital Fill-Rate SLA >= 95.0%, Working Capital Outlay <= $180,000, Supplier Capacity):

| Experiment | Baseline | Constrained Decision Intelligence Engine | Key Lift |
| :--- | :--- | :--- | :--- |
| **Exp 1 · Policy Benchmark (50 Scenarios)** | BI Threshold Rules: **$1.84M** net profit, **30.0%** violations, **0%** evidence<br>Unconstrained Heuristic: **$3.36M**, **100.0%** violations, **0%** evidence | **$3.92M** net profit, **0.0%** hard constraint violations, **100.0%** SQL & proof traceability | **+112.9%** (+$2.08M) vs BI Rules; **0%** violations |
| **Exp 2 · 1,000-Trial Monte Carlo CVaR-10%** | Point-Estimate Constrained DI: **$40,561** avg CVaR-10%, **38.0%** severe SLA breach rate | Risk-Aware CVaR-10% DI: **$53,117** avg CVaR-10%, **22.0%** severe SLA breach rate | **-28.3%** tail shortfall (+$12,557 CVaR/decision); **-42.1%** relative SLA breach drop |
| **Exp 3 · Closed-Loop Decision Ledger (Cycles 1 → 3)** | Cycle 1 (Day-1 Priors): **$3,544.58** MAE (4.71% MAPE) | Cycle 3 (Bayesian Recalibrated): **$492.75** MAE (0.68% MAPE) | **-86.1%** forecast calibration error reduction |

Total local CPU runtime for all 3 experiments (250,000 Monte Carlo trials + DuckDB warehouse + SQLite Decision Ledger + 3 charts): **0.39 seconds**.

## Benchmark Charts

![Experiment 1: BI vs Unconstrained vs Constrained DI](charts/exp1_bi_vs_di.png)
![Experiment 2: Point-Estimate DI vs CVaR-10% Risk-Aware DI](charts/exp2_cvar_risk.png)
![Experiment 3: Closed-Loop Decision Ledger Recalibration](charts/exp3_closed_loop.png)

## Interactive FastAPI Decision Intelligence Workbench (Port 8604)

![Decision Intelligence Workbench](screenshots/workbench_dec001.png)

## Quickstart (100% Local CPU)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Run all 3 experiments, populate DuckDB + SQLite Decision Ledger, and render charts
python src/benchmark.py

# 2. Launch the interactive Decision Intelligence Workbench on http://127.0.0.1:8604
uvicorn app:app --app-dir src --host 127.0.0.1 --port 8604
```

## Folder Structure

```text
102-decision-intelligence-beyond-business-intelligence/
├── src/
│   ├── decision_engine.py   # DuckDB warehouse, 50 scenarios, 4 hard constraints, 1,000-trial CVaR MC, SQLite ledger
│   ├── benchmark.py         # Runs Exp 1–3, writes data/benchmark_results.json & renders charts
│   └── app.py               # FastAPI Decision Intelligence Workbench (port 8604)
├── data/
│   └── benchmark_results.json
├── charts/
│   ├── exp1_bi_vs_di.png
│   ├── exp2_cvar_risk.png
│   └── exp3_closed_loop.png
├── diagrams/
│   └── architecture.png
├── screenshots/
│   ├── workbench_dec001.png
│   └── workbench_dec012.png
├── requirements.txt
└── README.md
```
