# Lesson 32: Is the Traditional Data Warehouse Dead? The Rise of the AI Lakehouse

> **Video:** [https://youtu.be/ACUHuoZ9Xos](https://youtu.be/ACUHuoZ9Xos) on [Data for AI](https://www.youtube.com/@data-4-ai)

A warehouse can tell you **what** happened. This lesson builds a small, fully local **AI lakehouse** that can also tell you **why**,
and what to do about it. It runs for a fictional appliance maker, **Northvane Appliances**, and combines:

- **Apache Iceberg** tables (shipments, warranty claims: monthly snapshots, schema evolution, time travel)
- a **Delta Lake** table (appliance fault-code telemetry, streamed in micro-batches)
- **DuckDB** reading both formats in place (views only, zero rows copied)
- **Saiku** running governed metrics and serving the ontology from an **Apache OSSIE** package, over its AI API and MCP
- **LanceDB** vectors over service documents (engineering bulletins, technician notes, supplier notices, warranty policy)
- a **local LLM agent** that picks tools and must pass a **grounding check**: every number in its answer has to come from a tool result

![The AI lakehouse architecture](docs/architecture.png)

## The question

> Which product's warranty claim rate jumped in Q3 2026 compared with Q2 2026, what is causing it, and what should our technicians do?

The trap: an old engineering bulletin (`EB-2026-014`, status `superseded`) blames a clogged filter. It is still the closest vector match.
The current bulletin (`EB-2026-031`, status `active`) blames a DP-22 pump seal from lot 26-07.

## What the demo shows (seeded data, recorded run)

| | Warehouse-only agent (metrics) | AI lakehouse agent (metrics + documents + ontology) |
|---|---|---|
| What happened | DW-400: **4.86 → 26.46** claims per 1,000 units | DW-400: **4.86 → 26.46** claims per 1,000 units |
| Why | "the warehouse data does not contain it" | DP-22 pump seal, lot 26-07 (`EB-2026-031`) |
| What to do | - | replace the seal with kit SK-22B, not the whole pump |
| Superseded bulletin | - | filtered out by `status = 'active'` before ranking |
| Grounding check | passed | passed |

Other numbers you will see: Iceberg `warranty_claims` has 9 snapshots (443 claims and 7 columns at the end of June, 1,019 claims and 8 columns now,
after adding `pump_lot` in July); the Delta table has 9 versions (180 rows at version 5, 270 now); DuckDB over Iceberg + Delta shows
925 E24 drain-fault telemetry events for DW-400 in Q3; Saiku's metrics and plain DuckDB SQL agree on all 10 product-quarter rows.
LLM wording varies between runs.

## Run it

Requirements: Python 3.11+, Docker (for Saiku), curl. For the agent, a local OpenAI-compatible LLM with tool calling on port 8092,
for example [llama.cpp](https://github.com/ggml-org/llama.cpp) with Qwen3 4B Instruct 2507 (Q4_K_M):

```bash
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8092 -c 8192 --jinja   # optional, for the agent
./run-local.sh            # data -> Iceberg + Delta -> DuckDB views -> LanceDB -> Saiku, then the checks
./run-local.sh --agent    # the same, then the warehouse-only agent and the AI lakehouse agent
./run-local.sh --down     # stop Saiku
```

Saiku UI: http://127.0.0.1:18080/ui/ (user `admin`, a random local password is generated into `.runtime/saiku_admin_password`).
Choose the `Northvane Lakehouse` OSSIE model in the Query Editor.

Step by step:

```bash
python scripts/lakehouse_tour.py iceberg     # snapshots, schema evolution, time travel
python scripts/lakehouse_tour.py delta       # Delta versions and time travel
python scripts/lakehouse_tour.py sql         # one DuckDB query over Iceberg + Delta
python scripts/check_metrics.py              # Saiku (MCP run_ossie_query) vs DuckDB
python scripts/ask_ontology.py               # ontology via Saiku AI API + MCP, asked to the local LLM
python scripts/search_docs.py                # naive vs active-only vector search
python agent/agent.py --mode warehouse       # metrics only
python agent/agent.py --mode lakehouse       # metrics + documents + ontology
```

## Project layout

| Path | What it is |
|---|---|
| `data/` | seeded source CSVs (fictional) |
| `docs/source/` | 7 service documents with front matter (`status`, `supersedes`, `products`) |
| `ossie/` | the Apache OSSIE package: `semantic_model.yaml` (metrics), `ontology.yaml` (22 concepts), `mapping.yaml` |
| `scripts/` | build the lakehouse, bind the package for Saiku, index documents, tours and checks |
| `saiku/` | Docker Compose file and the Saiku OSSIE datasource |
| `agent/` | the agent, its three tools, and a small client for Saiku's MCP endpoint |
| `checks/` | expected ontology facts; run outputs are written here |

## Honest scope

- The "object storage" is a local folder; the same table formats work on S3, ADLS or GCS. The Iceberg catalog is PyIceberg's SQL catalog on SQLite.
- DuckDB reads Iceberg and Delta through its `iceberg` and `delta` extensions; `scripts/stage_saiku_home.sh` downloads them once.
- Saiku confines DuckDB to its home folder with external access off, which also blocks the Iceberg and Delta extensions. This local demo turns
  that confinement off (`-Dsaiku.jdbc.fileEngineConfinement=false` in `saiku/docker-compose.yml`); the container only mounts this folder and
  listens on 127.0.0.1. Do not copy that setting to a shared server.
- Saiku serves the OSSIE ontology to agents as context (AI API and MCP `describe_ossie_ontology`). It is not an ontology reasoning engine.
- The semantic model uses one fact view (`product_quality`) so metrics never fan out across facts.
- Apache OSSIE is incubating at the Apache Software Foundation and has no Apache release yet; its spec may change.
  Incubation does not imply endorsement by the ASF.
- Company, products, suppliers, documents and numbers are fictional. LLM answers can vary between runs; the grounding check only checks numbers.

## Sources

- Databricks, "Databricks Launches Lakehouse//RT to Bring Real-Time Analytics Directly to the Lakehouse", June 16 2026:
  https://www.databricks.com/company/newsroom/press-releases/databricks-launches-lakehousert-bring-real-time-analytics-directly
- Databricks, "Databricks Launches LTAP: The First Lake Transactional/Analytical Processing Architecture", June 16 2026:
  https://www.databricks.com/company/newsroom/press-releases/databricks-launches-ltap-first-lake-transactionalanalytical
- Apache Iceberg incubator proposal (Netflix Atlas planning numbers): https://cwiki.apache.org/confluence/spaces/INCUBATOR/pages/109454835/IcebergProposal
- "Introducing Iceberg: Tables designed for object stores", Strata Data New York, September 2018:
  https://conferences.oreilly.com/strata/strata-ny-2018/public/schedule/detail/69503.html
- Apache Iceberg: https://iceberg.apache.org/ · Delta Lake: https://delta.io/ · DuckDB: https://duckdb.org/ · LanceDB: https://lancedb.com/
- Saiku: https://github.com/spiculedata/saiku · Apache OSSIE (incubating): https://github.com/apache/ossie
