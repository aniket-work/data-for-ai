"""Long-term agent memory (PostgresStore) and operational audit tables."""
from __future__ import annotations
import json
from typing import Any
import psycopg
from langgraph.store.postgres import PostgresStore
from .config import DATA_DIR


AUDIT_DDL = """
CREATE TABLE IF NOT EXISTS agent_audit_events (
    event_id        BIGSERIAL PRIMARY KEY,
    thread_id       TEXT NOT NULL,
    shipment_id     TEXT NOT NULL,
    shipper_id      TEXT NOT NULL,
    node_name       TEXT NOT NULL,
    action          TEXT NOT NULL,
    depot_id        TEXT,
    temp_safe       BOOLEAN,
    claim_usd       NUMERIC(10, 2) DEFAULT 0,
    contact_name    TEXT,
    contact_email   TEXT,
    contact_phone   TEXT,
    latency_ms      DOUBLE PRECISION NOT NULL,
    details         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sync_watermarks (
    table_name      TEXT PRIMARY KEY,
    last_synced_id  BIGINT NOT NULL DEFAULT 0,
    last_synced_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    rows_synced     BIGINT NOT NULL DEFAULT 0
);
"""


def init_operational_tables(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(AUDIT_DDL)
    conn.commit()


def seed_shipper_memory(store: PostgresStore) -> int:
    """Seed long-term cross-thread shipper policies into LangGraph PostgresStore."""
    policies = json.loads((DATA_DIR / "shipper_policies.json").read_text())
    for pol in policies:
        store.put(
            namespace=("shippers", pol["shipper_id"]),
            key="policy",
            value=pol,
        )
    return len(policies)


def get_shipper_policy(store: PostgresStore, shipper_id: str) -> dict[str, Any]:
    item = store.get(("shippers", shipper_id), "policy")
    if item is None:
        raise KeyError(f"Missing shipper policy in PostgresStore for {shipper_id}")
    return dict(item.value)


def log_audit_event(
    conn: psycopg.Connection,
    *,
    thread_id: str,
    shipment_id: str,
    shipper_id: str,
    node_name: str,
    action: str,
    depot_id: str | None = None,
    temp_safe: bool | None = None,
    claim_usd: float = 0.0,
    contact_name: str | None = None,
    contact_email: str | None = None,
    contact_phone: str | None = None,
    latency_ms: float = 0.0,
    details: dict[str, Any] | None = None,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO agent_audit_events (
                thread_id, shipment_id, shipper_id, node_name, action,
                depot_id, temp_safe, claim_usd, contact_name, contact_email,
                contact_phone, latency_ms, details
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
            """,
            (
                thread_id, shipment_id, shipper_id, node_name, action,
                depot_id, temp_safe, claim_usd, contact_name, contact_email,
                contact_phone, latency_ms, json.dumps(details or {}),
            ),
        )
    conn.commit()
