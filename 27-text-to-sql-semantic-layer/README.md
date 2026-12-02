# 27 — Build a Text-to-SQL Agent Using a Semantic Layer (Hands-On)

> **Video:** [https://youtu.be/ZVcqbNPDBH0](https://youtu.be/ZVcqbNPDBH0) on [Data for AI](https://www.youtube.com/@data-4-ai)

Ask a local model *"What was our active Enterprise ARR at the end of Q3?"* and raw Text-to-SQL writes a query that runs, returns a confident number, and is **$1.18M too high**. Nothing crashes. Nothing looks wrong.

In this lesson we build a Text-to-SQL agent on top of a **governed semantic layer** and put it side by side with raw Text-to-SQL. Same local model, same DuckDB warehouse, same questions. Every answer is checked against the numbers Finance signed off at the Q3 close.

The company is **Halcyon Cloud**, a fictional B2B SaaS business with subscriptions, upgrades, invoices, credit notes, churn and support tickets. All data is synthetic.

![Architecture](diagrams/text-to-sql-semantic-layer.png)

## The idea in one line

**Let the model pick the metric. Never let it invent the math.**

The semantic-layer agent sends the model a catalog of governed metrics and gets back a small JSON plan (metrics, filters, group-by, period). A validator rejects anything that is not governed, and a compiler writes the SQL from Finance's definitions in [`semantic/halcyon_revenue.yaml`](semantic/halcyon_revenue.yaml).

## The result (recorded take)

Same model (`qwen2.5:7b-instruct` on Ollama, CPU, temperature 0). The raw agent gets the table DDL, three sample rows per table, one-line column notes and one self-repair attempt.

| Question | Raw Text-to-SQL | Semantic-layer agent | CFO-verified close |
|---|---|---|---|
| What was our active Enterprise ARR at the end of Q3? | $8,930,280 (**+15.2%**) | $7,752,000 ✅ | $7,752,000 |
| What was our Q3 Net Revenue Retention and active Enterprise ARR? | query failed after 2 attempts | 97.10% and $7,752,000 ✅ | 97.10%, $7,752,000 |
| Which customer segment has the highest logo churn rate this quarter? | Mid-Market, 7.5% (**wrong segment**) | SMB, 10.78% ✅ | SMB, 10.78% |
| Show net revenue by region excluding internal test accounts. | total **+$17,220** (void invoices counted) | all 4 regions match ✅ | NA $1,475,730.50 · EMEA $815,868.50 · APAC $724,057.50 · LATAM $232,259.50 |
| What is our CAC payback period by segment? | invented a ratio per segment | refused: not a governed metric ✅ | not defined (no spend data) |

Raw-agent numbers change from run to run (a 7B model writing free-form SQL). The governed answers never do, because the model never writes the metric math.

## Why raw Text-to-SQL is wrong here

The warehouse has the traps real revenue data has:

- **Internal and sandbox orgs** (`account_type`) look exactly like Enterprise customers: $519,600 of fake ARR.
- **Mid-quarter upgrades** open a new subscription line while the old one keeps its contracted end date, so a plain `SUM(mrr_usd)` counts five Enterprise accounts twice: $658,680.
- **Trial lines** carry a list price (`is_trial = true`).
- **`billing_status` lags reality**: churned accounts sit in collections as `past_due`.
- **Credit notes and refunds** are stored as positive amounts, and **void** invoices are still in the table.

The semantic layer encodes each of these once: always-on guardrails, a one-row-per-account ARR snapshot (latest line wins), a canonical churn definition, and a net-revenue definition.

## Run it (about 2 minutes)

Requirements: Python 3.10+, [Ollama](https://ollama.com) with the model pulled.

```bash
ollama pull qwen2.5:7b-instruct
./run-local.sh            # venv, warehouse, close check, then the UI
# open http://127.0.0.1:8727
```

Or step by step:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python data/generate.py data/halcyon.duckdb   # fictional warehouse (seed 27, data through 2026-09-30)
python checks/verify.py                       # semantic layer vs Finance's hand-written close SQL
python app/server.py                          # side-by-side UI on :8727
python ask.py "Which customer segment has the highest logo churn rate this quarter?"
python ask.py --agent semantic "What is our CAC payback period by segment?"   # refused
```

Use another Ollama model with `LLM_MODEL=...`, or another host with `OLLAMA_URL=...`.

## What's in the folder

| Path | What it is |
|---|---|
| `data/generate.py` | Builds the synthetic Halcyon Cloud warehouse in DuckDB |
| `semantic/halcyon_revenue.yaml` | The governed semantic layer: metrics, grain, guardrails, synonyms, example plans |
| `agent/semantic_layer.py` | Plan validator and SQL compiler |
| `agent/agents.py` | The raw Text-to-SQL agent and the semantic-layer agent |
| `agent/llm.py` | Minimal local Ollama client |
| `checks/cfo_verified.sql` | Finance's hand-written Q3 close queries |
| `checks/verify.py`, `checks/compare.py` | Layer-vs-close test and the UI's match/mismatch check |
| `app/server.py`, `app/static/index.html` | The side-by-side demo UI |
| `ask.py` | The same agents from the terminal |

## Practical business value

- **Board and investors:** the number in chat equals the number in the close; nobody restates ARR or NRR.
- **Planning and compensation:** quotas and bonuses are set on real revenue, not sandbox or trial ARR.
- **Self-service:** analysts stop rewriting the same SQL; every team and every AI agent asks the same layer.
- **Audit and trust:** every governed answer carries its definition, owner, version, guardrails and compiled SQL.
- **Safe refusals:** an undefined metric gets a clear "ask Finance to define it", not a plausible guess.

## Try it yourself

1. Add a metric (for example `gross_revenue_retention`) to the YAML and a compile rule in `agent/semantic_layer.py`.
2. Add its close query to `checks/cfo_verified.sql` and make `checks/verify.py` pass.
3. Ask for it in the UI with a synonym and watch the plan pick it up.

Everything in this lesson is fictional and runs locally. No paid API keys.
