#!/bin/bash
# Run the Quaymark payment reconciliation demo locally.
# Needs: Docker, Python 3.11+, and a llama.cpp server with Qwen 2.5 7B Instruct (GGUF) on port 8831.
set -e
cd "$(dirname "$0")"
python3 data/generate.py
cd pipeline
docker run --rm -v "$PWD":/workspace datasqrl/cmd:0.12.5 test reconciliation-test-package.json
docker run -d --name quaymark-recon -p 127.0.0.1:8833:8888 -v "$PWD":/workspace datasqrl/cmd:0.12.5 run reconciliation-test-package.json
cd ..
echo "Waiting for the DataSQRL API ..."; until curl -sf -o /dev/null http://127.0.0.1:8833/v1/graphiql/; do sleep 3; done; sleep 10
python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
.venv/bin/python verify.py
.venv/bin/python -m uvicorn app.server:app --host 127.0.0.1 --port 8832
