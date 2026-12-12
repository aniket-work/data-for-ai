#!/bin/bash
# Lesson 45: Tarnwick predictive maintenance monitor (synthetic data, local LLM).
# Needs Python 3.12. For the live agent, start llama.cpp on port 8851:
#   llama-server -m qwen3-8b.gguf --port 8851 -c 16384 --jinja --reasoning-budget 0 -a qwen3-8b
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3.12 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
python data/generate.py
python verify.py
echo "Dashboard: http://127.0.0.1:8852"
python -m uvicorn app.server:app --host 127.0.0.1 --port 8852
