#!/usr/bin/env bash
# One command: virtual env and the web UI. Needs a local OpenAI-compatible model endpoint (see README).
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3.12 -m venv .venv 2>/dev/null || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
export LLM_PROVIDER=openai LLM_BASE_URL="${LLM_BASE_URL:-http://127.0.0.1:8802/v1}" LLM_MODEL_NAME="${LLM_MODEL_NAME:-qwen2.5-7b}"
export LLM_API_KEY="${LLM_API_KEY:-local}" LLM_TEMPERATURE=0 LLM_JSON_MODE=true LLM_GRAPH_FORMAT=jsonld
export LLM_REQUEST_TIMEOUT_SECONDS=900 LLM_MAX_INFLIGHT=2 PARALLEL_WORKERS=2
echo "Open http://127.0.0.1:8803"
exec .venv/bin/uvicorn app.server:app --app-dir . --host 127.0.0.1 --port 8803
