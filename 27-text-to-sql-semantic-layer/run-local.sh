#!/usr/bin/env bash
# Lesson 27: build the Halcyon Cloud warehouse, check the semantic layer, start the demo UI.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install -q -r requirements.txt
python data/generate.py data/halcyon.duckdb
python checks/verify.py
if ! curl -s http://127.0.0.1:11434/api/tags | grep -q "qwen2.5:7b-instruct"; then
  echo "Pull the local model first:  ollama pull qwen2.5:7b-instruct"
fi
echo "Open http://127.0.0.1:8727"
python app/server.py 8727
