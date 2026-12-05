#!/usr/bin/env bash
# Stage saiku/home: OSSIE datasource, DuckDB JDBC driver and DuckDB extensions.
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="$ROOT_UC/saiku/home"
DS_DIR="$HOME_DIR/repository/data/unknown/datasources"
PLUGINS_DIR="$HOME_DIR/plugins"
CACHE_DIR="$ROOT_UC/.runtime"
# Keep in lockstep with the Python duckdb package (requirements.txt).
DUCKDB_VERSION="${DUCKDB_VERSION:-2.0.1}"
DUCKDB_JDBC_JAR="duckdb_jdbc-${DUCKDB_VERSION}.0.jar"
DUCKDB_JDBC_URL="https://repo1.maven.org/maven2/org/duckdb/duckdb_jdbc/${DUCKDB_VERSION}.0/${DUCKDB_JDBC_JAR}"
EXT_DIR="$CACHE_DIR/duckdb_extensions/v${DUCKDB_VERSION}/linux_amd64"

mkdir -p "$DS_DIR" "$PLUGINS_DIR" "$CACHE_DIR" "$EXT_DIR"
cp -f "$ROOT_UC/saiku/datasources/northvane-quality-ossie.sds" "$DS_DIR/"
echo "ok  staged datasource northvane-quality-ossie.sds"

if [ ! -f "$CACHE_DIR/$DUCKDB_JDBC_JAR" ]; then
  echo "  fetching DuckDB JDBC $DUCKDB_VERSION ..."
  curl -fsSL -o "$CACHE_DIR/$DUCKDB_JDBC_JAR.partial" "$DUCKDB_JDBC_URL"
  mv "$CACHE_DIR/$DUCKDB_JDBC_JAR.partial" "$CACHE_DIR/$DUCKDB_JDBC_JAR"
fi
cp -f "$CACHE_DIR/$DUCKDB_JDBC_JAR" "$PLUGINS_DIR/duckdb_jdbc.jar"
echo "ok  staged DuckDB JDBC driver ($DUCKDB_VERSION)"

# Iceberg + Delta readers for DuckDB (Saiku's DuckDB and the Python scripts share them).
for ext in avro httpfs iceberg delta; do
  if [ ! -f "$EXT_DIR/$ext.duckdb_extension" ]; then
    curl -fsSL "https://extensions.duckdb.org/v${DUCKDB_VERSION}/linux_amd64/$ext.duckdb_extension.gz" | gunzip > "$EXT_DIR/$ext.duckdb_extension.partial"
    mv "$EXT_DIR/$ext.duckdb_extension.partial" "$EXT_DIR/$ext.duckdb_extension"
  fi
done
echo "ok  DuckDB extensions: avro httpfs iceberg delta"
