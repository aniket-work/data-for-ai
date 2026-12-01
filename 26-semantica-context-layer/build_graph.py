#!/usr/bin/env python3
"""Build the Bramble Airworks context graph for Lesson 26.

Everything here is fictional and runs locally. No API keys are required.
"""

from __future__ import annotations

from pathlib import Path
import logging
logging.getLogger("semantica").setLevel(logging.ERROR)

from semantica.context import ContextGraph

HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "context_graph.json"

# Fictional independent MRO. Aircraft ids are made up (BA- prefix).
# People are staff ids only.


IN_SERVICE_FROM = "2025-01-01T00:00:00"
IN_FORCE_UNTIL = "2026-12-31T23:59:59"


def build() -> ContextGraph:
    g = ContextGraph()
    g.graph_id = "bramble-airworks-context"

    # ----- Organization & places -----
    g.add_node(
        "ORG-BRAMBLE",
        "organization",
        content="Bramble Airworks",
        role="independent MRO",
        airfield="Fictional Ridgefield Municipal",
        valid_from=IN_SERVICE_FROM,
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_node(
        "HANGAR-B",
        "hangar",
        content="Hangar B",
        bay_count=4,
        door_height_m=8.5,
        valid_from=IN_SERVICE_FROM,
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_edge("ORG-BRAMBLE", "HANGAR-B", "operates")

    # ----- Aircraft -----
    aircraft = [
        ("AC-482", "BA-482", "KW-200 twin turboprop", 6420, "in_service"),
        ("AC-517", "BA-517", "KW-200 twin turboprop", 3180, "in_service"),
        ("AC-390", "BA-390", "KW-100 twin turboprop", 9105, "in_service"),
        ("AC-221", "BA-221", "KW-100 twin turboprop", 12040, "in_service"),
    ]
    for node_id, tail, typ, hours, status in aircraft:
        g.add_node(
            node_id,
            "aircraft",
            content=f"Aircraft {tail}",
            tail=tail,
            type=typ,
            total_hours=hours,
            status=status,
            valid_from=IN_SERVICE_FROM,
            valid_until=IN_FORCE_UNTIL,
        )
        g.add_edge("ORG-BRAMBLE", node_id, "maintains")
        g.add_edge(node_id, "HANGAR-B", "based_at")

    # ----- Staff (ids only) -----
    staff = [
        ("TECH-14", "technician", "airframe and hydraulics"),
        ("TECH-09", "technician", "powerplant"),
        ("INSP-03", "inspector", "quality and airworthiness release"),
    ]
    for node_id, role, specialty in staff:
        g.add_node(node_id, "staff", content=node_id, role=role, specialty=specialty, valid_from=IN_SERVICE_FROM, valid_until=IN_FORCE_UNTIL)
        g.add_edge("ORG-BRAMBLE", node_id, "employs")

    # ----- Parts -----
    g.add_node(
        "PT-HP77",
        "part",
        content="Hydraulic pump assembly HP-77",
        family="HP-77",
        serial="HP77-1844",
        installed_on="AC-482",
        valid_from=IN_SERVICE_FROM,
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_node(
        "PT-HP77-B",
        "part",
        content="Hydraulic pump assembly HP-77",
        family="HP-77",
        serial="HP77-0912",
        installed_on="AC-390",
        valid_from=IN_SERVICE_FROM,
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_node(
        "PT-OR12",
        "part",
        content="O-ring kit OR-12",
        family="OR-12",
        fits="HP-77",
        valid_from=IN_SERVICE_FROM,
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_edge("AC-482", "PT-HP77", "has_installed")
    g.add_edge("AC-390", "PT-HP77-B", "has_installed")
    g.add_edge("PT-OR12", "PT-HP77", "fits")

    # ----- Manuals / policy versions (validity windows matter) -----
    g.add_node(
        "MEL-V2",
        "manual",
        content="Minimum Equipment List v2",
        version="2",
        rule="Hydraulic pump seepage may be deferred for 50 flight hours.",
        valid_from="2025-01-01T00:00:00",
        valid_until="2026-09-30T23:59:59",
    )
    g.add_node(
        "MEL-V3",
        "manual",
        content="Minimum Equipment List v3",
        version="3",
        rule="Deferral is not allowed for HP-77 seepage once AD-2026-14 is in force.",
        valid_from="2026-10-01T00:00:00",
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_edge("MEL-V3", "MEL-V2", "supersedes")
    g.add_edge("ORG-BRAMBLE", "MEL-V2", "governed_by")
    g.add_edge("ORG-BRAMBLE", "MEL-V3", "governed_by")

    # ----- Airworthiness directives -----
    g.add_node(
        "AD-2025-09",
        "directive",
        content="AD-2025-09: inspect HP-77 fittings at 200-hour intervals",
        authority="fictional civil aviation notice",
        valid_from="2025-03-01T00:00:00",
        valid_until="2026-09-30T23:59:59",
    )
    g.add_node(
        "AD-2026-14",
        "directive",
        content="AD-2026-14: replace or ground HP-77 family if seepage is found, within 10 flight hours",
        authority="fictional civil aviation notice",
        limit_hours=10,
        valid_from="2026-10-01T00:00:00",
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_edge("AD-2026-14", "AD-2025-09", "supersedes")
    g.add_edge("AD-2026-14", "PT-HP77", "applies_to")
    g.add_edge("AD-2026-14", "PT-HP77-B", "applies_to")
    g.add_edge("AD-2025-09", "PT-HP77", "applies_to")
    g.add_edge("AD-2025-09", "PT-HP77-B", "applies_to")

    # ----- Work orders -----
    g.add_node(
        "WO-4390",
        "work_order",
        content="WO-4390: hydraulic pump seepage on BA-390",
        found="2026-08-10",
        finding="slow seepage at the rear fitting",
        status="closed",
        valid_from="2026-08-10T08:00:00",
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_edge("WO-4390", "AC-390", "on_aircraft")
    g.add_edge("WO-4390", "PT-HP77-B", "involves_part")
    g.add_edge("TECH-09", "WO-4390", "opened")

    g.add_node(
        "WO-4421",
        "work_order",
        content="WO-4421: scheduled 100-hour inspection on BA-517",
        found="2026-11-17",
        finding="no hydraulic defects",
        status="open",
        valid_from="2026-11-17T09:00:00",
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_edge("WO-4421", "AC-517", "on_aircraft")
    g.add_edge("TECH-09", "WO-4421", "assigned_to")

    g.add_node(
        "WO-4418",
        "work_order",
        content="WO-4418: hydraulic pump seepage on BA-482",
        found="2026-11-18",
        finding="seepage at the rear fitting of pump HP77-1844",
        hours_since_finding=6,
        status="open",
        valid_from="2026-11-18T15:40:00",
        valid_until=IN_FORCE_UNTIL,
    )
    g.add_edge("WO-4418", "AC-482", "on_aircraft")
    g.add_edge("WO-4418", "PT-HP77", "involves_part")
    g.add_edge("TECH-14", "WO-4418", "opened")
    g.add_edge("WO-4418", "HANGAR-B", "located_in")

    # ----- Evidence documents (fictional, short quotes) -----
    docs = [
        (
            "DOC-MEL-V2",
            "MEL v2 section 29-21",
            "Hydraulic pump seepage may be deferred for 50 flight hours with a daily leak check.",
            "MEL-V2",
            "2025-01-01T00:00:00",
            "2026-09-30T23:59:59",
        ),
        (
            "DOC-MEL-V3",
            "MEL v3 section 29-21",
            "Deferral is not allowed for HP-77 family seepage while AD-2026-14 is in force.",
            "MEL-V3",
            "2026-10-01T00:00:00",
            None,
        ),
        (
            "DOC-AD-2026-14",
            "AD-2026-14 notice",
            "If seepage is found on an HP-77 family pump, replace the assembly or ground the aircraft within 10 flight hours.",
            "AD-2026-14",
            "2026-10-01T00:00:00",
            None,
        ),
        (
            "DOC-WO-4418",
            "WO-4418 technician note",
            "BA-482, Hangar B: seepage at the rear fitting of pump serial HP77-1844. Six hours flown since the finding.",
            "WO-4418",
            "2026-11-18T15:40:00",
            None,
        ),
        (
            "DOC-WO-4390",
            "WO-4390 technician note",
            "BA-390: slow seepage at the rear fitting. Daily leak check started.",
            "WO-4390",
            "2026-08-10T08:00:00",
            None,
        ),
    ]
    for doc_id, title, quote, about, vf, vu in docs:
        kwargs = {"title": title, "quote": quote, "valid_from": vf, "valid_until": vu or IN_FORCE_UNTIL}
        g.add_node(doc_id, "document", content=title, **kwargs)
        g.add_edge(doc_id, about, "describes")

    # ----- Decisions (added as first-class nodes; 0.7.0 record_decision
    # always assigns a UUID, which is harder to follow in the Explorer UI.)
    def add_decision(
        decision_id,
        category,
        scenario,
        reasoning,
        outcome,
        confidence,
        entities,
        decision_maker,
        valid_from,
        valid_until=IN_FORCE_UNTIL,
        **props,
    ):
        kwargs = dict(
            category=category,
            scenario=scenario,
            reasoning=reasoning,
            outcome=outcome,
            confidence=confidence,
            decision_maker=decision_maker,
            timestamp=valid_from,
            recorded_at=valid_from,
            valid_from=valid_from,
            **props,
        )
        if valid_until:
            kwargs["valid_until"] = valid_until
        g.add_node(decision_id, "decision", content=scenario, **kwargs)
        for entity in entities:
            g.add_edge(decision_id, entity, "involves")
        g.add_edge(decision_maker, decision_id, "approved")
        return decision_id

    add_decision(
        "DEC-118",
        category="deferral",
        scenario="WO-4390 hydraulic pump seepage on BA-390, August 2026",
        reasoning="MEL v2 allowed a 50-hour deferral with a daily leak check. AD-2026-14 was not yet in force.",
        outcome="DEFER",
        confidence=0.86,
        entities=["WO-4390", "AC-390", "PT-HP77-B", "MEL-V2"],
        decision_maker="INSP-03",
        valid_from="2026-08-12T11:00:00",
        valid_until="2026-10-03T09:00:00",
        policy="MEL-V2",
        status="overturned",
    )
    g.add_edge("DEC-118", "DOC-MEL-V2", "cited")
    g.add_edge("DEC-118", "DOC-WO-4390", "cited")

    add_decision(
        "DEC-121",
        category="review",
        scenario="Review of DEC-118 after AD-2026-14 took effect",
        reasoning="MEL v3 and AD-2026-14 withdraw the 50-hour deferral. The earlier deferral cannot be used as a precedent.",
        outcome="OVERTURN",
        confidence=0.95,
        entities=["DEC-118", "WO-4390", "AC-390", "AD-2026-14", "MEL-V3"],
        decision_maker="INSP-03",
        valid_from="2026-10-03T09:00:00",
        policy="MEL-V3",
        status="in_force",
    )
    g.add_edge("DEC-121", "DEC-118", "overturns")
    g.add_edge("DEC-121", "AD-2026-14", "cited")
    g.add_edge("DEC-121", "DOC-MEL-V3", "cited")

    add_decision(
        "DEC-140",
        category="airworthiness",
        scenario="WO-4418 hydraulic pump seepage on BA-482, six hours since the finding",
        reasoning=(
            "AD-2026-14 is in force and applies to pump family HP-77. "
            "MEL v3 forbids deferral. The August deferral (DEC-118) was overturned by DEC-121 "
            "and is not a valid precedent. Six of the 10 allowed flight hours have already been used, "
            "so the aircraft is grounded until the pump is replaced."
        ),
        outcome="GROUND",
        confidence=0.97,
        entities=["WO-4418", "AC-482", "PT-HP77", "AD-2026-14", "MEL-V3", "TECH-14"],
        decision_maker="INSP-03",
        valid_from="2026-11-19T10:15:00",
        policy="MEL-V3",
        status="in_force",
        hours_used=6,
        hours_limit=10,
    )
    g.add_edge("DEC-140", "WO-4418", "decides")
    g.add_edge("DEC-140", "AC-482", "grounds")
    g.add_edge("DEC-140", "AD-2026-14", "cited")
    g.add_edge("DEC-140", "MEL-V3", "applied")
    g.add_edge("DEC-140", "DEC-121", "follows")
    g.add_edge("DEC-140", "DOC-AD-2026-14", "cited")
    g.add_edge("DEC-140", "DOC-WO-4418", "cited")

    add_decision(
        "DEC-136",
        category="release",
        scenario="WO-4421 100-hour inspection on BA-517, no hydraulic defects",
        reasoning="Inspection complete, no open airworthiness findings, MEL v3 does not restrict release.",
        outcome="RELEASE",
        confidence=0.91,
        entities=["WO-4421", "AC-517", "MEL-V3"],
        decision_maker="INSP-03",
        valid_from="2026-11-17T16:00:00",
        policy="MEL-V3",
        status="in_force",
    )
    g.add_edge("DEC-136", "WO-4421", "decides")

    return g


def main() -> None:
    g = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    g.save_to_file(str(OUT))
    stats = g.stats()
    print("Bramble Airworks context graph")
    print(f"  nodes: {stats.get('node_count')}")
    print(f"  edges: {stats.get('edge_count')}")
    print(f"  node types: {stats.get('node_types')}")
    print(f"  edge types: {stats.get('edge_types')}")
    print(f"  saved: data/context_graph.json")
    decisions = [n for n, node in g.nodes.items() if getattr(node, "node_type", "") == "decision"]
    print(f"  decisions: {', '.join(sorted(decisions))}")


if __name__ == "__main__":
    main()
