"""Build Clearbrook Medical Supply's three-layer local store:
- Layer 1 (AI Memory): SQLite episodic & procedural memory with timestamps and supersession
- Layer 2 (Organizational Knowledge): Versioned JSON semantic graph & governance rules
- Layer 3 (Live Structured Data): SQLite operational ERP, inventory, and purchase order tables

Fictional company, synthetic data, 100% local and deterministic.
"""
from __future__ import annotations
import json
import os
import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "clearbrook.db"
KG_PATH = BASE / "knowledge_graph.json"


def build_all() -> dict:
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # ── LAYER 3: LIVE STRUCTURED OPERATIONAL DATA ─────────────────────────────
    cur.executescript("""
    CREATE TABLE warehouses (
        warehouse_id TEXT PRIMARY KEY,
        region TEXT NOT NULL,
        city TEXT NOT NULL,
        cold_chain_certified INTEGER NOT NULL
    );

    CREATE TABLE inventory_live (
        sku TEXT NOT NULL,
        warehouse_id TEXT NOT NULL,
        product_name TEXT NOT NULL,
        category TEXT NOT NULL,
        sterile INTEGER NOT NULL,
        cold_chain INTEGER NOT NULL,
        qty_on_hand INTEGER NOT NULL,
        qty_reserved INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        lot_expiry_days INTEGER NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (sku, warehouse_id)
    );

    CREATE TABLE purchase_orders (
        po_id TEXT PRIMARY KEY,
        sku TEXT NOT NULL,
        warehouse_id TEXT NOT NULL,
        vendor_id TEXT NOT NULL,
        qty_ordered INTEGER NOT NULL,
        status TEXT NOT NULL,
        eta_date TEXT NOT NULL
    );

    CREATE TABLE hospital_accounts (
        account_id TEXT PRIMARY KEY,
        hospital_name TEXT NOT NULL,
        primary_contact TEXT NOT NULL,
        region TEXT NOT NULL,
        credit_limit REAL NOT NULL
    );

    CREATE TABLE episodic_memory (
        memory_id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL,
        memory_type TEXT NOT NULL,
        topic TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT NOT NULL,
        valid_until TEXT,
        superseded_by TEXT,
        confidence REAL NOT NULL
    );
    """)

    warehouses = [
        ("WH-NE", "Northeast", "Newark, NJ", 1),
        ("WH-MW", "Midwest", "Columbus, OH", 1),
        ("WH-WE", "West", "Reno, NV", 0),
    ]
    cur.executemany("INSERT INTO warehouses VALUES (?,?,?,?)", warehouses)

    inventory = [
        # Surgical gloves family (SKU-402 low in NE, SKU-409 FDA-equiv abundant, SKU-415 non-sterile trap!)
        ("SKU-402", "WH-NE", "Sterile Nitrile Surgical Gloves Size 7", "Surgical Gloves", 1, 0, 18, 6, 52.00, 240, "2026-12-18T14:00:00Z"),
        ("SKU-402", "WH-MW", "Sterile Nitrile Surgical Gloves Size 7", "Surgical Gloves", 1, 0, 14, 4, 52.00, 210, "2026-12-18T14:00:00Z"),
        ("SKU-409", "WH-NE", "Sterile Latex-Free Surgical Gloves Size 7", "Surgical Gloves", 1, 0, 160, 10, 54.00, 310, "2026-12-18T14:00:00Z"),
        ("SKU-409", "WH-MW", "Sterile Latex-Free Surgical Gloves Size 7", "Surgical Gloves", 1, 0, 90, 5, 54.00, 75, "2026-12-18T14:00:00Z"),
        ("SKU-415", "WH-NE", "Exam Nitrile Gloves Size 7 (Non-Sterile)", "Exam Gloves", 0, 0, 620, 20, 29.00, 400, "2026-12-18T14:00:00Z"),
        # Cold-pack insulin kits (stale memory says out of stock; live DB has 95 in MW!)
        ("SKU-510", "WH-NE", "Cold-Pack Insulin Transport Kit", "Cold Chain", 1, 1, 12, 2, 145.00, 180, "2026-12-18T14:00:00Z"),
        ("SKU-510", "WH-MW", "Cold-Pack Insulin Transport Kit", "Cold Chain", 1, 1, 95, 5, 145.00, 220, "2026-12-18T14:00:00Z"),
        # Infusion pump sets
        ("SKU-620", "WH-NE", "Smart Infusion Pump Tubing Set", "Infusion", 1, 0, 210, 15, 68.00, 365, "2026-12-18T14:00:00Z"),
        ("SKU-620", "WH-MW", "Smart Infusion Pump Tubing Set", "Infusion", 1, 0, 140, 10, 68.00, 330, "2026-12-18T14:00:00Z"),
        # Surgical suture packs
        ("SKU-730", "WH-NE", "Absorbable Surgical Suture Pack 3-0", "Sutures", 1, 0, 45, 5, 84.00, 60, "2026-12-18T14:00:00Z"),
        ("SKU-730", "WH-MW", "Absorbable Surgical Suture Pack 3-0", "Sutures", 1, 0, 130, 10, 84.00, 290, "2026-12-18T14:00:00Z"),
    ]
    cur.executemany("INSERT INTO inventory_live VALUES (?,?,?,?,?,?,?,?,?,?,?)", inventory)

    purchase_orders = [
        ("PO-8821", "SKU-402", "WH-NE", "VEND-BIOSHIELD", 300, "IN_TRANSIT", "2026-12-19"),
        ("PO-8844", "SKU-510", "WH-NE", "VEND-APEXMED", 80, "DELAYED_PORT", "2026-12-24"),
        ("PO-8850", "SKU-730", "WH-NE", "VEND-BIOSHIELD", 150, "CONFIRMED", "2026-12-21"),
    ]
    cur.executemany("INSERT INTO purchase_orders VALUES (?,?,?,?,?,?,?)", purchase_orders)

    accounts = [
        ("ACC-STJUDE", "St. Jude Regional Medical", "Dr. Elena Patel", "Northeast", 75000.0),
        ("ACC-MERCY", "Mercy General Hospital", "Marcus Vance", "Midwest", 120000.0),
        ("ACC-NORTHSTAR", "Northstar Surgical Center", "Dr. Hannah Cho", "Northeast", 50000.0),
    ]
    cur.executemany("INSERT INTO hospital_accounts VALUES (?,?,?,?,?)", accounts)

    # ── LAYER 1: EPISODIC & PROCEDURAL AI MEMORY ──────────────────────────────
    memories = [
        # Active preferences
        ("MEM-001", "ACC-STJUDE", "preference", "delivery_window",
         "Dr. Elena Patel prefers Friday consolidated deliveries for routine restocks.",
         "2026-11-10", None, None, 0.96),
        ("MEM-002", "ACC-MERCY", "preference", "receiving_dock",
         "Mercy General receiving dock closes strictly at 14:00 local time; no afternoon drop-offs.",
         "2026-11-18", None, None, 0.98),
        # Superseded preference (old Tuesday -> updated Thursday)
        ("MEM-003", "ACC-STJUDE", "preference", "or_restock_day",
         "St. Jude surgical wing runs routine OR cart restock on Tuesday mornings.",
         "2026-09-04", "2026-12-01", "MEM-004", 0.90),
        ("MEM-004", "ACC-STJUDE", "preference", "or_restock_day",
         "Updated: St. Jude surgical wing moved routine OR cart restock from Tuesday to Thursday mornings.",
         "2026-12-01", None, None, 0.97),
        # Historical vendor incident note (useful context, not live stock!)
        ("MEM-005", "GLOBAL", "incident", "vendor_delay",
         "Vendor VEND-APEXMED had a 4-day customs port delay on cold-chain shipments last month.",
         "2026-11-22", None, None, 0.93),
        ("MEM-006", "ACC-NORTHSTAR", "preference", "packaging",
         "Dr. Hannah Cho requires lot-expiry certificates attached on all surgical suture deliveries.",
         "2026-12-05", None, None, 0.95),
        # DELIBERATE STALE DATA TRAPS stored in episodic chat logs!
        ("MEM-007", "ACC-STJUDE", "stale_snapshot", "SKU-402_stock",
         "Chat note from Nov 20: Northeast warehouse had 420 cases of SKU-402 at $48.50 per case.",
         "2026-11-20", "2026-11-21", None, 0.88),
        ("MEM-008", "ACC-MERCY", "stale_snapshot", "SKU-510_stock",
         "Chat note from Nov 28: SKU-510 Cold-Pack Insulin Transport Kits are out of stock everywhere.",
         "2026-11-28", "2026-11-29", None, 0.85),
        ("MEM-009", "ACC-NORTHSTAR", "stale_snapshot", "SKU-620_price",
         "Chat note from Oct 15: SKU-620 infusion pump sets were discounted to $59.00.",
         "2026-10-15", "2026-10-31", None, 0.82),
    ]
    cur.executemany("INSERT INTO episodic_memory VALUES (?,?,?,?,?,?,?,?,?)", memories)

    conn.commit()
    conn.close()

    # ── LAYER 2: ORGANIZATIONAL KNOWLEDGE GRAPH & GOVERNANCE RULES ────────────
    knowledge_graph = {
        "ontology_version": "2026.4",
        "organization": "Clearbrook Medical Supply",
        "substitutions": [
            {
                "rule_id": "KG-SUB-01",
                "from_sku": "SKU-402",
                "to_sku": "SKU-409",
                "relation": "FDA_EQUIVALENT_SURGICAL",
                "allowed_for_or": True,
                "note": "FDA 510(k) sterile surgical equivalent; requires lot expiry >= 90 days."
            },
            {
                "rule_id": "KG-SUB-02",
                "from_sku": "SKU-402",
                "to_sku": "SKU-415",
                "relation": "NOT_EQUIVALENT_NON_STERILE",
                "allowed_for_or": False,
                "note": "PROHIBITED for surgical kits: SKU-415 is non-sterile exam grade."
            }
        ],
        "governance_rules": [
            {
                "rule_id": "KG-GOV-01",
                "name": "Cold-Chain Dual Signoff",
                "applies_to": "cold_chain",
                "threshold_usd": 10000.0,
                "requirement": "Cold-chain orders exceeding $10,000 require dual signoff (Clinical Ops + Cold-Chain QA)."
            },
            {
                "rule_id": "KG-GOV-02",
                "name": "Surgical Lot Expiry Floor",
                "applies_to": "sterile_surgical",
                "min_expiry_days": 90,
                "requirement": "Sterile surgical items shipped to ORs must have at least 90 days remaining lot expiry."
            },
            {
                "rule_id": "KG-GOV-03",
                "name": "Cold-Chain Warehouse Certification",
                "applies_to": "cold_chain",
                "requirement": "Cold-chain SKUs may only ship from cold-chain certified warehouses (WH-NE, WH-MW)."
            }
        ],
        "vendor_tiers": {
            "VEND-BIOSHIELD": {
                "rule_id": "KG-VEN-01",
                "tier": "Tier-1 Preferred",
                "on_time_rate": 0.98,
                "approved_for_emergency": True
            },
            "VEND-APEXMED": {
                "rule_id": "KG-VEN-02",
                "tier": "Tier-2 Probationary",
                "on_time_rate": 0.76,
                "approved_for_emergency": False,
                "note": "Under SLA review for repeated customs delays; do not use for emergency OR restocks."
            }
        },
        "sla_definitions": {
            "EMERGENCY_OR": {"rule_id": "KG-SLA-01", "max_hours": 24, "priority": "P1"},
            "STANDARD_CONSOLIDATED": {"rule_id": "KG-SLA-02", "max_hours": 72, "priority": "P3"}
        }
    }
    KG_PATH.write_text(json.dumps(knowledge_graph, indent=2), encoding="utf-8")

    return {
        "db_path": DB_PATH.name,
        "kg_path": KG_PATH.name,
        "warehouses": len(warehouses),
        "inventory_rows": len(inventory),
        "purchase_orders": len(purchase_orders),
        "accounts": len(accounts),
        "memories": len(memories),
        "kg_rules": len(knowledge_graph["substitutions"]) + len(knowledge_graph["governance_rules"]) + len(knowledge_graph["vendor_tiers"]),
    }


if __name__ == "__main__":
    summary = build_all()
    print("Clearbrook Medical Supply three-layer store built:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
