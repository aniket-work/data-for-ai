"""Hand-rolled Python ETL baseline for Sunstone Roastery orders.

Represents a typical quick custom ingestion script:
- Hardcoded DuckDB CREATE TABLE with fixed flat columns
- Manually extracts shipping_address and drops nested arrays as JSON strings
- Uses plain INSERT INTO (no idempotent merge or cursor state)
- Breaks on schema drift and duplicates rows on crash-and-retry
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

import duckdb


CREATE_SQL = """
CREATE TABLE IF NOT EXISTS raw_orders (
    order_id VARCHAR,
    customer_id VARCHAR,
    customer_email VARCHAR,
    updated_at VARCHAR,
    order_total_usd DOUBLE,
    currency VARCHAR,
    status VARCHAR,
    shipping_city VARCHAR,
    shipping_region VARCHAR,
    line_items_json VARCHAR,
    shipment_events_json VARCHAR
)
"""


def load_batch_hand_rolled(
    db_path: Path,
    pages: Iterable[List[Dict[str, Any]]],
    *,
    crash_after_page: int | None = None,
) -> Dict[str, Any]:
    """Load order pages into DuckDB with naive hand-rolled Python ETL."""
    con = duckdb.connect(str(db_path))
    con.execute(CREATE_SQL)

    inserted = 0
    dropped_fields: set[str] = set()
    known_top = {
        "order_id",
        "customer_id",
        "customer_email",
        "updated_at",
        "order_total_usd",
        "currency",
        "status",
        "shipping_address",
        "line_items",
        "shipment_events",
    }

    for page_num, page in enumerate(pages, start=1):
        rows = []
        for rec in page:
            extra = set(rec.keys()) - known_top
            dropped_fields.update(extra)
            if "delivery_instructions" in rec.get("shipping_address", {}):
                dropped_fields.add("shipping_address.delivery_instructions")

            # Naive cast: crashes when upstream sends "48.50 USD"
            total_val = float(rec["order_total_usd"])
            addr = rec.get("shipping_address", {})
            rows.append(
                (
                    rec["order_id"],
                    rec["customer_id"],
                    rec["customer_email"],
                    rec["updated_at"],
                    total_val,
                    rec["currency"],
                    rec["status"],
                    addr.get("city"),
                    addr.get("region"),
                    json.dumps(rec.get("line_items", [])),
                    json.dumps(rec.get("shipment_events", [])),
                )
            )

        con.executemany(
            "INSERT INTO raw_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        inserted += len(rows)

        if crash_after_page is not None and page_num == crash_after_page:
            con.close()
            raise RuntimeError(f"Simulated network crash after page {page_num}")

    total_rows = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]
    distinct_orders = con.execute(
        "SELECT COUNT(DISTINCT order_id) FROM raw_orders"
    ).fetchone()[0]
    con.close()
    return {
        "inserted_this_run": inserted,
        "total_rows": total_rows,
        "distinct_orders": distinct_orders,
        "duplicate_rows": total_rows - distinct_orders,
        "dropped_fields": sorted(dropped_fields),
    }
