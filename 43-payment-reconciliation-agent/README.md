# Lesson 43: Let's Build Data Engineering AI Agent for Payment Reconciliation

Video: https://youtu.be/a9h0246IjXY

A hands-on payment reconciliation pipeline for **Quaymark**, a fictional online marketplace, built with [DataSQRL](https://github.com/DataSQRL/sqrl), plus a local AI agent and a web UI on top of the MCP tools that DataSQRL generates.

## What you build

- **Six event streams** (synthetic, reproducible): orders, payment gateway captures, bank settlement lines, refunds and chargebacks, provider fee contracts and FX reference rates (pipeline/connectors/testdata).
- **One SQRL script** (pipeline/reconciliation.sqrl) that DataSQRL compiles into Flink, Kafka, Postgres and an API server:
  - DISTINCT deduplication of the fee contract and FX rate change streams,
  - temporal joins (FOR SYSTEM_TIME AS OF) for the contract fee and FX rate in force at capture time,
  - an interval join from each settlement line back to its capture (payout hours),
  - CaptureRecon: one row per capture with its break type and USD variance,
  - query functions that become GraphQL, REST and **MCP tools**: GetReconBreaks, GetOrderTrace, GetSettlementLines, GetRefundLines, GetBreakSummary, GetPspBreakSummary,
  - a snapshot test (BreakSummaryTest).
- **An agent** (agent/): the local model (Qwen 2.5 7B through llama.cpp) only plans which MCP tools to call; tool calls, root cause checks, totals and the remediation playbook are plain code, so every number comes from the pipeline.
- **A web UI** (app/): ask a question, watch the MCP tool calls, read the answer, the root cause and the fix.
- **verify.py**: recomputes every break from the raw files in plain Python and compares it with the MCP tools.

## Break types

| Break | Meaning |
|---|---|
| MISSING_SETTLEMENT | captured by the gateway, never settled by the bank |
| PARTIAL_SETTLEMENT | the bank settled less than captured minus refunds |
| FEE_MISMATCH | the fee deducted differs from the contract fee by more than 2 cents |
| FX_MISMATCH | the applied exchange rate is off the reference rate by more than 0.5 % |
| DELAYED_PAYOUT | the payout took longer than 48 hours |
| DUPLICATE_CAPTURE | the same order was captured more than once (customer charged twice) |

Refunds and chargebacks explain short settlements, so those captures stay MATCHED.

## Results on the demo data

| Break | Captures | USD |
|---|---|---|
| MISSING_SETTLEMENT | 9 | 3,485.23 not settled |
| PARTIAL_SETTLEMENT | 7 | 1,109.65 short |
| FX_MISMATCH | 6 | 35.40 |
| FEE_MISMATCH | 8 | 13.90 |
| DELAYED_PAYOUT | 10 | timing only |
| DUPLICATE_CAPTURE | 10 (5 orders) | 2,516.42 charged twice |
| MATCHED | 342 | |

## Run it

Requirements: Docker, Python 3.11+, llama.cpp server with a Qwen 2.5 7B Instruct GGUF on port 8831.

    ./run-local.sh

Or step by step:

    python3 data/generate.py
    cd pipeline
    docker run --rm -v "$PWD":/workspace datasqrl/cmd:0.12.5 test reconciliation-test-package.json
    docker run -d --name quaymark-recon -p 127.0.0.1:8833:8888 -v "$PWD":/workspace datasqrl/cmd:0.12.5 run reconciliation-test-package.json
    cd ..
    python verify.py
    python ask.py "Why is order QM-10310 off?"
    python -m uvicorn app.server:app --port 8832     # open http://127.0.0.1:8832

GraphiQL: http://127.0.0.1:8833/v1/graphiql/ and MCP endpoint: http://127.0.0.1:8833/v1/mcp

## What the compiler caught while building this

- Multiple ROWTIME columns in one table: keep one event time, turn the other into a plain value.
- A timestamp difference in a table the planner served from Postgres: moved into the Flink interval join.
- ROUND on a DOUBLE does not exist in Postgres: rounding happens in the agent.
- verify.py found the last capture missing: its watermark lagged by one second, so the temporal join never released it. The capture watermark now equals the capture time.

All data is synthetic. Quaymark and its merchants are fictional.
