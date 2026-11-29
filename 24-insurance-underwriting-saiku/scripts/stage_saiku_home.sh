#!/usr/bin/env bash
# Stage saiku-home: OSSIE datasource + DuckDB JDBC plugin jar.
set -euo pipefail
ROOT_UC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="$ROOT_UC/saiku/home"
DS_DIR="$HOME_DIR/repository/data/unknown/datasources"
PLUGINS_DIR="$HOME_DIR/plugins"
CACHE_DIR="$ROOT_UC/.runtime"
# Official DuckDB JDBC (Saiku 4.9.1 does not ship this for jdbc:duckdb: file URLs).
# Keep in lockstep with the Python duckdb package used by load_duckdb.py.
DUCKDB_JDBC_VERSION="${DUCKDB_JDBC_VERSION:-2.0.1.0}"
DUCKDB_JDBC_JAR="duckdb_jdbc-${DUCKDB_JDBC_VERSION}.jar"
DUCKDB_JDBC_URL="https://repo1.maven.org/maven2/org/duckdb/duckdb_jdbc/${DUCKDB_JDBC_VERSION}/${DUCKDB_JDBC_JAR}"

mkdir -p "$DS_DIR" "$PLUGINS_DIR" "$CACHE_DIR" "$HOME_DIR/warehouse"
cp -f "$ROOT_UC/saiku/datasources/insurance-underwriting-ossie.sds" "$DS_DIR/"
echo "ok  staged datasource insurance-underwriting-ossie.sds"

# Dashboard: live OSSIE KPI/chart tiles + ontology showcase text tiles.
# Built from ossie/ by scripts/build_underwriting_dashboard.py.
DASH_DIR="$HOME_DIR/repository/data/unknown/dashboards"
DASH_FILE="$ROOT_UC/saiku/dashboards/InsuranceUnderwriting.saikudash"
if [ -f "$DASH_FILE" ]; then
  mkdir -p "$DASH_DIR"
  cp -f "$DASH_FILE" "$DASH_DIR/"
  echo "ok  staged dashboard InsuranceUnderwriting.saikudash"
fi

CACHE_JAR="$CACHE_DIR/$DUCKDB_JDBC_JAR"
if [ ! -f "$CACHE_JAR" ]; then
  echo "  fetching DuckDB JDBC $DUCKDB_JDBC_VERSION ..."
  curl -fsSL -o "$CACHE_JAR.partial" "$DUCKDB_JDBC_URL"
  mv "$CACHE_JAR.partial" "$CACHE_JAR"
fi
cp -f "$CACHE_JAR" "$PLUGINS_DIR/duckdb_jdbc.jar"
echo "ok  staged DuckDB JDBC driver ($DUCKDB_JDBC_VERSION)"
