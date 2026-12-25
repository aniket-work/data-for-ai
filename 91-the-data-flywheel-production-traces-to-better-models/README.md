# Lesson 91 · The Data Flywheel (Production Traces to Better Models)

> **Video:** [Watch Lesson 91 on YouTube](https://youtu.be/CJH9nutd9KA)
> **Track:** Data Quality & Practical Skills · **100% Local CPU** (SQLite + `fastembed` `BAAI/bge-small-en-v1.5` + `scikit-learn` + FastAPI)

Turn live production traces into faster, cheaper, and more accurate specialist models with a repeatable 4-stage engineering loop — no cloud API keys or heavy MLOps platform required.

---

## Why This Lesson Matters

Most AI applications launch with a large, expensive model and a hand-tuned prompt — and then plateau. When edge cases fail in production, teams tweak prompts manually and silently break earlier use cases.

A practical **Data Flywheel** fixes that with four concrete stages:

1. **Collect Production Traces** — Log every request, prediction, confidence score, latency, and cost into SQLite / Postgres.
2. **Curate 50–100 Diverse Expert Examples** — Embed traces, cluster them, and have domain experts label high-leverage medoids + failure cases instead of wasting time on repetitive boilerplate.
3. **Failure-to-Regression-Test CI Gate** — Promote every real production failure into a locked Golden Regression Suite and block bad deploys automatically.
4. **Distill a Fast Specialist Router** — Train a lightweight specialist on expert labels + failure-mined teacher traces, escalating only ambiguous low-confidence edge cases.

> **Honest framing of vendor benchmarks:** NVIDIA's well-known data flywheel case study fine-tuned an 8B router to replace a 70B model, reporting ~96% accuracy with ~70% lower latency. That is a vendor-published result on a specific workload — treat it as directional inspiration, and rely on the **repeatable engineering workflow** measured on your own unseen held-out traces.

---

## Local CPU Benchmarks (BeaconPort Logistics · 1,200 Traces)

- **Scenario:** 1,200 B2B freight & cold-chain support routing traces across 6 operational queues (`customs_hold`, `cold_chain_alert`, `freight_claims`, `billing_dispute`, `route_reroute`, `edi_api_sync`).
- **Realistic distribution:** 800-trace Zipfian production pool (76% repetitive boilerplate, 24% cross-domain edge cases & ops slang drift) + 400-trace held-out test split (38% genuinely unseen phrasing templates).
- **Hardware:** Local CPU only · `fastembed` `BAAI/bge-small-en-v1.5` ONNX (median single-query embed latency: **6.04 ms**).

### Experiment 1 · Flywheel Progression (`v0` → `v3` vs 70B Teacher)

| Router Variant | Expert Labels | Distilled Traces | Held-Out Acc | Macro-F1 | Edge Cases | p50 Latency | Cost / 10k Reqs | Escalation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `v0` Zero-Shot Heuristic | 0 | 0 | 84.00% | 84.14% | 44.2% | 0.01 ms | $0.05 | 0.0% |
| `v1` Random 80 Expert | 80 | 0 | 91.75% | 91.61% | 70.8% | 6.04 ms | $0.35 | 0.0% |
| `v2` Diverse 80 Expert | 80 | 0 | 97.50% | 97.48% | 94.7% | 6.04 ms | $0.35 | 0.0% |
| **`v3` Distilled Specialist (100% Local)** | **80** | **320** | **98.25%** | **98.24%** | **100.0%** | **6.04 ms** | **$0.35** | **0.0%** |
| **`v3` Distilled + Selective Escalation (<0.62)** | **80** | **320** | **99.50%** | **99.50%** | **100.0%** | **6.04 ms** | **$2.04** | **13.5%** |
| 70B Teacher Only (Reference) | 0 | 0 | 96.75% | 96.76% | 96.5% | 692.95 ms | $12.41 | 100.0% |

- **114.7× faster** p50 latency locally (6.04 ms vs 692.95 ms) and **97.2% cheaper** ($0.35 vs $12.41 per 10k requests).
- Hybrid selective escalation (13.5% low-confidence edge cases) reaches **99.50% accuracy** while still cutting cost by **83.6%**.

![Experiment 1: Flywheel Progression](charts/exp1_flywheel_progression.png)

### Experiment 2 · Random vs Embedding-Diversity + Failure-Mining Curve (20 → 200 Labels)

| Curation Budget | Random Sampling (8-seed mean ± std) | Diverse + Failure-Mined | Gain |
| ---: | ---: | ---: | ---: |
| 20 labels | 76.00% (±6.06) | **85.25%** | **+9.25 pts** |
| **50 labels** | 91.97% (±1.41) | **96.25%** | **+4.28 pts** |
| **80 labels** | 91.81% (±1.37) | **97.50%** | **+5.69 pts** |
| **100 labels** | 92.88% (±1.86) | **96.50%** | **+3.62 pts** |
| 200 labels | 95.50% (±0.48) | **99.25%** | **+3.75 pts** |

> **Key result:** **50 diverse expert-labeled examples (96.25%) outperform 200 randomly sampled examples (95.50%)** — a **4× reduction** in human labeling effort.

![Experiment 2: Random vs Diverse Curation Curve](charts/exp2_curation_curve.png)

### Experiment 3 · Failure-to-Regression-Test CI Gate (50 Golden Production Failures)

CI Policy: require **≥ 92.0%** pass rate on the 50-test Golden Regression Suite **AND ≥ 90.0%** on P0 critical queues (`cold_chain_alert`, `customs_hold`).

| Candidate | Overall Test Acc | Golden Suite (50) | P0 Critical Floor | CI Gate Decision |
| --- | ---: | ---: | ---: | --- |
| `v0` Zero-Shot Heuristic | 84.00% | 9 / 50 (18.0%) | 13.3% | `BLOCK_DEPLOY` |
| `v1` Random 80 Expert | 91.75% | 31 / 50 (62.0%) | 86.7% | `BLOCK_DEPLOY` |
| `v2` Diverse 80 Expert | 97.50% | 46 / 50 (92.0%) | 86.7% | `BLOCK_DEPLOY` |
| **`v3` Distilled Specialist** | **98.25%** | **50 / 50 (100.0%)** | **100.0%** | **`PASS_DEPLOY`** |
| **`v3` + Selective Escalation** | **99.50%** | **50 / 50 (100.0%)** | **100.0%** | **`PASS_DEPLOY`** |
| `v3-BadDeploy` (Silent Regression) | 83.25% | 41 / 50 (82.0%) | 100.0% | `BLOCK_DEPLOY` |

![Experiment 3: Failure-to-Regression-Test CI Gate](charts/exp3_regression_ci_gate.png)

---

## Interactive FastAPI Workbench (Port 8593)

Inspect live production traces, compare `v0` vs `v3` predictions and escalation confidences, explore the 20→200 curation curve, and review promoted Golden Regression Tests:

![Workbench Overview](screenshots/wb_overview.png)

---

## Quick Start (Reproduce Locally in ~60 Seconds)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Generate 1,200 SQLite traces & run all 3 benchmarks (~6s on CPU)
python src/run_benchmarks.py

# 2. Regenerate all 3 charts
python src/make_charts.py

# 3. Launch the interactive FastAPI Workbench on http://127.0.0.1:8593
python src/app.py
```
