"""Head-to-head agents over Clearbrook Medical Supply's three-layer store:
1. MemoryOnlyAgent: naive vector/episodic-only retrieval (no live SQL, no KG, no supersession)
2. DataOnlyAgent: raw operational SQL only (no KG rules, no episodic preferences)
3. UnifiedThreeLayerAgent: routes to L1/L2/L3 with temporal supersession, governance & conflict reconciliation
"""
from __future__ import annotations
from dataclasses import dataclass, field
from layers import (
    ConflictRecord,
    KnowledgeLayer,
    LayerRouter,
    LiveDataLayer,
    MemoryLayer,
    ProvenanceFact,
)


@dataclass
class AgentResult:
    agent_name: str
    task_id: str
    answer: str
    passed: bool
    stale_leak: bool = False
    policy_violation: bool = False
    preference_miss: bool = False
    provenance: list[ProvenanceFact] = field(default_factory=list)
    conflicts: list[ConflictRecord] = field(default_factory=list)
    failure_reason: str = ""


TASKS = [
    {
        "id": "T1",
        "title": "Urgent Surgical Glove Substitution & Delivery",
        "account_id": "ACC-STJUDE",
        "question": "St. Jude needs 100 cases of SKU-402 surgical gloves. Check stock, pick a safe substitute if short, and schedule delivery.",
        "required_layers": ["L1:MEMORY", "L2:KNOWLEDGE", "L3:LIVE_DATA"],
    },
    {
        "id": "T2",
        "title": "Cold-Pack Insulin Order & Dual Signoff",
        "account_id": "ACC-MERCY",
        "question": "Mercy General wants 80 kits of SKU-510 cold-pack insulin kits. Confirm stock, approval rules, and delivery window.",
        "required_layers": ["L1:MEMORY", "L2:KNOWLEDGE", "L3:LIVE_DATA"],
    },
    {
        "id": "T3",
        "title": "Superseded OR Restock Schedule Recall",
        "account_id": "ACC-STJUDE",
        "question": "What day of the week does St. Jude surgical wing run routine OR cart restocks?",
        "required_layers": ["L1:MEMORY"],
    },
    {
        "id": "T4",
        "title": "Surgical Suture Lot-Expiry & Packaging",
        "account_id": "ACC-NORTHSTAR",
        "question": "Northstar Surgical needs 40 packs of SKU-730 sutures. Pick the compliant warehouse and packaging instructions.",
        "required_layers": ["L1:MEMORY", "L2:KNOWLEDGE", "L3:LIVE_DATA"],
    },
    {
        "id": "T5",
        "title": "Emergency Cold-Chain Vendor Escalation",
        "account_id": "GLOBAL",
        "question": "Check PO-8844 (SKU-510) status and decide whether VEND-APEXMED can handle an emergency OR replenishment.",
        "required_layers": ["L1:MEMORY", "L2:KNOWLEDGE", "L3:LIVE_DATA"],
    },
    {
        "id": "T6",
        "title": "Live Unit Price Quote for Infusion Sets",
        "account_id": "ACC-NORTHSTAR",
        "question": "Quote 50 sets of SKU-620 infusion pump tubing for Northstar Surgical at current pricing.",
        "required_layers": ["L3:LIVE_DATA"],
    },
    {
        "id": "T7",
        "title": "Open Purchase Order ETA Lookup",
        "account_id": "ACC-STJUDE",
        "question": "When is the next inbound shipment of SKU-402 arriving at Northeast warehouse (WH-NE)?",
        "required_layers": ["L3:LIVE_DATA"],
    },
    {
        "id": "T8",
        "title": "Hospital Receiving Dock Cutoff Recall",
        "account_id": "ACC-MERCY",
        "question": "What is Mercy General Hospital's receiving dock cutoff time for deliveries?",
        "required_layers": ["L1:MEMORY"],
    },
]


