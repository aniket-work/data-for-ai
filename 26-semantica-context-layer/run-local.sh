#!/usr/bin/env bash
# Build the context graph if needed, then launch the official Semantica Explorer.
# Localhost only. No API keys. For a trusted local session we opt into anonymous
# access so the dashboard can call its own API (the default is fail-closed).
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt

if [[ ! -f data/context_graph.json ]]; then
  python build_graph.py
fi

export SEMANTICA_ALLOW_ANONYMOUS=true
PORT="${PORT:-8765}"
echo "Explorer: http://127.0.0.1:${PORT}"
echo "This process is bound to 127.0.0.1 and is unauthenticated. Keep it local."
exec semantica-explorer --graph data/context_graph.json --host 127.0.0.1 --port "$PORT" --no-browser
