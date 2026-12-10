#!/usr/bin/env bash
# One command: virtual env, the synthetic music school database and the failure lab (no model needed).
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python data/generate.py
.venv/bin/python checks/failure_lab.py
echo
echo "Next: start a local model with an OpenAI-compatible endpoint (see README), then:"
echo "  .venv/bin/python t2s/ask.py --demo 1 --present"
