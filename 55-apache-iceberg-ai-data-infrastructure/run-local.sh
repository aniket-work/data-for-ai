#!/usr/bin/env bash
# Starts the Iceberg REST catalog (SQLite-backed) and Trino. Both containers use host networking
# and read the SAME lakehouse folder, mounted at /lakehouse.
#   REST catalog: http://127.0.0.1:18551     Trino: http://127.0.0.1:18552
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LAKE="${LAKE:-/lakehouse}"
REAL="$(readlink -f "$LAKE")"
mkdir -p "$REAL/warehouse"
docker rm -f l55-iceberg-rest l55-trino >/dev/null 2>&1 || true
docker run -d --name l55-iceberg-rest --network host --user "$(id -u):$(id -g)" \
  -v "$REAL":/lakehouse \
  -e CATALOG_REST_PORT=18551 \
  -e CATALOG_WAREHOUSE=file:///lakehouse/warehouse \
  -e CATALOG_URI=jdbc:sqlite:file:/lakehouse/catalog.db \
  -e CATALOG_JDBC_USER=lake -e CATALOG_JDBC_PASSWORD=lake \
  apache/iceberg-rest-fixture:latest >/dev/null
docker run -d --name l55-trino --network host \
  -v "$REAL":/lakehouse \
  -v "$HERE/trino/config.properties":/etc/trino/config.properties:ro \
  -v "$HERE/trino/jvm.config":/etc/trino/jvm.config:ro \
  -v "$HERE/trino/catalog/lake.properties":/etc/trino/catalog/lake.properties:ro \
  trinodb/trino:latest >/dev/null
for i in $(seq 1 60); do
  sleep 2
  docker logs l55-trino 2>&1 | grep -q 'SERVER STARTED' && break
done
echo "REST catalog: http://127.0.0.1:18551   Trino: http://127.0.0.1:18552"
