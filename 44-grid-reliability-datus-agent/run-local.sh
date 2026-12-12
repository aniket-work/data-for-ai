#!/bin/bash
# Lesson 44: Ferncastle grid reliability with Datus Agent and a local LLM.
# Needs Python 3.12 and a llama.cpp server (OpenAI compatible) on port 8841, for example:
#   llama-server -m qwen3-8b.gguf --port 8841 --jinja --reasoning-budget 0 -c 32768
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3.12 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
python data/generate.py
python verify.py
export FERNCASTLE_DB="$PWD/data/ferncastle.duckdb"
export DATUS_PROJECT="$PWD/datus_project"
mkdir -p ~/.datus/conf
[ -f ~/.datus/conf/agent.yml ] || envsubst < datus_project/agent.yml > ~/.datus/conf/agent.yml
echo "Datus CLI example:"
echo "  cd datus_project && datus --datasource ferncastle --subagent grid_reliability --print \"Why did SAIDI go up in October 2026 compared with September?\" --permission-mode auto"
echo "Companion UI: http://127.0.0.1:8842"
python -m uvicorn server:app --app-dir app --host 127.0.0.1 --port 8842
