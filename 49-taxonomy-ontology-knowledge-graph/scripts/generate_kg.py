#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate the KNOWLEDGE GRAPH: instances and facts for Larchmere Outfitters (fictional).

36 members (ids only, no personal data), 4 trip zones and 60 rentals from July to September 2026.
A few rentals break the rules on purpose, so the validator has something to find.

data/facts.json   the same facts as plain JSON (used for the hand-written gold answers)
data/kg.ttl       the facts as RDF triples (the knowledge graph)
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEATS = {"ExpeditionCanoe": 2, "DayCanoe": 2}
WATERCRAFT = ["SeaKayak", "ExpeditionCanoe", "SitOnTopKayak", "DayCanoe", "Paddleboard", "Packraft"]
TOURING = {"SeaKayak", "ExpeditionCanoe"}
SHELTER = ["DomeTent", "BivySack", "HammockTarp"]
KITCHEN = ["CanisterStove", "LiquidFuelStove", "CookSet"]
PRICE = {"SeaKayak": 65, "ExpeditionCanoe": 70, "SitOnTopKayak": 40, "DayCanoe": 45, "Paddleboard": 35, "Packraft": 50,
         "DomeTent": 28, "BivySack": 15, "HammockTarp": 18, "CanisterStove": 9, "LiquidFuelStove": 12, "CookSet": 6,
         "PFD": 5, "BearCanister": 7, "SatelliteMessenger": 14, "Snowshoes": 12, "IceCleats": 6}
ZONES = {"LarchBay": ("Larch Bay", "Frontcountry"), "HeronNarrows": ("Heron Narrows", "Frontcountry"),
         "RidgeLakes": ("Ridge Lakes", "Backcountry"), "ColdSpringBasin": ("Cold Spring Basin", "Backcountry")}
# deliberate rule breaks (rental number -> which rule)
BREAK_PFD = {2007, 2019, 2033, 2051}
BREAK_CERT = {2012, 2026, 2044}
BREAK_BEAR = {2015, 2038, 2056}


def main() -> int:
    rng = random.Random(49)
    members = [{"id": f"M-{100 + i}", "open_water": rng.random() < 0.45} for i in range(1, 37)]
    certified = [m for m in members if m["open_water"]]
    uncertified = [m for m in members if not m["open_water"]]
    rentals = []
    for n in range(2001, 2061):
        zone = rng.choice(list(ZONES))
        start = date(2026, 7, 1) + timedelta(days=rng.randrange(92))
        days = rng.randint(1, 6) if ZONES[zone][1] == "Backcountry" else rng.randint(1, 3)
        lines: dict[str, int] = {}
        boats = rng.choice([1, 1, 2])
        for _ in range(boats):
            b = rng.choice(WATERCRAFT)
            lines[b] = lines.get(b, 0) + 1
        if n in BREAK_CERT and not (set(lines) & TOURING):
            lines["SeaKayak"] = lines.get("SeaKayak", 0) + 1
        seats = sum(q * SEATS.get(t, 1) for t, q in lines.items())
        lines["PFD"] = seats - 1 if n in BREAK_PFD else seats
        if lines["PFD"] == 0:
            del lines["PFD"]
        if ZONES[zone][1] == "Backcountry" or rng.random() < 0.4:
            lines[rng.choice(SHELTER)] = rng.randint(1, 2)
            lines[rng.choice(KITCHEN[:2])] = 1
            if rng.random() < 0.5:
                lines["CookSet"] = 1
        if ZONES[zone][1] == "Backcountry":
            if n not in BREAK_BEAR:
                lines["BearCanister"] = rng.randint(1, 2)
            if rng.random() < 0.5:
                lines["SatelliteMessenger"] = 1
        if n in BREAK_BEAR and ZONES[zone][1] != "Backcountry":
            zone = rng.choice(["RidgeLakes", "ColdSpringBasin"])
            lines.pop("BearCanister", None)
        touring = bool(set(lines) & TOURING)
        if touring and n not in BREAK_CERT:
            member = rng.choice(certified)
        elif n in BREAK_CERT:
            member = rng.choice(uncertified)
        else:
            member = rng.choice(members)
        rentals.append({"id": f"R-{n}", "member": member["id"], "zone": zone, "start": start.isoformat(), "days": days,
                        "lines": [{"type": t, "qty": q} for t, q in lines.items()]})
    out = ROOT / "data"
    out.mkdir(exist_ok=True)
    facts = {"members": members, "zones": {k: {"label": v[0], "kind": v[1]} for k, v in ZONES.items()},
             "price_per_day_cad": PRICE, "rentals": rentals}
    (out / "facts.json").write_text(json.dumps(facts, indent=1) + "\n")

    ttl = ["# Larchmere Outfitters (fictional) KNOWLEDGE GRAPH: instances and facts.",
           "@prefix lmo: <https://example.com/larchmere/ontology#> .",
           "@prefix lmk: <https://example.com/larchmere/kg#> .",
           "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
           "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .", ""]
    for k, (label, kind) in ZONES.items():
        ttl.append(f'lmk:{k} a lmo:{kind}Zone ; rdfs:label "{label}" .')
    for m in members:
        holds = " ; lmo:holds lmo:OpenWaterCertificate" if m["open_water"] else ""
        ttl.append(f"lmk:{m['id'].replace('-', '')} a lmo:Member ; rdfs:label \"{m['id']}\"{holds} .")
    for r in rentals:
        rid = r["id"].replace("-", "")
        lines = " , ".join(f"[ lmo:gearType lmo:{ln['type']} ; lmo:quantity {ln['qty']} ]" for ln in r["lines"])
        ttl.append(f"lmk:{rid} a lmo:Rental ; rdfs:label \"{r['id']}\" ; lmo:rentedBy lmk:{r['member'].replace('-', '')} ; "
                   f"lmo:tripZone lmk:{r['zone']} ; lmo:startDate \"{r['start']}\"^^xsd:date ; lmo:days {r['days']} ;\n"
                   f"  lmo:hasLine {lines} .")
    (out / "kg.ttl").write_text("\n".join(ttl) + "\n")
    n_lines = sum(len(r["lines"]) for r in rentals)
    print(f"ok  data/kg.ttl: {len(members)} members, {len(ZONES)} zones, {len(rentals)} rentals, {n_lines} rental lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
