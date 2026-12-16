#!/usr/bin/env bash
# How to monitor multi-agent systems in production, hands-on (fictional Brackenridge Broadband, fully local).
#
#   ./run-local.sh --up        start self-hosted Langfuse (Docker) and the line diagnostics service
#   ./run-local.sh --suite     run the 14 support requests through the LangGraph team (no guards), traced to file + Langfuse
#   ./run-local.sh --guarded   run them again with the production guards on (GUARDS=1)
#   ./run-local.sh --monitor   per-agent metrics, loop detection, handoff success, cost per task and alerts, for both runs
#   ./run-local.sh --score     ground truth scorecard, before and after
#   ./run-local.sh --down      stop everything this script started
#
# Local LLM: any OpenAI-compatible server, default http://127.0.0.1:8951/v1 (override LLM_URL), e.g.
#   llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8951 -c 16384 --jinja --alias qwen3-4b
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_UC"
MODE="${1:---help}"
VENV="$ROOT_UC/.runtime/venv"; PY="$VENV/bin/python"
RUN="$ROOT_UC/.runtime"; mkdir -p "$RUN"
COMPOSE=(docker compose --env-file "$ROOT_UC/.env" -f "$ROOT_UC/langfuse/docker-compose.yml")

ensure_env() {
  if [ ! -f .env ]; then
    r() { openssl rand -hex "$1"; }
    sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(r 16)/" -e "s/^CLICKHOUSE_PASSWORD=.*/CLICKHOUSE_PASSWORD=$(r 16)/" \
        -e "s/^MINIO_PASSWORD=.*/MINIO_PASSWORD=$(r 16)/" -e "s/^REDIS_PASSWORD=.*/REDIS_PASSWORD=$(r 16)/" \
        -e "s/^SALT=.*/SALT=$(r 16)/" -e "s/^NEXTAUTH_SECRET=.*/NEXTAUTH_SECRET=$(r 16)/" \
        -e "s/^ENCRYPTION_KEY=.*/ENCRYPTION_KEY=$(r 32)/" -e "s/^LANGFUSE_PUBLIC_KEY=.*/LANGFUSE_PUBLIC_KEY=pk-lf-$(r 12)/" \
        -e "s/^LANGFUSE_SECRET_KEY=.*/LANGFUSE_SECRET_KEY=sk-lf-$(r 12)/" -e "s/^LANGFUSE_INIT_USER_PASSWORD=.*/LANGFUSE_INIT_USER_PASSWORD=$(r 12)/" \
        .env.example > .env
    chmod 600 .env
    echo "wrote .env with random local secrets"
  fi
}
ensure_venv() {
  [ -x "$PY" ] || { python3 -m venv "$VENV"; "$VENV/bin/pip" install -q -r requirements.txt; }
}
load_env() { set -a; . "$ROOT_UC/.env"; set +a; }

case "$MODE" in
  --up)
    ensure_env; ensure_venv; load_env
    "${COMPOSE[@]}" up -d
    OBS_SINKS=file,langfuse TRACE_FILE=traces/spans_diagnostics.jsonl nohup "$PY" frontdesk/diagnostics_api.py > "$RUN/diag.log" 2>&1 &
    echo $! > "$RUN/diag.pid"
    echo "Langfuse     http://127.0.0.1:13251  (first start takes a minute; sign in with LANGFUSE_INIT_USER_EMAIL / _PASSWORD from .env)"
    echo "Diagnostics  http://127.0.0.1:18751/line/BB-1001" ;;
  --suite)
    load_env; OBS_SINKS="file,langfuse" "$PY" scripts/run_suite.py ;;
  --guarded)
    load_env; GUARDS=1 OBS_SINKS="file,langfuse" "$PY" scripts/run_suite.py ;;
  --monitor)
    "$PY" scripts/monitor.py; "$PY" scripts/monitor.py --guarded ;;
  --score)
    "$PY" scripts/scorecard.py; "$PY" scripts/scorecard.py --guarded; "$PY" scripts/scorecard.py --compare ;;
  --down)
    [ -f "$RUN/diag.pid" ] && kill "$(cat "$RUN/diag.pid")" 2>/dev/null || true; rm -f "$RUN/diag.pid"
    [ -f .env ] && "${COMPOSE[@]}" down --remove-orphans || true ;;
  *) sed -n 2,12p "$0" ;;
esac
