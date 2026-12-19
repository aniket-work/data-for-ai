"""Automated verification suite for Lesson 62 (Clearbrook Medical Supply)."""
from __future__ import annotations
from pathlib import Path
from setup_data import DB_PATH, KG_PATH, build_all
from layers import KnowledgeLayer, LiveDataLayer, MemoryLayer
from agents import DataOnlyAgent, MemoryOnlyAgent, TASKS, UnifiedThreeLayerAgent

checks = 0


def check(cond: bool, msg: str):
    global checks
    if not cond:
        raise AssertionError(f"FAILED: {msg}")
    checks += 1


def main():
    summary = build_all()
    check(DB_PATH.exists(), "SQLite database exists")
    check(KG_PATH.exists(), "Knowledge graph JSON exists")
    check(summary["warehouses"] == 3, "3 warehouses loaded")
    check(summary["inventory_rows"] == 11, "11 live inventory rows loaded")
    check(summary["purchase_orders"] == 3, "3 open purchase orders loaded")
    check(summary["accounts"] == 3, "3 hospital accounts loaded")
    check(summary["memories"] == 9, "9 episodic memory records loaded")

    mem = MemoryLayer()
    kg = KnowledgeLayer()
    live = LiveDataLayer()

    # Layer 1 temporal supersession & stale snapshot filtering
    stjude_active = mem.get_active_memories("ACC-STJUDE", include_global=False)
    active_ids = {m["memory_id"] for m in stjude_active}
    check("MEM-001" in active_ids, "MEM-001 active preference returned")
    check("MEM-004" in active_ids, "MEM-004 updated Thursday preference returned")
    check("MEM-003" not in active_ids, "MEM-003 superseded Tuesday preference filtered out")
    check("MEM-007" not in active_ids, "MEM-007 stale stock snapshot filtered out")

    mercy_active = mem.get_active_memories("ACC-MERCY", include_global=False)
    mercy_ids = {m["memory_id"] for m in mercy_active}
    check("MEM-002" in mercy_ids, "MEM-002 dock cutoff active")
    check("MEM-008" not in mercy_ids, "MEM-008 stale stockout filtered out")

    stale_402 = mem.find_stale_snapshots("ACC-STJUDE", "SKU-402")
    check(len(stale_402) == 1 and stale_402[0]["memory_id"] == "MEM-007", "Found stale SKU-402 snapshot")

    # Layer 2 knowledge graph rules
    check(kg.version == "2026.4", "Ontology version is 2026.4")
    subs = kg.get_approved_substitutes("SKU-402")
    check(len(subs) == 1 and subs[0]["to_sku"] == "SKU-409", "SKU-409 approved surgical substitute")
    blocked = kg.get_blocked_substitutes("SKU-402")
    check(len(blocked) == 1 and blocked[0]["to_sku"] == "SKU-415", "SKU-415 blocked non-sterile substitute")
    check(kg.check_cold_chain_approval(True, 11600.0) is not None, "Cold-chain > $10k triggers dual signoff")
    check(kg.check_cold_chain_approval(True, 9500.0) is None, "Cold-chain <= $10k does not trigger dual signoff")
    check(kg.check_cold_chain_approval(False, 25000.0) is None, "Non-cold-chain does not trigger cold-chain signoff")
    rid, min_days = kg.get_min_surgical_expiry_days()
    check(rid == "KG-GOV-02" and min_days == 90, "Surgical expiry floor is 90 days")
    check(kg.get_vendor_tier("VEND-APEXMED")["approved_for_emergency"] is False, "ApexMed blocked for emergency")
    check(kg.get_vendor_tier("VEND-BIOSHIELD")["approved_for_emergency"] is True, "BioShield approved for emergency")

    # Layer 3 live operational data
    inv_402 = live.get_inventory("SKU-402", "WH-NE")[0]
    check(inv_402["qty_available"] == 12, "Live SKU-402 WH-NE available is 12 (18 - 6)")
    check(inv_402["unit_price"] == 52.00, "Live SKU-402 price is $52.00")
    inv_510 = live.get_inventory("SKU-510", "WH-MW")[0]
    check(inv_510["qty_available"] == 90, "Live SKU-510 WH-MW available is 90 (95 - 5)")
    inv_620 = live.get_inventory("SKU-620", "WH-NE")[0]
    check(inv_620["unit_price"] == 68.00, "Live SKU-620 price is $68.00")
    po_402 = live.get_open_pos("SKU-402")[0]
    check(po_402["po_id"] == "PO-8821" and po_402["eta_date"] == "2026-12-19", "PO-8821 ETA verified")

    # Head-to-head agents across all 8 tasks
    m_agent = MemoryOnlyAgent(mem)
    d_agent = DataOnlyAgent(live)
    u_agent = UnifiedThreeLayerAgent(mem, kg, live)

    m_res = [m_agent.run(t) for t in TASKS]
    d_res = [d_agent.run(t) for t in TASKS]
    u_res = [u_agent.run(t) for t in TASKS]

    check(len(TASKS) == 8, "Exactly 8 benchmark tasks")
    check(sum(r.passed for r in m_res) == 1, "Memory-Only passes 1/8 (T8 only)")
    check(sum(r.stale_leak for r in m_res) == 4, "Memory-Only has 4 stale-fact leaks (T1, T2, T3, T6)")
    check(sum(r.passed for r in d_res) == 2, "Data-Only passes 2/8 (T6, T7 only)")
    check(sum(r.policy_violation for r in d_res) == 4, "Data-Only has 4 clinical/policy violations (T1, T2, T4, T5)")
    check(sum(r.preference_miss for r in d_res) == 5, "Data-Only has 5 preference misses")

    check(sum(r.passed for r in u_res) == 8, "Unified 3-Layer passes 8/8")
    check(sum(r.stale_leak for r in u_res) == 0, "Unified 3-Layer has 0 stale leaks")
    check(sum(r.policy_violation for r in u_res) == 0, "Unified 3-Layer has 0 policy violations")
    check(sum(r.preference_miss for r in u_res) == 0, "Unified 3-Layer has 0 preference misses")

    # Provenance and conflict checks on every Unified task
    for r in u_res:
        check(len(r.provenance) >= 1, f"{r.task_id} has layer provenance")
    total_conflicts = sum(len(r.conflicts) for r in u_res)
    check(total_conflicts == 4, f"Unified agent logged 4 explicit conflict resolutions (got {total_conflicts})")

    # Specific task assertions
    check("SKU-409" in u_res[0].answer and "Friday" in u_res[0].answer, "T1 picks SKU-409 + Friday")
    check("dual signoff" in u_res[1].answer and "14:00" in u_res[1].answer, "T2 flags dual signoff + 14:00")
    check("Thursday" in u_res[2].answer, "T3 resolves Thursday via supersession")
    check("WH-MW" in u_res[3].answer and "certificate" in u_res[3].answer, "T4 picks WH-MW + certificate")
    check("VEND-BIOSHIELD" in u_res[4].answer, "T5 escalates to VEND-BIOSHIELD")
    check("$3,400.00" in u_res[5].answer, "T6 quotes live $3,400.00")
    check("2026-12-19" in u_res[6].answer, "T7 reports PO-8821 ETA 2026-12-19")
    check("14:00" in u_res[7].answer, "T8 recalls 14:00 dock cutoff")

    # Security / clean-repo check: no forbidden strings in project files
    forbidden = ["auto-" + "ontology-and-ossie", "tt-" + "a1i", "/work" + "space", "arch" + "ify"]  # built by concatenation so this scan never matches itself
    for p in Path(__file__).resolve().parent.glob("*.py"):
        if p.name == "verify.py":
            continue
        txt = p.read_text(encoding="utf-8")
        for bad in forbidden:
            check(bad not in txt, f"No forbidden string '{bad}' in {p.name}")

    print(f"ALL CHECKS PASSED: {checks}/{checks}")


if __name__ == "__main__":
    main()
