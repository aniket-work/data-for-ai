# Lesson 96 · Agentic Memory: How AI Remembers Enterprise Knowledge

> **Video:** [Watch Lesson 96 on YouTube](https://youtu.be/A0mwqI27iHE) · **Duration:** 12:13 · **100% Local CPU (Zero Paid APIs)**

Stateless LLM calls forget everything between sessions, unbounded chat logs blow up prompt token budgets, and flat vector RAG retrieves stale or contradictory facts whenever enterprise knowledge changes over time.

In this hands-on lesson, we build and benchmark a **3-Tier Enterprise Agentic Memory Engine** (`sqlite3` + `FTS5` + local TF-IDF hybrid scoring) for the fictional industrial telemetry enterprise **Solstice Meridian Systems** across **50 multi-session agent trajectories** (10 accounts × 5 sessions across 4 strictly isolated tenants).

![3-Tier Agentic Memory Architecture](diagrams/agentic_memory_architecture.png)

---

## Architecture: 3-Tier Enterprise Agentic Memory

1. **Tier 1 · Working Memory:** Strictly bounded active-session scratchpad (≤380 tokens) holding the current goal, active entity slots, top active canonical facts, and top BM25-ranked episodic summaries.
2. **Tier 2 · Episodic Memory:** Append-only SQLite session ledger indexed with `FTS5` + `BM25` relevance ranking, timestamped `day_num`, and SHA-256 provenance hashes.
3. **Tier 3 · Semantic & Procedural Memory:** Canonical entity facts and learned operational SOP rules featuring:
   - **Belief Revision:** Verified updates create version `v2` as `active` and mark `v1` as `superseded` (`superseded_by = new_id`) — preserving full audit lineage while surfacing strictly one active truth.
   - **TTL Decay:** Temporary overrides (such as a 14-day holiday freeze) expire automatically once `created_day + ttl_days < current_day`.
   - **Multi-Tenant Isolation & Write-Provenance Gate:** Strict SQL `WHERE tenant_id = ? AND role_scope IN (...)` filtering at read time + a 5-check deterministic provenance & confidence gate at write time.

---

## 3-Experiment Local CPU Benchmark Results

### Experiment 1 · Memory Architecture Comparison (50 Trajectories, 150 Queries)

| Architecture | Cross-Session Recall | Fact-Update Resolution | Avg Prompt Tokens / Turn | p95 Retrieval Latency |
| --- | ---: | ---: | ---: | ---: |
| Stateless LLM (Session 5 only) | 13.33% (20/150) | 22.22% (20/90) | 46.1 | 0.000 ms |
| Rolling Summary (lossy text) | 53.33% (80/150) | 66.67% (60/90) | 76.1 | 0.000 ms |
| Flat Vector RAG (TF-IDF top-3) | 46.67% (70/150) | 11.11% (10/90) | 144.2 | 0.174 ms |
| **3-Tier Agentic Memory (Ours)** | **100.00% (150/150)** | **100.00% (90/90)** | **132.4** | **0.372 ms** |

![Exp 1 Architecture Comparison](charts/exp1_architecture_comparison.png)

### Experiment 2 · Periodic Consolidation & TTL Decay Scaling (10 → 250 Sessions)

| Sessions | Unbounded Chat Log Tokens | Consolidated 3-Tier Prompt Tokens | Token Reduction | Recall | p95 Latency |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 1,570 | 83.8 | 18.7× | 100.0% | 0.199 ms |
| 50 | 7,850 | 83.8 | 93.7× | 100.0% | 0.201 ms |
| 100 | 15,700 | 83.8 | 187.5× | 100.0% | 0.287 ms |
| **250** | **39,250** | **83.8** | **468.7×** | **100.0%** | **0.700 ms** |

![Exp 2 Consolidation Scaling](charts/exp2_consolidation_scaling.png)

### Experiment 3 · Multi-Tenant Isolation & Write-Provenance Gate

- **Cross-Tenant Isolation (40 adversarial queries):** Unscoped flat index leaks **40/40 (100.0%)** vs Scoped 3-Tier Engine **0/40 (0.0% leakage)**.
- **Write-Provenance & Confidence Gate (32 write attempts):** **100.0% precision & 100.0% recall** — **16/16 valid enterprise updates committed**, **16/16 untrusted/conflicting writes blocked** (4 untrusted sources, 4 prompt injections, 4 low confidence `< 0.75`, 2 missing provenance refs, 2 cross-tenant writes).

![Exp 3 Multi-Tenant Isolation & Provenance Gate](charts/exp3_isolation_provenance_gate.png)

---

## Interactive Inspector UI (FastAPI on Port 8598)

| 3-Tier Memory Browser | Belief-Revision Diff & Replay | Tenant & Provenance Audit |
| :---: | :---: | :---: |
| ![Browser](screenshots/ui_memory_browser.png) | ![Revision](screenshots/ui_belief_revision.png) | ![Audit](screenshots/ui_audit_gate.png) |

---

## Run It Yourself (Local CPU)

```bash
cd 96-agentic-memory-how-ai-remembers-enterprise-knowledge
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Reproduce all 3 experiments & build data/solstice_memory.db (< 1 second)
python src/benchmark.py

# 2. Regenerate charts & architecture diagram
python src/make_charts.py

# 3. Launch the interactive Agentic Memory & Belief-Revision Inspector
uvicorn src.app:app --host 127.0.0.1 --port 8598
```
