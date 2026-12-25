# Lesson 95 — Context Graphs: Teaching AI How Your Business Makes Decisions

> **Practical demonstration:** Capture decisions, exceptions, and their supporting evidence in an append-only Context Graph (SQLite + NetworkX) with a 3-experiment local CPU benchmark and interactive FastAPI Explorer.

[Watch Lesson 95 on YouTube](https://youtu.be/9yp3L1hgpkQ)

---

## Why Systems of Record Fail AI Agents

Systems of record (CRM, ERP, billing databases) only store **final state** — for example, *"Renewal approved at 24% discount."* They never store the **decision trace**:
- Which policy version and rule were overridden?
- What verifiable evidence (IoT cold-chain telemetry, competitor quote, CFO letter) justified the exception?
- Who had authority to approve it?
- Is that precedent still **active**, **conditional**, or **expired / superseded**?

A **Context Graph** models **Customers, Versioned Policies, Hard Guardrails, Decision Traces, Cryptographic Evidence Nodes (SHA-256), Approvers, and Temporal Exception Precedents** as an append-only linked graph so AI agents reason over institutional judgment with verifiable proof.

![VerveGrid Context Graph Architecture](diagrams/architecture.png)

---

## Hands-On Local CPU Benchmark (VerveGrid Logistics)

We seed a deterministic enterprise dataset (`seed=95`) for the fictional cold-chain freight operator **VerveGrid Logistics**:
- **30 enterprise accounts** (Strategic, Enterprise, Mid-Market, SMB)
- **18 versioned policies** across 4 domains (Renewal Discounts, SLA Credit Waivers, Rush Cold-Chain Routing, Credit-Limit Overrides), including **5 non-waivable hard guardrails**
- **120 historical append-only DecisionTrace nodes**, **174 SHA-256 Evidence nodes**, **40 ExceptionPrecedents** (20 active, 12 expired, 8 conditional), and **180 raw unstructured Slack/ticket/email logs** (**388 initial nodes, 634 typed edges**)

### Experiment 1 — 30 Complex Enterprise Decision Scenarios

| Engine | Decision Accuracy | Exception Precedent Recall | Evidence Citation Completeness | Policy Violation Rate |
| --- | ---: | ---: | ---: | ---: |
| **Static Policy RAG (TF-IDF)** | 73.3% (22/30) | 0.0% (0/8) | 0.0% | 0.0% |
| **SQL Final-State Only (CRM/ERP)** | 53.3% (16/30) | 0.0% (0/8) | 0.0% | **46.7% (14/30)** |
| **Context Graph Traversal (2–3 Hop)** | **100.0% (30/30)** | **100.0% (8/8)** | **100.0% (30/30)** | **0.0% (0/30)** |

![Experiment 1 Decision Quality](charts/exp1_decision_quality.png)

### Experiment 2 — Context Efficiency & Sub-Millisecond Latency

| Retrieval Strategy | Avg Tokens / Decision | Token Reduction | Signal-to-Noise Ratio | p95 Latency (Local CPU) |
| --- | ---: | ---: | ---: | ---: |
| **Raw Unstructured Dump (Slack + Email + Policies)** | 9,784 | baseline | 0.9% | 0.025 ms |
| **Context Graph — 2-Hop Subgraph** | **368** | **96.2%** | **98.3%** | **0.083 ms** |
| **Context Graph — 3-Hop (+ Evidence Hashes & Approvers)** | **580** | **94.1%** | **98.5%** | **0.150 ms** |

![Experiment 2 Context Efficiency](charts/exp2_context_efficiency.png)

### Experiment 3 — Immutable Decision Write-Back & Evidence Gate (24 Proposals)

- **Valid Decision Commit Rate:** **100.0% (12/12 committed)** — ledger grows append-only from **120 → 132 verified traces** (**412 nodes, 688 edges**) with **100.0% SHA-256 hash-chain integrity**.
- **Ungrounded Decision Block Rate:** **100.0% (12/12 blocked)**:
  - 3 missing / invalid SHA-256 evidence hashes
  - 3 expired exception precedent citations
  - 2 stale policy versions
  - 2 unauthorized approver ranks
  - 2 hard-guardrail breaches (active credit hold & missing safety compliance certificate)

![Experiment 3 Write-Back Gate](charts/exp3_writeback_gate.png)

---

## Interactive FastAPI Explorer (Port 8597)

![VerveGrid Context Graph Explorer](screenshots/explorer_overview.png)

---

## Quick Start (100% Local CPU, Zero Paid APIs)

```bash
python3 -m venv venv && source venv/bin/activate
pip install networkx fastapi uvicorn matplotlib numpy pillow

# 1. Seed SQLite + NetworkX Context Graph & run all 3 benchmark experiments
python src/benchmark.py

# 2. Launch the interactive Context Graph & Decision Trace Explorer
cd src && uvicorn app:app --host 127.0.0.1 --port 8597
# Open http://127.0.0.1:8597
```