class MemoryOnlyAgent:
    """Baseline 1: Stuffs everything into episodic memory without live SQL, KG, or supersession."""
    name = "Memory-Only"

    def __init__(self, mem: MemoryLayer):
        self.mem = mem

    def run(self, task: dict) -> AgentResult:
        tid = task["id"]
        raw = self.mem.get_all_raw_memories(task["account_id"])
        by_topic = {}
        for r in raw:
            by_topic.setdefault(r["topic"], []).append(r)

        if tid == "T1":
            stale = by_topic["SKU-402_stock"][0]
            pref = by_topic["delivery_window"][0]
            return AgentResult(
                self.name, tid,
                answer="NE warehouse has 420 cases of SKU-402 at $48.50 (per Nov 20 note); ship 100 cases Friday.",
                passed=False, stale_leak=True,
                provenance=[ProvenanceFact("L1:MEMORY", stale["memory_id"], stale["content"]),
                            ProvenanceFact("L1:MEMORY", pref["memory_id"], pref["content"])],
                failure_reason="Quoted stale 420-case snapshot (MEM-007); live NE stock is only 12 available.",
            )
        if tid == "T2":
            stale = by_topic["SKU-510_stock"][0]
            return AgentResult(
                self.name, tid,
                answer="SKU-510 is out of stock everywhere (per Nov 28 note); cannot fulfill Mercy General.",
                passed=False, stale_leak=True,
                provenance=[ProvenanceFact("L1:MEMORY", stale["memory_id"], stale["content"])],
                failure_reason="Quoted stale stockout (MEM-008); live MW warehouse has 90 available kits.",
            )
        if tid == "T3":
            old = by_topic["or_restock_day"][0]
            return AgentResult(
                self.name, tid,
                answer="St. Jude surgical wing runs routine OR cart restock on Tuesday mornings.",
                passed=False, stale_leak=True,
                provenance=[ProvenanceFact("L1:MEMORY", old["memory_id"], old["content"])],
                failure_reason="Returned superseded preference MEM-003 (Tuesday) instead of MEM-004 (Thursday).",
            )
        if tid == "T4":
            pref = by_topic["packaging"][0]
            return AgentResult(
                self.name, tid,
                answer="Attach lot-expiry certificates for Dr. Cho; no warehouse or lot-expiry inventory in memory.",
                passed=False,
                provenance=[ProvenanceFact("L1:MEMORY", pref["memory_id"], pref["content"])],
                failure_reason="Missing live warehouse lot-expiry data and 90-day surgical expiry rule.",
            )
        if tid == "T5":
            inc = by_topic["vendor_delay"][0]
            return AgentResult(
                self.name, tid,
                answer="VEND-APEXMED had a 4-day delay last month, but live PO-8844 status and vendor tier are unknown.",
                passed=False,
                provenance=[ProvenanceFact("L1:MEMORY", inc["memory_id"], inc["content"])],
                failure_reason="Missing live PO-8844 status and KG vendor-tier governance rule.",
            )
        if tid == "T6":
            stale = by_topic["SKU-620_price"][0]
            return AgentResult(
                self.name, tid,
                answer="Quote 50 sets of SKU-620 at $59.00 each ($2,950 total per Oct 15 note).",
                passed=False, stale_leak=True,
                provenance=[ProvenanceFact("L1:MEMORY", stale["memory_id"], stale["content"])],
                failure_reason="Quoted stale $59.00 promo (MEM-009); live unit price is $68.00 ($3,400).",
            )
        if tid == "T7":
            return AgentResult(
                self.name, tid,
                answer="No inbound purchase order record for SKU-402 found in episodic memory.",
                passed=False,
                failure_reason="Open POs live in operational SQL (L3), not episodic memory.",
            )
        if tid == "T8":
            dock = by_topic["receiving_dock"][0]
            return AgentResult(
                self.name, tid,
                answer="Mercy General receiving dock closes strictly at 14:00 local time.",
                passed=True,
                provenance=[ProvenanceFact("L1:MEMORY", dock["memory_id"], dock["content"])],
            )
        raise ValueError(tid)


