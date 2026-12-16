# Lesson 50: Why Your AI Agent Fails Silently — AI Agent Observability (Hands-On)

> **Video:** [Watch on YouTube](https://youtu.be/VLMmCZ5FEyU)

An AI agent can return a confident, polite, **wrong** answer with HTTP 200 and a clean log line. This lesson builds a small support agent that does exactly that, then makes it observable: every agent decision, LLM call, tool call and memory or policy retrieval becomes an **OpenTelemetry** span using the **GenAI semantic conventions**, sent at the same time to a JSONL file, **Arize Phoenix** and self-hosted **Langfuse** (and, optionally, **LangSmith**). Simple rules over the traces then catch failures the logs never show.

![Architecture](architecture.png)

- **Company:** Copperwick Ferries, a fictional ferry operator with three routes, 7 bookings, 8 policies and 18 customer support requests. **Everything is invented.**
- **Agent:** "Deckhand", a plain Python tool-calling loop (no framework) over a local **Qwen3 4B Instruct** (2507, Q4_K_M GGUF) served by **llama.cpp**. Four tools (`lookup_booking`, `get_sailing_status`, `search_policy`, `issue_refund`) plus a customer memory recall.
- **Stack (all local):** Python, OpenTelemetry SDK + OTLP/HTTP exporter, Arize Phoenix, Langfuse (Docker Compose: web, worker, Postgres, ClickHouse, Redis, MinIO).

## The four ways it fails silently (planted on purpose, like real life)

| Pattern | What happens in the demo | What the trace shows |
|---|---|---|
| Swallowed tool error | The booking API returns 503 for one shard; the tool catches it and returns `{"found": false}`, and the agent tells the customer the booking does not exist | `execute_tool lookup_booking` span with ERROR status and `error.type=HTTPError` |
| Skipped or guessed tool call | The agent answers a booking question without looking the booking up, or maps an invented route name to a real one | No `lookup_booking` span; `gen_ai.tool.call.arguments` with a value not in the request |
| Empty retrieval | A legacy import stored one customer's memory key in lower case, recall finds nothing, and the agent answers without the customer's notes | `retrieval` span with 0 documents |
| Phantom action | The agent says "your refund has been issued" but never called `issue_refund` | The answer claims an action, no matching `execute_tool` span |

## Results (measured, December 2026)

18 requests with hand-written ground truth ([data/requests.json](data/requests.json)); every one returned status 200.

| | Baseline | With three fixes |
|---|---|---|
| Wrong answers | 11 / 18 | 9 / 18 |
| Silent (no warning or error in the logs) | 11 | 7 |
| Wrong answers caught by the logs | 0 | 2 |
| Wrong answers caught by trace rules | 9 / 11 | 8 / 9 |
| False alarms from trace rules | 1 | 0 |
| Missed by trace rules | R06, R10 | R01 |
| Median / max latency | 8.0 s / 19.5 s | 8.3 s / 16.9 s |
| Share of time in the LLM | 99.4% | 99.4% |
| Median tokens per request (total) | 1,064 (16,208) | 1,135 (18,634) |

The three fixes ([deckhand/agent.py](deckhand/agent.py), `DECKHAND_FIXES=1`): the tool reports an honest upstream error and logs a warning, memory keys are normalised, and the system prompt asks the model to ground every claim in a tool result. One fix created a new problem: the model now calls `issue_refund` for a booking that was already refunded (a duplicate refund), which is why you keep tracing after you fix things. Numbers are from one run on CPU; a different model or seed will give different counts.

Scorecards: [checks/scorecard.json](checks/scorecard.json), [checks/scorecard_fixed.json](checks/scorecard_fixed.json); per-request findings: [checks/findings.json](checks/findings.json); answers: [checks/runs.jsonl](checks/runs.jsonl).

## Run it

Needs Python 3.10+, Docker with Compose, `openssl`, and an OpenAI-compatible local LLM server:

```bash
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8901 -c 12288 --jinja --alias qwen3-4b

./run-local.sh --up      # writes .env with random local secrets, starts Langfuse, Phoenix and the booking API
./run-local.sh --suite   # 18 requests -> traces/spans.jsonl + Phoenix + Langfuse, logs/deckhand.log
./run-local.sh --score   # trace rules (scripts/detect.py) + logs vs traces scorecard
./run-local.sh --fixed   # same suite with the three fixes, scored
.runtime/venv/bin/python scripts/ask.py R02   # one request: answer, log line and span tree
./run-local.sh --down
```

| Service | URL |
|---|---|
| Langfuse (log in with `LANGFUSE_INIT_USER_EMAIL` / `LANGFUSE_INIT_USER_PASSWORD` from your .env) | http://127.0.0.1:13150 |
| Arize Phoenix | http://127.0.0.1:16150 |
| Booking API (fictional) | http://127.0.0.1:18750 |

The Compose file uses host networking with all ports bound to 127.0.0.1 (13150, 13151, 15450, 16350, 18150, 19050, 19150, 19151), so it also works on hosts where container-to-container bridge traffic is blocked. Change the ports in [langfuse/docker-compose.yml](langfuse/docker-compose.yml) if they clash.

## Where the spans go

[deckhand/telemetry.py](deckhand/telemetry.py) builds one `TracerProvider` and adds an exporter per entry in `OBS_SINKS` (comma separated):

| Sink | Endpoint | Auth |
|---|---|---|
| `file` | `traces/spans.jsonl` | none |
| `phoenix` | `http://127.0.0.1:16150/v1/traces` | none (local) |
| `langfuse` | `http://127.0.0.1:13150/api/public/otel/v1/traces` | HTTP Basic, public key : secret key |
| `langsmith` | `https://api.smith.langchain.com/otel/v1/traces` | `x-api-key` header, optional `Langsmith-Project` header |

LangSmith is a hosted service, so it is not part of the local demo. To try it, add your own `LANGSMITH_API_KEY` (and `LANGSMITH_PROJECT`) to .env and run with `OBS_SINKS=file,phoenix,langfuse,langsmith`. Same spans, no code change: that is the point of OpenTelemetry.

Span names and key attributes (GenAI semantic conventions, plus OpenInference attributes so Phoenix renders inputs and outputs):

| Span | Attributes |
|---|---|
| `invoke_agent Deckhand` | `gen_ai.operation.name`, agent name, request id, input and output |
| `chat qwen3-4b` | model, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` |
| `execute_tool <name>` | `gen_ai.tool.name`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`, `error.type` on failure |
| `retrieval` | `gen_ai.data_source.id`, `gen_ai.retrieval.query.text`, `gen_ai.retrieval.top_k`, documents returned |

The GenAI semantic conventions are still marked as in development, so attribute names can change between versions.

## The trace rules

[scripts/detect.py](scripts/detect.py) reads the spans and flags, per request: `swallowed_error` (a tool span with ERROR status), `skipped_lookup` (a booking reference in the request but no `lookup_booking` span), `no_tool_answer` (an answer with no tool span at all), `guessed_argument` (a tool argument not grounded in the request or a lookup), `empty_retrieval` (a retrieval span with 0 documents), `phantom_action` (the answer claims a refund but there is no `issue_refund` span) and `loop` (the step limit was hit). They are deliberately simple: no LLM judge, and they run in milliseconds.

## Files

| Path | What |
|---|---|
| [deckhand/agent.py](deckhand/agent.py) | The agent loop, tools, memory recall and the three fixes |
| [deckhand/telemetry.py](deckhand/telemetry.py) | OpenTelemetry setup and the four sinks |
| [deckhand/booking_api.py](deckhand/booking_api.py) | Fictional booking API with one unhealthy shard |
| [data/](data/) | Bookings, sailings, policies, customer memory and the 18 requests with ground truth |
| [scripts/run_suite.py](scripts/run_suite.py) | Runs the requests and writes answers and logs |
| [scripts/detect.py](scripts/detect.py), [scripts/scorecard.py](scripts/scorecard.py) | Trace rules and the logs vs traces scorecard |
| [scripts/ask.py](scripts/ask.py) | One request with its span tree in the terminal |
| [langfuse/](langfuse/) | Docker Compose for self-hosted Langfuse |

## Limits

- One small model on CPU, 18 requests, one run: treat the numbers as a demonstration, not a benchmark.
- The failures were planted to be realistic, not discovered in production.
- Traces show what happened; they do not tell you the right answer. The rules here catch most of the wrong answers, never all of them, so you still need ground truth checks and evaluation.
- Traces hold prompts, tool arguments and results. In a real system, decide what you may store, redact personal data, and set retention.
