#!/usr/bin/env bash
# Start Apache Polaris 1.9.1, the official Polaris Console, and the Lesson 25 explorer.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
COMPOSE=(docker compose -f docker-compose.yml)

usage() {
  cat <<'USAGE'
Usage: ./run-local.sh [command]

  (default)       Start the stack, wait, create the catalog and Iceberg tables
  --register      Also register the OSSIE semantic model in Polaris
  --check         Run the add / list / update / delete / re-add check
  --down          Stop the stack
  --no-open       Do not print or open browser URLs
  --help          Show this help

Local demo credentials (not for production): client id demo, client secret local-demo
USAGE
}

OPEN_BROWSER=1
DO_REGISTER=0
DO_CHECK=0
DO_DOWN=0
for arg in "$@"; do
  case "$arg" in
    --register) DO_REGISTER=1 ;;
    --check) DO_CHECK=1 ;;
    --down) DO_DOWN=1 ;;
    --no-open) OPEN_BROWSER=0 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $arg" >&2; usage; exit 1 ;;
  esac
done

if [ "$DO_DOWN" = 1 ]; then
  "${COMPOSE[@]}" down
  exit 0
fi

if ! command -v docker >/dev/null; then
  echo "Docker is required." >&2
  exit 1
fi

if ! docker image inspect apache/polaris-console:local >/dev/null 2>&1; then
  echo "Official Polaris Console image not found. Building it (one-time)..."
  "$ROOT/scripts/build-console.sh"
fi

if ! command -v python3 >/dev/null; then
  echo "Python 3 is required for bootstrap and checks." >&2
  exit 1
fi
python3 -c "import yaml,json" 2>/dev/null || python3 -m pip install --user pyyaml >/dev/null

# Keep a copy of the OSSIE package inside explorer/ so the companion UI can serve it from one volume.
mkdir -p "$ROOT/explorer/ossie"
cp -a "$ROOT/ossie/." "$ROOT/explorer/ossie/"

echo "Starting Apache Polaris 1.9.1, RustFS, the official Console, and the Lesson 25 explorer..."
"${COMPOSE[@]}" up -d

echo "Waiting for Polaris and creating the ashgrove catalog, retail namespace and Iceberg tables..."
python3 "$ROOT/scripts/bootstrap.py"

if [ "$DO_REGISTER" = 1 ]; then
  python3 "$ROOT/scripts/register_model.py" --replace
fi

if [ "$DO_CHECK" = 1 ]; then
  python3 "$ROOT/scripts/check_crud.py"
fi

echo
echo "Ready."
echo "  Official Polaris Console:              http://localhost:8080"
echo "  Lesson 25 Semantic Model Explorer:     http://localhost:8280"
echo "  Polaris API:                           http://localhost:8181"
echo "  Health:                                http://localhost:8182/q/health"
echo "  Local demo client:                     demo / local-demo"
echo
echo "The Console shows the catalog, the retail namespace and the Iceberg tables."
echo "The Explorer is the lesson companion UI for add / select / update / delete"
echo "of the Apache OSSIE semantic model, with the ontology shown beside it."
if [ "$OPEN_BROWSER" = 1 ]; then
  if command -v xdg-open >/dev/null; then
    xdg-open http://localhost:8080 >/dev/null 2>&1 || true
    xdg-open http://localhost:8280 >/dev/null 2>&1 || true
  fi
fi
