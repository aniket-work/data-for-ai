#!/usr/bin/env bash
# Lesson 28: build the Tidewind warehouse, start the MCP server, check every permission, open the Agent Playground.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install -q -r requirements.txt
python data/generate.py
python -m server.mcp_server &
MCP_PID=$!
trap 'kill $MCP_PID 2>/dev/null || true' EXIT
sleep 2
python checks/policy_tests.py
if ! curl -s http://127.0.0.1:11434/api/tags | grep -q "qwen2.5:7b-instruct"; then
  echo "Pull the local model first:  ollama pull qwen2.5:7b-instruct"
fi
echo "MCP server: http://127.0.0.1:8728/mcp   Agent Playground: http://127.0.0.1:8729"
python -m app.server
