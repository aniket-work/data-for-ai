# Lesson 94 · Cleaning Data & Entity Resolution with LLMs: In-Context Clustering & 3-Agent Splink

> **Video:** [Watch Lesson 94 on YouTube](https://youtu.be/kOsrxp5YxRE) · **Duration:** 12:34 · **Fictional Company:** HarborForge Industrial Supply

Entity resolution links messy records referring to the same real-world supplier, customer, or product across disconnected upstream systems. Naive exact joins miss 70% of duplicates, naive fuzzy matching merges hard-negative lookalikes, and naive pairwise LLM prompting explodes quadratically in API calls ($O(N^2)$).

This lesson benchmarks two key 2026 patterns on **240 dirty B2B supplier records** (90 canonical entities, 28,680 total possible pairs, 210 true-positive pairs, and 14 hard-negative lookalike pairs) using **real Splink 5.0.0 + DuckDB 2.0.1** on local CPU:

1. **In-Context Clustering LLM vs Pairwise LLM:** Feed an entire candidate block (3–10 records) into a single prompt so the model partitions canonical clusters jointly instead of judging isolated pairs one by one.
2. **3-Agent Auto-Configured Splink:** Use a 3-agent workflow (**Schema Profiler -> Blocking & Comparison Designer -> EM Calibration & QA Critic**) to generate multi-pass blocking rules and Fellegi-Sunter comparisons for Splink on DuckDB without specialist linkage expertise.
3. **Production Hybrid Pipeline + Golden-Record Survivorship:** Let 3-Agent Splink resolve bulk volume at **$0 API cost**, escalate only ambiguous **gray-zone blocks** to In-Context Clustering LLM, and merge verified clusters via deterministic survivorship rules.

---

## Architecture

![Production Hybrid Entity Resolution Architecture](diagrams/architecture.png)

---

## Local CPU Benchmark Results (HarborForge Industrial Supply)

### Exp 1 · 5-Method Entity Resolution Shootout (240 Dirty Records -> 90 Ground-Truth Entities)

| Method | Pairwise F1 | Exact Cluster F1 | API Calls | Est. Cost (USD) | Latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Exact Normalized | 46.15% | 13.82% | 0 | $0.0000 | 0.01 s |
| Fuzzy String (RapidFuzz) | 84.98% | 74.85% | 0 | $0.0000 | 0.01 s |
| 3-Agent Splink EM (DuckDB 2.0.1) | 84.30% | 72.62% | 0 | $0.0000 | 1.39 s |
| Pairwise LLM (All Blocked Pairs) | 94.52% | 86.05% | 368 | $0.0123 | 19.32 s |
| **In-Context Clustering LLM** | **100.00%** | **100.00%** | **67 (5.49× fewer)** | **$0.0045 (-63.4%)** | **4.86 s (3.98× faster)** |

![Exp 1 Chart](charts/exp1_methods_f1_calls.png)

### Exp 2 · Real Splink 5.0.0 on DuckDB: Naive Default vs 3-Agent Auto-Configured

| Metric | Naive Default Splink | 3-Agent Auto-Configured Splink | Lift |
| --- | ---: | ---: | --- |
| Candidate Pairs Evaluated | 3,270 | **368** | **8.89× fewer pairs** |
| Search-Space Reduction vs $O(N^2)$ | 88.60% | **98.72%** | +10.12 pp cut (99.05% blocking recall) |
| Uncertain Gray-Zone Pairs ($0.15 < p < 0.85$) | 222 | **22** | **10.09× fewer uncertain pairs** |
| Recall | 60.00% | **97.14%** | +37.14 pp |
| Pairwise F1 | 73.04% | **84.30%** | +11.26 pp |
| Exact Cluster F1 | 40.93% | **72.62%** | +31.69 pp |

![Exp 2 Chart](charts/exp2_splink_3agent.png)

### Exp 3 · Production Hybrid Pipeline + Golden-Record Survivorship

- **80.4%** of Splink-evaluated pairs resolved at **$0 API cost** on local CPU
- Only **17 gray-zone blocks** escalated to In-Context Clustering LLM (**21.65× fewer API calls** vs Pairwise LLM: 17 vs 368; **$0.0015** = **87.8% cheaper**; **2.63 s** total latency)
- Combined accuracy: **97.67% Pairwise F1**, **96.63% Exact Cluster F1**, **100.0% Recall**, **95.45% Precision**
- **Golden-Record Survivorship Merge:** 240 dirty records -> **88 clean golden suppliers** (63.3% dedup reduction), lifting key-field completeness from **75.5% -> 100.0%**

![Exp 3 Chart](charts/exp3_hybrid_pipeline.png)

---

## Interactive Workbench UI (FastAPI · Port 8596)

![Workbench Overview](screenshots/ui_overview.png)
![Splink Waterfall & Golden Records](screenshots/ui_waterfall_golden.png)

---

## Run Locally in 60 Seconds

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install splink duckdb fastapi uvicorn rapidfuzz pandas numpy matplotlib

# 1. Generate the 240-record HarborForge dirty supplier dataset
python src/generate_dataset.py

# 2. Run all 3 benchmarks (real Splink 5.0.0 + DuckDB 2.0.1 + Hybrid + Golden Survivorship)
python src/er_benchmark.py

# 3. Regenerate charts & architecture diagram
python src/make_charts.py

# 4. Launch the interactive Entity Resolution & Splink Workbench
python src/app.py
# Open http://127.0.0.1:8596
```

## Folder Contents

| Path | Description |
| --- | --- |
| `src/generate_dataset.py` | Generates 240 dirty B2B supplier records across 4 systems + 14 hard-negative lookalike pairs |
| `src/splink_three_agent.py` | Real Splink 5.0.0 + DuckDB 2.0.1 3-Agent Auto-Configured pipeline vs Naive Default baseline |
| `src/er_benchmark.py` | Runs all 3 experiments (5-method shootout, Splink 3-Agent vs Naive, Hybrid + Golden Survivorship) |
| `src/make_charts.py` | Generates dark-theme benchmark charts and architecture diagram |
| `src/app.py` | Local FastAPI Entity Resolution & Splink Workbench UI (port 8596) |
| `data/` | `dirty_suppliers.csv`, `ground_truth_entities.csv`, `golden_suppliers.csv`, `benchmark_results.json`, `agent1_schema_profile.json`, `gray_zone_clusters.json`, `splink_three_agent_preds.csv` |
| `charts/` | Benchmark figures for Exp 1, Exp 2, and Exp 3 |
| `diagrams/` | `architecture.png` |
| `screenshots/` | FastAPI Workbench UI captures (`ui_overview.png`, `ui_waterfall_golden.png`) |
