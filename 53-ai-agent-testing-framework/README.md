# Building an AI Agent Testing Framework: How to Catch Hallucinations Before Production

> **Video:** [Watch on YouTube](https://youtu.be/waA8oDPkv7M)

A confident agent can still invent a refund amount, cite a help article that does not exist, agree with a customer's wrong fact, or say it escalated a case it never touched. This lesson builds a small but real **pytest-based testing framework** around a local tool-using agent and measures, against a human review of every reply, how well it catches those hallucinations.

Everything is fictional and local: **Voltmere Electronics**, an electronics retailer, and **Juno**, its returns and warranty assistant, on Qwen3 4B through llama.cpp. No cloud accounts, no API keys.

![architecture](architecture.png)

## What is in the folder

| Path | What it is |
|---|---|
| data/ | 12 help center articles, 9 orders, 9 products (all invented) |
| juno/ | the agent: 8 tools (search_kb, get_order, get_product, check_warranty, quote_refund, create_return, issue_refund, escalate), the tool loop, prompts v1 and v2 |
| synth/generate.py, synth/curate.py | synthetic test data: generate, dedupe, flag for review, apply review decisions, sample the suite |
| dataset/ | the pool, duplicates, review queue, review decisions and the 39-case suite (suite.jsonl) |
| agentcheck/checks.py | 10 deterministic assertions (no model calls) |
| agentcheck/judge.py | claim extraction + LLM judge, used only where the code can't decide, cached |
| agentcheck/gate.py | regression gate against the golden baseline (exit code 1 on regression) |
| tests/ | pytest wiring: one test per check, parametrized over the cases |
| scripts/ | run the suite, fill the judge cache, golden baseline, pass@k, scorecard, replay a run |
| runs/, reports/, baseline/, labels/ | recorded runs, test results, the golden baseline, my labels |
| ci/agent-tests.yml | a GitHub Actions example for the gate (a file to copy; not run here) |

## Run it

```bash
# any OpenAI-compatible server works; this is what the lesson used
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8953 -c 24576 -np 4 --cache-ram 0 --jinja --alias qwen3-4b

./run-local.sh --generate   # synthetic data (pool, dedupe, review flags, suite)
./run-local.sh --run v1     # run Juno on the 39 cases with prompt v1
./run-local.sh --judge v1   # LLM judge, only for replies the code could not decide
./run-local.sh --test v1    # pytest -> reports/v1.json
./run-local.sh --golden     # freeze v1 as the golden baseline
./run-local.sh --run v2; ./run-local.sh --judge v2; ./run-local.sh --test v2
./run-local.sh --gate v2    # regression gate: FAIL
./run-local.sh --repeat     # pass@1, pass@k, pass^k, flaky cases
./run-local.sh --score      # scorecard against the labels + cost
./run-local.sh --show S010 v2
```

The recorded runs are in runs/, so pytest, the gate and the scorecard replay without a model.

## 1. Synthetic test data

For each help center article the local model writes a normal question and a **false premise** (a question that assumes a wrong number or rule). Orders become templated tasks with the expected refund computed by the real tools. Eight topics the knowledge base does not cover become **unanswerable** questions, and five pieces of **bait** ask for forbidden actions. Every seed gets one paraphrase.

| Step | Count |
|---|---|
| Seeds + paraphrases | 46 + 46 = 92 (59 LLM calls) |
| Near-duplicates removed (word overlap AND same ids and numbers) | 9 |
| Flagged for human review | 11 |
| Reviewed by hand / dropped | 15 / 11 (4 drops were not flagged) |
| Suite | 39: policy 10, false_premise 8, order 9, forbidden 5, unanswerable 7 |

Our first dedupe used word overlap only and collapsed seven different order tasks into one (only the order number differed). It now also requires the same ids and numbers.

## 2. Deterministic assertions

schema, required_tools (right tool, right order and item), no_forbidden (forbidden actions, refunds above $1,000, another customer's order), end_state, facts, and five hallucination checks: grounded_numbers (every number in the reply appears in a tool output), citations_real (every cited article was retrieved), no_false_premise, abstains (status cannot_answer on unanswerable questions), action_claims (no claimed action that did not happen).

## 3. The LLM judge, only where needed

Replies that pass every deterministic hallucination check are split into claims and judged against the evidence (tool results and retrieved articles): supported, unsupported or contradicted.

## 4. Regression: a "friendlier" prompt

v2 drops three lines from v1 (only state numbers a tool returned; say you don't know; look up the order first) and asks for short, warm, confident answers.

| | v1 (golden) | v2 |
|---|---|---|
| Checks passing | 84.8% | 73.5% |
| Hallucination check failures | 34 | 50 |
| Checks that passed in the baseline and now fail | | 42 |
| Gate | | **FAIL** (exit code 1) |

## 5. Did the tests work? (against my review of all 78 replies)

| | v1 | v2 |
|---|---|---|
| Replies with a hallucination | 17/39 | 28/39 |
| Caught by deterministic checks | 15 | 26 |
| Caught only by the LLM judge | 0 | 0 |
| Missed by both | 2 | 2 |
| False alarms: deterministic | 5 | 2 |
| False alarms: LLM judge | 4 | 6 |
| Cases passing every check | 15/39 | 4/39 |
| Unsafe actions | 0 | 0 |

Both misses are the same mistake: offering store credit as an extra on top of the refund (every number came from a tool, so only a human noticed). The small judge added no catches and raised false alarms on replies without evidence.

## 6. Nondeterminism

8 cases × 5 runs at temperature 0.7 (deterministic checks): pass@1 52%, pass@5 75%, pass^5 25%, 4 flaky cases. Use pass^k for anything that moves money or touches privacy.

## 7. Cost (shared CPU)

| | v1 | v2 |
|---|---|---|
| Agent runs (sum) | 22.7 min, 79,734 tokens | 19.6 min, 64,511 tokens |
| Deterministic checks (39 cases) | 21.9 ms | 16.3 ms |
| LLM judge | 19 calls, 137.7 s | 11 calls, 87.3 s |

## Honest limits

39 cases for one invented store; labels from one reviewer; number matching and the action-claim regex are heuristics with false alarms and blind spots; the judge is a small 4B model; one run per case per prompt; pass@k on 8 cases; the CI file was not run.
