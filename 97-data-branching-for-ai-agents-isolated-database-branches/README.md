# Lesson 97 · Data Branching for AI Agents: Isolated Database Branches & 3-Way Merge

> **Video:** [Watch Lesson 97 on YouTube](https://youtu.be/9isxMb8LCGg)

Letting AI agents run write experiments directly on shared production or staging databases causes silent data corruption, cross-agent race conditions, and painful full-snapshot rollbacks.

In this hands-on lesson for **Data for AI**, we build a **100% local CPU Copy-on-Write (CoW) Database Branching & Three-Way Merge Engine** in Python (`sqlite3` + `DuckDB` verification) for the fictional enterprise **Cairnstone Clearing & Treasury** (**250,000 operational rows**), benchmark it across 3 local CPU experiments, and explore live branch diffs, write-write conflicts, and invariant blocks in an interactive **FastAPI Workbench (port 8599)**.

> **Data Branching vs Database Cloning:**
> - **Data Branching (Lesson 97):** Multi-branch Git-style commit graph, cell-level diffs, automated invariant gates, and bidirectional **three-way merge** back into `main`.
> - **Database Cloning (Lesson 98 next):** One-way throwaway operational sandbox for testing without ever merging back to production.

---

## Architecture

![Copy-on-Write Data Branching Architecture](diagrams/cow_branching_architecture.png)

- **Immutable Base (`main.db`)**: 250,000 rows across `accounts` (25,000), `credit_limits` (25,000), `fee_schedules` (25,000), and `settlement_ledger` (175,000) — `13.86 MB` on disk, deterministic seed `9701`.
- **Copy-on-Write Overlays (`branches/*.overlay.db`)**: Each agent branch is created in **~1.86 ms** with a **~24 KB** delta overlay — zero base-table duplication.
- **Automated Invariant Gate**: Deterministic checks enforcing `no_negative_balances`, `credit_and_fee_bounds`, `fk_integrity`, and `row_count_guardrail` (blocks > 5% mass deletions).
- **Three-Way Merge**: Compares `(base_commit, main_head, branch_head)` per cell — non-overlapping updates merge atomically, overlapping write-write conflicts halt cleanly with exact cell diffs, and bad branches discard in **~1.09 ms** at **0.0% blast radius**.

---

## Local CPU Benchmark Results (250,000 Rows, Zero Paid APIs)

### Experiment 1 · Full DB Copy vs Copy-on-Write Scaling (1 → 50 Concurrent Agent Branches)

![Exp 1 Scaling Chart](charts/exp1_cow_scaling.png)

| Concurrent Branches | Full Copy Storage | CoW Overlay Storage | Storage Reduction | Full Copy Total | CoW Total (Create/Branch) | Speedup |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 13.86 MB | 0.03 MB | **500×** | 21 ms | 6 ms | 3.5× |
| 10 | 138.55 MB | 0.27 MB | **505×** | 211 ms | 47 ms | 4.5× |
| 25 | 346.38 MB | 0.69 MB | **502×** | 468 ms | 108 ms | 4.3× |
| **50** | **692.77 MB** | **1.38 MB** | **502.4× leaner** | **1,068.26 ms** | **254.59 ms (1.855 ms create)** | **4.2× faster** |

### Experiment 2 · Shared Staging DB vs Isolated CoW Branches (20 Parallel Agents: 16 Valid + 4 Faulty)

![Exp 2 Isolation Chart](charts/exp2_isolation_safety.png)

| Metric | Shared Staging DB | Isolated CoW Branches |
| --- | ---: | ---: |
| Main / Staging Corruption Events | 4 events | **0 events** |
| Cross-Agent Interference Rate | 100.0% (16/16 valid agents hit) | **0.0% (0/16 hit)** |
| Rollback / Discard Latency | 23.33 ms (full backup restore) | **1.093 ms (21.3× faster)** |
| Cell-Level Diff Auditability | 0.0% | **100.0% (SHA-256 digests)** |

### Experiment 3 · Automated Invariant Gate & Three-Way Merge (12 Candidate Branches)

![Exp 3 Invariant & Merge Chart](charts/exp3_invariant_merge.png)

- **6 / 6** clean non-overlapping branches merged atomically into `main`
- **2 / 2** write-write cell conflicts caught and halted before overwriting `main`
- **4 / 4** invariant-violating branches (negative balances, > 5% mass delete, orphan FK, 420 bps wire fee) blocked & discarded at **0.0% blast radius**
- **5.904 ms** average invariant gate latency; **100%** `main.db` integrity verified via SQLite & DuckDB

---

## Interactive FastAPI Workbench (Port 8599)

| Three-Way Write-Write Conflict Inspector | Automated Invariant Gate Block |
| --- | --- |
| ![Conflict Inspector](screenshots/workbench_conflict_diff.png) | ![Invariant Block](screenshots/workbench_invariant_block.png) |

---

## Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Build 250,000-row Cairnstone DB + run all 3 local CPU experiments
python src/benchmark.py

# 2. Regenerate charts & architecture diagram
python src/make_charts.py

# 3. Launch the interactive Agent Data Branching Workbench on port 8599
cd src && uvicorn app:app --host 127.0.0.1 --port 8599
```

---

## Repository Contents

- `src/branch_engine.py` — Cairnstone 250k-row dataset builder + `CoWBranchStore` (overlays, Commit DAG, cell diffs, invariant gate, 3-way merge)
- `src/benchmark.py` — Reproducible 3-experiment local CPU benchmark + DuckDB verification
- `src/make_charts.py` — Dark-theme benchmark charts & architecture diagram generator
- `src/app.py` & `src/workbench.html` — FastAPI Workbench UI (port 8599)
- `data/benchmark_results.json` — Exact benchmark metrics
- `charts/`, `diagrams/`, `screenshots/` — All rendered visuals
