#!/usr/bin/env bash
# Taxonomy vs ontology vs knowledge graph, hands-on: fictional Larchmere Outfitters, fully local.
#
#   ./run-local.sh            build the knowledge graph, answer the 12 questions with plain queries,
#                             build the serving table and start Saiku with the Apache OSSIE package
#   ./run-local.sh --ask      ask a local LLM the 12 questions at four context levels (3 runs each)
#   ./run-local.sh --score    print the scorecard from checks/runs/
#   ./run-local.sh --down     stop Saiku
#
# Local LLM: any OpenAI-compatible server, default http://127.0.0.1:8891/v1 (override LLM_BASE_URL).
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_UC"

MODE=build
SAIKU_URL="http://127.0.0.1:18149/ui/"
for a in "$@"; do
  case "$a" in
    --ask) MODE=ask ;;
    --score) MODE=score ;;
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
docker compose version >/dev/null 2>&1 || COMPOSE=(docker-compose -f "$ROOT_UC/saiku/docker-compose.yml")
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

llm_up() { curl -sf -o /dev/null "${LLM_BASE_URL:-http://127.0.0.1:8891/v1}/models" || die "no local LLM at ${LLM_BASE_URL:-http://127.0.0.1:8891/v1} (see README)"; }

case "$MODE" in
  ask) llm_up; "$PY" scripts/ask_llm.py; exec "$PY" scripts/scorecard.py ;;
  score) exec "$PY" scripts/scorecard.py ;;
esac

say "== [1/4] knowledge graph (seeded, fictional Larchmere Outfitters) =="
"$PY" scripts/generate_kg.py
say "== [2/4] plain queries per level vs hand-written gold =="
"$PY" scripts/graph_answers.py | tail -4
say "== [3/4] serving table + Saiku with the Apache OSSIE package (semantic model + ontology) =="
"$PY" scripts/build_serving.py
have docker || die "docker is required for Saiku"
bash scripts/stage_saiku_home.sh
"$PY" scripts/bind_ossie_for_saiku.py | tail -1
"${COMPOSE[@]}" up -d --force-recreate --quiet-pull 2>&1 | grep -v -e '^ *Container' -e '^ *Network' || true
for i in $(seq 1 90); do curl -sf -o /dev/null "$SAIKU_URL" && break; sleep 2; done
curl -sf -o /dev/null "$SAIKU_URL" || die "Saiku did not start (docker compose -f saiku/docker-compose.yml logs)"
say "== [4/4] checks =="
for i in $(seq 1 30); do "$PY" scripts/metrics_check.py >/dev/null 2>&1 && break; sleep 3; done
"$PY" scripts/metrics_check.py | tail -1
say ""
say "ok  Saiku UI: $SAIKU_URL  (local sign-in details: see README)"
say "next: ./run-local.sh --ask   (needs a local LLM)"
