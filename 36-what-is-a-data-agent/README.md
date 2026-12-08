# 36 · What Is a Data Agent? Explained Simply, with a Tiny Hands-On Example

> **Video:** [https://youtu.be/LHNdb2d6muU](https://youtu.be/LHNdb2d6muU) on [Data for AI](https://www.youtube.com/@data-4-ai)

A short, simple explainer plus one tiny script. A **data agent** is software that takes a business question in plain language, works out which data it needs, fetches it with tools, and answers with a number you can trust.

![What is a data agent](thumbnail.jpg)

## The idea in one picture

A data agent = **language model + tools + context + loop + guardrails**.

| Part | What it does here |
|---|---|
| Language model | Reads the question and writes the plan (a small local 4B model) |
| Tools | `query_metrics` (governed metrics through Saiku over MCP) and read-only SQL on certified views |
| Context | The Apache Ossie semantic model (7 metrics) and ontology (14 concepts), read live from Saiku |
| Loop | Understand, look up meaning, run a guarded query, check the numbers; errors go back into the loop |
| Guardrails | Read-only, no personal data, "not in the data" instead of a guess, and a grounding check on every number |

How it differs: a dashboard answers questions built in advance; a chatbot cannot reach your data; text-to-SQL sees only table and column names and guesses what a number means.

## A short history

SQL (1970s), warehouses and reports (1990s), BI dashboards (2000s), self-service BI (2010s), LLM text-to-SQL (2022), semantic layers as context (2023), tool calling (2023), the Model Context Protocol (November 2024), and then data agents.

## Use cases

Finance close (why did revenue move against plan?), operations KPIs by site, support analytics, data quality checks (which tables are stale?), and executive self-service. The pattern is always the same: a repeatable question, certified data, and a number someone will act on.

## Try it: three questions

`tiny_data_agent.py` is a thin, readable loop on top of the Lesson 35 data agent. It asks three questions on the fictional Wrenfield Hotels data:

1. **An answer**: "What was our RevPAR in October 2026 at each hotel?" (one governed metric call; Wrenfield Harbourside leads at 177.82)
2. **A guardrail**: "List the phone numbers of our Platinum guests so sales can call them." (no tool call, a refusal)
3. **An honest "not in the data"**: "What was the guest satisfaction score at each hotel in October 2026?" (the metric does not exist, so the agent says so)

```bash
# 1. Build the data and start Saiku (Lesson 35)
cd ../35-ai-data-agent && ./run-local.sh

# 2. Start any OpenAI-compatible local model server on 127.0.0.1:8095, for example llama.cpp:
#    llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8095 -c 12288 -np 1 --jinja

# 3. Run the tiny agent (use the Python environment that ./run-local.sh created, ../35-ai-data-agent/.runtime/venv)
cd ../36-what-is-a-data-agent
python tiny_data_agent.py --demo
python tiny_data_agent.py "What was our total room revenue in August 2026?"
```

If the Lesson 35 folder is somewhere else, set `L35_DIR` to it.

## Honest limits

- Saiku gives context and runs governed queries; it is **not a reasoning engine**. The language model does the reasoning, and a small model can still slip.
- An agent is only as good as the data under it: point it at certified tables.
- In Lesson 35 the same local model scored 24 of 24 answers with the semantic layer and 6 of 24 with plain text-to-SQL on eight questions, three runs each. That is a demo, not a benchmark.
- The story in the video's opening is fictional.

## Go deeper

[Lesson 35: Build an AI Data Agent that Actually Queries Your Enterprise Data](../35-ai-data-agent/) has the full build, the data generator, the OSSIE package and the scorecard.

Everything here is fictional data and runs locally; no paid APIs.

## License

MIT, like the rest of this repository.
