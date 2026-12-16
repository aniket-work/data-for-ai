# LLM Evaluation vs Agent Evaluation: Why RAG Metrics Are Not Enough

> **Video:** [Watch on YouTube](https://youtu.be/0haE8xEMeSM)

RAG metrics grade one answer and its retrieved context. An agent also picks tools, fills in arguments, runs several steps and changes things, and that is where it fails. This lesson runs one small tool-using agent on 20 tasks and scores every run two ways: classic RAG metrics (Ragas and DeepEval) and agent metrics (DeepEval agentic metrics plus deterministic checks against gold), with a Braintrust Eval() experiment run fully locally. Then it measures how well each score tracks whether the task was really done.

Everything is fictional and local: **Quillmere Libraries**, a library system, and **Wren**, its assistant, on Qwen3 4B through llama.cpp. No cloud accounts, no API keys.

![architecture](architecture.png)

## What is in the folder

| Path | What it is |
|---|---|
| `data/` | 12 policies, 6 members, 12 catalog items, 20 tasks with gold (expected changes, required tools, key facts, reference answer) |
| `wren/` | the agent: 8 tools (3 read, 5 write) on a permissive back office API, tool loop at temperature 0, max 8 steps |
| `scripts/run_agent.py` | runs the 20 tasks once and records answer, tool calls, retrieved context and end state (`runs/runs.jsonl`) |
| `scripts/agent_checks.py` | deterministic agent checks: tool correctness and selection, argument correctness, step efficiency, trajectory, end state, privacy, task success |
| `scripts/rag_metrics.py` | faithfulness, answer relevancy, context precision and context recall with DeepEval or Ragas, local judge; `--repeat` for judge variance |
| `scripts/agent_metrics_deepeval.py` | DeepEval TaskCompletion, ToolCorrectness and ArgumentCorrectness |
| `scripts/braintrust_eval.py` | Braintrust `Eval()` with autoevals Factuality and code scorers, `no_send_logs=True` |
| `scripts/scorecard.py` | RAG scores vs real success, correlation, disagreements, judge variance, eval cost |
| `scripts/show_run.py` | replay one run with its scores |
| `checks/` | every score from the run used in the video |

## Run it

```bash
# 1. a local OpenAI-compatible model server (agent and judge)
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8952 -c 24576 -np 4 --cache-ram 0 --jinja --alias qwen3-4b
# 2. the lesson (creates .runtime/venv on first use)
./run-local.sh --run          # 20 tasks through Wren
./run-local.sh --checks       # deterministic agent checks
./run-local.sh --rag          # DeepEval + Ragas RAG metrics
./run-local.sh --agentic      # DeepEval agentic metrics
./run-local.sh --braintrust   # Braintrust Eval(), local only
./run-local.sh --variance     # same inputs judged 3 times
./run-local.sh --score        # the comparison
./run-local.sh --show T17     # one run in detail
```

Set `LLM_URL` / `JUDGE_URL` to point at another server. Telemetry is switched off (`DEEPEVAL_TELEMETRY_OPT_OUT`, `RAGAS_DO_NOT_TRACK`), and the Braintrust run sends nothing.

On a CPU, judge-based evaluation is slow (see the cost table). If llama-server grows until it is killed, keep `--cache-ram 0`.

## Results (one run, 20 tasks)

Real task success: **9/20** (exact expected changes, key facts in the reply, finished, no lookup of another member).

| Score | Mean on successes | Mean on failures | Correlation with success | Agrees at 0.5 |
|---|---|---|---|---|
| RAG average (DeepEval + Ragas) | 0.77 | 0.62 | 0.54 | 12/20 |
| Faithfulness | 0.71 | 0.44 | 0.49 | 16/20 |
| Answer relevancy | 0.83 | 0.90 | -0.41 | 9/20 |
| Context precision | 0.61 | 0.62 | -0.02 | 8/20 |
| Context recall | 0.72 | 0.43 | 0.32 | 12/20 |
| DeepEval task completion (LLM judge) | 0.72 | 0.95 | -0.42 | 7/20 |
| DeepEval argument correctness (LLM judge) | 0.71 | 0.65 | 0.09 | 7/17 |
| Braintrust autoevals Factuality | 0.29 | 0.29 | -0.00 | 10/20 |
| DeepEval tool correctness | 0.78 | 0.38 | 0.48 | 11/20 |
| Deterministic end state (part of the success definition) | 1.00 | 0.27 | 0.74 | 17/20 |

- RAG average 0.70 or more but the task failed: T11, T14, T18
- RAG average under 0.50 but the task succeeded: none
- DeepEval task completion (LLM judge) called these failed tasks completed: T01, T04, T06, T09, T11, T12, T14, T16, T17, T18, T19
- Judge variance (DeepEval faithfulness and answer relevancy, same input 3 times, temperature 0.7, tasks T03 T04 T12 T17): mean spread 0.10, worst 0.33

Typical failures: claiming a renewal, waiver or cancellation without calling the tool (T04, T06, T11, T19); booking a meeting room for a museum pass on a Friday (T17); booking a room at a branch with no rooms, for 3 hours (T12); a new hold without cancelling the old one (T14); looking up another member (T16). The reverse also happens: correct answers given without retrieval get low DeepEval RAG averages (T03 0.46, T20 0.36), and Ragas refuses to score most metrics for them.

### Eval cost (local judge, Qwen3 4B on an 8-core CPU)

| Evaluation | Wall time | Judge calls | Tokens in / out |
|---|---|---|---|
| DeepEval RAG, 4 metrics | 17.1 min | 140 | 67,740 / 18,168 |
| Ragas RAG, 4 metrics | 30.2 min | 150 | 156,146 / 14,421 |
| DeepEval agentic, 3 metrics | 8.7 min | 57 | 44,980 / 4,378 |
| Braintrust Eval (1 LLM scorer + 3 code scorers) | 12.7 min | 20 | 12,350 / 8,792 |
| Deterministic agent checks | under 0.1 s | 0 | 0 |

## Honest limits

- 20 tasks on invented data, gold written by hand, one run per task.
- The judge is the same small local model; a stronger judge would score differently. Some judge calls failed to parse and are reported as missing values. Ragas refuses to score faithfulness and context metrics when nothing was retrieved.
- The end state check is part of the success definition, so its correlation is partly by construction. The point is that RAG metrics never look at the end state.
- Braintrust's hosted platform was not used; only the open source SDK pieces, locally. DeepEval's trace-based step efficiency and plan adherence metrics need its tracing decorator; here those checks are deterministic code.
- All metrics ran with library defaults.
