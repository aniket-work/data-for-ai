#!/usr/bin/env bash
# One command: virtual env, the synthetic supply chain database, the guardrail checks and the hand-written answers.
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python data/generate.py
.venv/bin/python checks/guard_tests.py
.venv/bin/python checks/gold_answers.py
echo
echo "Next: start a local model with tool calling (see README), then:"
echo "  .venv/bin/python agent/ask.py --demo"
