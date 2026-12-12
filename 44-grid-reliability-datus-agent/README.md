# Lesson 44: Get the Outage Number Right with Datus Agent

Hands-on companion for the Data for AI video **"Get the Outage Number Right: Datus Agent Hands-On with Context, Metrics and a Local LLM"**.

Video: https://youtu.be/d7jVE5uMDnI

A power utility asks: *What was our SAIDI this year?* The regulator's answer depends on rules that are not in any schema:

| Rule | Meaning |
|---|---|
| Sustained only | interruptions of 5 minutes or more |
| Unplanned only | planned maintenance is reported separately |
| No major event days | the August 14 and 15 storm is its own number |
| All customers served | divide by 370,300 customers, not by customers interrupted |

We give those rules to [Datus Agent](https://github.com/Datus-ai/Datus-agent) (open source, Apache 2.0) as context: a semantic model with governed metrics, a rules file and scoped subagents, all running with a local model (Qwen3 8B on llama.cpp, CPU only).

## What is inside

| Path | What it does |
|---|---|
| data/generate.py | Builds ferncastle.duckdb: 4 regions, 48 feeders, 370,300 customers, 910 outages (synthetic, reproducible) and the outage_events view |
| context/ferncastle_reliability.yml | Semantic model (OSI format) with governed saidi, saifi and major event metrics |
| context/reliability_rules.md | The business rules the agent reads |
| datus_project/ | Datus project folder plus agent.yml with two subagents: grid_baseline (database tools only) and grid_reliability (ask_metrics with semantic tools) |
| runs/ | Real Datus transcripts (JSONL) from the video |
| agent/companion.py | Companion planner: the local model plans JSON calls, Datus SemanticTools run them, code writes the answer |
| app/ | FastAPI web UI on port 8842 |
| verify.py | Recomputes every figure from the raw tables, no semantic model |

## Results (Jan 1 to Nov 30, 2026)

| Figure | verify.py | Datus |
|---|---|---|
| SAIDI | 167.62 min | 167.62 |
| SAIFI | 1.656 | 1.656 |
| CAIDI | 101.2 min | |
| October vs September | +17.31 | +17.31 |
| of which Millbrook | +14.52 | +14.52 |
| of which EQUIPMENT | +15.57 | +15.57 |
| SAIDI with the storm | 744.2 | 744.2 |
| Baseline subagent (no context) | | 4,733,757.1 "minutes" (wrong) |

Honest note: in one run the 8B model read only January (16.88) from its own correct monthly table, so the companion builds the final answer in code.

## Run it

1. Start a local OpenAI compatible model on port 8841, for example llama.cpp:
   llama-server -m qwen3-8b.gguf --port 8841 --jinja --reasoning-budget 0 -c 32768
2. ./run-local.sh (Python 3.12; Datus does not work on 3.13 yet)
3. Open http://127.0.0.1:8842 and ask: What was our SAIDI and SAIFI for January to November 2026?

Datus CLI, from datus_project/:

    datus --datasource ferncastle --subagent grid_baseline --print "What was our SAIDI for January to November 2026?" --permission-mode auto
    datus --datasource ferncastle --subagent grid_reliability --print "Why did SAIDI go up in October 2026 compared with September?" --permission-mode auto

Tips learned while building: Datus time ranges are end exclusive (end on 2026-12-01 to include November 30); write ratio metrics with the sql expression form; keep small models on a few tools and few turns.

The opening story is the August 14, 2003 blackout, from the official U.S.-Canada task force final report. Ferncastle Electric is fictional and all data is synthetic.
