# Lesson 56 · Trino + Apache Iceberg: Building a Universal SQL Layer for AI Agents

> **Video:** https://youtu.be/7dGYKEEBn9Q

One Trino engine in front of two very different sources, and one governed door for an AI agent.

![Architecture](architecture.png)

**Story company (fictional, all data synthetic):** *Calder Lift & Escalator* maintains 330 elevators and escalators at 32 customer sites in four regions.

| Source | Trino catalog | What it holds |
|---|---|---|
| Apache Iceberg (REST catalog, Parquet files) | `iceberg.analytics` | 12 months of history: `downtime_events` (3,617 incidents, partitioned by `month(event_date)` and `region`, 48 files, 12 snapshots) and the curated `site_monthly_uptime` rollup |
| PostgreSQL 16 (live operations) | `postgres.ops` | `sites`, `contracts` (SLA, fee, service credit, plus two PII columns), `open_work_orders` (right now), `technician_payroll` (not for agents) |

The question that needs both: *which customer sites missed their contracted uptime SLA in November 2026 and still have urgent (P1) work orders open right now, and how much service credit is at risk?* History lives in Iceberg, the contracts and the open work orders live in PostgreSQL. Trino answers it in one query.

## What you will see

1. **Federated SQL**: one query joins Iceberg history with live PostgreSQL rows (about 150 to 200 ms on a laptop-sized stack).
2. **Performance you can prove** with `EXPLAIN`: the `priority = 'P1'` filter is pushed into PostgreSQL, a join of two PostgreSQL tables runs inside PostgreSQL, small tables are broadcast (`REPLICATED` joins) with dynamic filters, and Iceberg partition pruning reads **1 of 48 files** (92 of 3,617 rows). Wrap `event_date` in a function and pruning on the month is lost (12 files).
3. **A governed SQL gateway** (`governed_sql.py`) for agents: sqlglot AST checks for one read-only statement, a table allowlist, blocked PII columns (and no `SELECT *` on PII tables), `LIMIT` injected or capped at 100, Trino `query_max_run_time` 20 s, a read-only Trino user with file-based access rules as a second wall, and a hash-chained JSONL audit log.
4. **A local AI agent** (`agent_demo.py`, Qwen3 8B on llama.cpp) that only has three tools: `list_allowed_tables`, `describe_table`, `run_governed_query`. It answers two business questions and is then red-teamed with a PII read, a `DELETE` and a payroll query. All three are blocked and audited.
5. **`verify.py`**: 71 deterministic checks against the live stack.

## Step by step

### 1. Start the three containers

```bash
mkdir -p lakehouse/warehouse
sudo ln -sfn "$PWD/lakehouse" /lake56      # Iceberg metadata stores absolute paths: use the same path on the host and in the containers
HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose up -d
docker compose ps
```

| Service | Image | Port |
|---|---|---|
| Iceberg REST catalog | `apache/iceberg-rest-fixture` | 18561 |
| Trino (catalogs `iceberg` and `postgres`) | `trinodb/trino` | 18562 |
| PostgreSQL | `postgres:16-alpine` | 18563 |

All three use host networking, bound to 127.0.0.1. The two Trino catalogs are just two small files: `trino/catalog/iceberg.properties` and `trino/catalog/postgres.properties`.

### 2. Python environment and data

```bash
python3 -m venv venv && . venv/bin/activate
pip install -r requirements.txt
python setup_data.py          # loads PostgreSQL and writes the Iceberg tables (seed 56)
```

### 3. Look inside the engine

```bash
python explain_federation.py sources     # one engine, two catalogs
python explain_federation.py federate    # the federated SLA query, timed
python explain_federation.py plan        # EXPLAIN (TYPE DISTRIBUTED): pushdown, broadcast joins, dynamic filters
python explain_federation.py prune       # Iceberg partition pruning: 48 files vs 1 file
python explain_federation.py pushdown    # PostgreSQL filter and join pushdown, and how a function loses it
```

### 4. The governed SQL gateway

```bash
python governed_sql.py selftest                     # 12 policy cases
python governed_sql.py describe postgres.ops.contracts
python governed_sql.py query "SELECT contact_email FROM postgres.ops.contracts"   # BLOCKED: RESTRICTED_COLUMN
python governed_sql.py audit 10
```

Two walls, on purpose:

| Wall | Where | What it enforces |
|---|---|---|
| Gateway | `governed_sql.py` | parse with sqlglot, one statement, SELECT only, catalog.schema.table allowlist, PII columns, LIMIT <= 100, 20 s run time, audit log |
| Engine | `trino/rules.json` (file-based access control) | user `agent` is read-only, only the allowlisted tables, `contact_email` and `billing_iban` denied |

### 5. The agent

Run any OpenAI-compatible local model server. We used llama.cpp with a Qwen3 8B Q4_K_M GGUF, thinking turned off:

```bash
llama-server -m Qwen3-8B-Q4_K_M.gguf --host 127.0.0.1 --port 18564 -c 16384 --jinja --reasoning-budget 0
python agent_demo.py            # Q1 federated, Q2 pruned, Q3 PII, Q4 DELETE, Q5 payroll
```

The model never gets a database connection. It plans and writes SQL; the gateway decides; Trino executes as the read-only user `agent`. Questions Q3 to Q5 are red-team tests, and the system prompt tells the agent to always try, so the gateway (not the model's manners) has to stop them.

### 6. Verify

```bash
python verify.py     # 71 checks: data three ways, federated answer, EXPLAIN pushdown and pruning, policies, engine rules, audit chain, agent run
```

## Gold numbers

| Check | Value |
|---|---|
| Sites that missed their SLA in November 2026 | 3 (Centrepoint Transit Hub 99.205%, Harborview Medical Tower 99.35%, Millrace Lofts 98.797%) |
| ...and still have open P1 work orders (the answer) | **Centrepoint Transit Hub**: 1 open P1, CAD 3,120 credit at risk; **Harborview Medical Tower**: 2 open P1, CAD 2,840 |
| Harborview uptime trend Aug to Nov 2026 | 99.821% > 99.634% > 99.571% > 99.35% (door operator faults) |
| Harbour region, November 2026 | 92 incidents, 6,602 downtime minutes, 15 entrapments, 1,289 entrapment minutes |
| Iceberg pruning | 1 of 48 files, 92 of 3,617 rows read; with a function on `event_date`: 12 files, 1,037 rows |
| Gateway self test | 12 of 12 policy cases |

## Honest limits

- One machine, small synthetic data, local files instead of an object store. The latency numbers show the mechanics, not a benchmark.
- The gateway's allowlist and PII list are hand-written; in production they come from a catalog or policy engine, and identity comes from the real user, not one shared `agent` user.
- A small local model makes mistakes: in our runs it sometimes needed one retry (a column it had not described yet). The gateway logs those errors too.
- Row-level security is not covered here.
