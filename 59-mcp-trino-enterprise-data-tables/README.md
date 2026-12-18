# Lesson 59: MCP + Trino: Giving AI Agents Access to Thousands of Enterprise Data Tables

> **Video:** https://youtu.be/LqDjp3pe9Aw

An AI agent at **Vantage Rail & Port** (a fictional rail freight and port terminal operator, all data synthetic) has to answer:

> Which terminals missed their dwell time target most in November 2026, by commodity group, and how many containers are on an open hold there right now?

The answer lives in **three different systems**: an Apache Iceberg lakehouse (container move history), a PostgreSQL operational database (live yard holds) and a small reference catalog (terminals, commodity codes and dwell targets). The PostgreSQL database also holds a sprawling enterprise estate of more than 1,300 tables, so the agent sees **1,335 tables** in total.

This lesson builds a **Model Context Protocol (MCP) server over Trino** that lets the agent:

1. **Discover progressively**: catalog -> schema -> keyword table search -> describe one table, instead of reading 1,335 schemas.
2. **Query across sources**: one federated Trino query joins Iceberg + PostgreSQL + memory tables.
3. **Stay safe**: every query is checked on the SQL syntax tree (sqlglot) before Trino sees it, runs as a read-only Trino user with a time limit, and is written to a hash chained audit log.

## What is live and what is scripted

| Part | How it runs |
|---|---|
| Iceberg REST catalog, PostgreSQL 16, Trino | Real Docker containers |
| 1,335 tables, comments and columns | Real tables in Trino's metadata. Most estate tables are empty structural stand-ins; the four tables the demo queries hold real synthetic rows |
| MCP server and the six tools | Real MCP server (Python `mcp` SDK), real stdio JSON-RPC calls |
| The agent's plan | A fixed, deterministic sequence of MCP calls (no LLM), so every run is reproducible. The SQL is built from what `describe_table` returned |
| Token counts | Real counts with the o200k_base tokenizer (tiktoken) |

## Architecture

```
AI agent (MCP client)
   |  JSON-RPC over stdio
MCP server "vantage-trino"
   |  list_catalogs  list_schemas  search_tables  describe_table  explain_query  run_readonly_sql
   |  SQL guard (sqlglot AST): read-only, qualified names, allowlist, blocked tables, LIMIT clamp
   |  hash chained audit log
Trino 484 (user mcp_agent: read-only file access rules, 20 s query time limit)
   |-- lakehouse  -> Apache Iceberg REST catalog, Parquet files   (container_moves, railcar_trips)
   |-- ops        -> PostgreSQL 16                                (terminal_ops.yard_holds, vessel_calls, 1,300+ estate tables, hr: restricted)
   |-- reference  -> Trino memory catalog                         (terminals, commodity_codes)
```

## Step by step

Requirements: Docker, Python 3.11+.

```bash
# 1. Python environment
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Start the three containers (host networking, ports 18591 to 18593)
sudo ln -sfn "$PWD/lakehouse" /lake59    # Iceberg files use the same path on the host and in the containers
mkdir -p lakehouse runs
HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose up -d
curl -s localhost:18592/v1/info          # wait for "starting":false

# 3. Load the synthetic data (Iceberg + PostgreSQL + memory catalog)
python setup_data.py

# 4. Build the table index the MCP server searches
python mcp_trino_server.py --refresh     # indexed 1335 tables

# 5. Talk to the MCP server as an agent
python agent_client.py tools      # the 6 tools
python agent_client.py budget     # 73,825 tokens to dump every schema vs 1,950 with progressive discovery
python agent_client.py discover   # catalog -> schema -> search_tables -> describe_table
python agent_client.py ask        # federated SQL over Iceberg + PostgreSQL + memory
python agent_client.py attack     # unsafe queries vs the guardrails
python agent_client.py audit      # hash chained audit log

# 6. Check everything end to end
python verify.py                  # 59/59 checks
```

The memory catalog lives in Trino's RAM: after restarting Trino, run `python setup_data.py` again.

To use the server from any MCP client, point it at `python mcp_trino_server.py` (stdio transport).

## Results

| Check | Value |
|---|---|
| Tables the agent can see | 1,335 (2 Iceberg, 1,331 PostgreSQL, 2 memory) |
| Keyword search over all of them | about 11 to 16 ms per search |
| Tokens to dump every schema into a prompt | 73,825 |
| Tokens for progressive discovery (10 MCP calls) | 1,950 (38x fewer) |
| Federated answer | Kestrel Point Reefer Terminal, Reefer Food: 730 of 1,730 moves missed the 48 hour target (42.2%), 23 containers on an open hold now |
| Unsafe queries | 8 of 10 blocked by the guard, 2 clamped to 100 rows |
| Second wall | Trino itself denies DROP, INSERT, CREATE and payroll reads for mcp_agent |
| verify.py | 59/59 |

## Files

| File | Purpose |
|---|---|
| `docker-compose.yml` | Iceberg REST catalog, PostgreSQL 16, Trino |
| `trino/` | Trino config, three catalogs, file based access rules for `mcp_agent` |
| `setup_data.py` | Loads the synthetic Iceberg, PostgreSQL and memory data |
| `mcp_trino_server.py` | The MCP server and its six tools |
| `sql_guard.py` | AST level SQL safety checks |
| `agent_client.py` | Deterministic agent that calls the MCP tools |
| `verify.py` | End to end checks against the live stack |

## Honest limits

- Keyword search is simple on purpose. Large estates add embeddings, popularity and certification signals.
- The guard limits what SQL can do; it does not decide whether an answer is right. Keep a human review for important decisions.
- Most estate tables are empty stand-ins; real estates have more columns per table, which makes the full schema dump even larger.
- Row level security per end user is not covered here; the agent uses one read-only identity.
