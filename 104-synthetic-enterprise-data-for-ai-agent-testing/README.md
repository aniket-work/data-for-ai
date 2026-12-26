# Lesson 104: Synthetic Enterprise Data for AI Agent Testing (Hands-On)

> **Video:** [Watch Lesson 104 on YouTube](https://youtu.be/jCZDjApRbb4)

**Generating Realistic Banking Transactions & Operational Exceptions on 100% Local CPU**

Teams cannot test AI agents against real production banking ledgers due to PII, PCI, and compliance walls. Yet naive random or Faker mock datasets break relational invariants, flatten cross-column correlations, and omit rare multi-row operational exceptions — causing agents to pass toy CI suites and fail in production.

This lesson implements a **100% local CPU Synthetic Banking Transaction & Operational Exception Engine** in Python, DuckDB, NumPy, SciPy, and FastAPI for **Coppervale Commercial Bank** across **50,000 linked relational transactions** and **8 realistic operational exception archetypes**.

![Architecture Diagram](diagrams/architecture.png)

## What You Build

- **4 Linked Relational DuckDB Tables** (`src/synth_bank_generator.py`):
  - `accounts` (1,200 commercial banking accounts across `SMB_RETAIL`, `MID_MARKET`, `ENTERPRISE_TREASURY`, `FINTECH_PARTNER` with clearly synthetic `SYN-CVB-*`, `999010400`, and `ZZ99*` identifiers)
  - `counterparties` (450 domestic & cross-border counterparties including watchlist aliases)
  - `transactions` (50,000 FK-linked transactions totaling **$664.18M** across `FX_WIRE`, `ACH`, `WIRE`, and `CARD` generated via a Cholesky Gaussian copula)
  - `operational_exceptions` (660 ground-truth exception events spanning 1,200 transactions = **2.40%** rate, **$30.87M** exposure)
- **8 Deterministic Operational Exception Archetypes**:
  1. `DUPLICATE_WIRE_SETTLEMENT`
  2. `SUB_10K_STRUCTURING_BURST`
  3. `ACH_RETURN_CODE_SPIKE`
  4. `STALE_FX_SETTLEMENT_MISMATCH`
  5. `DORMANT_ACCOUNT_VELOCITY_TAKEOVER`
  6. `SANCTION_ADJACENT_FUZZY_MATCH`
  7. `SPLIT_APPROVAL_THRESHOLD_EVASION`
  8. `MIDNIGHT_LEDGER_CUTOFF_GAP`
- **3-Experiment Local CPU Benchmark** (`src/benchmark.py` — 15.93s total runtime)
- **Interactive FastAPI Workbench** (`src/app.py` on port `8606`)

## Local CPU Benchmark Results

| Experiment | Metric | Naive Random / Faker Mock | Marginal-Only Synthetic | Relational Copula + Exceptions |
|---|---|---:|---:|---:|
| **Exp 1** (50k tx) | Marginal Fidelity (`1 - KS`) | 46.92% | 88.10% | **97.89%** |
| **Exp 1** (50k tx) | Correlation Preservation | 85.98% | 85.01% | **98.91%** |
| **Exp 1** (50k tx) | Relational & Business-Rule Validity | 48.54% | 97.32% | **100.00%** |
| **Exp 1** (50k tx) | Zero-PII Privacy Gate (Leaks / Exact Clones / Median DCR) | 0 / 0 / 1.911 | 0 / 0 / 0.186 | **0 / 0 / 0.161** |
| **Exp 2** (120 cases) | Pre-Deploy CI Failure Modes Caught (of 8) | 12.5% (1/8) | 25.0% (2/8) | **100.0% (8/8)** |
| **Exp 2** (120 cases) | Production Exception Recall (80 Exception Cases) | 17.5% (14/80) | 37.5% (30/80) | **100.0% (80/80)** |
| **Exp 2** (120 cases) | False-Positive Escalation Rate (40 Clean Controls) | 30.0% (12/40) | 30.0% (12/40) | **0.0% (0/40)** |
| **Exp 3** (Scaling) | Seed `104` Byte-Exact SHA-256 Match & 250k Throughput | — | — | **100% Exact · 5.77s (43.3k rows/s)** |

### Benchmark Charts

![Exp 1: Fidelity & Validity](charts/exp1_fidelity_validity.png)
![Exp 2: Pre-Deploy Agent Bug Detection](charts/exp2_agent_predeploy.png)
![Exp 3: Reproducibility & Throughput](charts/exp3_reproducibility_scale.png)

### Interactive FastAPI Workbench (Port 8606)

![Workbench Controls](screenshots/workbench_controls.png)
![Workbench Agent Pre-Deploy Runner](screenshots/workbench_agent.png)

## Quick Start (100% Local CPU, Zero Paid APIs)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate 50,000 linked banking transactions & 660 operational exceptions into DuckDB
python src/synth_bank_generator.py

# 2. Run the 3-experiment local CPU benchmark & regenerate charts
python src/benchmark.py

# 3. Launch the interactive Synthetic Banking & Exception Workbench on http://127.0.0.1:8606
python src/app.py
```
