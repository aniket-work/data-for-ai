# The OpenTelemetry Revolution for AI Agents: One Standard to Trace Every Agent, Tool and LLM Call

> **Video:** [Watch on YouTube](https://youtu.be/Wa94q-BqXfQ)

When a multi-agent system is slow or expensive, the logs of each agent rarely tell you why. This lesson instruments a small but real **three-agent system** with the **OpenTelemetry SDK** and the **GenAI semantic conventions**, carries one trace across every agent with the **W3C traceparent** header, sends everything through an **OpenTelemetry Collector** to two backends (Jaeger and Arize Phoenix) plus a file, then reads the traces to find a bottleneck and a token hog, fixes both, and measures before and after.

Everything is fictional and local: **Thistlegate Renovations**, a home renovation company, whose Concierge, Estimator and Scheduler agents quote jobs on Qwen3 4B through llama.cpp. No cloud accounts, no API keys.

![architecture](architecture.png)

## What is in the folder

| Path | What it is |
|---|---|
| data/ | 62 catalog items, 6 crews, 12 customers, 12 quote requests (all invented) |
| thistle/telemetry.py | SDK setup (resource, batch span processor, OTLP HTTP exporter), traceparent inject and extract over HTTP |
| thistle/genai.py | GenAI spans: invoke_agent, execute_tool, chat (model, provider, token usage, finish reasons, opt-in message content) |
| thistle/backend.py | the back-office tools API (catalog, search, crews, availability, permits, customers, labour) |
| thistle/agents.py | Concierge, Estimator and Scheduler as separate HTTP services; a "before" and an "after" version |
| collector/ | Collector config (redaction, OpenInference mapping for Phoenix, Jaeger, file export), Jaeger config, docker compose, a tail sampling example |
| scripts/ | run the suite, trace tree, critical path, tokens and cost per agent, compare, sampling, overhead, semconv status |
| runs/, reports/ | recorded runs and the measured numbers |

## Run it

```bash
# any OpenAI-compatible server works; this is what the lesson used
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8954 -c 24576 -np 4 --cache-ram 0 --jinja --alias qwen3-4b

./run-local.sh --up              # Collector + Jaeger (Docker, host network), Phoenix, tools API
./run-local.sh --agents before   # the first version of the three agents
./run-local.sh --suite before    # 12 quote requests, one trace each
./run-local.sh --agents after    # the version after reading the traces
./run-local.sh --suite after
./run-local.sh --analyze         # critical path, tokens and cost per agent, before vs after
./run-local.sh --down            # stop everything
```

Jaeger UI: http://127.0.0.1:16654, Phoenix UI: http://127.0.0.1:16054, Collector OTLP: 14454 (gRPC) and 14554 (HTTP).

## 1. One trace across three agents

Each request starts a root span in the web service. Every HTTP call injects the W3C traceparent header and every agent extracts it, so the Concierge, the Estimator, the Scheduler and every tool call land in one trace (about 58 spans before, 40 after).

## 2. GenAI semantic conventions

Agent spans are invoke_agent, tool spans are execute_tool, model calls are chat spans (kind CLIENT) with gen_ai.provider.name, gen_ai.request.model, gen_ai.usage.input_tokens and output_tokens and gen_ai.response.finish_reasons. Prompt and reply content is opt-in (OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true). The Collector redacts emails and phone numbers before export.

## 3. What the traces showed (12 requests)

Critical path, before: LLM estimator 43%, LLM concierge 36%, LLM scheduler 10%, tool crew_availability 7%, tool check_permit 3%.

The Estimator used most input tokens: the whole catalog sat in its prompt and the Scheduler called it a second time (2 Estimator runs per request). The Concierge called the agents one after another, and the Scheduler checked all six crews one at a time.

Fixes: a search_materials tool instead of the catalog in the prompt, a labour table tool, Estimator and Scheduler in parallel, only skilled crews checked, in parallel with the permit check.

## 4. Before vs after

| | before | after | change |
|---|---|---|---|
| Median latency | 63.6 s | 34.5 s | -46% |
| p95 latency | 80.3 s | 43.3 s | -46% |
| LLM calls per request | 5.0 | 3.9 | |
| Tokens per request | 4,444 | 1,284 | -71% |
| Cost per 1,000 quotes (at USD 0.15 / 0.60 per million in / out tokens) | USD 0.85 | USD 0.32 | |
| Quality checks passing | 10/12 | 12/12 | |

A second round of both versions (same 12 requests, new traces) gave median 59.1 s before and 28.2 s after, 4,400 vs 1,308 tokens per request, and 10/12 vs 12/12 checks passing. The model is nondeterministic, so expect your numbers to move a little.

## 5. Sampling and overhead

Of 48 traces, 20 were interesting (an error or slower than 74.8 s). Head sampling at 10% kept 2 of them; tail sampling in the Collector would keep 20 of 20 (see collector/tail_sampling.example.yaml).

The SDK cost about 17.7 microseconds per span, about 1.02 ms per request. Capturing prompts made each trace about 2.3x bigger (22.6 KB vs 9.8 KB).

## Honest limits

The GenAI semantic conventions are still experimental and attribute names have already moved; pin your versions. Captured prompts are personal data: the redaction here catches emails and phone numbers, not names. Tail sampling needs all spans of a trace on one Collector. 12 requests, one machine, a small local model; the cost is an illustration with example prices.
