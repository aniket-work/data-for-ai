#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Twelve questions, four per level, with hand-written gold answers.

Taxonomy and ontology answers are written by hand from the catalogue rules.
Knowledge-graph answers are computed in plain Python from data/facts.json (not from the graph).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOURING = {"SeaKayak", "ExpeditionCanoe"}
WATERCRAFT = {"SeaKayak", "ExpeditionCanoe", "SitOnTopKayak", "DayCanoe", "Paddleboard", "Packraft"}
SEATS = {"ExpeditionCanoe": 2, "DayCanoe": 2}


def _kg_gold() -> dict:
    f = json.loads((ROOT / "data" / "facts.json").read_text())
    cert = {m["id"]: m["open_water"] for m in f["members"]}
    back = {z for z, v in f["zones"].items() if v["kind"] == "Backcountry"}
    pfd_short, no_cert, no_bear, aug_back = set(), set(), set(), 0
    for r in f["rentals"]:
        q = {ln["type"]: ln["qty"] for ln in r["lines"]}
        seats = sum(n * SEATS.get(t, 1) for t, n in q.items() if t in WATERCRAFT)
        if seats and q.get("PFD", 0) < seats:
            pfd_short.add(r["id"])
        if set(q) & TOURING and not cert[r["member"]]:
            no_cert.add(r["member"])
        if r["zone"] in back and "BearCanister" not in q:
            no_bear.add(r["id"])
        if r["zone"] in back and r["start"].startswith("2026-08"):
            aug_back += 1
    return {"pfd": sorted(pfd_short), "cert": sorted(no_cert), "bear": sorted(no_bear), "aug": aug_back}


def questions() -> list[dict]:
    k = _kg_gold()
    return [
        {"id": "T1", "level": "taxonomy", "kind": "set", "q": "List every specific gear type filed under Watercraft at Larchmere (leaf types only, not the subcategories).",
         "gold": ["Sea Kayak", "Expedition Canoe", "Sit On Top Kayak", "Day Canoe", "Paddleboard", "Packraft"]},
        {"id": "T2", "level": "taxonomy", "kind": "yesno", "q": "At Larchmere, is a Packraft filed as a kind of Touring Watercraft?", "gold": "no"},
        {"id": "T3", "level": "taxonomy", "kind": "set", "q": "Under which top-level category is a Satellite Messenger filed?", "gold": ["Safety Gear"]},
        {"id": "T4", "level": "taxonomy", "kind": "number", "q": "How many specific gear types are filed under Shelter and Camp Kitchen combined?", "gold": 6},
        {"id": "O1", "level": "ontology", "kind": "contains", "q": "A Larchmere rental includes exactly one Day Canoe. Which safety item must the rental also include, and how many of them at least?",
         "gold": [["pfd", "life jacket", "flotation"], ["2", "two"]]},
        {"id": "O2", "level": "ontology", "kind": "yesno", "q": "Can a member who does not hold the Open Water certificate rent a Sea Kayak?", "gold": "no"},
        {"id": "O3", "level": "ontology", "kind": "contains", "q": "How often must a Packraft be inspected?",
         "gold": [["every return", "each return", "after every", "after each"]]},
        {"id": "O4", "level": "ontology", "kind": "contains", "q": "How often must a Liquid Fuel Stove be inspected?",
         "gold": [["every return", "each return", "after every", "after each"]]},
        {"id": "K1", "level": "kg", "kind": "set", "q": "Which rentals broke the PFD rule (fewer PFDs than watercraft seats)? List the rental ids.", "gold": k["pfd"]},
        {"id": "K2", "level": "kg", "kind": "set", "q": "Which members rented Touring Watercraft without holding the Open Water certificate? List the member ids.", "gold": k["cert"]},
        {"id": "K3", "level": "kg", "kind": "number", "q": "How many rentals went to Backcountry zones with a start date in August 2026?", "gold": k["aug"]},
        {"id": "K4", "level": "kg", "kind": "set", "q": "Which rentals to Backcountry zones did not include a Bear Canister? List the rental ids.", "gold": k["bear"]},
    ]


if __name__ == "__main__":
    for q in questions():
        print(q["id"], q["kind"], q["q"], "->", q["gold"], file=sys.stdout)
