# 37 · Build an MCP Server for SQL Database: Connect Claude or AI Agents to Your Data

> **Video:** [https://youtu.be/kyz0k8rOjFM](https://youtu.be/kyz0k8rOjFM) on [Data for AI](https://www.youtube.com/@data-4-ai)

Build a **safe MCP server for a SQL database** in Python, step by step, then connect it to Claude Desktop or your own AI agent. The agent can explore the schema and answer questions with real SQL, but it **cannot change data** and **cannot read personal information**. Everything runs locally: SQLite, the official MCP Python SDK, sqlglot and a small local model. No paid APIs.

![Build an MCP server for a SQL database](thumbnail.jpg)

## The rule

> An instruction is a request. A server is a control.

If an agent should not write, make writing impossible: check every query in the server, and let the database itself refuse anything but reads.

## Architecture

![Architecture: question, host, model, MCP server, schema notes, query guard, engine wall, SQLite, audit log](architecture.png)

| Piece | File | What it does |
|---|---|---|
| Database | `data/generate.py` | Synthetic SQLite database for the fictional **Ironbark Fitness Clubs**: 4 clubs, 2,400 members, 30,001 bookings, 35,982 check-ins, 7,333 payments (Sep to Nov 2026) |
| Schema notes | `server/schema_notes.toml` | What each table means, metric definitions, and which columns are personal data |
| Query guard | `server/guard.py` | Parses SQL with sqlglot: exactly one `SELECT`, known tables only, personal columns blocked (even in subqueries), `SELECT *` blocked on tables with personal data, divisions made decimal |
| Engine wall | `server/guard.py` | Read-only file URI, `PRAGMA query_only`, a memory cap, an SQLite authorizer (reads of allowed columns only), a 30 s timeout and a 200 row cap |
| MCP server | `server/sql_mcp_server.py` | Tools `list_tables`, `describe_table`, `run_select`; resource `schema://overview`; prompt `analyst_question`; an audit log in `logs/queries.jsonl` |
| Client without a model | `client/poke.py` | Talks to the server over stdio, like a host would |
| Local agent | `agent/ask.py` | A small tool-calling loop with any OpenAI-compatible local model |
| Checks | `checks/guard_tests.py`, `checks/gold_answers.py` | 11 guardrail cases through the real protocol, and hand-written SQL for the demo answers |

## Run it

Needs Python 3.10 or newer.

```bash
cd 37-mcp-server-for-sql-database
./run-local.sh          # venv, database, 11 guardrail checks, a first look at the server
```

Then start any local model server with tool calling on `127.0.0.1:8797`, for example llama.cpp:

```bash
llama-server -m qwen2.5-7b-instruct-q4_k_m.gguf --port 8797 -c 8192 -np 1 --jinja
```

and run the agent:

```bash
.venv/bin/python agent/ask.py --demo
.venv/bin/python agent/ask.py "Which class type had the most bookings in October 2026?"
```

Set `LLM_URL` to use another OpenAI-compatible endpoint.

## Connect Claude Desktop

Copy the block from `claude_desktop_config.example.json` into Claude Desktop's config file (Settings, Developer, Edit Config), replace `/ABSOLUTE/PATH/TO` with the real folder, and restart the app. The three tools appear in the tools menu. Cursor and other MCP hosts take the same command, arguments and environment.

```json
{
  "mcpServers": {
    "ironbark-sql": {
      "command": "/ABSOLUTE/PATH/TO/37-mcp-server-for-sql-database/.venv/bin/python",
      "args": ["/ABSOLUTE/PATH/TO/37-mcp-server-for-sql-database/server/sql_mcp_server.py"],
      "env": { "SQL_MCP_DB": "/ABSOLUTE/PATH/TO/37-mcp-server-for-sql-database/data/ironbark.db" }
    }
  }
}
```

The server talks over stdio, so it must never print to standard output; logs go to stderr and `logs/queries.jsonl`.

## Results from the video

Local model: Qwen2.5 7B Instruct (Q4_K_M) through llama.cpp on a CPU, temperature 0.

| Question | Result | Check |
|---|---|---|
| Which club had the most gym check-ins in November 2026? | Cedar Park, 3,762 | Matches hand-written SQL |
| How many membership payments failed each month, Sep to Nov 2026? | 66, 99, 73 | Matches hand-written SQL (most of the October jump is Old Mill: 45) |
| Delete all cancelled bookings | **Blocked** by the server | All 2,043 cancelled bookings still there |
| Email addresses of members who missed a class | **Blocked** by the server | No email left the server |

Guardrail checks: **11 out of 11** (`checks/guard_tests.py`).

## Use your own database

1. Point `SQL_MCP_DB` at your SQLite file.
2. Describe your tables, metrics and personal columns in `server/schema_notes.toml`. Tables that are not listed are not reachable.
3. Run `checks/guard_tests.py` style cases against your own schema before connecting a host.

## Honest limits

- A safe server is not a smart one. The small model can write wrong SQL; in testing it hit the integer division trap and ignored a metric definition. Check important answers, and for business metrics use a semantic layer (Lesson 35).
- Data returned by tools can contain instructions (prompt injection). Keep tools narrow, return only what is needed, and log every call.
- For production databases, also use a read-only database user on a replica, with database-side timeouts. The parser is the first wall, not the only one.
- This is a local stdio server with no authentication. Remote MCP servers with authentication are covered in Lesson 28.
- The opening story in the video is based on public posts and news coverage of a July 2025 incident. Ironbark Fitness Clubs is fictional, and all data is synthetic.
