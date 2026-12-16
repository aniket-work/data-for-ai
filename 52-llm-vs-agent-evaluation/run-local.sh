#!/usr/bin/env bash
# LLM evaluation vs agent evaluation, hands-on (fictional Quillmere Libraries, fully local, no accounts).
#
#   ./run-local.sh --run         run the 20 member requests through Wren once, save trajectories to runs/runs.jsonl
#   ./run-local.sh --checks      deterministic agent checks (tools, arguments, steps, trajectory, end state, task success)
#   ./run-local.sh --rag         classic RAG metrics with DeepEval and Ragas (local model as judge)
#   ./run-local.sh --agentic     DeepEval agentic metrics (task completion, tool correctness, argument correctness)
#   ./run-local.sh --braintrust  Braintrust Eval() with autoevals, run locally (no_send_logs, no account, no key)
#   ./run-local.sh --variance    judge variance: the same inputs scored 3 times at judge temperature 0.7
#   ./run-local.sh --score       RAG scores vs real task success: table, correlation, disagreements, cost
#   ./run-local.sh --show T17    replay one run with its scores
#
# Local LLM (agent and judge): any OpenAI-compatible server, default http://127.0.0.1:8952/v1 (override LLM_URL / JUDGE_URL), e.g.
#   llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8952 -c 36864 -np 6 --jinja --alias qwen3-4b
set -euo pipefail
ROOT_UC="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_UC"
VENV="$ROOT_UC/.runtime/venv"; PY="$VENV/bin/python"
export DEEPEVAL_TELEMETRY_OPT_OUT=YES RAGAS_DO_NOT_TRACK=true DO_NOT_TRACK=1
[ -x "$PY" ] || { python3 -m venv "$VENV"; "$VENV/bin/pip" install -q -r requirements.txt; }
case "${1:---help}" in
  --run)        "$PY" scripts/run_agent.py ;;
  --checks)     "$PY" scripts/agent_checks.py ;;
  --rag)        "$PY" scripts/rag_metrics.py deepeval; "$PY" scripts/rag_metrics.py ragas ;;
  --agentic)    "$PY" scripts/agent_metrics_deepeval.py ;;
  --braintrust) "$PY" scripts/braintrust_eval.py ;;
  --variance)   "$PY" scripts/rag_metrics.py deepeval --repeat 3 --temperature 0.7 --only T03 T04 T12 T17 ;;
  --score)      "$PY" scripts/scorecard.py; "$PY" scripts/scorecard.py --summary; "$PY" scripts/scorecard.py --cost ;;
  --show)       "$PY" scripts/show_run.py "${2:-T17}" ;;
  --all)        "$PY" scripts/run_agent.py; scripts/eval_all.sh; "$PY" scripts/scorecard.py --summary; "$PY" scripts/scorecard.py --cost ;;
  *)            sed -n '2,14p' "$0" ;;
esac
