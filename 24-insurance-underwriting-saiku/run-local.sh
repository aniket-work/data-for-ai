#!/usr/bin/env bash
# P&C underwriting KPIs: Apache OSSIE (semantic model + ontology) -> Saiku (UI + Calcite) -> DuckDB.
#
# Usage (from this folder):
#   ./run-local.sh                 # DuckDB + bind OSSIE + Saiku UI + KPI and ontology checks
#   ./run-local.sh --smoke-only    # DuckDB + Saiku KPI re-check only
#   ./run-local.sh --saiku-only    # restart Saiku against the existing DuckDB + bound OSSIE
#   ./run-local.sh --down          # stop Saiku
#   ./run-local.sh --no-open       # do not open the browser
set -euo pipefail

ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_UC"

SMOKE_ONLY=0
SAIKU_ONLY=0
DO_DOWN=0
OPEN_BROWSER=1
ASK_ONTOLOGY_ONLY=0
DO_LLM=1
SAIKU_URL="http://127.0.0.1:18080/ui/"

usage() {
  cat <<'USAGE'
P&C underwriting on Saiku (Apache OSSIE semantic model + ontology -> Calcite -> DuckDB).

  ./run-local.sh
  ./run-local.sh --saiku-only
  ./run-local.sh --smoke-only
  ./run-local.sh --down
  ./run-local.sh --no-open
  ./run-local.sh --ask-ontology   # REST + MCP ontology check, then a local LLM question
  ./run-local.sh --no-llm         # skip the local LLM question
  ./run-local.sh -h | --help

UI:         http://127.0.0.1:18080/ui/   (sign-in: see README)
Metrics:    http://127.0.0.1:18080/rest/saiku/api/ai/ossie/query
Ontology:   GET /rest/saiku/api/ai/ossie/ontology/Insurance%20Underwriting/insurance_underwriting
MCP:        POST /rest/saiku/api/mcp  (describe_ossie_ontology)
KPIs:       checks/saiku_results.json (and DuckDB via smoke_duckdb_kpis.py)
Ontology:   checks/ontology_api.json, checks/ontology_answer.md
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --smoke-only) SMOKE_ONLY=1; shift ;;
    --saiku-only) SAIKU_ONLY=1; shift ;;
    --no-open) OPEN_BROWSER=0; shift ;;
    --ask-ontology) ASK_ONTOLOGY_ONLY=1; shift ;;
    --no-llm) DO_LLM=0; shift ;;
    --down) DO_DOWN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

# Saiku runs as your user, so it can write saiku/home on Linux bind mounts too.
export SAIKU_UID="${SAIKU_UID:-$(id -u)}" SAIKU_GID="${SAIKU_GID:-$(id -g)}"
COMPOSE=(docker compose -f "$ROOT_UC/saiku/docker-compose.yml")
VENV="$ROOT_UC/.runtime/venv"
PY="$VENV/bin/python"
PW_FILE="$ROOT_UC/.runtime/saiku_admin_password"

ensure_password() {
  # Local demo password: taken from SAIKU_ADMIN_PASSWORD or generated once, never printed.
  mkdir -p "$ROOT_UC/.runtime"
  if [ -n "${SAIKU_ADMIN_PASSWORD:-}" ]; then
    :
  elif [ -s "$PW_FILE" ]; then
    SAIKU_ADMIN_PASSWORD="$(cat "$PW_FILE")"
  else
    SAIKU_ADMIN_PASSWORD="$(head -c 48 /dev/urandom | base64 | LC_ALL=C tr -dc 'A-Za-z0-9' | cut -c1-20)"
    ( umask 077; printf '%s' "$SAIKU_ADMIN_PASSWORD" >"$PW_FILE" )
    say "  created local Saiku sign-in details in .runtime/ (see README)"
  fi
  export SAIKU_ADMIN_PASSWORD
}

ensure_python() {
  if [ -x "$PY" ]; then
    return 0
  fi
  local pybin=""
  for c in python3.13 python3.12 python3.11 python3; do
    if have "$c"; then pybin="$c"; break; fi
  done
  [ -n "$pybin" ] || die "need python3.11 or later"
  say "[deps] creating .runtime/venv with $pybin"
  mkdir -p "$ROOT_UC/.runtime"
  "$pybin" -m venv "$VENV"
  "$VENV/bin/pip" install -q -U pip
  "$VENV/bin/pip" install -q -r "$ROOT_UC/requirements.txt"
}

