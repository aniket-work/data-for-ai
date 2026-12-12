#!/bin/bash
# Larkhaven profitability agent: build the data, validate the three layers, start the UI on 127.0.0.1:8822.
# Needs a local OpenAI-compatible model server (for example llama.cpp llama-server) at LLM_BASE_URL (default http://127.0.0.1:8821/v1).
set -e; cd "$(dirname "$0")"
python data/generate.py
python verify.py
uvicorn app.server:app --host 127.0.0.1 --port 8822
