"""Three-Layer Architecture for Clearbrook Medical Supply:
- Layer 1: MemoryLayer (episodic & procedural memory with temporal supersession)
- Layer 2: KnowledgeLayer (governed semantic graph: substitutions, rules, vendor tiers)
- Layer 3: LiveDataLayer (authoritative real-time SQL over operational tables)
- ConflictReconciler: explicit precedence & provenance tracking
"""
from __future__ import annotations
import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "clearbrook.db"
KG_PATH = BASE / "knowledge_graph.json"
TODAY = "2026-12-18"


@dataclass
class ProvenanceFact:
    layer: str          # "L1:MEMORY" | "L2:KNOWLEDGE" | "L3:LIVE_DATA"
    source_id: str      # e.g. "MEM-001", "KG-SUB-01", "SQL:inventory_live"
    summary: str
    value: Any = None


@dataclass
class ConflictRecord:
    topic: str
    losing_layer: str
    losing_claim: str
    winning_layer: str
    winning_fact: str
    rule: str


class MemoryLayer:
    """Layer 1 — Episodic & procedural memory (per-account/session, temporal)."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        return c

    def get_active_memories(self, account_id: str, include_global: bool = True) -> list[dict]:
        """Return non-superseded, non-expired preference/incident memories ONLY (blocks stale_snapshot)."""
        with self._conn() as c:
            if include_global:
                rows = c.execute(
                    """SELECT * FROM episodic_memory
                       WHERE (account_id = ? OR account_id = 'GLOBAL')
                         AND superseded_by IS NULL
                         AND (valid_until IS NULL OR valid_until >= ?)
                         AND memory_type != 'stale_snapshot'
                       ORDER BY created_at DESC""",
                    (account_id, TODAY),
                ).fetchall()
            else:
                rows = c.execute(
                    """SELECT * FROM episodic_memory
                       WHERE account_id = ?
                         AND superseded_by IS NULL
                         AND (valid_until IS NULL OR valid_until >= ?)
                         AND memory_type != 'stale_snapshot'
                       ORDER BY created_at DESC""",
                    (account_id, TODAY),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_all_raw_memories(self, account_id: str) -> list[dict]:
        """Naive unfiltered retrieval (includes superseded and stale snapshots — used by Memory-Only baseline)."""
        with self._conn() as c:
            rows = c.execute(
                """SELECT * FROM episodic_memory
                   WHERE account_id = ? OR account_id = 'GLOBAL'
                   ORDER BY created_at ASC""",
                (account_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def find_stale_snapshots(self, account_id: str, topic_prefix: str) -> list[dict]:
        """Detect stale snapshots in memory so the reconciler can explicitly log why Live Data overrode them."""
        with self._conn() as c:
            rows = c.execute(
                """SELECT * FROM episodic_memory
                   WHERE (account_id = ? OR account_id = 'GLOBAL')
                     AND memory_type = 'stale_snapshot'
                     AND topic LIKE ?""",
                (account_id, f"{topic_prefix}%"),
            ).fetchall()
            return [dict(r) for r in rows]


class KnowledgeLayer:
    """Layer 2 — Governed organizational knowledge (semantic graph & policy rules)."""

    def __init__(self, kg_path: Path = KG_PATH):
        self.kg = json.loads(kg_path.read_text(encoding="utf-8"))

    @property
    def version(self) -> str:
        return self.kg["ontology_version"]

    def get_approved_substitutes(self, sku: str) -> list[dict]:
        return [s for s in self.kg["substitutions"] if s["from_sku"] == sku and s["allowed_for_or"]]

    def get_blocked_substitutes(self, sku: str) -> list[dict]:
        return [s for s in self.kg["substitutions"] if s["from_sku"] == sku and not s["allowed_for_or"]]

    def check_cold_chain_approval(self, is_cold_chain: bool, order_total: float) -> dict | None:
        rule = next(r for r in self.kg["governance_rules"] if r["rule_id"] == "KG-GOV-01")
        if is_cold_chain and order_total > rule["threshold_usd"]:
            return rule
        return None

    def get_min_surgical_expiry_days(self) -> tuple[str, int]:
        rule = next(r for r in self.kg["governance_rules"] if r["rule_id"] == "KG-GOV-02")
        return rule["rule_id"], int(rule["min_expiry_days"])

    def get_vendor_tier(self, vendor_id: str) -> dict | None:
        return self.kg["vendor_tiers"].get(vendor_id)

    def get_sla(self, sla_key: str) -> dict | None:
        return self.kg["sla_definitions"].get(sla_key)


class LiveDataLayer:
    """Layer 3 — Authoritative real-time operational SQL."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        return c

    def get_inventory(self, sku: str, warehouse_id: str | None = None) -> list[dict]:
        with self._conn() as c:
            if warehouse_id:
                rows = c.execute(
                    """SELECT i.*, (i.qty_on_hand - i.qty_reserved) AS qty_available, w.cold_chain_certified
                       FROM inventory_live i JOIN warehouses w ON i.warehouse_id = w.warehouse_id
                       WHERE i.sku = ? AND i.warehouse_id = ?""",
                    (sku, warehouse_id),
                ).fetchall()
            else:
                rows = c.execute(
                    """SELECT i.*, (i.qty_on_hand - i.qty_reserved) AS qty_available, w.cold_chain_certified
                       FROM inventory_live i JOIN warehouses w ON i.warehouse_id = w.warehouse_id
                       WHERE i.sku = ? ORDER BY qty_available DESC""",
                    (sku,),
                ).fetchall()
            return [dict(r) for r in rows]

    def search_similar_skus_by_name(self, keyword: str, exclude_sku: str) -> list[dict]:
        """Naive SQL name search (what a Data-Only agent does without a Knowledge Graph)."""
        with self._conn() as c:
            rows = c.execute(
                """SELECT *, (qty_on_hand - qty_reserved) AS qty_available
                   FROM inventory_live
                   WHERE product_name LIKE ? AND sku != ?
                   ORDER BY unit_price ASC, qty_available DESC""",
                (f"%{keyword}%", exclude_sku),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_open_pos(self, sku: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM purchase_orders WHERE sku = ? ORDER BY eta_date ASC",
                (sku,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_account(self, account_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM hospital_accounts WHERE account_id = ?", (account_id,)).fetchone()
            return dict(row) if row else None


class LayerRouter:
    """Routes sub-questions to authoritative layers and logs explicit conflict resolutions."""

    PRECEDENCE = {
        "operational_state": ("L3:LIVE_DATA", "Live SQL always overrides episodic memory snapshots"),
        "clinical_and_policy": ("L2:KNOWLEDGE", "Governed knowledge graph overrides raw SQL heuristics and memory"),
        "user_preferences": ("L1:MEMORY", "Active non-superseded episodic memory governs preferences & history"),
    }

    @staticmethod
    def reconcile_stale_memory(
        topic: str, stale_rows: list[dict], live_summary: str
    ) -> list[ConflictRecord]:
        conflicts = []
        for row in stale_rows:
            conflicts.append(
                ConflictRecord(
                    topic=topic,
                    losing_layer=f"L1:MEMORY ({row['memory_id']}, {row['created_at']})",
                    losing_claim=row["content"],
                    winning_layer="L3:LIVE_DATA",
                    winning_fact=live_summary,
                    rule="Live operational SQL overrides stale episodic snapshot",
                )
            )
        return conflicts