open_url() {
  [ "$OPEN_BROWSER" = 1 ] || return 0
  if have open; then open "$1" >/dev/null 2>&1 || true
  elif have xdg-open; then xdg-open "$1" >/dev/null 2>&1 || true
  fi
}

wait_saiku() {
  say "  waiting for Saiku at $SAIKU_URL ..."
  local i
  for i in $(seq 1 90); do
    if curl -sf -o /dev/null "$SAIKU_URL"; then
      say "  saiku: ready"
      return 0
    fi
    sleep 2
  done
  die "Saiku did not become ready on $SAIKU_URL (check: docker compose -f saiku/docker-compose.yml logs)"
}

start_saiku() {
  have docker || die "docker is required for the Saiku UI"
  [ -f "$ROOT_UC/insurance.duckdb" ] || die "missing insurance.duckdb (run without --saiku-only first)"
  [ -f "$ROOT_UC/saiku/ossie-bound/semantic_model.yaml" ] || die "missing saiku/ossie-bound/semantic_model.yaml"
  ensure_password
  bash "$ROOT_UC/scripts/stage_saiku_home.sh"
  say "  starting Saiku (docker compose) ..."
  # Recreate so Saiku always mounts the freshly loaded insurance.duckdb.
  "${COMPOSE[@]}" up -d --force-recreate --quiet-pull 2>&1 | grep -v -e '^ *Container' -e '^ *Network' || true
  wait_saiku
}

if [ "$DO_DOWN" = 1 ]; then
  say "== stopping Saiku =="
  SAIKU_ADMIN_PASSWORD="${SAIKU_ADMIN_PASSWORD:-unused-for-down}" "${COMPOSE[@]}" down --remove-orphans
  say "ok  stopped"
  exit 0
fi

if [ "$SMOKE_ONLY" = 1 ]; then
  ensure_python
  "$PY" "$ROOT_UC/scripts/smoke_duckdb_kpis.py"
  "$PY" "$ROOT_UC/scripts/smoke_saiku_kpis.py"
  exit 0
fi

if [ "$ASK_ONTOLOGY_ONLY" = 1 ]; then
  ensure_python
  ensure_password
  start_saiku
  if [ "$DO_LLM" = 1 ]; then
    "$PY" "$ROOT_UC/scripts/ask_ontology.py"
  else
    "$PY" "$ROOT_UC/scripts/ask_ontology.py" --no-llm
  fi
  exit $?
fi

if [ "$SAIKU_ONLY" = 1 ]; then
  ensure_python
  start_saiku
  "$PY" "$ROOT_UC/scripts/smoke_saiku_kpis.py"
  if [ "$DO_LLM" = 1 ]; then
    "$PY" "$ROOT_UC/scripts/ask_ontology.py"
  else
    "$PY" "$ROOT_UC/scripts/ask_ontology.py" --no-llm
  fi
  say ""
  say "ok  Saiku UI: $SAIKU_URL  (sign-in: see README)"
  open_url "$SAIKU_URL"
  exit 0
fi

ensure_python
[ -f "$ROOT_UC/ossie/semantic_model.yaml" ] || die "missing ossie/semantic_model.yaml"
say "== [1/5] Apache OSSIE package: ossie/ (semantic_model, ontology, mapping) =="

say "== [2/5] load DuckDB =="
"$PY" "$ROOT_UC/scripts/load_duckdb.py"
"$PY" "$ROOT_UC/scripts/smoke_duckdb_kpis.py"

say "== [3/5] bind OSSIE sources + ontology -> DuckDB views (Saiku) =="
"$PY" "$ROOT_UC/scripts/bind_ossie_for_saiku.py"

say "== [4/5] Saiku UI (semantic model) =="
start_saiku
say "  Saiku OSSIE KPI check ..."
"$PY" "$ROOT_UC/scripts/smoke_saiku_kpis.py"

say "== [5/5] Ontology via Saiku AI API + MCP =="
if [ "$DO_LLM" = 1 ]; then
  "$PY" "$ROOT_UC/scripts/ask_ontology.py"
else
  "$PY" "$ROOT_UC/scripts/ask_ontology.py" --no-llm
fi

say ""
say "ok  ready"
say "  UI:     $SAIKU_URL  (sign-in: see README)"
say "  KPIs:   checks/saiku_results.json"
  say "  Onto:   checks/ontology_api.json"
open_url "$SAIKU_URL"
