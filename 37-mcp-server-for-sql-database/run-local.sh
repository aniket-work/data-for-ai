#!/usr/bin/env bash
# One command: virtual env, the synthetic SQLite database, the guardrail checks and a first look at the server.
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python data/generate.py
.venv/bin/python checks/guard_tests.py
.venv/bin/python client/poke.py
echo
echo "Next: start a local model with tool calling (see README), then:"
echo "  .venv/bin/python agent/ask.py --demo"