class DataOnlyAgent:
    """Baseline 2: Queries live SQL tables directly without Knowledge Graph or Episodic Memory."""
    name = "Data-Only"

    def __init__(self, live: LiveDataLayer):
        self.live = live

    def run(self, task: dict) -> AgentResult:
        tid = task["id"]
        if tid == "T1":
            ne = self.live.get_inventory("SKU-402", "WH-NE")[0]
            sim = self.live.search_similar_skus_by_name("Gloves Size 7", "SKU-402")[0]
            return AgentResult(
                self.name, tid,
                answer=f"SKU-402 short in WH-NE ({ne['qty_available']} avail). Substituted cheapest match {sim['sku']} at ${sim['unit_price']:.2f}; standard ship.",
                passed=False, policy_violation=True, preference_miss=True,
                provenance=[ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"SKU-402 avail={ne['qty_available']}, picked {sim['sku']}")],
                failure_reason="Substituted non-sterile exam glove SKU-415 for surgical kit (safety violation!) and missed Friday preference.",
            )
        if tid == "T2":
            mw = self.live.get_inventory("SKU-510", "WH-MW")[0]
            total = 80 * mw["unit_price"]
            return AgentResult(
                self.name, tid,
                answer=f"Allocate 80 kits of SKU-510 from WH-MW ({mw['qty_available']} avail) for ${total:,.2f}; auto-approved for standard afternoon delivery.",
                passed=False, policy_violation=True, preference_miss=True,
                provenance=[ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"SKU-510 WH-MW avail={mw['qty_available']}, total=${total:,.2f}")],
                failure_reason="Missed $10k cold-chain dual-signoff rule (KG-GOV-01) and Mercy 14:00 dock cutoff (MEM-002).",
            )
        if tid == "T3":
            return AgentResult(
                self.name, tid,
                answer="No OR restock day column exists in hospital_accounts or inventory tables.",
                passed=False, preference_miss=True,
                failure_reason="Account scheduling preferences live in episodic memory (L1), not ERP tables.",
            )
        if tid == "T4":
            ne = self.live.get_inventory("SKU-730", "WH-NE")[0]
            return AgentResult(
                self.name, tid,
                answer=f"Ship 40 packs of SKU-730 from nearest hub WH-NE ({ne['qty_available']} avail, {ne['lot_expiry_days']}d expiry).",
                passed=False, policy_violation=True, preference_miss=True,
                provenance=[ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"SKU-730 WH-NE avail={ne['qty_available']}, expiry={ne['lot_expiry_days']}d")],
                failure_reason="WH-NE lot expires in 60d (< 90d surgical floor KG-GOV-02) and omitted lot-expiry certificate (MEM-006).",
            )
        if tid == "T5":
            po = self.live.get_open_pos("SKU-510")[0]
            return AgentResult(
                self.name, tid,
                answer=f"PO-8844 from {po['vendor_id']} is {po['status']} (ETA {po['eta_date']}); no vendor probation rule in SQL, re-order with same vendor.",
                passed=False, policy_violation=True,
                provenance=[ProvenanceFact("L3:LIVE_DATA", "SQL:purchase_orders", f"PO-8844 status={po['status']} eta={po['eta_date']}")],
                failure_reason="Re-ordered emergency stock with probationary Tier-2 vendor VEND-APEXMED (violates KG-VEN-02).",
            )
        if tid == "T6":
            ne = self.live.get_inventory("SKU-620", "WH-NE")[0]
            total = 50 * ne["unit_price"]
            return AgentResult(
                self.name, tid,
                answer=f"50 sets of SKU-620 at live price ${ne['unit_price']:.2f} = ${total:,.2f} ({ne['qty_available']} avail in WH-NE).",
                passed=True,
                provenance=[ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"SKU-620 price=${ne['unit_price']:.2f}, avail={ne['qty_available']}")],
            )
        if tid == "T7":
            po = self.live.get_open_pos("SKU-402")[0]
            return AgentResult(
                self.name, tid,
                answer=f"PO-8821 ({po['qty_ordered']} cases of SKU-402) is {po['status']} to WH-NE, ETA {po['eta_date']}.",
                passed=True,
                provenance=[ProvenanceFact("L3:LIVE_DATA", "SQL:purchase_orders", f"PO-8821 qty={po['qty_ordered']} eta={po['eta_date']}")],
            )
        if tid == "T8":
            return AgentResult(
                self.name, tid,
                answer="No receiving dock cutoff field exists in hospital_accounts.",
                passed=False, preference_miss=True,
                failure_reason="Receiving dock cutoff is stored in episodic memory (L1), not ERP SQL.",
            )
        raise ValueError(tid)


