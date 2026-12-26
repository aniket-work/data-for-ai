# Lesson 103 — Process Mining for AI Agents: Discovering Operational Bottlenecks from Enterprise Event Logs (Hands-On)

> **Video:** [Watch Lesson 103 on YouTube](https://youtu.be/YMrooIVoEow) · **Channel:** [Data for AI](https://www.youtube.com/@data-4-ai)  
> **Stack:** 100% Local CPU · Python + DuckDB + NetworkX + NumPy + Matplotlib + FastAPI (port `8605`)

Asking an AI agent *"why are our orders or claims slow?"* over summary KPI tables or raw event log dumps misses the real operational choreography: **hidden waiting queues, costly rework loops, ping-pong handoffs, and maverick compliance bypasses**.

In this hands-on lesson, we build a complete **Event-Log Process Mining & Agent Bottleneck Engine** for **Alderbrook Freight & Claims** across **6,000 commercial cargo claim cases** (**43,133 timestamped events**, **$101.6M** total claim volume).

## Architecture

![Process Mining Architecture for AI Agents](diagrams/architecture.png)

## Local CPU Benchmark Results (0.60s total runtime)

### Experiment 1 — 25 Agent Diagnostic Questions (KPI SQL vs Sampled Raw Logs vs Process-Mined Context)

| Context Strategy | Overall Accuracy (25 Qs) | Bottleneck Root-Cause Acc. | Maverick Bypass & Conformance Recall | Agent Context Size |
|---|---:|---:|---:|---:|
| Summary KPI SQL | 12.0% (3/25) | 28.6% | 0.0% | 351 tokens |
| Sampled Raw Events (200 rows) | 8.0% (2/25) | 14.3% | 0.0% | 14,468 tokens |
| **Process-Mined DFG + Conformance** | **100.0% (25/25)** | **100.0%** | **100.0%** | **2,260 tokens (-99.93% vs 3.12M full log)** |

![Experiment 1: Agent Diagnostic Accuracy & Context Compression](charts/exp1_agent_diagnostics.png)

### Experiment 2 — Conformance Replay & Hidden Operational Waste (6,000 Cases, 26 Variants)

- **Mean Replay Fitness:** `0.9013` (**4,045** conformant vs **1,955** non-conformant cases = **32.58%**)
- **Waiting vs Active Service Time:** Average active service time is only **5.40h**, while average waiting time is **73.84h** (**93.19%** of end-to-end cycle time is pure waiting!)
- **#1 Waiting-Time Bottleneck:** `Doc_Intake_Check -> Carrier_Liability_Verify` accounts for **323,490 waiting hours** (**73.02%** of all company-wide waiting time; **38.03h** median wait, **86.78h** P95 wait)
- **Documentation Rework Loop:** **1,407 cases (23.45%)**, **1,648 loop instances**, **$304,880** direct labor waste, **+63.4h** median delay (**121.99h** vs **58.60h** happy path)
- **Maverick Compliance Bypass (>=$15,000 claims):** **206 cases (9.39%** of paid high-value claims), **$6.45M** ($6,448,324) unapproved payout exposure (Coastal: 65, West: 59)

![Experiment 2: Conformance Replay & Waste](charts/exp2_conformance_waste.png)

### Experiment 3 — Counterfactual What-If Cycle-Time & SLA Simulation (6,000 Cases)

| Scenario | Median Cycle | P95 Cycle | SLA Compliance | Median Reduction | P95 Reduction | SLA Lift |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (Current State) | 69.31h | 159.37h | 47.88% | — | — | — |
| Fix A: Eliminate 80% Rework Loops | 62.11h | 123.45h | 57.87% | -10.39% | -22.54% | +9.99 pp |
| Fix B: Relieve 70% CarrierDesk Wait | 36.52h | 80.77h | 88.78% | -47.31% | -49.32% | +40.90 pp |
| **Combined Fix + Automated Compliance Gate** | **33.07h** | **62.36h** | **96.43%** | **-52.29%** | **-60.87%** | **+48.55 pp** |

![Experiment 3: What-If Cycle-Time Simulation](charts/exp3_whatif_simulation.png)

## Interactive Agent Process Mining Workbench (FastAPI on port `8605`)

| DFG Bottleneck Heatmap | What-If Cycle-Time Simulator |
|---|---|
| ![DFG Bottleneck Heatmap](screenshots/workbench_dfg.png) | ![What-If Simulator](screenshots/workbench_simulator.png) |

## Quick Start (100% Local CPU)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 1. Generate 6,000-case Alderbrook event log & run 3-experiment benchmark + charts
python src/process_miner.py
python src/benchmark.py

# 2. Launch the interactive Process Mining Workbench on http://127.0.0.1:8605
python src/app.py
```
