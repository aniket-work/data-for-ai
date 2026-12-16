#!/usr/bin/env bash
# baseline suite, then guarded suite (used for the lesson numbers)
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export OBS_SINKS=file,langfuse
.runtime/venv/bin/python scripts/run_suite.py && echo BASELINE_DONE
GUARDS=1 .runtime/venv/bin/python scripts/run_suite.py && echo GUARDED_DONE
