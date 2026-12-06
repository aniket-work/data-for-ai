#!/usr/bin/env bash
# Stage saiku/home: the OSSIE datasource and the DuckDB JDBC driver.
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

mkdir -p "$DS_DIR" "$PLUGINS_DIR" "$CACHE_DIR"
cp -f "$ROOT_UC/saiku/datasources/lumenford-ridership-ossie.sds" "$DS_DIR/"
if [ ! -f "$CACHE_DIR/$DUCKDB_JDBC_JAR" ]; then
  echo "  fetching DuckDB JDBC $DUCKDB_VERSION ..."
  curl -fsSL -o "$CACHE_DIR/$DUCKDB_JDBC_JAR.partial" "$DUCKDB_JDBC_URL"
  mv "$CACHE_DIR/$DUCKDB_JDBC_JAR.partial" "$CACHE_DIR/$DUCKDB_JDBC_JAR"
fi
cp -f "$CACHE_DIR/$DUCKDB_JDBC_JAR" "$PLUGINS_DIR/duckdb_jdbc.jar"
echo "ok  staged Saiku datasource + DuckDB JDBC driver ($DUCKDB_VERSION)"
