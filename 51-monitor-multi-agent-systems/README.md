# Lesson 51: How to Monitor Multi-Agent Systems in Production (LangGraph, Langfuse, OpenTelemetry)

> **Video:** [Watch on YouTube](https://youtu.be/cB3V4BIa6ZE)

A team of agents can fail in ways a single agent cannot: a supervisor routes work to the wrong specialist, two agents hand a request back and forth, a handoff drops the account number, a sub-agent fails and the supervisor still reports success. Every one of those can end with HTTP 200 and a clean log line. This lesson builds a small **LangGraph** support team, traces every agent, model call, tool call and **handoff** with **OpenTelemetry**, carries the trace into a separate service, reads it in self-hosted **Langfuse**, turns the spans into per-agent metrics and alerts, and then adds production guards and measures what they fixed and what they broke.

![Architecture](architecture.png)

- **Company:** Brackenridge Broadband, a fictional internet provider with 8 accounts, outages, plans, policies and 14 customer support requests with hand-written ground truth. **Everything is invented.**
- **Team:** a LangGraph supervisor ("front desk") and four specialists: billing, tech support, plans and retention, with 13 tools between them. Handoffs use LangGraph `Command(goto=...)`.
- **Model:** a local **Qwen3 4B Instruct** (2507, Q4_K_M GGUF) served by **llama.cpp** (OpenAI-compatible API).
- **Stack (all local):** Python, LangGraph, OpenTelemetry SDK + OTLP/HTTP exporter, Langfuse (Docker Compose: web, worker, Postgres, ClickHouse, Redis, MinIO), a small line diagnostics service in its own process.

## Five ways multi-agent systems fail

| Failure | What happens in the demo | What the trace shows |
|---|---|---|
| Loop | The supervisor sends a bill question to billing six times (T08) | Six `handoff frontdesk → billing` spans, 12,492 tokens, 157 s |
| Wrong delegation | "Waive my late fee and move me to a cheaper plan" goes only to plans; the reply says the fee was waived (T07) | No `execute_tool waive_late_fee` span: a phantom action |
| Lost context | A handoff arrives without the account id and the next agent invents one | `execute_tool` span with an unknown id, `error.type` set |
| Hidden failure | The diagnostics service returns 503, the tool falls back to a cached old test, the customer hears "your line is fine" (T06) | A CLIENT span with ERROR status inside the tech support agent, under a "resolved" answer |
| Runaway cost | Extra hops mean extra model calls | Tokens and model calls per request, per agent |

## Results (measured, December 2026)

14 requests, one run each, on CPU. Every request logged `completed status=200` with zero warnings or errors.

| | No guards | With guards (`GUARDS=1`) |
|---|---|---|
| Requests really solved (ground truth) | 7 / 14 | 8 / 14 |
| Silent failures (said resolved, was wrong) | 7 | 2 |
| Honest escalations to a human | 0 | 4 |
| Failures the monitor alerted on | 5 / 7 | (guards turned 4 into escalations) |
| Failures the monitor paged on | 3 (two hidden failures, one phantom action) | 0 |
| Pages on requests that ended right | 4 loops, at 3 to 5 times the tokens | 0 |
| Handoff success rate | 70% | 93% |
| Handoffs per request, mean / worst | 2.4 / 6 | 1.7 / 3 |
| Tokens, total / worst request | 85,889 / 15,937 | 82,894 / 12,892 |
| Model calls | 118 | 97 |
| Median latency | 40 s | 45 s |
| Cost per 1,000 requests (example price) | $1.14 | $1.06 |

What the monitor missed: two cancellations where the reply left out the early termination fee (T04, T12). The answer was incomplete, not wrong-looking, and no span showed it. Those still need ground truth checks or an evaluator.

What the guards broke: the token budget escalated one request (T05) that had been answered correctly without guards, and one retention offer was applied twice (T12). Guards make the team honest and bounded, not smarter.

The cost figure uses an example price of $0.15 / $0.60 per million input / output tokens; change it in [scripts/monitor.py](scripts/monitor.py).

Scorecards: [checks/scorecard_baseline.json](checks/scorecard_baseline.json), [checks/scorecard_guarded.json](checks/scorecard_guarded.json); monitor output: [checks/monitor_baseline.json](checks/monitor_baseline.json), [checks/monitor_guarded.json](checks/monitor_guarded.json); answers: [checks/runs_baseline.jsonl](checks/runs_baseline.jsonl), [checks/runs_guarded.jsonl](checks/runs_guarded.jsonl); spans: [traces/](traces/); logs: [logs/](logs/).

## Run it

Needs Python 3.10+, Docker with Compose, `openssl`, and an OpenAI-compatible local LLM server:

```bash
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8951 -c 16384 --jinja --alias qwen3-4b

./run-local.sh --up        # writes .env with random local secrets, starts Langfuse and the diagnostics service
./run-local.sh --suite     # 14 requests, no guards → traces/spans_baseline.jsonl + Langfuse, logs/frontdesk_baseline.log
./run-local.sh --guarded   # same 14 requests with the production guards on
./run-local.sh --monitor   # per-agent metrics, loops, handoff success, cost and alerts for both runs
./run-local.sh --score     # ground truth scorecard, before and after
.runtime/venv/bin/python scripts/ask.py T07 --replay             # one request as a compact span tree
.runtime/venv/bin/python scripts/ask.py T06 --replay --guarded
./run-local.sh --down
```

| Service | URL |
|---|---|
| Langfuse (sign in with `LANGFUSE_INIT_USER_EMAIL` / `LANGFUSE_INIT_USER_PASSWORD` from your .env) | http://127.0.0.1:13251 |
| Line diagnostics service (fictional) | http://127.0.0.1:18751/line/BB-1001 |

The Compose file uses host networking with every port bound to 127.0.0.1 (13251, 13252, 15451, 16351, 18251, 19251, 19252, 19351, 19359), so it also works on hosts where container-to-container bridge traffic is blocked. Change the ports in [langfuse/docker-compose.yml](langfuse/docker-compose.yml) if they clash.

## What gets traced

[frontdesk/telemetry.py](frontdesk/telemetry.py) builds one `TracerProvider` with a file exporter and an OTLP/HTTP exporter to Langfuse (`/api/public/otel/v1/traces`, HTTP Basic with the public and secret key). Any OTLP backend works the same way.

| Span | Attributes |
|---|---|
| `invoke_agent <agent>` | `gen_ai.operation.name`, `gen_ai.agent.name`, task id, input and output |
| `chat qwen3-4b` | model, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` |
| `execute_tool <tool>` | `gen_ai.tool.name`, arguments, result, `error.type` on failure |
| `handoff <from> → <to>` | `multiagent.handoff.from`, `.to`, `.reason`, hop number, whether the account id travelled with it, guard decisions |
| diagnostics server span | continues the same trace through the W3C `traceparent` header |

Langfuse-specific attributes (`langfuse.observation.type`, `langfuse.trace.name`, `langfuse.session.id`) make agents, tools and generations render with the right types. The GenAI semantic conventions are still marked as in development, so attribute names can change between versions; the handoff attributes are this lesson's own.

## Monitoring and alerts

[scripts/monitor.py](scripts/monitor.py) reads the spans only (no ground truth) and computes per agent (visits, latency, tokens, errors), per request (hops, path, tokens, model calls) and for the fleet (handoff success rate, tokens per request p95, cost per 1,000 requests). [monitoring/alerts.yaml](monitoring/alerts.yaml) holds the rules:

- **Page:** `handoff_loop`, `handoff_ping_pong`, `runaway_hops`, `hidden_failure`, `phantom_action`, `graph_aborted`
- **Warn:** `token_budget`, `lost_context_handoff`, `invented_argument`, `empty_tool_result`, `bounce_handoff`
- **Fleet:** `handoff_success_rate_low`, `tokens_per_task_p95_high`

[scripts/scorecard.py](scripts/scorecard.py) then compares the alerts with ground truth ([data/tasks.json](data/tasks.json)) and the write actions the tools really performed ([traces/actions.jsonl](traces/actions.jsonl)).

## The production guards

All in `handoff()` and the finish step of [frontdesk/graph.py](frontdesk/graph.py), switched on with `GUARDS=1`:

- At most 4 handoffs per request, plus LangGraph's own `recursion_limit` as a backstop with a polite fallback answer.
- No ping-pong: a specialist cannot hand straight back to the agent that just handed to it.
- Visit cap of 2 per specialist: a loop breaker finishes if the reports are good, otherwise escalates to a human.
- Handoff payload check: the account id must travel with every handoff.
- Tools fail loudly: a 2 second timeout and an error instead of a cached fallback; unknown accounts, plans and areas are rejected.
- A token budget of 12,000 per request.
- A phantom-claim check: the final reply cannot claim an action (waived, credited, booked, cancelled) that no tool performed.

## Files

| Path | What |
|---|---|
| [frontdesk/graph.py](frontdesk/graph.py) | The LangGraph supervisor, four specialists, handoffs and guards |
| [frontdesk/tools.py](frontdesk/tools.py) | The 13 tools, with the hidden-failure fallback and its guarded version |
| [frontdesk/telemetry.py](frontdesk/telemetry.py) | OpenTelemetry setup, file and Langfuse exporters |
| [frontdesk/claims.py](frontdesk/claims.py) | Phrases that claim an action, for the phantom check |
| [frontdesk/diagnostics_api.py](frontdesk/diagnostics_api.py) | Fictional line diagnostics service in its own process |
| [data/](data/) | Accounts, outages, plans, policies and the 14 tasks with ground truth |
| [scripts/run_suite.py](scripts/run_suite.py) | Runs the requests and writes answers and logs |
| [scripts/monitor.py](scripts/monitor.py), [monitoring/alerts.yaml](monitoring/alerts.yaml) | Metrics and alert rules from spans |
| [scripts/scorecard.py](scripts/scorecard.py) | Monitor vs ground truth, before and after the guards |
| [scripts/ask.py](scripts/ask.py) | One request as a compact span tree |
| [langfuse/](langfuse/) | Docker Compose for self-hosted Langfuse |

## Limits

- 14 requests, one small model on CPU, one run per mode: a demonstration, not a benchmark. Answers and timings vary run to run.
- The failures are realistic but the data is invented and the team is small.
- The alert rules and guards are simple and tuned to this team. They catch most failures, never all; incomplete answers still need ground truth checks or an evaluator.
- Traces hold prompts, tool arguments and results. In a real system, decide what you may store, redact personal data, and set retention.
