#!/usr/bin/env bash
# Agentic DataOps, locally: a Dagster pipeline with data contract checks -> published Parquet
# -> Saiku (Apache OSSIE semantic model + ontology, MCP) -> a local LLM agent that diagnoses,
# tests a fix in a sandbox, waits for a human approval, repairs and validates.
#
#   ./run-local.sh              build November (30 daily runs), start Saiku, run the checks
#   ./run-local.sh --incident   the vendor ships export v3 on Dec 1 and the run fails
#   ./run-local.sh --agent      let the agent handle the latest failed run (needs a local LLM)
#   ./run-local.sh --ui         open the Dagster UI on http://127.0.0.1:3033
#   ./run-local.sh --down       stop Saiku
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_UC"

MODE=build
SAIKU_URL="http://127.0.0.1:18083/ui/"
for a in "$@"; do
  case "$a" in
    --incident) MODE=incident ;;
    --agent) MODE=agent ;;
    --ui) MODE=ui ;;
    --down) MODE=down ;;
    -h|--help) sed -n 2,11p "$0"; exit 0 ;;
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
export DAGSTER_HOME="$ROOT_UC/.runtime/dagster_home"

if [ "$MODE" = down ]; then
  SAIKU_ADMIN_PASSWORD="${SAIKU_ADMIN_PASSWORD:-unused-for-down}" "${COMPOSE[@]}" down --remove-orphans
  exit 0
fi

# Local demo password: SAIKU_ADMIN_PASSWORD or generated once into .runtime/, never printed.
mkdir -p "$ROOT_UC/.runtime" "$DAGSTER_HOME"
if [ -z "${SAIKU_ADMIN_PASSWORD:-}" ]; then
  if [ ! -s "$PW_FILE" ]; then
    ( umask 077; head -c 48 /dev/urandom | base64 | LC_ALL=C tr -dc 'A-Za-z0-9' | cut -c1-20 >"$PW_FILE" )
  fi
  SAIKU_ADMIN_PASSWORD="$(cat "$PW_FILE")"
fi
export SAIKU_ADMIN_PASSWORD
[ -f "$DAGSTER_HOME/dagster.yaml" ] || printf 'telemetry:\n  enabled: false\n' >"$DAGSTER_HOME/dagster.yaml"

if [ ! -x "$PY" ]; then
  pybin=""; for c in python3.13 python3.12 python3.11 python3; do have "$c" && { pybin="$c"; break; }; done
  [ -n "$pybin" ] || die "need python 3.11 or later"
  say "[deps] creating .runtime/venv"
  "$pybin" -m venv "$VENV"; "$VENV/bin/pip" install -q -U pip; "$VENV/bin/pip" install -q -r requirements.txt
fi

case "$MODE" in
  incident)
    "$PY" scripts/simulate_vendor_upgrade.py
    "$PY" scripts/run_pipeline.py --date 2026-12-01 || say "(expected: the run failed and nothing was published)"
    exit 0 ;;
  agent)
    exec "$PY" agent/agent.py ;;
  ui)
    say "Dagster UI on http://127.0.0.1:3033  (Ctrl+C to stop)"
    exec "$VENV/bin/dagster-webserver" -m pipeline.definitions -h 127.0.0.1 -p 3033 ;;
esac

say "== [1/5] source data (seeded, fictional Lumenford Transit) =="
"$PY" scripts/generate_data.py
say "== [2/5] data contract =="
cp -f contracts/fare_taps.base.yaml contracts/fare_taps.yaml
rm -rf warehouse serving "$DAGSTER_HOME"/{history,storage,schedules} checks/agent_runs checks/approvals.jsonl
say "ok  contracts/fare_taps.yaml (fare_cents: integer, US cents; changes need human approval)"
say "== [3/5] Dagster: 30 daily runs, every check blocking =="
"$PY" scripts/run_pipeline.py --backfill 2026-11-01 2026-11-30 --quiet
say "== [4/5] Saiku: Apache OSSIE semantic model + ontology over the published files =="
have docker || die "docker is required for Saiku"
"$PY" scripts/build_serving_views.py
bash scripts/stage_saiku_home.sh
"$PY" scripts/bind_ossie_for_saiku.py | tail -1
"${COMPOSE[@]}" up -d --force-recreate --quiet-pull 2>&1 | grep -v -e '^ *Container' -e '^ *Network' || true
for i in $(seq 1 90); do curl -sf -o /dev/null "$SAIKU_URL" && break; sleep 2; done
curl -sf -o /dev/null "$SAIKU_URL" || die "Saiku did not start (docker compose -f saiku/docker-compose.yml logs)"
say "== [5/5] checks =="
for i in $(seq 1 30); do "$PY" scripts/check_metrics.py >/dev/null 2>&1 && break; sleep 3; done
"$PY" scripts/check_metrics.py
"$PY" scripts/ask_ontology.py --no-llm | tail -2
say ""
say "ok  Saiku UI: $SAIKU_URL  (user admin, password in .runtime/saiku_admin_password)"
say "next: ./run-local.sh --incident, then ./run-local.sh --agent"
