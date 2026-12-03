# NVIDIA Auto-Ontology Hands-On: Grounding AI Agents on Enterprise Data

> **Video:** [https://youtu.be/a6RTWQb3XBU](https://youtu.be/a6RTWQb3XBU) on [Data for AI](https://www.youtube.com/@data-4-ai)
>
> Lesson 29. Open-source library: [NVIDIA/auto-ontology](https://github.com/NVIDIA/auto-ontology). Fictional domain: Copperkettle Coffee Co., a specialty coffee roaster.

A number is only as good as the definition someone certified. This lesson runs the public NVIDIA Auto-Ontology library against a small, realistic shop database and shows the lift a certified ontology gives a text-to-SQL agent.

## The semantic traps

Copperkettle has six tables: `catalog.products`, `sales.customers`, `sales.orders`, `sales.order_lines`, `billing.subscriptions`, and `billing.refunds`.

Two business words look obvious and are not:

- **Revenue.** `sales.orders.total` still includes tax and shipping, and a query on `order_date` also picks up cancelled and unshipped rows. Certified **Net Revenue** is item subtotal minus discounts minus refunds, only on shipped orders, dated by `shipped_date`.
- **Active customer.** `sales.customers.is_active` was set at signup by a legacy CRM and never cleared, so it is true for every row. Certified **Active Subscribers** counts subscriptions whose status is `active`.

On the published seed, an ungrounded agent answers **$31,164.93** for October 2026 revenue and **700** active customers. After the two metrics are certified, the grounded agent returns **$24,292.65** from **330** shipped orders, and **234** active subscribers, plus the SQL and the steps.

## What this folder contains

| Path | What it is |
| --- | --- |
| `data/schema.sql`, `data/seed.sql` | The Copperkettle database (700 customers, 3,303 orders, 5,941 order lines, 383 subscriptions, 182 refunds) |
| `scripts/generate.py` | Rebuilds the seed deterministically (`random.seed(2910)`) |
| `scripts/raw_agent.py` | Schema-only text-to-SQL agent (no ontology) |
| `scripts/certify.py` | Creates and certifies Net Revenue and Active Subscribers over the Auto-Ontology REST interface |
| `scripts/ask.py` | Asks the Auto-Ontology ReAct agent a question and prints the answer, SQL and rows |
| `checks/verify_numbers.sql` | Gold SQL for the two traps and the certified results |
| `diagrams/architecture.png` | How ingest, certify and the ReAct agent fit together |
| `run-local.sh` | Creates the database and checks the gold numbers |

## Run it yourself

1. Clone and start [NVIDIA Auto-Ontology](https://github.com/NVIDIA/auto-ontology) with Docker Compose, following its README. Point `CONNECTION_STRINGS` at a Postgres database named `copperkettle`. For a fully local run, point the four model roles at an OpenAI-compatible endpoint such as Ollama. The catalog column is 2048 dimensions; if your embedding model emits fewer, pad the vectors (cosine similarity is unchanged).
2. Seed the shop database (Postgres client on the host, or `docker exec` into the Compose Postgres service):

   ```bash
   export PGHOST=127.0.0.1 PGPORT=5433 PGUSER=postgres PGDATABASE=copperkettle
   ./run-local.sh
   ```

3. Sign in to the Auto-Ontology web app (default `http://127.0.0.1:3000`). Turn on **Settings → Semantic Compilation** and wait until compilation finishes (on a small local model this can take many minutes).
4. In **Business Glossary**, open **Order Details** and **Subscription Details**, or run `scripts/certify.py` after minting a token in the user menu and setting `AUTO_ONTOLOGY_TOKEN`.
5. Ask in **Chat**, or run `scripts/ask.py "What was our revenue in October 2026?"`. Compare with `scripts/raw_agent.py` on the same question.

The default NVIDIA Auto-Ontology setup uses hosted models. A small local chat model is weaker, so the wording of answers can vary from run to run. The certified SQL does not.

The Auto-Ontology MCP server needs a browser sign-in, so this lesson demonstrates the web UI and the REST interface.

## Historical incidents mentioned in the video

These are real, documented cases of uncertified meaning, used to show why the same class of bug is dangerous once an agent answers at machine speed:

- **NASA Mars Climate Orbiter, 23 September 1999.** Ground software reported thruster impulse in pound-force seconds; navigation expected newton-seconds. The orbiter arrived about 170 km lower than planned. Mission cost: $125 million. Source: NASA Mishap Investigation Board, Phase I report, November 1999.
- **Air Canada Flight 143 (the Gimli Glider), 23 July 1983.** Fuel was converted with the factor 1.77 (litres to pounds) instead of about 0.8 kg/L. Both engines stopped in flight. Source: Board of Inquiry final report on the accident.
- **Knight Capital, 1 August 2012.** A flag that used to activate old Power Peg code was reused for new code, and one of eight servers still ran the old meaning. In 45 minutes the firm sent more than 4 million executions and lost over $460 million. Source: SEC order, Release No. 34-70694, 16 October 2013.
