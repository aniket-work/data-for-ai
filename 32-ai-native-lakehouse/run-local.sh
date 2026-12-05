#!/usr/bin/env bash
# The AI lakehouse, locally: Iceberg + Delta tables -> DuckDB -> Saiku (Apache OSSIE metrics + ontology)
# + LanceDB document vectors -> a local LLM agent.
#
#   ./run-local.sh              build the lakehouse, start Saiku, run the checks
#   ./run-local.sh --agent      also ask the agent (needs a local LLM, see README)
#   ./run-local.sh --down       stop Saiku
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_UC"

ASK_AGENT=0; DO_DOWN=0
SAIKU_URL="http://127.0.0.1:18080/ui/"
for a in "$@"; do
  case "$a" in
    --agent) ASK_AGENT=1 ;;
    --down) DO_DOWN=1 ;;
    -h|--help) sed -n 2,8p "$0"; exit 0 ;;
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

if [ "$DO_DOWN" = 1 ]; then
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

say "== [1/6] source data (seeded, fictional Northvane Appliances) =="
"$PY" scripts/generate_data.py
say "== [2/6] Apache Iceberg tables (PyIceberg, SQL catalog) =="
"$PY" scripts/build_lakehouse.py
say "== [3/6] Delta Lake table (telemetry micro-batches) =="
"$PY" scripts/stream_telemetry.py
say "== [4/6] DuckDB extensions + views over Iceberg and Delta =="
bash scripts/stage_saiku_home.sh
"$PY" scripts/build_serving_views.py
say "== [5/6] document vectors (LanceDB) =="
"$PY" scripts/index_documents.py
say "== [6/6] Saiku: Apache OSSIE semantic model + ontology =="
have docker || die "docker is required for Saiku"
"$PY" scripts/bind_ossie_for_saiku.py
"${COMPOSE[@]}" up -d --force-recreate --quiet-pull 2>&1 | grep -v -e '^ *Container' -e '^ *Network' || true
for i in $(seq 1 90); do curl -sf -o /dev/null "$SAIKU_URL" && break; sleep 2; done
curl -sf -o /dev/null "$SAIKU_URL" || die "Saiku did not start (docker compose -f saiku/docker-compose.yml logs)"
"$PY" scripts/check_metrics.py
"$PY" scripts/ask_ontology.py --no-llm
if [ "$ASK_AGENT" = 1 ]; then
  "$PY" agent/agent.py --mode warehouse
  "$PY" agent/agent.py --mode lakehouse
fi
say ""
say "ok  Saiku UI: $SAIKU_URL  (user admin, password in .runtime/saiku_admin_password)"
