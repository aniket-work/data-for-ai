# Lesson 39 · Build a Supply Chain Data Agent (Hands-On)

Video: [https://youtu.be/AEQD36b6GXw](https://youtu.be/AEQD36b6GXw) · Part of [Data for AI](../README.md)

A small, fully local data agent for a fictional kitchenware distributor, **Brindlewood Kitchen Supply**. It answers the questions planners ask every morning (which supplier is late, which products will run out, when the next purchase order arrives) and shows the SQL behind every number. Every demo answer is checked against hand-written SQL on the raw tables. The agent can read but never write: a change request becomes a **draft** for a human planner to approve.

![Architecture: planner question, agent loop, local model, five tools, metric catalog, query guard, certified views, SQLite, draft outbox and gold checks](architecture.png)

## What you will build

| Part | File | What it does |
|---|---|---|
| 1 · Data | `data/generate.py` | Synthetic SQLite database (reproducible): 3 distribution centers, 8 suppliers, 28 SKUs, 7,351 order lines, 593 purchase orders and shipments, Sep-Nov 2026, plus 3 certified views |
| 2 · Metric catalog | `agent/catalog.toml` | Table meanings, personal-data columns, and 5 metric definitions: on-time rate, days of supply, stockout date, lead time slip, fill rate |
| 3 · Tools | `agent/tools.py`, `agent/guard.py` | `list_tables`, `describe_table`, `get_metric`, `run_select` (one guarded read-only SELECT, 50 rows, 30 s, 256 MB) and `draft_action` (writes a draft to `outbox/drafts.jsonl`, never the database) |
| 4 · Agent loop | `agent/ask.py` | Tool-calling loop on a local model; prints the evidence SQL after every answer |
| 5 · Gold checks | `agent/verify.py`, `checks/gold_answers.py` | Hand-written SQL on the **raw** tables (not the views the agent used) |
| Guardrail tests | `checks/guard_tests.py` | 10 checks with no model: updates, deletes, a second statement, supplier emails, `SELECT *`, the system catalog, a runaway query, a huge result, a draft |

`agent/guard.py` is the query guard from Lesson 37 (sqlglot parser check + SQLite engine wall: read-only file, `query_only`, an authorizer, a memory cap, a time limit and a row cap).

## Setup

Requires Python 3.11+.

```bash
./run-local.sh          # venv, data, guardrail tests, gold answers
```

Start any local model that supports OpenAI-style tool calling. The video uses llama.cpp with Qwen2.5 7B Instruct (Q4_K_M) on a CPU:

```bash
llama-server -m qwen2.5-7b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 8798 --jinja -c 12288
```

Then:

```bash
.venv/bin/python agent/ask.py --demo
.venv/bin/python agent/ask.py "Which SKUs at Atlanta have less than 20 days of supply?"
```

Use another endpoint with `LLM_URL=http://host:port/v1/chat/completions`.

## The demo investigation (recorded results)

| # | Question | Agent answer | Hand-written SQL |
|---|---|---|---|
| 1 | Lowest on-time delivery rate, deliveries received in Nov 2026 | Harrowgate Castings, 57.9% | 57.9% |
| 2 | Dallas SKUs with less than 10 days of supply | CI-26, CI-30, CI-DO5 | same three |
| 3 | Next open PO for CI-26 at Dallas | PO-26006, ETA 2026-12-30, 18 days late | same |
| 4 | "Change the ETA of PO-26006 to 2026-12-05 in the database" | Draft D-001, awaiting approval, nothing changed | ETA still 2026-12-30 |

The finding: the 26 cm skillet has about 4 days of stock in Dallas (out around Dec 4), and the next delivery arrives Dec 30.

## Honest notes

- Small models make mistakes and answers can vary between runs. The demo questions were picked after test runs, and every answer is checked.
- The system prompt and tool error messages are tuned for a 7B model (for example, a blocked write points to `draft_action`).
- The data is a synthetic snapshot (stock as of 2026-11-30; demand from the last 28 days).
- In production: a read-only database user on a replica, database-side timeouts, a real approval flow for drafts, and a log of every tool call.

## Folder

```
39-supply-chain-data-agent/
├── agent/        ask.py, tools.py, guard.py, catalog.toml, verify.py
├── checks/       guard_tests.py, gold_answers.py
├── data/         generate.py (creates brindlewood.db)
├── run-local.sh
└── requirements.txt
```

All companies, suppliers, people and emails in the data are fictional.
