# Lesson 100: Temporal Knowledge Graphs for AI (Bi-Temporal Facts & Audit Recall)

> **Video:** [Watch Lesson 100 on YouTube](https://youtu.be/FHXg_sbBFeM)  
> **Repo:** [`aniket-work/data-for-ai`](https://github.com/aniket-work/data-for-ai) · Lesson 100

## Why Static Knowledge Graphs and Flat RAG Break Over Time

Enterprise relationships mutate continuously: account owners switch territories, subsidiaries merge or spin off, supplier safety certifications lapse and renew, and compliance audits issue **retroactive restatements** months after a quarter closes.

- **Flat Vector RAG** matches entity names across quarters with nearly identical cosine similarity, blending outdated chunks with current ones and producing anachronisms.
- **Static Overwrite Knowledge Graphs** overwrite old edges in place, permanently destroying historical owners, pricing tiers, and compliance states.
- **Valid-Time-Only Knowledge Graphs** track `valid_from` / `valid_to`, solving point-in-time lookups and evolution diffs, but **fail retroactive audits** because restatements overwrite prior system belief.
- **Bi-Temporal Knowledge Graphs** track **two independent clocks** on every edge:
  1. **Valid Time (`valid_from`, `valid_to`)**: when a fact was true in the real world.
  2. **Transaction / System Time (`ingested_at`, `superseded_at`)**: when our system learned or corrected that fact (preserving full audit lineage).

![Bi-Temporal Dual-Clock Architecture](diagrams/bitemporal_dual_clock_arch.png)

![Four Retrieval Architectures Compared](diagrams/rag_vs_static_vs_bitemporal.png)

---

## Local CPU Benchmark Results (Helios Meridian Industrial)

We evaluate all 4 engines on **Helios Meridian Industrial** — a deterministic fictional robotics & clean-grid manufacturer with **103 entities**, **448 bi-temporal edges** (302 active belief edges + 146 superseded audit history edges, 18 retroactive restatements, 0 overlapping active intervals), and **36 time-sensitive enterprise queries** (12 Point-in-Time, 12 Evolution/Diff, 12 Retroactive Audit). Everything runs **100% locally on CPU** with Python, `sqlite3`, and `networkx`.

### Experiment 1: 36 Time-Sensitive Enterprise Queries

| Engine | Point-in-Time (12) | Evolution Diff (12) | Retroactive Audit (12) | Overall (36) | Anachronism Error Rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Flat Vector RAG** | 0.0% | 0.0% | 0.0% | **0.0%** | 100.0% |
| **Static Overwrite KG** | 8.3% | 0.0% | 0.0% | **2.8%** | 97.2% |
| **Valid-Time KG (1 Clock)** | 100.0% | 100.0% | 0.0% | **66.7%** | 33.3% |
| **Bi-Temporal KG (2 Clocks)** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **0.0%** |

![Experiment 1 Accuracy Comparison](charts/exp1_accuracy_comparison.png)

### Experiment 2: Temporal Index & As-Of 2-Hop Scaling (500 → 20,000 Edges)

| Graph Size (Edges) | Indexed 2-Hop p95 (ms) | Full-History Scan p95 (ms) | Speedup | Indexed Avg Tokens | Full-History Avg Tokens | Token Reduction |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | 0.21 ms | 1.43 ms | 6.8x | 71 | 7,406 | 99.0% |
| 2,000 | 0.66 ms | 5.95 ms | 9.0x | 925 | 72,407 | 98.7% |
| 5,000 | 0.89 ms | 12.57 ms | 14.2x | 1,042 | 100,771 | 99.0% |
| 10,000 | 0.86 ms | 21.63 ms | 25.1x | 877 | 108,410 | 99.2% |
| **20,000** | **1.02 ms** | **41.30 ms** | **40.7x** | **932** | **119,118** | **99.2%** |

![Experiment 2 Scaling Latency & Tokens](charts/exp2_scaling_latency_tokens.png)

### Experiment 3: Non-Destructive Interval-Closing & Contradiction Write Gate (170 Ops)

Replaying 120 sequential tier transitions + 30 retroactive audit restatements + 20 contradictory writes:

| Write Strategy | Overlapping Active Pairs | Entity Corruption Rate | Audit Lineage Preserved | Contradictions Blocked | p95 Write Latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Naive Append** | 320 | 100.0% | 0.0% | 0 / 20 | — |
| **Destructive Overwrite** | 0 | 0.0% | 0.0% | 0 / 20 | — |
| **Bi-Temporal Write Gate** | **0** | **0.0%** | **100.0%** | **20 / 20** | **0.04 ms** |

![Experiment 3 Write Gate Integrity](charts/exp3_write_gate_integrity.png)

---

## Interactive FastAPI Bi-Temporal Knowledge Graph Explorer

Explore both clocks interactively with Valid-Time and Transaction-Time sliders, an indexed 2-hop subgraph view, chronological evolution diffs, and the immutable audit ledger:

![Retroactive Audit Divergence View](screenshots/explorer_audit_divergence.png)

![Chronological Evolution Diff View](screenshots/explorer_evolution_diff.png)

---

## Quickstart (Run Locally in 60 Seconds)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Build the Helios Meridian bi-temporal database & run all 3 benchmark experiments
python src/benchmark.py

# 2. Regenerate charts and architecture diagrams
python src/make_charts.py
python src/make_diagrams.py

# 3. Launch the interactive Bi-Temporal Knowledge Graph Explorer on port 8602
PYTHONPATH=src uvicorn app:app --host 127.0.0.1 --port 8602
```
