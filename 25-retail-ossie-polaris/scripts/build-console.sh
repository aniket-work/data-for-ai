#!/usr/bin/env bash
# Build the official Apache Polaris Console image locally.
# The image is not published on Docker Hub; this clones apache/polaris-tools and builds it.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORKDIR="${CONSOLE_SRC:-$ROOT/.runtime/polaris-tools}"
IMAGE="${CONSOLE_IMAGE:-apache/polaris-console:local}"
if docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Image $IMAGE already present."
  exit 0
fi
mkdir -p "$(dirname "$WORKDIR")"
if [ ! -d "$WORKDIR/.git" ]; then
  git clone --depth 1 --filter=blob:none --sparse https://github.com/apache/polaris-tools.git "$WORKDIR"
  git -C "$WORKDIR" sparse-checkout set console
fi
echo "Building $IMAGE from $WORKDIR/console ..."
docker build -f "$WORKDIR/console/docker/Dockerfile" -t "$IMAGE" "$WORKDIR/console"
echo "Built $IMAGE"
