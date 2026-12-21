#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON_BIN:-python3}"
"$PY" scripts/01_seed_lakehouse.py
"$PY" scripts/02_benchmark_two_copy_etl.py
"$PY" scripts/03_benchmark_ltap_unified.py
"$PY" scripts/04_generate_report.py
echo "All 4 steps complete. Launch console with: $PY -m mariner.dashboard"
