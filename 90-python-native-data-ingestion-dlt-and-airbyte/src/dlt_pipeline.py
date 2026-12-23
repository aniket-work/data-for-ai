"""Real dlt[duckdb] pipeline for Sunstone Roastery orders.

Demonstrates:
- Embedded Python library (no separate platform/server to operate)
- Automatic nested JSON -> relational parent/child normalization (_dlt_id / _dlt_parent_id)
- Incremental cursor loading with dlt.sources.incremental + idempotent merge
- Schema evolution (evolve) vs strict schema contracts (freeze)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List

import dlt
import duckdb


def run_dlt_orders_pipeline(
    db_path: Path,
    pipeline_name: str,
    dataset_name: str,
    pages: Iterable[List[Dict[str, Any]]],
    *,
    write_disposition: str = "merge",
    schema_contract: Any = "evolve",
    use_incremental: bool = True,
    pipelines_dir: Path | None = None,
) -> Dict[str, Any]:
    """Run a real dlt[duckdb] pipeline over paginated nested order batches."""
    destination = dlt.destinations.duckdb(str(db_path))
    pipeline = dlt.pipeline(
        pipeline_name=pipeline_name,
        destination=destination,
        dataset_name=dataset_name,
        pipelines_dir=str(pipelines_dir) if pipelines_dir else None,
    )

    if use_incremental:
        @dlt.resource(
            name="orders",
            write_disposition=write_disposition,
            primary_key="order_id",
            schema_contract=schema_contract,
        )
        def orders_resource(
            updated_at=dlt.sources.incremental(
                "updated_at", initial_value="2026-01-01T00:00:00Z"
            )
        ):
            for page in pages:
                yield page
    else:
        @dlt.resource(
            name="orders",
            write_disposition=write_disposition,
            primary_key="order_id" if write_disposition == "merge" else None,
            schema_contract=schema_contract,
        )
        def orders_resource():
            for page in pages:
                yield page

    load_info = pipeline.run(orders_resource())
    load_info.raise_on_failed_jobs()

    # Inspect real DuckDB tables created by dlt
    con = duckdb.connect(str(db_path), read_only=True)
    tables = [
        row[0]
        for row in con.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = ?
              AND table_name NOT LIKE '_dlt_%'
            ORDER BY table_name
            """,
            [dataset_name],
        ).fetchall()
    ]
    table_counts = {}
    table_columns = {}
    for tbl in tables:
        cnt = con.execute(f'SELECT COUNT(*) FROM "{dataset_name}"."{tbl}"').fetchone()[0]
        cols = [
            (r[0], r[1])
            for r in con.execute(
                """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = ? AND table_name = ?
                ORDER BY ordinal_position
                """,
                [dataset_name, tbl],
            ).fetchall()
        ]
        table_counts[tbl] = cnt
        table_columns[tbl] = cols

    distinct_orders = con.execute(
        f'SELECT COUNT(DISTINCT order_id) FROM "{dataset_name}"."orders"'
    ).fetchone()[0]
    total_orders = table_counts.get("orders", 0)
    con.close()

    return {
        "tables": tables,
        "table_counts": table_counts,
        "table_columns": table_columns,
        "total_orders": total_orders,
        "distinct_orders": distinct_orders,
        "duplicate_orders": total_orders - distinct_orders,
        "has_failed_jobs": load_info.has_failed_jobs,
    }
