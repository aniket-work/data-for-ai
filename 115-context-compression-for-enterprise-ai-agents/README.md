# Lesson 115 — Context Compression for Enterprise AI Agents: Cut Token Pollution Without Losing Critical Facts

> **Video:** [Watch Lesson 115 on YouTube](https://youtu.be/wiBhJOqD-UA)

> **100% Local CPU** · Python + SQLite + scikit-learn TF-IDF + FastAPI Workbench (port `8617`) · Zero paid APIs

Enterprise AI agents routinely inject raw ERP JSON payloads, 28-column SQL dumps, duplicated support ticket threads, and long policy handbooks straight into the context window — wasting **75–94% of tokens on boilerplate noise** and causing lost-in-the-middle degradation.

This lesson implements a **Structured 4-Stage Fact-Anchored Context Compression Engine** at the tool-output boundary for **Silveroak Industrial Supply** across **30 multi-tool enterprise agent trajectories** (**270 ground-truth critical facts** spanning 5 workflows where every tool owns distinct, non-overlapping facts):

1. **Stage 1 — Schema & Field Projection:** Strips 21 ERP metadata keys (`_links`, `etag`, `sync_cursor`, `audit_trail`, `warehouse_geo_cache`, null fields), projects 28-column SQL dumps down to 6 business columns, and removes email legal footers and auto-responders.
2. **Stage 2 — Near-Duplicate Folding:** 3-gram word shingle Jaccard folding collapses quoted support ticket reply chains and status pings into clean chronological deltas.
3. **Stage 3 — Query-Conditioned Salience Filtering:** Uses `scikit-learn` `TfidfVectorizer` (unigrams + bigrams) cosine similarity combined with explicit query entity joins to prune distractor SQL rows and irrelevant policy clauses.
4. **Stage 4 — Lossless Numeric/Entity Fact-Anchor Preservation:** Extracts and pins every entity ID, controller exception code, policy rule code, dollar amount, percentage, and ISO date into a top `VERIFIED FACT ANCHORS` block with a SHA-256 verification digest.

---

## Architecture

![Structured 4-Stage Fact-Anchored Context Compression Boundary](diagrams/context_compression_pipeline.png)

---

## Benchmark Results (30 Trajectories · 270 Ground-Truth Facts · Strict 4,096-Token Budget)

| Strategy | Avg Tokens | Reduction | Compression | Critical Fact Retention | Signal-to-Noise (SNR) | Distractor Removal | <=4,096 Intact | Local CPU p50 / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **(A) Raw Uncompressed** | 6,337.7 | 0.0% | 1.00x | 100.0% (270/270) | 5.7% | 0.0% | 0/30 (0.0%) | 0.18 / 0.21 ms |
| **(B) Naive Head/Tail (4,096 cap)** | 4,057.0 | -36.0% | 1.56x | 83.7% (226/270) | 7.4% | 0.0% | 0/30 (0.0%) | 8.06 / 8.19 ms |
| **(C) Generic TF-IDF (No Anchors)** | 532.4 | -91.6% | 11.91x | 79.6% (215/270) | 53.8% | 90.0% | 0/30 (0.0%) | 4.27 / 4.77 ms |
| **(D) 4-Stage Fact-Anchored** | **407.3** | **-93.6%** | **15.56x** | **100.0% (270/270)** | **88.4%** | **100.0%** | **30/30 (100.0%)** | **5.35 / 5.94 ms** |

- **Stage-by-Stage Token Funnel (avg tokens):** Raw `6,337.7` -> Stage 1 Schema Projection `1,652.6` (-73.9%) -> Stage 2 Near-Duplicate Folding `1,340.1` (-78.9%) -> Stage 3 TF-IDF Salience `322.9` (-94.9%) -> Stage 4 Fact-Anchored `407.3` (-93.6%).
- **10,000 Agent Runs/Day Projection ($3/1M input tokens):** Drops daily volume from `63,377,000` -> `4,073,000` tokens/day (**59,304,000 fewer tokens/day**), saving **$177.91/day · $5,337.30/month · $64,937.15/year**.

### Charts
- [Experiment 1 — Token Volume vs Critical Fact Retention & SNR](charts/exp1_tokens_vs_retention.png)
- [Experiment 2 — 4-Stage Token Funnel, Distractor Removal & Strict 4,096 Budget Fit](charts/exp2_stage_funnel_and_budget.png)
- [Experiment 3 — Local CPU Latency (150 Runs) & 10k Runs/Day Cost Projection](charts/exp3_latency_and_cost.png)

### Interactive Workbench Screenshots
- [Side-by-Side Raw vs Compressed Inspector](screenshots/workbench_inspector.png)
- [Stage Funnel & 30-Trajectory Benchmark Matrix](screenshots/workbench_funnel.png)

---

## Quick Start (100% Local CPU)

```bash
pip install -r requirements.txt

# 1. Run all 3 benchmark experiments + build SQLite audit store (data/silveroak_context.db)
python src/benchmark.py

# 2. Regenerate charts & architecture diagram
python src/gen_charts.py

# 3. Launch the interactive Context Compression Workbench on port 8617
cd src && uvicorn app:app --host 127.0.0.1 --port 8617
```
