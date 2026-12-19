# Lesson 62: AI Memory, Knowledge & Data Understanding: Why Agents Need All Three Layers

> **Video:** coming soon

Same eight hospital supply orders, same data, three AI agents. A **memory only** agent scores **1 of 8** and leaks stale stock
from old notes. A **live data only** agent scores **2 of 8**: it sees prices and counts in SQL but not clinical meaning, so it
picks cheaper non sterile exam gloves for a surgical kit. The **unified three layer** agent keeps AI memory, organizational
knowledge and live data in separate stores and resolves conflicts explicitly: **8 of 8**, with zero stale leaks and zero policy
violations. The example is **Clearbrook Medical Supply**, a fictional medical distributor (all data is synthetic).

![Architecture](architecture.png)

```
Hospital request -> Intent and layer router
   -> L1 AI Memory:          episodic notes and preferences, superseded records filtered out
   -> L2 Org Knowledge:      versioned semantic graph (ontology 2026.4): substitutions, approvals, expiry floors, vendor tiers
   -> L3 Live Data:          operational SQLite ERP tables, queried fresh every turn
   -> Conflict and provenance merger (live SQL over stale memory, knowledge graph over naive SQL) -> grounded answer with source tags
```

## What you will see

1. **The conflation trap.** Memory only quotes a stale November note (420 cases of surgical gloves) when live stock is 12.
   Data only substitutes the cheapest match, non sterile SKU-415, for a surgical kit and misses the Friday delivery preference.
2. **Layer 1, AI Memory.** Timestamps and supersession pointers: MEM-004 supersedes MEM-003, so St. Jude's old Tuesday restock
   day never leaks back and the answer is Thursday.
3. **Layer 2, Organizational Knowledge.** FDA equivalent substitutions (SKU-402 to SKU-409), cold chain dual signoff above
   $10,000, a 90 day surgical lot expiry floor and vendor tier rules.
4. **Layer 3, Live Structured Data.** Current warehouse stock, open purchase orders, live prices and lot expiries.
5. **Conflict precedence.** Four collisions are caught and logged across the eight tasks: three times live SQL overrode stale
   stock or price snapshots in memory, and once temporal supersession replaced Tuesday with Thursday.
6. **A head to head scorecard** and **verify.py** with 71 automated checks.

## Files

| File | Purpose |
| --- | --- |
| setup_data.py | Builds the synthetic SQLite database clearbrook.db (3 warehouses, 11 inventory rows, 3 purchase orders, 3 hospital accounts, 9 memory records) and knowledge_graph.json (7 governed rules) |
| layers.py | The three layers: MemoryLayer (with supersession), KnowledgeLayer (semantic graph) and LiveDataLayer (live SQLite queries) |
| agents.py | The eight hospital supply tasks, the Memory-Only, Data-Only and Unified 3-Layer agents, and the deterministic evaluator |
| benchmark.py | Terminal views: layers, inspect T1 to T8, conflicts, scorecard |
| verify.py | 71 automated checks over database integrity, supersession, ontology rules, conflict precedence and scorecard totals |

## Run it

```
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python setup_data.py               # build the synthetic three layer store
python benchmark.py layers         # compare the three layers and their failure modes
python benchmark.py inspect T1     # task deep dive across all three agents (T1 to T8)
python benchmark.py conflicts      # every layer conflict caught and resolved
python benchmark.py scorecard      # full 8 task head to head scorecard
python verify.py                   # ALL CHECKS PASSED: 71/71
```

## The study behind the lesson

Rasmussen et al., *Zep: A Temporal Knowledge Graph Architecture for Agent Memory* (2025). Zep, powered by Graphiti, separates
raw episodic messages from resolved semantic entities and tracks when facts are superseded. On LongMemEval-S with GPT-4o, full
context stuffing averaged 115,000 tokens, 28.9 seconds latency and 60.2 percent accuracy. Zep used about 1,600 tokens, cut
latency to 2.58 seconds and reached 71.2 percent accuracy. On temporal reasoning, accuracy rose from 45.1 to 62.4 percent.

## Honest notes

The three layers, the SQLite queries, the knowledge graph lookups, the supersession logic and the conflict log are real and run
locally in Python. **No language model is called.** Answers come from a deterministic local router, which isolates the effect of
the data architecture. Clearbrook Medical Supply is fictional and all data is synthetic.