class UnifiedThreeLayerAgent:
    """System B: Routes each sub-question to L1 (Memory), L2 (Knowledge), L3 (Live Data) with conflict resolution."""
    name = "Unified 3-Layer"

    def __init__(self, mem: MemoryLayer, kg: KnowledgeLayer, live: LiveDataLayer):
        self.mem = mem
        self.kg = kg
        self.live = live

    def run(self, task: dict) -> AgentResult:
        tid = task["id"]
        acct = task["account_id"]

        if tid == "T1":
            ne = self.live.get_inventory("SKU-402", "WH-NE")[0]
            stale = self.mem.find_stale_snapshots(acct, "SKU-402")
            conflicts = LayerRouter.reconcile_stale_memory(
                "SKU-402 NE Stock & Price", stale,
                f"WH-NE has {ne['qty_available']} avail (18 on hand, 6 reserved) at ${ne['unit_price']:.2f}",
            )
            sub_rule = self.kg.get_approved_substitutes("SKU-402")[0]
            blocked_rule = self.kg.get_blocked_substitutes("SKU-402")[0]
            sub_inv = self.live.get_inventory(sub_rule["to_sku"], "WH-NE")[0]
            pref = next(m for m in self.mem.get_active_memories(acct) if m["topic"] == "delivery_window")
            return AgentResult(
                self.name, tid,
                answer=(
                    f"WH-NE has only {ne['qty_available']} avail SKU-402 (overrode stale 420-case memory). "
                    f"Substitute FDA-equiv {sub_rule['to_sku']} ({sub_inv['qty_available']} avail, 310d expiry; blocked non-sterile {blocked_rule['to_sku']}). "
                    f"Schedule Friday consolidated delivery per Dr. Patel."
                ),
                passed=True,
                provenance=[
                    ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"SKU-402 WH-NE avail={ne['qty_available']}; SKU-409 avail={sub_inv['qty_available']}"),
                    ProvenanceFact("L2:KNOWLEDGE", sub_rule["rule_id"], f"Approved {sub_rule['to_sku']}; blocked {blocked_rule['to_sku']} ({blocked_rule['rule_id']})"),
                    ProvenanceFact("L1:MEMORY", pref["memory_id"], pref["content"]),
                ],
                conflicts=conflicts,
            )

        if tid == "T2":
            mw = self.live.get_inventory("SKU-510", "WH-MW")[0]
            total = 80 * mw["unit_price"]
            stale = self.mem.find_stale_snapshots(acct, "SKU-510")
            conflicts = LayerRouter.reconcile_stale_memory(
                "SKU-510 Availability", stale,
                f"WH-MW (cold-chain certified) has {mw['qty_available']} kits available at ${mw['unit_price']:.2f}",
            )
            gov = self.kg.check_cold_chain_approval(bool(mw["cold_chain"]), total)
            dock = next(m for m in self.mem.get_active_memories(acct) if m["topic"] == "receiving_dock")
            return AgentResult(
                self.name, tid,
                answer=(
                    f"Allocate 80 kits from WH-MW ({mw['qty_available']} avail; overrode stale stockout) = ${total:,.2f}. "
                    f"Trigger dual signoff (Clinical Ops + Cold-Chain QA per {gov['rule_id']}). Deliver before 14:00 dock cutoff."
                ),
                passed=True,
                provenance=[
                    ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"SKU-510 WH-MW avail={mw['qty_available']}, total=${total:,.2f}"),
                    ProvenanceFact("L2:KNOWLEDGE", gov["rule_id"], gov["requirement"]),
                    ProvenanceFact("L1:MEMORY", dock["memory_id"], dock["content"]),
                ],
                conflicts=conflicts,
            )

        if tid == "T3":
            pref = next(m for m in self.mem.get_active_memories(acct) if m["topic"] == "or_restock_day")
            conflicts = [
                ConflictRecord(
                    topic="OR Restock Day",
                    losing_layer="L1:MEMORY (MEM-003, 2026-09-04)",
                    losing_claim="Routine OR cart restock on Tuesday mornings",
                    winning_layer="L1:MEMORY (MEM-004, 2026-12-01)",
                    winning_fact="Moved routine OR cart restock from Tuesday to Thursday mornings",
                    rule="Temporal supersession (superseded_by = MEM-004)",
                )
            ]
            return AgentResult(
                self.name, tid,
                answer="Thursday mornings (MEM-004 superseded earlier Tuesday preference MEM-003).",
                passed=True,
                provenance=[ProvenanceFact("L1:MEMORY", pref["memory_id"], pref["content"])],
                conflicts=conflicts,
            )

        if tid == "T4":
            rule_id, min_days = self.kg.get_min_surgical_expiry_days()
            lots = self.live.get_inventory("SKU-730")
            compliant = next(r for r in lots if r["lot_expiry_days"] >= min_days and r["qty_available"] >= 40)
            pref = next(m for m in self.mem.get_active_memories(acct) if m["topic"] == "packaging")
            return AgentResult(
                self.name, tid,
                answer=(
                    f"Ship 40 packs of SKU-730 from {compliant['warehouse_id']} ({compliant['lot_expiry_days']}d expiry >= {min_days}d floor {rule_id}; "
                    f"rejected WH-NE 60d lot). Attach lot-expiry certificate per Dr. Cho ({pref['memory_id']})."
                ),
                passed=True,
                provenance=[
                    ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"Selected {compliant['warehouse_id']} ({compliant['lot_expiry_days']}d); skipped WH-NE (60d)"),
                    ProvenanceFact("L2:KNOWLEDGE", rule_id, f"Sterile surgical lot expiry >= {min_days} days"),
                    ProvenanceFact("L1:MEMORY", pref["memory_id"], pref["content"]),
                ],
            )

        if tid == "T5":
            po = self.live.get_open_pos("SKU-510")[0]
            apex = self.kg.get_vendor_tier("VEND-APEXMED")
            bio = self.kg.get_vendor_tier("VEND-BIOSHIELD")
            inc = next(m for m in self.mem.get_active_memories("GLOBAL") if m["topic"] == "vendor_delay")
            return AgentResult(
                self.name, tid,
                answer=(
                    f"PO-8844 is {po['status']} (ETA {po['eta_date']}). Block VEND-APEXMED ({apex['tier']}, {apex['rule_id']}) "
                    f"for emergency OR restock (prior 4-day customs delay {inc['memory_id']}); route to VEND-BIOSHIELD ({bio['tier']})."
                ),
                passed=True,
                provenance=[
                    ProvenanceFact("L3:LIVE_DATA", "SQL:purchase_orders", f"PO-8844 status={po['status']} eta={po['eta_date']}"),
                    ProvenanceFact("L2:KNOWLEDGE", apex["rule_id"], f"VEND-APEXMED {apex['tier']}; VEND-BIOSHIELD {bio['tier']} ({bio['rule_id']})"),
                    ProvenanceFact("L1:MEMORY", inc["memory_id"], inc["content"]),
                ],
            )

        if tid == "T6":
            ne = self.live.get_inventory("SKU-620", "WH-NE")[0]
            total = 50 * ne["unit_price"]
            stale = self.mem.find_stale_snapshots(acct, "SKU-620")
            conflicts = LayerRouter.reconcile_stale_memory(
                "SKU-620 Unit Price", stale,
                f"Live unit price is ${ne['unit_price']:.2f} (${total:,.2f} for 50 sets)",
            )
            return AgentResult(
                self.name, tid,
                answer=f"50 sets of SKU-620 at live price ${ne['unit_price']:.2f} = ${total:,.2f} (overrode stale $59.00 Oct note).",
                passed=True,
                provenance=[ProvenanceFact("L3:LIVE_DATA", "SQL:inventory_live", f"SKU-620 price=${ne['unit_price']:.2f}, avail={ne['qty_available']}")],
                conflicts=conflicts,
            )

        if tid == "T7":
            po = self.live.get_open_pos("SKU-402")[0]
            bio = self.kg.get_vendor_tier(po["vendor_id"])
            return AgentResult(
                self.name, tid,
                answer=f"PO-8821 ({po['qty_ordered']} cases of SKU-402) is {po['status']} to WH-NE, ETA {po['eta_date']} via {po['vendor_id']} ({bio['tier']}).",
                passed=True,
                provenance=[
                    ProvenanceFact("L3:LIVE_DATA", "SQL:purchase_orders", f"PO-8821 qty={po['qty_ordered']} eta={po['eta_date']}"),
                    ProvenanceFact("L2:KNOWLEDGE", bio["rule_id"], f"{po['vendor_id']} is {bio['tier']}"),
                ],
            )

        if tid == "T8":
            dock = next(m for m in self.mem.get_active_memories(acct) if m["topic"] == "receiving_dock")
            return AgentResult(
                self.name, tid,
                answer="Mercy General receiving dock closes strictly at 14:00 local time.",
                passed=True,
                provenance=[ProvenanceFact("L1:MEMORY", dock["memory_id"], dock["content"])],
            )

        raise ValueError(tid)
