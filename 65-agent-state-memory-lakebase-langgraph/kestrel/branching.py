"""Copy-on-Write style Postgres branching for safe production agent debugging."""
from __future__ import annotations
import time
import psycopg
from .config import pg_uri, PROD_DB, BRANCH_DB


def create_debug_branch(source_db: str = PROD_DB, branch_db: str = BRANCH_DB) -> dict:
    """Create an instant isolated database branch from production Postgres, then mask PII on the branch.
    Models Lakebase / Neon copy-on-write branching locally via Postgres database cloning."""
    t0 = time.perf_counter()
    with psycopg.connect(pg_uri("postgres"), autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname IN (%s, %s) AND pid <> pg_backend_pid()
                """,
                (source_db, branch_db),
            )
            cur.execute(f"DROP DATABASE IF EXISTS {branch_db}")
            cur.execute(f"CREATE DATABASE {branch_db} WITH TEMPLATE {source_db}")
    clone_ms = round((time.perf_counter() - t0) * 1000, 2)

    t1 = time.perf_counter()
    with psycopg.connect(pg_uri(branch_db)) as bconn:
        with bconn.cursor() as cur:
            cur.execute(
                """
                UPDATE agent_audit_events
                SET contact_name = 'REDACTED_CONTACT',
                    contact_email = 'redacted-' || left(md5(COALESCE(contact_email, '')), 8) || '@branch.invalid',
                    contact_phone = '555-0199'
                """
            )
            masked_rows = cur.rowcount
        bconn.commit()
    mask_ms = round((time.perf_counter() - t1) * 1000, 2)

    return {
        "source_db": source_db,
        "branch_db": branch_db,
        "branch_create_ms": clone_ms,
        "pii_mask_ms": mask_ms,
        "pii_rows_masked": int(masked_rows),
    }


def db_integrity_fingerprint(dbname: str) -> dict:
    """Compute a deterministic fingerprint of checkpoints, audit events, and Biovax memory."""
    with psycopg.connect(pg_uri(dbname)) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM checkpoints")
            ckpts = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM agent_audit_events")
            events = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM agent_audit_events WHERE temp_safe = FALSE")
            unsafe = int(cur.fetchone()[0])
            cur.execute("SELECT value->>'preferred_fallback_depot' FROM store WHERE prefix = 'shippers.SHP-BIOVAX' AND key = 'policy'")
            r = cur.fetchone()
            biovax_depot = r[0] if r else None
            cur.execute("SELECT COUNT(*) FROM agent_audit_events WHERE contact_email LIKE '%@example.com'")
            pii_emails = int(cur.fetchone()[0])
    return {
        "dbname": dbname,
        "checkpoints": ckpts,
        "audit_events": events,
        "unsafe_events": unsafe,
        "biovax_fallback_depot": biovax_depot,
        "unmasked_pii_rows": pii_emails,
    }
