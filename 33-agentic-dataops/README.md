# Lesson 33: Can AI Agents Build, Monitor and Repair Data Pipelines?

> **Video:** [https://youtu.be/igGWZZDv9iw](https://youtu.be/igGWZZDv9iw) on [Data for AI](https://www.youtube.com/@data-4-ai)

Agentic data engineering and DataOps, hands-on and fully local. A **Dagster** pipeline loads nightly fare-tap exports for a fictional
city transit agency, **Lumenford Transit**, guarded by a **data contract** and **blocking quality checks**. Then the fare vendor ships an
unannounced **schema change**, the pipeline fails, and a **local LLM agent** diagnoses the problem, tests a fix in a sandbox,
**waits for human approval**, reruns the day and **validates the output**.

- **Dagster** assets with daily partitions and blocking asset checks (a failed check stops everything downstream)
- a **data contract** (`contracts/fare_taps.base.yaml`): columns, units, quality ranges, and "changes require human approval"
- **DuckDB** for staging and the daily fact table; only days that pass every check are published as Parquet
- **Saiku** serving an **Apache OSSIE** package: a semantic model (governed metrics) and an ontology of the pipeline's business concepts,
  over Saiku's AI API and MCP
- a **DataOps agent** (local LLM, read-only tools + a sandbox) with a grounding check, a human approval gate and an approval log

![The agentic DataOps architecture](docs/architecture.png)

## The incident

November 2026 runs clean: 30 daily partitions, 135,377 boardings, $263,377.90 in fares, every check passing.
On **December 1** the vendor upgrades to **export v3.0**:

| v2.4 (contract) | v3.0 (Dec 1) |
|---|---|
| `fare_cents`: integer, US cents | `fare_amount`: decimal, **dollars** |
| - | new column `payment_channel` |

Nobody told the data team.

## What the demo shows (seeded data, recorded run)

| Step | Who | Result |
|---|---|---|
| Detect | blocking `schema_contract` check | run fails: missing `fare_cents`, unexpected `fare_amount`, `payment_channel`; staging, fact and publish are not executed; Saiku still serves Nov 30 |
| Blind fix | `scripts/naive_fix.py` (sandbox, `fare_amount` × 1) | `fare_in_range` FAIL (median paid fare 3 cents), `revenue_per_boarding` FAIL ($0.02): would have published $99.92 instead of ~$9,562 |
| Diagnose | agent: Dagster run log, lineage, Saiku ontology + metrics (MCP), source profile | dollars, not cents: `fare_amount` × 100 matches the `fare_cents` history |
| Test | agent: `test_fix` in a sandbox copy | all checks pass |
| Approve | a human types `y` | contract adapter written with `approved_by` / `approved_at`; `checks/approvals.jsonl` appended |
| Rerun + validate | Dagster + Saiku MCP `run_ossie_query` vs plain SQL | 4,993 boardings, $9,561.90, $1.92 per boarding (vs 5,118 same-weekday average); Saiku = SQL |

The agent never writes to production on its own: its tools are read-only, fixes run in `.runtime/sandbox`, and the only production change
(a contract adapter) happens after approval. A grounding check rejects any answer containing a number no tool returned.
LLM wording varies between runs.

## Run it

Requirements: Python 3.11+, Docker (for Saiku), curl. For the agent, a local OpenAI-compatible LLM with tool calling on port 8093,
for example [llama.cpp](https://github.com/ggml-org/llama.cpp) with Qwen3 4B Instruct 2507 (Q4_K_M):

```bash
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8093 -c 12288 --jinja   # optional, for the agent
./run-local.sh              # November: 30 Dagster runs with checks, publish, Saiku, then the checks
./run-local.sh --incident   # the vendor ships export v3.0 for Dec 1 and the run fails
./run-local.sh --agent      # the agent diagnoses the failed run, tests a fix, asks you to approve
./run-local.sh --ui         # Dagster UI on http://127.0.0.1:3033 (lineage, runs, check results)
./run-local.sh --down       # stop Saiku
```

Saiku UI: http://127.0.0.1:18083/ui/ (user `admin`, a random local password is generated into `.runtime/saiku_admin_password`).
Choose the `Lumenford Ridership` OSSIE model in the Query Editor.

Step by step:

```bash
cat contracts/fare_taps.yaml                         # the data contract the pipeline enforces
python scripts/run_pipeline.py --date 2026-11-30     # one healthy partition
python scripts/simulate_vendor_upgrade.py            # drop the v3.0 export for Dec 1
python scripts/run_pipeline.py --date 2026-12-01     # the blocking schema check fails
python scripts/naive_fix.py                          # a blind rename, caught in the sandbox
python scripts/ask_ontology.py                       # ontology via Saiku AI API + MCP, asked to the local LLM
python agent/agent.py                                # diagnose -> test -> approve -> rerun -> validate
python scripts/check_metrics.py                      # Saiku (MCP run_ossie_query) vs DuckDB
```

`LLM_BASE_URL` and `LLM_MODEL` point the agent at another local model; `python agent/agent.py --yes` skips the prompt (for CI only).

## Project layout

| Path | What it is |
|---|---|
| `scripts/generate_data.py` | seeded fare taps (8 routes, Nov 2026, export v2.4) and `data/routes.csv` |
| `scripts/simulate_vendor_upgrade.py` | the Dec 1 export v3.0 (the injected schema + unit change) |
| `contracts/` | the data contract; `run-local.sh` copies the base file to `fare_taps.yaml`, which the pipeline reads |
| `pipeline/` | Dagster definitions (assets, partitions, blocking checks) and the step functions |
| `ossie/` | the Apache OSSIE package: `semantic_model.yaml` (metrics), `ontology.yaml` (17 concepts), `mapping.yaml` |
| `saiku/` | Docker Compose file and the Saiku OSSIE datasource |
| `agent/` | the agent, its five tools, and a small client for Saiku's MCP endpoint |
| `checks/` | expected ontology facts; run outputs, agent runs and the approval log are written here |

## Honest scope

- This is a small, local demo of the pattern, not a production incident platform. Dagster runs in-process with a local instance
  (`.runtime/dagster_home`); in production you would run the Dagster daemon, sensors and alerting.
- The agent repairs one class of incident end to end (a renamed column with a unit change): its `test_fix` tool only maps a source column
  to a contract column with a multiplier. Other problems (missing days, duplicates, unknown routes) are caught by the checks, but there is
  no repair tool for them here.
- "Autonomous pipeline creation" is covered in the theory: agents can draft pipelines and tests, which a human reviews. This repo does not
  generate its pipeline with an LLM.
- Saiku serves the OSSIE semantic model and ontology to agents as context (AI API and MCP `describe_ossie_ontology`). It is not a reasoning
  engine; the LLM does the reasoning.
- Apache OSSIE is incubating at the Apache Software Foundation and has no Apache release yet; its spec may change.
  Incubation does not imply endorsement by the ASF.
- Lumenford Transit, its fare vendor, routes and numbers are fictional. LLM answers can vary between runs; the grounding check only checks numbers.

## Sources

- Gartner, "Gartner Identifies the Top Trends for Data and Analytics", Sydney, June 16 2026 (agentic data management):
  https://www.gartner.com/en/newsroom/press-releases/2026-06-16-gartner-identifies-the-top-trends-for-data-and-analytics
- NASA, Mars Climate Orbiter Mishap Investigation Board, Phase I Report, November 10 1999
- Dagster: https://dagster.io/ · DuckDB: https://duckdb.org/ · llama.cpp: https://github.com/ggml-org/llama.cpp
- Saiku: https://github.com/spiculedata/saiku · Apache OSSIE (incubating): https://github.com/apache/ossie
