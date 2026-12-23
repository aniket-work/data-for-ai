# Lesson 82: The LLM Wiki Pattern (Compile Knowledge Instead of Retrieving It)

> **Data for AI** — Lesson 82 Hands-On Code, Obsidian Vault & Two-Regime Benchmark
> Video: *(publishing shortly)*

Andrej Karpathy's April 3, 2026 **LLM Wiki pattern** proposes a sharp shift from classic RAG: instead of re-chunking and searching raw documents on every query, an LLM **compiles** raw sources once into an interlinked 3-folder Obsidian markdown vault (`raw/` → `wiki/` → `outputs/`) with `[[wikilinks]]`, `index.md`, `log.md`, and automated `lint` checks — **without a vector database**.

This lesson builds a complete Obsidian-ready vault for **Vespera Maritime Systems** (96 curated engineering articles, 4 autonomous subsea vehicles, 10 superseding 2025→2026 engineering bulletins) and benchmarks LLM Wiki honestly against local **Vector RAG** (`BAAI/bge-small-en-v1.5` + Qdrant) across **two regimes**:

---

## Regime 1: Bounded Curated Corpus (96 Articles, 36 Labeled Queries)

| Query Bucket (9 each) | Vector RAG (Qdrant + bge-small, Top-5) | LLM Wiki (`index.md` + `[[wikilinks]]`) | Delta |
|---|---:|---:|---:|
| Single-Fact Lookup | 100.0% | 100.0% | +0.0 pts |
| **Multi-Hop Synthesis** | **33.3%** | **88.9%** | **+55.6 pts** |
| Contradiction Resolution | 100.0% | 100.0% | +0.0 pts *(explicitly reconciled in wiki)* |
| Cross-Reference Summary | 77.8% | 88.9% | +11.1 pts |
| **Overall Completeness (36 queries)** | **77.8%** | **94.4%** | **+16.6 pts** |
| Retrieval Latency (p50, CPU) | 4.00 ms | **0.39 ms** | **10.3x faster** |
| Avg Input Tokens / Query | **589 tok** | 2,644 tok | 4.5x more context tokens |

**Automated Lint Hygiene Audit (`vault/outputs/lint_report.md`):**
- Caught **1 unindexed orphan raw source** (`raw/096_orphan_field_memo_arctic_drift.md`)
- Caught **1 stale wiki page** (`wiki/vehicle-nautilus-iv.md` compiled 2026-04-05 vs newer `raw/090_nautilus-iv_post-dive-qa.md` dated 2026-04-12)
- Verified **0 broken `[[wikilinks]]`** across 21 compiled pages and **10 reconciled contradictions**

![Regime 1 Bounded Corpus Benchmark](outputs/chart1_bounded_regime.png)

---

## Regime 2: Honest Scaling & Dynamic Churn Crossover (100 → 10,000 Docs)

LLM Wiki assumes **bounded, curated, relatively stable knowledge** (~50–250 articles). As corpus size or daily update churn grows, `wiki/index.md` bloats past practical per-query token budgets and LLM recompilation/linting costs explode while Vector RAG stays flat `O(1)` per query:

| Corpus Size | `index.md` Tokens | LLM Wiki (2%/mo churn) | LLM Wiki (10%/day churn) | Vector RAG (1k queries/mo) | Recommended |
|---:|---:|---:|---:|---:|---|
| 100 docs | 1,188 tok | $8.62/mo | $10.56/mo | $2.62/mo | **LLM Wiki** |
| 250 docs | 2,970 tok | $13.29/mo | $18.16/mo | $2.62/mo | **LLM Wiki** |
| 500 docs | 5,940 tok | $21.08/mo | $30.81/mo | $2.62/mo | **Hybrid (Wiki + RAG)** |
| 1,000 docs | 11,880 tok | $36.66/mo | $56.12/mo | $2.62/mo | **Vector RAG** |
| 5,000 docs | 59,400 tok | $161.28/mo | $258.62/mo | $2.62/mo | **Vector RAG** |
| 10,000 docs | 118,800 tok | $317.05/mo | $511.75/mo | $2.62/mo | **Vector RAG** |

![Regime 2 Scaling Crossover](outputs/chart2_scaling_crossover.png)

---

## Quickstart (100% Local CPU — Zero Paid API Keys)

```bash
pip install -r requirements.txt

# 1. Generate 96 raw Vespera Maritime docs & compile + lint the Obsidian vault
python data/generate_corpus.py
python src/wiki_compiler.py --mode local

# Optional: use your local OpenAI-compatible server (oMLX :8998 / Ollama :11434)
# OPENAI_BASE_URL=http://localhost:8998/v1 python src/wiki_compiler.py --mode llm

# 2. Run the two-regime LLM Wiki vs Qdrant Vector RAG benchmark & generate charts
python src/benchmark.py

# 3. Launch the Obsidian-style Vault & Benchmark Explorer (http://127.0.0.1:8584)
uvicorn --app-dir app server:app --port 8584
```

You can also open `./vault/` directly in **Obsidian Desktop** to explore the `[[wikilinks]]` graph, compiled platform pages, and backlinks.

---

## Folder Layout

- `vault/` — Complete Obsidian-ready 3-folder vault (`SCHEMA.md`, `.obsidian/`, `raw/`, `wiki/`, `outputs/`)
- `data/generate_corpus.py` — Generates the 96 Vespera Maritime Systems markdown articles
- `src/wiki_compiler.py` — Dual-mode (local CPU / local OpenAI-compatible LLM) ingest compiler, query engine, and linter
- `src/benchmark.py` — Two-regime benchmark (Qdrant + FastEmbed vs LLM Wiki) and chart generator
- `app/server.py` + `app/index.html` — Interactive FastAPI Obsidian-style Vault & Benchmark Explorer (port 8584)
- `outputs/` — Benchmark charts and Explorer desktop screenshots
