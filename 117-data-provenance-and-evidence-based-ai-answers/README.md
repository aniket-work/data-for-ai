# Lesson 117: Data Provenance & Evidence-Based AI Answers

> **Video:** [Watch Lesson 117 on YouTube](https://youtu.be/Q1Svo7F-kpw)

> **Attach exact source records, executable SQL transformations, SHA-256 Merkle proofs, and an automated replay verifier to every executive AI claim — 100% local CPU, zero paid APIs.**

![Data Provenance Architecture](diagrams/data_provenance_architecture.png)

## Why This Lesson Matters

An executive AI answer without verifiable **Data Provenance** (*"Q3 net margin fell 3.8% to $4.12M"*) is unusable in finance, compliance, and operations. Neither **uncited prose** nor **table-level citations** can tell an auditor which exact rows entered the sum, which SQL transformations ran, whether credit memos were subtracted, or whether an upstream vendor invoice was silently edited after the answer was delivered.

In this lesson, we build a runnable **W3C PROV-Inspired Cryptographic Provenance & Evidence-Based AI Answer Engine** in Python + **DuckDB** + **SQLite** for **Kelmscott Holdings** over an auditable **80,000-row Financial & Procurement Warehouse**:

| Table | Rows | Role |
|---|---:|---|
| `gl_journal_entries` | 54,500 | FY2025 general ledger postings (Revenue, COGS, OpEx, Volume Rebates, manual adjustments) |
| `vendor_invoices` | 24,000 | Procurement invoices across Strategic, Preferred & Standard tiers (incl. 3,428 Credit Memos & 960 Disputed) |
| `fx_rates_daily` | 1,460 | Daily closing FX rates across 365 days × 4 currencies (USD, EUR, GBP, JPY) |
| `cost_center_hierarchy` | 40 | 4 divisions × 8 departments with annual OpEx budgets |
| **Total** | **80,000** | Snapshot `SNAP-4C7E0C909950` |

---

## Measured Local CPU Benchmark Results

We benchmarked **3 systems** across **40 executive financial & compliance questions (160 individual claims)** plus **20 adversarial tamper/drift scenarios** on local CPU:

- **(A) Uncited Prose Answer Baseline**
- **(B) Document/Table-Level Citation Only**
- **(C) Full Cryptographic Row + Transform Provenance Bundle with Automated Verification Gate**

### Experiment 1: Claim Grounding, Audit Reproducibility & Verification Gate Catch Rate (40 Questions / 160 Claims)

| System | Exact Claim Grounding (Row + SQL) | Independent Audit Reproducibility | Mismatched Claim Catch Rate (Gate) |
|---|---:|---:|---:|
| **A: Uncited Prose Baseline** | 0.0% | 0.0% | 0.0% |
| **B: Table-Level Citation Only** | 0.0% | 0.0% | 0.0% |
| **C: Full Cryptographic Provenance + Gate** | **100.0%** (160/160) | **100.0%** (160/160) | **100.0%** (40/40) |

![Experiment 1](charts/exp1_grounding_reproducibility.png)

### Experiment 2: Tamper & Upstream-Drift Detection (20 Adversarial Audit Scenarios)

Four realistic mutation classes (5 scenarios each): silently edited vendor invoice amounts, stale/mutated daily FX rates, silently dropped credit memos, and altered GL journals / hallucinated rounding.

| System | Detected | Pinpoint Table & Step Localization |
|---|---:|---:|
| **A: Uncited Prose Baseline** | 0/20 (0.0%) | 0.0% |
| **B: Table-Level Citation Only** | 0/20 (0.0%) | 0.0% |
| **C: Full SHA-256 Provenance Verifier** | **20/20 (100.0%)** | **100.0%** |

![Experiment 2](charts/exp2_tamper_drift_detection.png)

### Experiment 3: Provenance Overhead on Local CPU

| Metric | p50 | p95 | Mean | Max |
|---|---:|---:|---:|---:|
| **Bundle Generation Latency** | **19.60 ms** | **33.55 ms** | 20.32 ms | 39.70 ms |
| **Independent Replay Verification Latency** | **19.32 ms** | **33.08 ms** | 19.75 ms | 33.82 ms |
| **JSON Provenance Bundle Size** | **4.68 KB** | **4.98 KB** | 4.75 KB | 5.00 KB |

![Experiment 3](charts/exp3_provenance_overhead.png)

---

## Interactive FastAPI Provenance Inspector Workbench (Port 8619)

The local workbench renders every executive answer with clickable **Claim Chips**, an interactive **Provenance Lineage Graph** (`Source Rows -> Executable SQL Pipeline -> Verification Gate`), and a live **SHA-256 Replay Verifier** with a one-click **Simulate Upstream Tamper** button.

### Clean Cryptographic Replay Match
![Workbench Verified](screenshots/workbench_verified.png)

### Live Upstream Tamper Simulation & Pinpoint Localization
![Workbench Tamper Detected](screenshots/workbench_tamper_detected.png)

---

## Quickstart (100% Local CPU)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Build the 80,000-row DuckDB warehouse, run all 3 experiments & regenerate charts
python src/benchmark.py

# 2. Launch the interactive Provenance Inspector Workbench on port 8619
uvicorn src.app:app --host 127.0.0.1 --port 8619
```

Open `http://127.0.0.1:8619/` in your browser to inspect all 40 certified audit bundles and trigger live tamper simulations.
