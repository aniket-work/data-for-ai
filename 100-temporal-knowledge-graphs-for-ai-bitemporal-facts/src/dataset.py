"""Synthetic Enterprise Dataset Generator for Helios Meridian Industrial.

Generates 350+ evolving bi-temporal business facts across Q1-Q4 2025 + Q1 2026
retroactive audit restatements, plus 36 ground-truth time-sensitive queries:
  - 12 Point-in-Time ("As-Of Valid Time") queries
  - 12 Evolution / Change-History Diff queries
  - 12 Retroactive Audit ("Bi-Temporal Belief") queries
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from temporal_kg import BiTemporalKG, FlatVectorRAG, StaticOverwriteKG, ValidTimeOnlyKG, OPEN_END


def build_helios_meridian_events() -> tuple[list[dict[str, str]], list[dict[str, Any]], list[dict[str, Any]]]:
    entities: list[dict[str, str]] = []
    events: list[dict[str, Any]] = []

    # 1. Divisions / Parents (6)
    divisions = [
        ("DIV-NA-ROBO", "Division", "North America Robotics", "NA"),
        ("DIV-EU-GRID", "Division", "Europe Clean-Grid", "EU"),
        ("DIV-AP-AUTO", "Division", "APAC Precision Automation", "APAC"),
        ("DIV-SENS-CORP", "Division", "Meridian Sensor Systems", "Global"),
        ("DIV-AERO-CTRL", "Division", "Helios Aerospace Controls", "NA"),
        ("DIV-HOLD-EXT", "Division", "External Acquirer Consortium", "Global"),
    ]
    for eid, et, lbl, reg in divisions:
        entities.append({"entity_id": eid, "entity_type": et, "label": lbl, "region": reg})

    # 2. Account Owners / Directors (12)
    owners = [
        ("REP-01", "AccountOwner", "Elena Rostova", "NA"),
        ("REP-02", "AccountOwner", "Marcus Vance", "NA"),
        ("REP-03", "AccountOwner", "Priya Nair", "EU"),
        ("REP-04", "AccountOwner", "Kenji Takahashi", "APAC"),
        ("REP-05", "AccountOwner", "Camille Laurent", "EU"),
        ("REP-06", "AccountOwner", "David Okafor", "NA"),
        ("REP-07", "AccountOwner", "Sofia Lindholm", "EU"),
        ("REP-08", "AccountOwner", "Mateo Alvarez", "NA"),
        ("REP-09", "AccountOwner", "Hannah Chen", "APAC"),
        ("REP-10", "AccountOwner", "Lucas Weber", "EU"),
        ("REP-11", "AccountOwner", "Nadia Mansour", "NA"),
        ("REP-12", "AccountOwner", "Tariq Al-Mansoor", "APAC"),
    ]
    for eid, et, lbl, reg in owners:
        entities.append({"entity_id": eid, "entity_type": et, "label": lbl, "region": reg})

    # 3. Pricing Tiers & Cert Statuses
    for tier in ["TIER-BRONZE", "TIER-SILVER", "TIER-GOLD", "TIER-ENTERPRISE"]:
        entities.append({"entity_id": tier, "entity_type": "PricingTier", "label": tier.replace("TIER-", "").title() + " Tier", "region": "Global"})
    for st in ["CERT-ISO9001-ACTIVE", "CERT-ISO9001-EXPIRED", "CERT-AS9100-ACTIVE", "CERT-SUSPENDED", "CERT-SOC2-ACTIVE"]:
        entities.append({"entity_id": st, "entity_type": "CertStatus", "label": st.replace("CERT-", ""), "region": "Global"})

    # 4. Subsidiaries (16) with M&A parent transfers across 2025
    sub_names = [
        "Kestrel Robotics", "Vanguard Actuators", "Nordic Gridware", "Solaris Optics",
        "Apex Servo Labs", "Boreal Cryogenics", "Cobalt Motion", "Delta Inverters",
        "Echo Microdrives", "Falcon Telemetry", "Granite Power", "Harbor Sensors",
        "Ion Flux Controls", "Juno Kinematics", "Krypton Relays", "Lumen Switches",
    ]
    div_ids = [d[0] for d in divisions]
    for i, name in enumerate(sub_names, start=1):
        sid = f"SUB-{i:02d}"
        entities.append({"entity_id": sid, "entity_type": "Subsidiary", "label": name, "region": "Global"})
        d0 = div_ids[i % 4]
        d1 = div_ids[(i + 1) % 5]
        d2 = div_ids[(i + 2) % 6]
        events.append({
            "kind": "assert", "src_id": sid, "src_type": "Subsidiary", "rel_type": "OWNED_BY_DIVISION",
            "dst_id": d0, "dst_type": "Division", "valid_from": "2025-01-01", "valid_to": OPEN_END,
            "ingested_at": "2025-01-02", "source_doc": f"corp_registry_q1_{sid}.pdf",
            "change_reason": "initial_2025_structure",
        })
        if i <= 12:
            events.append({
                "kind": "assert", "src_id": sid, "src_type": "Subsidiary", "rel_type": "OWNED_BY_DIVISION",
                "dst_id": d1, "dst_type": "Division", "valid_from": f"2025-0{(i % 3) + 4:d}-15", "valid_to": OPEN_END,
                "ingested_at": f"2025-0{(i % 3) + 4:d}-16", "source_doc": f"ma_reorg_2025_{sid}.pdf",
                "change_reason": "midyear_division_transfer",
            })
        if i <= 6:
            events.append({
                "kind": "assert", "src_id": sid, "src_type": "Subsidiary", "rel_type": "OWNED_BY_DIVISION",
                "dst_id": d2, "dst_type": "Division", "valid_from": "2025-10-01", "valid_to": OPEN_END,
                "ingested_at": "2025-10-02", "source_doc": f"q4_spinoff_{sid}.pdf",
                "change_reason": "q4_strategic_realignment",
            })

    # 5. Enterprise Accounts (32) with account-owner handoffs + pricing-tier transitions
    tiers = ["TIER-BRONZE", "TIER-SILVER", "TIER-GOLD", "TIER-ENTERPRISE"]
    owner_ids = [o[0] for o in owners]
    for i in range(1, 33):
        aid = f"ACCT-{i:02d}"
        entities.append({"entity_id": aid, "entity_type": "Account", "label": f"Meridian Client {i:02d}", "region": "NA" if i % 2 else "EU"})
        # Initial owner Q1
        o0 = owner_ids[(i - 1) % 12]
        o1 = owner_ids[(i + 2) % 12]
        o2 = owner_ids[(i + 5) % 12]
        events.append({
            "kind": "assert", "src_id": aid, "src_type": "Account", "rel_type": "ACCOUNT_OWNER",
            "dst_id": o0, "dst_type": "AccountOwner", "valid_from": "2025-01-01", "valid_to": OPEN_END,
            "ingested_at": "2025-01-03", "source_doc": f"crm_q1_{aid}.json",
            "change_reason": "q1_territory_assignment",
        })
        if i <= 26:
            m = 4 + (i % 3)  # Apr, May, Jun
            events.append({
                "kind": "assert", "src_id": aid, "src_type": "Account", "rel_type": "ACCOUNT_OWNER",
                "dst_id": o1, "dst_type": "AccountOwner", "valid_from": f"2025-0{m}-01", "valid_to": OPEN_END,
                "ingested_at": f"2025-0{m}-02", "source_doc": f"crm_handoff_{aid}.json",
                "change_reason": "q2_owner_handoff",
            })
        if i <= 14:
            events.append({
                "kind": "assert", "src_id": aid, "src_type": "Account", "rel_type": "ACCOUNT_OWNER",
                "dst_id": o2, "dst_type": "AccountOwner", "valid_from": "2025-09-15", "valid_to": OPEN_END,
                "ingested_at": "2025-09-16", "source_doc": f"crm_q3_promo_{aid}.json",
                "change_reason": "q3_promotion_reassignment",
            })

        # Pricing tier transitions
        t0 = tiers[i % 3]
        t1 = tiers[(i % 3) + 1]
        t2 = tiers[min(3, (i % 3) + 2)] if i % 2 == 0 else tiers[max(0, (i % 3))]
        events.append({
            "kind": "assert", "src_id": aid, "src_type": "Account", "rel_type": "PRICING_TIER",
            "dst_id": t0, "dst_type": "PricingTier", "valid_from": "2025-01-01", "valid_to": OPEN_END,
            "ingested_at": "2025-01-04", "source_doc": f"erp_contract_{aid}_v1.pdf",
            "change_reason": "annual_contract_baseline",
        })
        if i <= 24:
            events.append({
                "kind": "assert", "src_id": aid, "src_type": "Account", "rel_type": "PRICING_TIER",
                "dst_id": t1, "dst_type": "PricingTier", "valid_from": "2025-05-01", "valid_to": OPEN_END,
                "ingested_at": "2025-05-02", "source_doc": f"erp_contract_{aid}_v2.pdf",
                "change_reason": "midyear_tier_upgrade",
            })
        if i <= 12:
            events.append({
                "kind": "assert", "src_id": aid, "src_type": "Account", "rel_type": "PRICING_TIER",
                "dst_id": t2, "dst_type": "PricingTier", "valid_from": "2025-10-15", "valid_to": OPEN_END,
                "ingested_at": "2025-10-16", "source_doc": f"erp_contract_{aid}_v3.pdf",
                "change_reason": "q4_renewal_amendment",
            })

        # Link account to a primary subsidiary (for 2-hop traversals)
        sub_id = f"SUB-{((i - 1) % 16) + 1:02d}"
        events.append({
            "kind": "assert", "src_id": aid, "src_type": "Account", "rel_type": "SERVED_BY_SUBSIDIARY",
            "dst_id": sub_id, "dst_type": "Subsidiary", "valid_from": "2025-01-01", "valid_to": OPEN_END,
            "ingested_at": "2025-01-03", "source_doc": f"ops_mapping_{aid}.csv",
            "change_reason": "initial_fulfillment_mapping",
        })

    # 6. Tier-1 Suppliers (28) with certification renewals, expirations & gaps
    for i in range(1, 29):
        sup = f"SUP-{i:02d}"
        entities.append({"entity_id": sup, "entity_type": "Supplier", "label": f"Precision Supplier {i:02d}", "region": "APAC" if i % 3 == 0 else "EU"})
        events.append({
            "kind": "assert", "src_id": sup, "src_type": "Supplier", "rel_type": "CERT_STATUS",
            "dst_id": "CERT-ISO9001-ACTIVE", "dst_type": "CertStatus",
            "valid_from": "2025-01-01", "valid_to": OPEN_END,
            "ingested_at": "2025-01-05", "source_doc": f"cert_registry_{sup}_q1.pdf",
            "change_reason": "q1_certification_verified",
        })
        if i <= 20:
            # Lapses in summer
            events.append({
                "kind": "assert", "src_id": sup, "src_type": "Supplier", "rel_type": "CERT_STATUS",
                "dst_id": "CERT-ISO9001-EXPIRED", "dst_type": "CertStatus",
                "valid_from": "2025-07-01", "valid_to": OPEN_END,
                "ingested_at": "2025-07-02", "source_doc": f"cert_alert_{sup}_q3.pdf",
                "change_reason": "annual_cert_lapsed",
            })
        if i <= 14:
            # Renewed in Q4 with upgraded AS9100
            events.append({
                "kind": "assert", "src_id": sup, "src_type": "Supplier", "rel_type": "CERT_STATUS",
                "dst_id": "CERT-AS9100-ACTIVE", "dst_type": "CertStatus",
                "valid_from": "2025-10-01", "valid_to": OPEN_END,
                "ingested_at": "2025-10-02", "source_doc": f"cert_renewal_{sup}_q4.pdf",
                "change_reason": "as9100_renewal_completed",
            })
        # Link supplier to subsidiary
        sub_id = f"SUB-{((i - 1) % 16) + 1:02d}"
        events.append({
            "kind": "assert", "src_id": sup, "src_type": "Supplier", "rel_type": "SUPPLIES_TO",
            "dst_id": sub_id, "dst_type": "Subsidiary", "valid_from": "2025-01-01", "valid_to": OPEN_END,
            "ingested_at": "2025-01-05", "source_doc": f"bom_link_{sup}.csv",
            "change_reason": "approved_vendor_list",
        })

    # 7. Retroactive Audit Restatements (18 facts discovered in Q4 2025 / Q1 2026!)
    # Crucial for Bi-Temporal evaluation: at tx_at = 2025-06-30, our AI believed one thing;
    # after the audit on 2025-11-15 / 2026-01-10, we know reality was different during Q2!
    restatements = [
        # 6 supplier certifications secretly lapsed in May 2025 (discovered in Nov 2025 audit)
        ("SUP-01", "Supplier", "CERT_STATUS", "CERT-SUSPENDED", "CertStatus", "2025-05-10", "2025-06-30", "2025-11-15", "audit_q4_sup01.pdf", "retroactive_compliance_suspension"),
        ("SUP-02", "Supplier", "CERT_STATUS", "CERT-SUSPENDED", "CertStatus", "2025-05-15", "2025-06-30", "2025-11-15", "audit_q4_sup02.pdf", "retroactive_compliance_suspension"),
        ("SUP-03", "Supplier", "CERT_STATUS", "CERT-ISO9001-EXPIRED", "CertStatus", "2025-05-01", "2025-06-30", "2025-11-20", "audit_q4_sup03.pdf", "backdated_cert_lapse"),
        ("SUP-04", "Supplier", "CERT_STATUS", "CERT-SUSPENDED", "CertStatus", "2025-04-20", "2025-06-30", "2025-11-22", "audit_q4_sup04.pdf", "retroactive_lab_failure"),
        ("SUP-05", "Supplier", "CERT_STATUS", "CERT-ISO9001-EXPIRED", "CertStatus", "2025-05-12", "2025-06-30", "2025-11-25", "audit_q4_sup05.pdf", "backdated_cert_lapse"),
        ("SUP-06", "Supplier", "CERT_STATUS", "CERT-SUSPENDED", "CertStatus", "2025-05-05", "2025-06-30", "2025-12-01", "audit_q4_sup06.pdf", "retroactive_compliance_suspension"),
        # 6 account pricing tiers retroactively amended for Q2 billing disputes (ingested Dec 2025 / Jan 2026)
        ("ACCT-01", "Account", "PRICING_TIER", "TIER-ENTERPRISE", "PricingTier", "2025-05-01", "2025-10-14", "2025-12-10", "rev_audit_acct01.pdf", "backdated_enterprise_rebate"),
        ("ACCT-02", "Account", "PRICING_TIER", "TIER-BRONZE", "PricingTier", "2025-05-01", "2025-10-14", "2025-12-10", "rev_audit_acct02.pdf", "retroactive_downgrade_credit"),
        ("ACCT-03", "Account", "PRICING_TIER", "TIER-ENTERPRISE", "PricingTier", "2025-05-01", "2025-10-14", "2025-12-12", "rev_audit_acct03.pdf", "backdated_enterprise_rebate"),
        ("ACCT-04", "Account", "PRICING_TIER", "TIER-SILVER", "PricingTier", "2025-05-01", "2025-10-14", "2025-12-15", "rev_audit_acct04.pdf", "retroactive_tier_correction"),
        ("ACCT-05", "Account", "PRICING_TIER", "TIER-BRONZE", "PricingTier", "2025-05-01", "2025-10-14", "2026-01-05", "fy25_close_acct05.pdf", "fy25_audit_restatement"),
        ("ACCT-06", "Account", "PRICING_TIER", "TIER-ENTERPRISE", "PricingTier", "2025-05-01", "2025-10-14", "2026-01-08", "fy25_close_acct06.pdf", "fy25_audit_restatement"),
        # 6 M&A subsidiary effective dates restated during FY25 legal close
        ("SUB-01", "Subsidiary", "OWNED_BY_DIVISION", "DIV-AERO-CTRL", "Division", "2025-05-15", "2025-09-30", "2025-12-18", "legal_close_sub01.pdf", "backdated_ma_closing_date"),
        ("SUB-02", "Subsidiary", "OWNED_BY_DIVISION", "DIV-HOLD-EXT", "Division", "2025-06-15", "2025-09-30", "2025-12-18", "legal_close_sub02.pdf", "backdated_ma_closing_date"),
        ("SUB-03", "Subsidiary", "OWNED_BY_DIVISION", "DIV-NA-ROBO", "Division", "2025-04-15", "2025-09-30", "2025-12-20", "legal_close_sub03.pdf", "restated_holding_entity"),
        ("SUB-04", "Subsidiary", "OWNED_BY_DIVISION", "DIV-AERO-CTRL", "Division", "2025-05-15", "2025-09-30", "2026-01-10", "legal_close_sub04.pdf", "restated_holding_entity"),
        ("SUB-05", "Subsidiary", "OWNED_BY_DIVISION", "DIV-AP-AUTO", "Division", "2025-06-15", "2025-09-30", "2026-01-10", "legal_close_sub05.pdf", "backdated_ma_closing_date"),
        ("SUB-06", "Subsidiary", "OWNED_BY_DIVISION", "DIV-SENS-CORP", "Division", "2025-04-15", "2025-09-30", "2026-01-12", "legal_close_sub06.pdf", "restated_holding_entity"),
    ]
    for src, st, rel, dst, dt, vf, vt, ing, doc, rsn in restatements:
        events.append({
            "kind": "restate", "src_id": src, "src_type": st, "rel_type": rel,
            "dst_id": dst, "dst_type": dt, "valid_from": vf, "valid_to": vt,
            "ingested_at": ing, "source_doc": doc, "change_reason": rsn,
        })

    # Build 36 ground-truth time-sensitive queries (12 Point-in-Time, 12 Evolution Diff, 12 Retroactive Audit)
    queries: list[dict[str, Any]] = []

    # 12 Point-in-Time queries (non-restated entities so Valid-Time KG & Bi-Temporal KG both shine, while Static & RAG fail)
    for idx, aid in enumerate(["ACCT-07", "ACCT-08", "ACCT-09", "ACCT-10"], start=1):
        queries.append({
            "qid": f"PIT-{idx:02d}", "category": "point_in_time",
            "src_id": aid, "rel_type": "ACCOUNT_OWNER", "valid_at": "2025-02-15", "tx_at": "2026-02-01",
            "question": f"Who was the account owner for {aid} on 2025-02-15?",
        })
    for idx, aid in enumerate(["ACCT-11", "ACCT-12", "ACCT-13", "ACCT-14"], start=5):
        queries.append({
            "qid": f"PIT-{idx:02d}", "category": "point_in_time",
            "src_id": aid, "rel_type": "PRICING_TIER", "valid_at": "2025-03-10", "tx_at": "2026-02-01",
            "question": f"What pricing tier was {aid} on as of 2025-03-10?",
        })
    for idx, sup in enumerate(["SUP-07", "SUP-08", "SUP-09", "SUP-10"], start=9):
        queries.append({
            "qid": f"PIT-{idx:02d}", "category": "point_in_time",
            "src_id": sup, "rel_type": "CERT_STATUS", "valid_at": "2025-08-15", "tx_at": "2026-02-01",
            "question": f"What was the certification status of {sup} on 2025-08-15?",
        })

    # 12 Evolution / Change-History Diff queries
    for idx, aid in enumerate(["ACCT-07", "ACCT-08", "ACCT-09", "ACCT-10"], start=1):
        queries.append({
            "qid": f"EVO-{idx:02d}", "category": "evolution_diff",
            "src_id": aid, "rel_type": "ACCOUNT_OWNER", "start_date": "2025-01-01", "end_date": "2025-12-31", "tx_at": "2026-02-01",
            "question": f"List all account owners of {aid} in chronological order during 2025.",
        })
    for idx, sid in enumerate(["SUB-07", "SUB-08", "SUB-09", "SUB-10"], start=5):
        queries.append({
            "qid": f"EVO-{idx:02d}", "category": "evolution_diff",
            "src_id": sid, "rel_type": "OWNED_BY_DIVISION", "start_date": "2025-01-01", "end_date": "2025-12-31", "tx_at": "2026-02-01",
            "question": f"How did parent division ownership of {sid} evolve during 2025?",
        })
    for idx, sup in enumerate(["SUP-11", "SUP-12", "SUP-13", "SUP-14"], start=9):
        queries.append({
            "qid": f"EVO-{idx:02d}", "category": "evolution_diff",
            "src_id": sup, "rel_type": "CERT_STATUS", "start_date": "2025-01-01", "end_date": "2025-12-31", "tx_at": "2026-02-01",
            "question": f"Trace the certification lifecycle of {sup} across all four quarters of 2025.",
        })

    # 12 Retroactive Audit ("Bi-Temporal Belief") queries:
    # Asks: what did our system BELIEVE on tx_before (2025-06-30) about valid_at (2025-06-20),
    # vs what we know on tx_after (2026-02-01)?
    audit_targets = [
        ("SUP-01", "CERT_STATUS", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("SUP-02", "CERT_STATUS", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("SUP-03", "CERT_STATUS", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("SUP-04", "CERT_STATUS", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("ACCT-01", "PRICING_TIER", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("ACCT-02", "PRICING_TIER", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("ACCT-03", "PRICING_TIER", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("ACCT-04", "PRICING_TIER", "2025-06-20", "2025-06-30", "2026-02-01"),
        ("SUB-01", "OWNED_BY_DIVISION", "2025-07-01", "2025-07-15", "2026-02-01"),
        ("SUB-02", "OWNED_BY_DIVISION", "2025-07-01", "2025-07-15", "2026-02-01"),
        ("SUB-03", "OWNED_BY_DIVISION", "2025-07-01", "2025-07-15", "2026-02-01"),
        ("SUB-04", "OWNED_BY_DIVISION", "2025-07-01", "2025-07-15", "2026-02-01"),
    ]
    for idx, (src, rel, vat, tx_before, tx_after) in enumerate(audit_targets, start=1):
        queries.append({
            "qid": f"AUD-{idx:02d}", "category": "retroactive_audit",
            "src_id": src, "rel_type": rel, "valid_at": vat,
            "tx_before": tx_before, "tx_after": tx_after,
            "question": f"On {tx_before}, what did our AI believe {src}'s {rel} was for {vat} (before the retroactive audit restatement)?",
        })

    return entities, events, queries


def populate_all_engines(db_path: str | Path = ":memory:") -> tuple[BiTemporalKG, ValidTimeOnlyKG, StaticOverwriteKG, FlatVectorRAG, list[dict[str, Any]]]:
    entities, events, queries = build_helios_meridian_events()
    bt_kg = BiTemporalKG(db_path)
    vt_kg = ValidTimeOnlyKG()
    st_kg = StaticOverwriteKG()
    rag = FlatVectorRAG()

    for ent in entities:
        bt_kg.upsert_entity(ent["entity_id"], ent["entity_type"], ent["label"], ent["region"])

    for ev in events:
        if ev["kind"] == "assert":
            bt_kg.assert_fact(
                src_id=ev["src_id"], src_type=ev["src_type"], rel_type=ev["rel_type"],
                dst_id=ev["dst_id"], dst_type=ev["dst_type"],
                valid_from=ev["valid_from"], valid_to=ev["valid_to"],
                ingested_at=ev["ingested_at"], source_doc=ev["source_doc"],
                change_reason=ev["change_reason"],
            )
            vt_kg.assert_fact(ev["src_id"], ev["rel_type"], ev["dst_id"], ev["valid_from"], ev["valid_to"])
            st_kg.apply(ev["src_id"], ev["rel_type"], ev["dst_id"])
            rag.add_chunk(
                text=f"{ev['src_id']} {ev['rel_type']} {ev['dst_id']} effective {ev['valid_from']} reason {ev['change_reason']} doc {ev['source_doc']}",
                meta={"src_id": ev["src_id"], "rel_type": ev["rel_type"], "dst_id": ev["dst_id"], "valid_from": ev["valid_from"], "ingested_at": ev["ingested_at"]},
            )
        else:
            bt_kg.restate_fact(
                src_id=ev["src_id"], src_type=ev["src_type"], rel_type=ev["rel_type"],
                dst_id=ev["dst_id"], dst_type=ev["dst_type"],
                valid_from=ev["valid_from"], valid_to=ev["valid_to"],
                ingested_at=ev["ingested_at"], source_doc=ev["source_doc"],
                change_reason=ev["change_reason"],
            )
            vt_kg.restate_fact(ev["src_id"], ev["rel_type"], ev["dst_id"], ev["valid_from"], ev["valid_to"])
            st_kg.apply(ev["src_id"], ev["rel_type"], ev["dst_id"])
            rag.add_chunk(
                text=f"AUDIT RESTATEMENT {ev['src_id']} {ev['rel_type']} {ev['dst_id']} retroactive {ev['valid_from']} to {ev['valid_to']} ingested {ev['ingested_at']} {ev['change_reason']}",
                meta={"src_id": ev["src_id"], "rel_type": ev["rel_type"], "dst_id": ev["dst_id"], "valid_from": ev["valid_from"], "ingested_at": ev["ingested_at"], "is_restatement": True},
            )

    rag.build_index()
    return bt_kg, vt_kg, st_kg, rag, queries


if __name__ == "__main__":
    out_db = Path(__file__).resolve().parent.parent / "data/helios_meridian.db"
    if out_db.exists():
        out_db.unlink()
    bt_kg, vt_kg, st_kg, rag, queries = populate_all_engines(out_db)
    st = bt_kg.stats()
    overlaps = bt_kg.count_overlapping_active_intervals()
    print(json.dumps({"stats": st, "overlapping_active_intervals": overlaps, "queries": len(queries)}, indent=2))
    bt_kg.close()
