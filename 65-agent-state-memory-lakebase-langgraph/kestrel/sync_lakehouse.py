"""Synced Tables pipeline: incremental Postgres -> Parquet Lakehouse + DuckDB Analytics."""
from __future__ import annotations
import time
from pathlib import Path
import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
import duckdb
from .config import LAKEHOUSE_DIR, pg_uri, PROD_DB


def sync_postgres_to_lakehouse(dbname: str = PROD_DB, out_dir: Path = LAKEHOUSE_DIR) -> dict:
    """Incrementally sync operational Postgres tables (audit events, checkpoints, memory store)
    into governed Parquet lakehouse tables (with PII hashed for analytical consumers)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    with psycopg.connect(pg_uri(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT last_synced_id FROM sync_watermarks WHERE table_name = 'agent_audit_events'")
            row = cur.fetchone()
            last_id = int(row[0]) if row else 0

            cur.execute(
                """
                SELECT event_id, thread_id, shipment_id, shipper_id, node_name, action,
                       depot_id, temp_safe, claim_usd::double precision,
                       md5(COALESCE(contact_email, '')) AS contact_hash,
                       latency_ms, details::text, created_at::text
                FROM agent_audit_events
                WHERE event_id > %s
                ORDER BY event_id
                """,
                (last_id,),
            )
            audit_rows = cur.fetchall()

            cur.execute(
                """
                SELECT thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id,
                       metadata::text
                FROM checkpoints
                ORDER BY thread_id, checkpoint_id
                """
            )
            ckpt_rows = cur.fetchall()

            cur.execute(
                """
                SELECT prefix, key, value::text, updated_at::text
                FROM store
                ORDER BY prefix, key
                """
            )
            store_rows = cur.fetchall()

            if audit_rows:
                max_id = max(r[0] for r in audit_rows)
                cur.execute(
                    """
                    INSERT INTO sync_watermarks (table_name, last_synced_id, last_synced_at, rows_synced)
                    VALUES ('agent_audit_events', %s, NOW(), %s)
                    ON CONFLICT (table_name) DO UPDATE
                    SET last_synced_id = EXCLUDED.last_synced_id,
                        last_synced_at = NOW(),
                        rows_synced = sync_watermarks.rows_synced + EXCLUDED.rows_synced
                    """,
                    (max_id, len(audit_rows)),
                )
                conn.commit()

    audit_path = out_dir / "synced_agent_audit_events.parquet"
    if audit_rows:
        cols = [
            "event_id", "thread_id", "shipment_id", "shipper_id", "node_name", "action",
            "depot_id", "temp_safe", "claim_usd", "contact_hash", "latency_ms", "details", "created_at"
        ]
        new_tbl = pa.table({c: [r[i] for r in audit_rows] for i, c in enumerate(cols)})
        if audit_path.exists():
            old_tbl = pq.read_table(audit_path)
            combined = pa.concat_tables([old_tbl, new_tbl])
        else:
            combined = new_tbl
        pq.write_table(combined, audit_path)

    ckpt_path = out_dir / "synced_langgraph_checkpoints.parquet"
    ckpt_cols = ["thread_id", "checkpoint_ns", "checkpoint_id", "parent_checkpoint_id", "metadata"]
    pq.write_table(pa.table({c: [r[i] for r in ckpt_rows] for i, c in enumerate(ckpt_cols)}), ckpt_path)

    store_path = out_dir / "synced_agent_memory.parquet"
    store_cols = ["prefix", "key", "value", "updated_at"]
    pq.write_table(pa.table({c: [r[i] for r in store_rows] for i, c in enumerate(store_cols)}), store_path)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "sync_elapsed_ms": elapsed_ms,
        "audit_rows_synced_delta": len(audit_rows),
        "checkpoints_synced_total": len(ckpt_rows),
        "memory_entries_synced_total": len(store_rows),
        "parquet_files": [audit_path.name, ckpt_path.name, store_path.name],
    }


def run_lakehouse_analytics(out_dir: Path = LAKEHOUSE_DIR) -> dict:
    """Run offline analytical queries on the synced Parquet lakehouse via DuckDB (zero load on live Postgres)."""
    con = duckdb.connect()
    audit_p = str(out_dir / "synced_agent_audit_events.parquet")
    ckpt_p = str(out_dir / "synced_langgraph_checkpoints.parquet")
    mem_p = str(out_dir / "synced_agent_memory.parquet")

    t0 = time.perf_counter()
    summary = con.execute(f"""
        SELECT
            COUNT(*) AS total_events,
            COUNT(DISTINCT shipment_id) AS shipments_processed,
            SUM(CASE WHEN node_name = 'finalize' THEN claim_usd ELSE 0 END) AS total_approved_claims_usd,
            SUM(CASE WHEN node_name = 'select_depot' AND temp_safe = FALSE THEN 1 ELSE 0 END) AS unsafe_routing_incidents,
            ROUND(AVG(latency_ms), 3) AS avg_node_latency_ms
        FROM read_parquet('{audit_p}')
    """).fetchone()

    unsafe_shipments = con.execute(f"""
        SELECT shipment_id, shipper_id, depot_id, claim_usd, details
        FROM read_parquet('{audit_p}')
        WHERE node_name = 'select_depot' AND temp_safe = FALSE
        ORDER BY shipment_id
    """).fetchall()

    by_shipper = con.execute(f"""
        SELECT
            shipper_id,
            COUNT(DISTINCT shipment_id) AS shipments,
            SUM(CASE WHEN node_name = 'finalize' THEN claim_usd ELSE 0 END) AS total_claims_usd,
            SUM(CASE WHEN node_name = 'select_depot' AND temp_safe = FALSE THEN 1 ELSE 0 END) AS unsafe_routes
        FROM read_parquet('{audit_p}')
        GROUP BY shipper_id
        ORDER BY total_claims_usd DESC
    """).fetchall()

    ckpt_stats = con.execute(f"""
        SELECT COUNT(*) AS total_checkpoints, COUNT(DISTINCT thread_id) AS threads
        FROM read_parquet('{ckpt_p}')
    """).fetchone()

    mem_count = con.execute(f"SELECT COUNT(*) FROM read_parquet('{mem_p}')").fetchone()[0]
    query_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "duckdb_query_ms": query_ms,
        "total_events": int(summary[0]),
        "shipments_processed": int(summary[1]),
        "total_approved_claims_usd": float(summary[2] or 0),
        "unsafe_routing_incidents": int(summary[3] or 0),
        "avg_node_latency_ms": float(summary[4] or 0),
        "total_checkpoints": int(ckpt_stats[0]),
        "checkpoint_threads": int(ckpt_stats[1]),
        "memory_entries": int(mem_count),
        "unsafe_shipments": [
            {"shipment_id": r[0], "shipper_id": r[1], "depot_id": r[2], "claim_usd": float(r[3]), "details": r[4]}
            for r in unsafe_shipments
        ],
        "by_shipper": [
            {"shipper_id": r[0], "shipments": int(r[1]), "total_claims_usd": float(r[2]), "unsafe_routes": int(r[3])}
            for r in by_shipper
        ],
    }
