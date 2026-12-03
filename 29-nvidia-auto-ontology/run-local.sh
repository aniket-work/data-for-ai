#!/usr/bin/env bash
# Seed the Copperkettle Coffee Co. database. Auto-Ontology itself is started
# from a clone of https://github.com/NVIDIA/auto-ontology (see the README).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
: "${PGHOST:=127.0.0.1}" "${PGPORT:=5433}" "${PGUSER:=postgres}" "${PGDATABASE:=copperkettle}"
psql -v ON_ERROR_STOP=1 -c "SELECT 1" >/dev/null
psql -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE ${PGDATABASE}" 2>/dev/null || true
psql -v ON_ERROR_STOP=1 -f "$HERE/data/schema.sql"
psql -v ON_ERROR_STOP=1 -f "$HERE/data/seed.sql"
psql -v ON_ERROR_STOP=1 -f "$HERE/checks/verify_numbers.sql"
echo "Copperkettle is ready on ${PGHOST}:${PGPORT}/${PGDATABASE}"
