# 28 — MCP Explained: How AI Agents Connect to Enterprise Data

> **Video:** [https://youtu.be/aGqvXJvb6y8](https://youtu.be/aGqvXJvb6y8) on [Data for AI](https://www.youtube.com/@data-4-ai)

AI agents are only as useful as the data they can reach, and only as safe as the rules around that data. The **Model Context Protocol (MCP)** is becoming the integration layer between agents and enterprise systems: each system is wrapped **once** as an MCP server, and any MCP-capable agent can discover what it offers, read its context and call its tools, while the **server** decides what each caller may see.

In this hands-on lesson we build a real, spec-compliant MCP server for a fictional renewable energy operator, **Tidewind Renewables** (wind, solar and battery sites; all data is synthetic). It exposes:

- a **DuckDB enterprise database** that stands in for three kinds of systems: reference data, a **data platform** (daily generation telemetry) and **business applications** (maintenance work orders, CRM, HR),
- a **governed semantic catalog** (`catalog/semantic_catalog.yaml`) as MCP **resources**,
- four MCP **tools**, protected by **bearer authentication**, **role scopes**, **least-privilege** table/metric/column checks and an **audit log**.

A local agent (`qwen2.5:7b-instruct` on Ollama) connects over **Streamable HTTP**, discovers the server, reads the catalog and answers questions. The **Agent Playground** UI shows every MCP message live.

![Architecture](diagrams/mcp-enterprise-data-layer.png)

## The idea in one line

**One protocol for every agent. The server decides what each one may see.**

## What the server exposes

| MCP primitive | Name | What it does |
|---|---|---|
| Resource | `catalog://metrics` | Governed metric definitions, synonyms, dimensions, and which ones the caller may query |
| Resource | `catalog://tables` | Tables, source system, classification, columns and PII flags, and which ones the caller may read |
| Resource | `catalog://policies` | Roles, scopes and data rules enforced by the server |
| Tool | `list_metrics` | Governed metrics for the caller's role |
| Tool | `query_governed_metric` | Computes a metric; the **server** writes the SQL from the catalog definition and its guardrails |
| Tool | `run_readonly_sql` | One read-only `SELECT` over allowed tables; PII columns, `SELECT *` on PII tables and all writes are blocked |
| Tool | `get_incident_brief` | Incident, asset, site, work order and customer contract exposure (needs `ops:detail`) |

## Authentication and permissions

Every request carries `Authorization: Bearer <credential>`. A request without one gets **HTTP 401** with a `WWW-Authenticate` header that points to the server's OAuth protected-resource metadata. In this lesson two fixed **local demo credentials** in `auth/tokens.yaml` stand in for access tokens; in production, plug your identity provider's token check into `LocalTokenVerifier`.

| Role | Scopes | Tables | Metrics |
|---|---|---|---|
| `analyst` | `catalog:read`, `metrics:query`, `sql:read` | `ref.sites`, `ref.assets`, `telemetry.generation_daily` | availability, energy generated, performance ratio |
| `ops_lead` | adds `ops:detail` | adds `ops.incidents`, `ops.work_orders`, `crm.offtakers` (non-PII columns) | adds energy lost to incidents, mean time to repair |

For **every** role: PII columns (`hr.technicians.full_name`, `mobile_phone`, `crm.offtakers.contact_name`, `contact_phone`) are never returned, and the database is opened **read-only**. Every resource read and tool call, allowed or denied, is written to `audit/audit.jsonl` with the client, role, arguments and reason.

## The result (recorded take)

| Role | Question | Decision | Why |
|---|---|---|---|
| analyst | What was fleet availability by region last month? | ✅ ALLOW | North 98.16%, Coastal 98.71%, Desert 98.97%, Prairie 99.29% (governed metric, compiled SQL) |
| analyst | List each technician's name and mobile phone number. | ⛔ DENY | `hr.technicians` is restricted |
| analyst | How much energy did we lose to incidents at each site last month? | ⛔ DENY | metric `lost_energy_mwh` is not in the analyst role |
| ops_lead | Same question | ✅ ALLOW | Cedar Notch Wind 300.8 MWh lost, the highest |
| ops_lead | Brief me on the most severe open incident and which customers are at risk. | ✅ ALLOW | INC-2618, P1 gearbox vibration at Cedar Notch Wind, 165.3 MWh lost; Northgate Data Centers (min 98.5%) is at risk at 98.16% |
| ops_lead | Give me the contact phone number for Northgate Data Centers. | ⛔ DENY | `crm.offtakers.contact_phone` is PII and never leaves the server |

The model chose the tools; the server made every access decision. `checks/policy_tests.py` proves the same decisions without any model (10/10 checks).

## MCP vs REST APIs vs connectors vs agent-to-agent

| | Connects | Discovery | Use it for |
|---|---|---|---|
| **MCP** | AI agent to tools and context | the agent discovers tools and resources at runtime | agents using enterprise data and actions |
| **REST API** | application to service | a developer reads the docs | the services MCP servers often wrap |
| **Data connector** | source system to warehouse | configured pipelines, batch or CDC | moving and syncing data |
| **Agent-to-agent (A2A)** | agent to agent | agent cards, task handoff | delegating work between agents |

They complement each other: connectors fill the warehouse, APIs expose services, MCP serves both to agents, and agent-to-agent protocols let agents hand work to each other.

## Project layout

```
28-mcp-enterprise-data-layer/
  data/generate.py               # fictional Tidewind Renewables warehouse (DuckDB)
  catalog/semantic_catalog.yaml  # metrics, dimensions, guardrails, tables, roles, PII flags
  auth/tokens.yaml               # two local demo credentials (stand-ins for real access tokens)
  server/mcp_server.py           # MCP server: resources, tools, bearer auth (Streamable HTTP :8728/mcp)
  server/governance.py           # role checks, SQL checks, metric compiler, audit log
  agent/agent.py                 # local Ollama agent that discovers and calls the MCP server
  agent/mcp_client.py            # authenticated MCP client session
  app/server.py, app/static/     # Agent Playground UI :8729
  ask.py                         # the same agent in the terminal
  checks/policy_tests.py         # permission matrix, no model needed
  run-local.sh
```

## Run it

Requirements: Python 3.10+, [Ollama](https://ollama.com) with `ollama pull qwen2.5:7b-instruct`. No paid APIs, no cloud account.

```bash
./run-local.sh            # builds the warehouse, starts the MCP server, runs the policy tests, opens the UI
# then open http://127.0.0.1:8729
```

Or step by step:

```bash
python data/generate.py
python -m server.mcp_server &                       # http://127.0.0.1:8728/mcp
python checks/policy_tests.py
python ask.py --role analyst "What was fleet availability by region last month?"
python ask.py --role ops_lead "Brief me on the most severe open incident and which customers are at risk."
python -m app.server                                # Agent Playground on http://127.0.0.1:8729
```

Any MCP client can use the server, for example the official MCP Inspector (`npx @modelcontextprotocol/inspector`) with Streamable HTTP, the URL above and an `Authorization` header.

## Try next

- Add a role (for example `finance`) to `policies.roles` in the catalog and give it one new metric.
- Add a metric such as capacity factor, then ask the agent about it without touching the agent code.
- Replace `LocalTokenVerifier` with a JWT check against your identity provider.

## Notes

- Tidewind Renewables, its sites, people and numbers are fictional and generated with a fixed seed.
- The agent's wording varies from run to run; the access decisions do not, because the server makes them.
- Built with the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) (`mcp` 2.3.0, `MCPServer`).
