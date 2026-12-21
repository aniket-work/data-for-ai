#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose up -d --wait
python3 scripts/01_run_prod_agent.py
python3 scripts/02_sync_to_lakehouse.py
python3 scripts/03_cow_branch_debug.py
python3 scripts/04_generate_report.py
