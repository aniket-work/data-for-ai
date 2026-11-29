#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Minimal DuckDB SqlClient for MetricFlowEngine (warehouse binding only)."""

from __future__ import annotations

import duckdb
from metricflow.data_table.mf_table import MetricFlowDataTable
from metricflow.protocols.sql_client import SqlEngine
from metricflow.sql.render.duckdb_renderer import DuckDbSqlPlanRenderer
from metricflow_semantics.sql.sql_bind_parameters import SqlBindParameterSet


class DuckDbSqlClient:
    """Execute MetricFlow SQL against a local DuckDB file."""

    def __init__(self, path: str) -> None:
        self._con = duckdb.connect(path)
        self._renderer = DuckDbSqlPlanRenderer()

    @property
    def sql_engine_type(self) -> SqlEngine:
        return SqlEngine.DUCKDB

    @property
    def sql_plan_renderer(self) -> DuckDbSqlPlanRenderer:
        return self._renderer

    def query(
        self,
        stmt: str,
        sql_bind_parameter_set: SqlBindParameterSet = SqlBindParameterSet(),
    ) -> MetricFlowDataTable:
        del sql_bind_parameter_set  # DuckDB path uses inlined literals from MetricFlow
        cur = self._con.execute(stmt)
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        return MetricFlowDataTable.create_from_rows(column_names=cols, rows=rows)

    def execute(
        self,
        stmt: str,
        sql_bind_parameter_set: SqlBindParameterSet = SqlBindParameterSet(),
    ) -> None:
        del sql_bind_parameter_set
        self._con.execute(stmt)

    def dry_run(
        self,
        stmt: str,
        sql_bind_parameter_set: SqlBindParameterSet = SqlBindParameterSet(),
    ) -> None:
        del stmt, sql_bind_parameter_set

    def close(self) -> None:
        self._con.close()

    def render_bind_parameter_key(self, bind_parameter_key: str) -> str:
        return f"${bind_parameter_key}"
