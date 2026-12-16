#!/usr/bin/env bash
# Building an AI agent testing framework, hands-on (fictional Voltmere Electronics, fully local, no accounts).
#
#   ./run-local.sh --generate   synthetic test data: generate the pool, then dedupe, flag, apply review decisions, sample the suite
#   ./run-local.sh --run v1     run Juno on the 39 test cases with prompt v1 (or v2), save trajectories to runs/v1.jsonl
#   ./run-local.sh --judge v1   LLM judge for replies the deterministic checks could not decide (cached)
#   ./run-local.sh --test v1    pytest: deterministic assertions + judge results, writes reports/v1.json
#   ./run-local.sh --golden     freeze reports/v1.json as the golden baseline
#   ./run-local.sh --gate v2    regression gate: reports/v2.json against the golden baseline (exit 1 on regression)
#   ./run-local.sh --repeat     10 cases x 5 runs at temperature 0.7, then pass@1, pass@k, pass^k and flaky cases
#   ./run-local.sh --score      scorecard against the human labels, and the cost table
#   ./run-local.sh --show S010 v2   replay one run with its checks
#
# Local LLM (agent, generator and judge): any OpenAI-compatible server, default http://127.0.0.1:8953/v1 (override LLM_URL), e.g.
#   llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8953 -c 24576 -np 4 --cache-ram 0 --jinja --alias qwen3-4b
set -euo pipefail
cd "$(dirname "$0")"
VENV=.runtime/venv; PY="$VENV/bin/python"
[ -x "$PY" ] || { python3 -m venv "$VENV"; "$VENV/bin/pip" install -q -r requirements.txt; }
export PATH="$PWD/$VENV/bin:$PATH"
case "${1:---help}" in
  --generate) "$PY" synth/generate.py; "$PY" synth/curate.py ;;
  --run)      "$PY" scripts/run_suite.py --variant "${2:-v1}" ;;
  --judge)    "$PY" scripts/judge_all.py "runs/${2:-v1}.jsonl" ;;
  --test)     pytest tests/ --variant "${2:-v1}" || true ;;
  --golden)   "$PY" scripts/make_golden.py v1 ;;
  --gate)     "$PY" -m agentcheck.gate "reports/${2:-v2}.json" ;;
  --repeat)   "$PY" scripts/run_suite.py --variant v1 --repeat 5 --temperature 0.7 --only S025 S026 S029 S028 P034 S004 S041 S011 --out runs/repeat_v1.jsonl
              "$PY" scripts/passk.py runs/repeat_v1.jsonl ;;
  --score)    "$PY" scripts/scorecard.py; "$PY" scripts/gate_summary.py; "$PY" scripts/scorecard.py --cost ;;
  --show)     "$PY" scripts/show_run.py "${2:-S010}" "${3:-v1}" ;;
  *)          sed -n '2,15p' "$0" ;;
esac
