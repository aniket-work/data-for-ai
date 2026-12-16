#!/usr/bin/env bash
# Why your AI agent fails silently: AI agent observability, hands-on (fictional Copperwick Ferries, fully local).
#
#   ./run-local.sh --up        start self-hosted Langfuse (Docker), Arize Phoenix and the booking API
#   ./run-local.sh --suite     run the 18 support requests through Deckhand, traced to file + Phoenix + Langfuse
#   ./run-local.sh --score     logs vs traces vs ground truth scorecard
#   ./run-local.sh --fixed     rerun the suite with the three fixes on (DECKHAND_FIXES=1) and score it
#   ./run-local.sh --down      stop everything this script started
#
# Local LLM: any OpenAI-compatible server, default http://127.0.0.1:8901/v1 (override LLM_URL), e.g.
#   llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --port 8901 -c 12288 --jinja --alias qwen3-4b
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
    ensure_env; ensure_venv
    "${COMPOSE[@]}" up -d
    PHOENIX_PORT=16150 PHOENIX_GRPC_PORT=14150 PHOENIX_HOST=127.0.0.1 PHOENIX_WORKING_DIR="$RUN/phoenix" \
      nohup "$VENV/bin/phoenix" serve > "$RUN/phoenix.log" 2>&1 & echo $! > "$RUN/phoenix.pid"
    nohup "$PY" deckhand/booking_api.py > "$RUN/booking_api.log" 2>&1 & echo $! > "$RUN/booking_api.pid"
    echo "Langfuse  http://127.0.0.1:13150  (first start takes a minute)"
    echo "Phoenix   http://127.0.0.1:16150"
    echo "Bookings  http://127.0.0.1:18750/health" ;;
  --suite)
    load_env; OBS_SINKS="${OBS_SINKS:-file,phoenix,langfuse}" "$PY" scripts/run_suite.py ;;
  --score)
    "$PY" scripts/detect.py && "$PY" scripts/scorecard.py ;;
  --fixed)
    load_env; DECKHAND_FIXES=1 PHOENIX_PROJECT=copperwick-deckhand-fixed OBS_SINKS="${OBS_SINKS:-file,phoenix,langfuse}" "$PY" scripts/run_suite.py
    "$PY" scripts/detect.py --fixed && "$PY" scripts/scorecard.py --fixed ;;
  --down)
    for p in phoenix booking_api; do [ -f "$RUN/$p.pid" ] && kill "$(cat "$RUN/$p.pid")" 2>/dev/null || true; rm -f "$RUN/$p.pid"; done
    [ -f .env ] && "${COMPOSE[@]}" down --remove-orphans || true ;;
  *) sed -n 2,12p "$0" ;;
esac
