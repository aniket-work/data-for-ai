# Lesson 113: Knowledge Graph Reasoning vs LLM Reasoning

> **Video:** [Watch Lesson 113 on YouTube](https://youtu.be/xyfpohmZck0)

**Deterministic Graph Traversal vs Model-Generated Multi-Hop Answers (100% Local CPU)**

This hands-on lesson compares **Flat-Context Serialized-Triples LLM Reasoning** against **Pure Deterministic Knowledge Graph Traversal** and a **Hybrid Neuro-Symbolic Architecture** on an enterprise **Supply-Chain & Corporate Ownership Risk Graph** for the fictional **Ardenvale Global Holdings** (**3,500 typed nodes**, **11,110 directed typed edges**) stored in **SQLite** and queried with **Python + NetworkX + FastAPI**.

> **Video:** *Link TBD (coming soon on Data for AI)*

---

## Core Thesis

- **Large Language Models** excel at natural-language intent parsing and executive explanation, but degrade sharply across **3–6 hop transitive inference**, multiplicative beneficial ownership stakes, exhaustive sole-source supply cascades, and circular ownership loops.
- **Deterministic Knowledge Graph Reasoning** (formal BFS/DFS, exact stake-product propagation, cycle detection, and edge-by-edge **SHA-256 Proof Certificates**) guarantees **100.0% accuracy**, **0.0% hallucinated edges**, and **100.0% repeat-run determinism** in sub-millisecond local CPU time.
- **Hybrid Neuro-Symbolic Architecture** pairs natural-language intent parsing with deterministic graph execution and grounded synthesis citing *only* verified proof edges.

![Hybrid Neuro-Symbolic Architecture](diagrams/neuro_symbolic_architecture.png)

---

## Enterprise Risk Graph & 60-Query Multi-Hop Suite

- **Enterprise:** Ardenvale Global Holdings (fictional industrial group, deterministic seed `2026113`)
- **Scale:** **3,500 typed nodes** (15 HoldingCompanies, 185 Subsidiaries, 900 Suppliers, 1,400 Components, 550 Factories, 410 ProductLines, 40 Jurisdictions) and **11,110 directed typed edges** (`OWNS`, `SUPPLIES`, `DEPENDS_ON`, `MANUFACTURES`, `LOCATED_IN`)
- **Evaluation Suite:** **60 multi-hop queries** — exactly **10 queries at every hop depth from 1-hop to 6-hop** across 4 reasoning families:
  1. **Transitive Beneficial Ownership (>25% UBO)** (18 queries, including diamond cross-holdings)
  2. **Single-Point-of-Failure (SPOF) Supply-Chain Cascades** (15 queries, sole-source revenue-at-risk)
  3. **Sanctioned-Jurisdiction Exposure** (15 queries, indirect multi-tier vendor/subsidiary links)
  4. **Circular Ownership Loops** (12 queries at depths 3–6, mixing true cycles and open chains)

> **Methodology Transparency:** Baseline A (`FlatContextLLMBaseline` in `src/kg_engine.py`) is an explicitly documented **transparent local CPU simulation** of flat-context serialized-triples LLM reasoning (48-triple lexical context window, depth-dependent bridge truncation, multiplicative arithmetic drift, shortcut-edge hallucination, and temperature sampling variance) — zero external API keys required, 100% reproducible.

---

## Local CPU Benchmark Results (60 Queries x 5 Runs = 300 Executions)

### Experiment 1: Multi-Hop Accuracy by Traversal Depth (1-Hop to 6-Hop)

| Hop Depth | Queries | Flat-Context LLM Baseline | Pure Deterministic KG | Hybrid Neuro-Symbolic |
| :--- | :---: | :---: | :---: | :---: |
| 1-Hop | 10 | 90.0% | **100.0%** | **100.0%** |
| 2-Hop | 10 | 90.0% | **100.0%** | **100.0%** |
| 3-Hop | 10 | 40.0% | **100.0%** | **100.0%** |
| 4-Hop | 10 | 30.0% | **100.0%** | **100.0%** |
| 5-Hop | 10 | 20.0% | **100.0%** | **100.0%** |
| 6-Hop | 10 | 20.0% | **100.0%** | **100.0%** |
| **Overall** | **60** | **48.3%** | **100.0%** | **100.0%** |

![Experiment 1: Multi-Hop Accuracy by Depth](charts/exp1_multihop_accuracy.png)

### Experiment 2: Hallucinated Edges, Cycle/Cascade Recall & Proof Coverage

| Metric | Flat-Context LLM Baseline | Pure Deterministic KG | Hybrid Neuro-Symbolic |
| :--- | :---: | :---: | :---: |
| Hallucinated Shortcut Edges (Lower is better) | 28.3% (17/60) | **0.0% (0/60)** | **0.0% (0/60)** |
| Cycle & Cascade Recall (23 positive cases) | 39.1% | **100.0%** | **100.0%** |
| Verifiable SHA-256 Proof-Certificate Coverage | 0.0% | **100.0%** | **100.0%** |

![Experiment 2: Hallucinated Edges & Proof Coverage](charts/exp2_hallucination_proofs.png)

### Experiment 3: 5x Repeat-Run Determinism & Local CPU Latency

| Metric | Flat-Context LLM Baseline | Pure Deterministic KG | Hybrid Neuro-Symbolic |
| :--- | :---: | :---: | :---: |
| 5x Repeat-Run Exact Consistency | 28.3% | **100.0%** | **100.0%** |
| p50 Query Latency (Local CPU) | 44.364 ms | **0.031 ms** | **0.041 ms** |
| p95 Query Latency (Local CPU) | 61.277 ms | **0.080 ms** | **0.089 ms** |

![Experiment 3: Repeat-Run Determinism & Latency](charts/exp3_determinism_latency.png)

---

## Interactive FastAPI Workbench (Port 8615)

The local workbench lets you compare Flat-Context LLM Baseline vs Hybrid Neuro-Symbolic side by side, inspect SVG multi-hop proof graphs, and review sole-source revenue-at-risk cascades.

![Side-by-Side Comparator & Multi-Hop Proof Graph](screenshots/workbench_comparator.png)
![Ownership & Cascade Risk Inspector](screenshots/workbench_risk_inspector.png)

---

## Quickstart (100% Local CPU)

```bash
pip install -r requirements.txt

# 1. Build the 3,500-node SQLite graph and run all 3 benchmark experiments
python src/benchmark.py

# 2. Regenerate charts and the architecture diagram
python src/gen_charts.py

# 3. Launch the interactive KG vs LLM Reasoning Workbench on port 8615
uvicorn app:app --app-dir src --host 127.0.0.1 --port 8615
```

---

## Folder Structure

```text
113-knowledge-graph-reasoning-vs-llm-reasoning/
├── README.md
├── requirements.txt
├── src/
│   ├── kg_engine.py        # 3,500-node graph builder, Deterministic KG, Hybrid Neuro-Symbolic, Baseline A
│   ├── benchmark.py        # 3-experiment local CPU benchmark runner (300 executions/system)
│   ├── gen_charts.py       # Benchmark charts & architecture diagram generator
│   └── app.py              # Interactive FastAPI Workbench (port 8615)
├── data/
│   ├── benchmark_results.json
│   └── eval_queries.json
├── charts/
│   ├── exp1_multihop_accuracy.png
│   ├── exp2_hallucination_proofs.png
│   └── exp3_determinism_latency.png
├── diagrams/
│   └── neuro_symbolic_architecture.png
└── screenshots/
    ├── workbench_comparator.png
    └── workbench_risk_inspector.png
```
