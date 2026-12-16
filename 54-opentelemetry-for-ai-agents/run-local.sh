#!/usr/bin/env bash
# The OpenTelemetry revolution for AI agents, hands-on (fictional Thistlegate Renovations, fully local).
#
#   ./run-local.sh --up             OpenTelemetry Collector + Jaeger (Docker), Phoenix, and the back-office tools API
#   ./run-local.sh --agents before  start the three agents, first version   (--agents after: the version after reading the traces)
#   ./run-local.sh --suite before   send the 12 quote requests (root span in the 'web' service; the label must match the agents)
#   ./run-local.sh --analyze        critical path, tokens and cost per agent, before vs after (reads the collector's file export)
#   ./run-local.sh --down           stop everything this script started
#
# Local LLM: any OpenAI-compatible server, default http://127.0.0.1:8954/v1 (override LLM_URL), e.g.
#   llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8954 -c 24576 -np 4 --jinja --alias qwen3-4b
# Jaeger UI http://127.0.0.1:16654   Phoenix UI http://127.0.0.1:16054   Collector OTLP http://127.0.0.1:14554
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_UC"
MODE="${1:---help}"
VENV="$ROOT_UC/.runtime/venv"; PY="$VENV/bin/python"
RUN="$ROOT_UC/.runtime"; mkdir -p "$RUN" traces/collector runs
DOCKER="docker"; docker info >/dev/null 2>&1 || DOCKER="sudo docker"
ensure_venv() { [ -x "$PY" ] || { python3 -m venv "$VENV"; "$VENV/bin/pip" install -q -r requirements.txt; }; }
stop_agents() { for p in concierge estimator scheduler; do [ -f "$RUN/$p.pid" ] && kill "$(cat "$RUN/$p.pid")" 2>/dev/null || true; rm -f "$RUN/$p.pid"; done; }

case "$MODE" in
  --up)
    ensure_venv; chmod 777 traces/collector
    (cd collector && $DOCKER compose up -d)
    PHOENIX_PORT=16054 PHOENIX_GRPC_PORT=14054 PHOENIX_HOST=127.0.0.1 PHOENIX_WORKING_DIR="$RUN/phoenix" \
      nohup "$VENV/bin/phoenix" serve > "$RUN/phoenix.log" 2>&1 & echo $! > "$RUN/phoenix.pid"
    nohup "$PY" thistle/backend.py > "$RUN/backend.log" 2>&1 & echo $! > "$RUN/backend.pid"
    echo "Jaeger http://127.0.0.1:16654   Phoenix http://127.0.0.1:16054" ;;
  --agents)
    stop_agents; sleep 1
    for p in concierge estimator scheduler; do
      THISTLE_VARIANT="${2:-before}" OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT="${CAPTURE:-true}" \
        nohup "$PY" thistle/agents.py "$p" > "$RUN/$p.log" 2>&1 & echo $! > "$RUN/$p.pid"
    done
    echo "agents started (${2:-before})" ;;
  --suite)
    THISTLE_VARIANT="${2:-before}" "$PY" scripts/run_suite.py ;;
  --analyze)
    "$PY" scripts/critical_path.py; "$PY" scripts/tokens.py; "$PY" scripts/compare.py ;;
  --down)
    stop_agents
    for p in backend phoenix; do [ -f "$RUN/$p.pid" ] && kill "$(cat "$RUN/$p.pid")" 2>/dev/null || true; rm -f "$RUN/$p.pid"; done
    (cd collector && $DOCKER compose down --remove-orphans) || true ;;
  *) sed -n 2,13p "$0" ;;
esac
