#!/usr/bin/env bash
# GraphRAG vs traditional (vector) RAG, locally, on one fictional e-bike maker's documents.
# Saiku serves the Apache OSSIE semantic model + ontology; the ontology types the knowledge graph.
#
#   ./run-local.sh              data, Saiku, the vector index and the checks (no LLM needed)
#   ./run-local.sh --graph      build the knowledge graph + community reports (needs a local LLM)
#   ./run-local.sh --ask        ask all six questions to both pipelines, then print the scorecard
#   ./run-local.sh --down       stop Saiku
#
# Local LLM: any OpenAI-compatible server, default http://127.0.0.1:8094/v1 (override LLM_BASE_URL).
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_UC"

MODE=build
SAIKU_URL="http://127.0.0.1:18084/ui/"
for a in "$@"; do
  case "$a" in
    --graph) MODE=graph ;;
    --ask) MODE=ask ;;
    --down) MODE=down ;;
    -h|--help) sed -n 2,10p "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

export SAIKU_UID="${SAIKU_UID:-$(id -u)}" SAIKU_GID="${SAIKU_GID:-$(id -g)}"
COMPOSE=(docker compose -f "$ROOT_UC/saiku/docker-compose.yml")
VENV="$ROOT_UC/.runtime/venv"; PY="$VENV/bin/python"
PW_FILE="$ROOT_UC/.runtime/saiku_admin_password"

if [ "$MODE" = down ]; then
  SAIKU_ADMIN_PASSWORD="${SAIKU_ADMIN_PASSWORD:-unused-for-down}" "${COMPOSE[@]}" down --remove-orphans
  exit 0
fi

# Local demo password: SAIKU_ADMIN_PASSWORD or generated once into .runtime/, never printed.
mkdir -p "$ROOT_UC/.runtime"
if [ -z "${SAIKU_ADMIN_PASSWORD:-}" ]; then
  if [ ! -s "$PW_FILE" ]; then
    ( umask 077; head -c 48 /dev/urandom | base64 | LC_ALL=C tr -dc 'A-Za-z0-9' | cut -c1-20 >"$PW_FILE" )
  fi
  SAIKU_ADMIN_PASSWORD="$(cat "$PW_FILE")"
fi
export SAIKU_ADMIN_PASSWORD

if [ ! -x "$PY" ]; then
  pybin=""; for c in python3.13 python3.12 python3.11 python3; do have "$c" && { pybin="$c"; break; }; done
  [ -n "$pybin" ] || die "need python 3.11 or later"
  say "[deps] creating .runtime/venv"
  "$pybin" -m venv "$VENV"; "$VENV/bin/pip" install -q -U pip; "$VENV/bin/pip" install -q -r requirements.txt
fi

llm_up() { curl -sf -o /dev/null "${LLM_BASE_URL:-http://127.0.0.1:8094/v1}/models" || die "no local LLM at ${LLM_BASE_URL:-http://127.0.0.1:8094/v1} (see README)"; }

case "$MODE" in
  graph)
    llm_up; exec "$PY" -u graphrag/index_graph.py ;;
  ask)
    llm_up
    for q in q1 q2 q3 q4 q5 q6; do "$PY" graphrag/ask.py "$q"; done
    exec "$PY" graphrag/scorecard.py ;;
esac

say "== [1/4] documents and claims data (seeded, fictional Halden Cycleworks) =="
"$PY" scripts/generate_data.py
say "ok  $(ls docs/*.md | wc -l | tr -d ' ') documents in docs/"
say "== [2/4] Saiku: Apache OSSIE semantic model + ontology =="
have docker || die "docker is required for Saiku"
"$PY" scripts/build_serving_views.py
bash scripts/stage_saiku_home.sh
"$PY" scripts/bind_ossie_for_saiku.py | tail -1
"${COMPOSE[@]}" up -d --force-recreate --quiet-pull 2>&1 | grep -v -e '^ *Container' -e '^ *Network' || true
for i in $(seq 1 90); do curl -sf -o /dev/null "$SAIKU_URL" && break; sleep 2; done
curl -sf -o /dev/null "$SAIKU_URL" || die "Saiku did not start (docker compose -f saiku/docker-compose.yml logs)"
say "== [3/4] vector index (chunks + embeddings, no LLM) =="
"$PY" graphrag/index_vector.py
say "== [4/4] checks =="
for i in $(seq 1 30); do "$PY" scripts/claims_check.py >/dev/null 2>&1 && break; sleep 3; done
"$PY" scripts/claims_check.py | tail -1
"$PY" scripts/ask_ontology.py --no-llm | tail -2
say ""
say "ok  Saiku UI: $SAIKU_URL  (local sign-in details: see README)"
say "next: ./run-local.sh --graph, then ./run-local.sh --ask"
