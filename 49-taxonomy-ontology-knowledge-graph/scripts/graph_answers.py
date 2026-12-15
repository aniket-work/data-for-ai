#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Answer the twelve questions with plain queries, no LLM, using only what each level holds.

taxonomy   SPARQL over skos:broader (the is-a tree)
ontology   SPARQL over rdfs:subClassOf plus the class annotations (seats, certificate, inspection policy)
kg         the SHACL rules run against the knowledge graph (pySHACL) plus one SPARQL count
A level that does not hold the needed information returns None ("cannot answer").
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

P = """PREFIX skos: <http://www.w3.org/2004/02/skos/core#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX lmo: <https://example.com/larchmere/ontology#> PREFIX lmt: <https://example.com/larchmere/taxonomy#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> PREFIX sh: <http://www.w3.org/ns/shacl#>
"""


def _labels(g, q):
    return sorted(str(r[0]) for r in g.query(P + q))


def taxonomy_answers() -> dict:
    g = common.graph("taxonomy.ttl")
    leaves = "FILTER NOT EXISTS { ?x ^skos:broader ?child }"
    return {
        "T1": _labels(g, f"SELECT ?l WHERE {{ ?x skos:broader+ lmt:Watercraft ; skos:prefLabel ?l . {leaves} }}"),
        "T2": "yes" if g.query(P + "ASK { lmt:Packraft skos:broader+ lmt:TouringWatercraft }").askAnswer else "no",
        "T3": _labels(g, "SELECT ?l WHERE { lmt:SatelliteMessenger skos:broader+ ?top . ?top skos:topConceptOf lmt:Gear ; skos:prefLabel ?l }"),
        "T4": len(_labels(g, f"SELECT ?x WHERE {{ VALUES ?c {{ lmt:Shelter lmt:CampKitchen }} ?x skos:broader+ ?c . {leaves} }}")),
    }


def _nearest(g, cls: str, prop: str):
    """Walk up rdfs:subClassOf until a class states the annotation (the most specific one wins)."""
    frontier, seen = [f"lmo:{cls}"], set()
    while frontier:
        nxt = []
        for c in frontier:
            rows = list(g.query(P + f"SELECT ?v WHERE {{ {c} lmo:{prop} ?v }}"))
            if rows:
                return str(rows[0][0])
            for r in g.query(P + f"SELECT ?s WHERE {{ {c} rdfs:subClassOf ?s }}"):
                s = "lmo:" + str(r[0]).split("#")[-1]
                if s not in seen:
                    seen.add(s)
                    nxt.append(s)
        frontier = nxt
    return None


def ontology_answers() -> dict:
    g = common.graph("ontology.ttl")
    pfd_rule = bool(list(g.query(P + "SELECT ?r WHERE { lmo:RulePFD rdfs:comment ?r }")))
    needs = _nearest(g, "SeaKayak", "requiresCertificate")
    return {
        "O1": ["PFD", str(int(_nearest(g, "DayCanoe", "seats")))] if pfd_rule else None,
        "O2": "no" if needs else "yes",
        "O3": [_nearest(g, "Packraft", "inspectionPolicy")],
        "O4": [_nearest(g, "LiquidFuelStove", "inspectionPolicy")],
    }


def validate():
    """Run the SHACL rules (from the ontology) against the knowledge graph."""
    import pyshacl
    data = common.graph("ontology.ttl", "kg.ttl")
    shapes = common.graph("rules.shacl.ttl")
    conforms, report, _ = pyshacl.validate(data, shacl_graph=shapes, ont_graph=None, inference="none", advanced=True)
    rows = []
    for r in report.query(P + "SELECT ?focus ?msg WHERE { ?v a sh:ValidationResult ; sh:focusNode ?focus ; sh:resultMessage ?msg }"):
        rows.append((str(r.focus).split("#")[-1], str(r.msg)))
    return conforms, rows, data


def kg_answers() -> dict:
    _, rows, g = validate()
    rid = lambda x: x[0] + "-" + x[1:]  # R2007 -> R-2007
    by_rule = lambda word: sorted({rid(f) for f, m in rows if m.startswith(word)})
    cert_members = set()
    for f in by_rule("Certificate"):
        for r in g.query(P + f"SELECT ?ml WHERE {{ ?r rdfs:label \"{f}\" ; lmo:rentedBy/rdfs:label ?ml }}"):
            cert_members.add(str(r[0]))
    aug = list(g.query(P + """SELECT (COUNT(?r) AS ?n) WHERE { ?r a lmo:Rental ; lmo:tripZone ?z ; lmo:startDate ?d .
        ?z a lmo:BackcountryZone . FILTER (?d >= "2026-08-01"^^xsd:date && ?d <= "2026-08-31"^^xsd:date) }"""))[0][0]
    return {"K1": by_rule("PFD"), "K2": sorted(cert_members), "K3": int(aug), "K4": by_rule("Bear")}


def answers_by_level() -> dict:
    """What each level can answer on its own (None = cannot answer)."""
    t, o, k = taxonomy_answers(), ontology_answers(), kg_answers()
    none_t = {q: None for q in t}
    none_o = {q: None for q in o}
    none_k = {q: None for q in k}
    return {"taxonomy": {**t, **none_o, **none_k}, "ontology": {**t, **o, **none_k}, "kg": {**t, **o, **k}}


if __name__ == "__main__":
    from questions import questions
    res = answers_by_level()
    for q in questions():
        got = res["kg"][q["id"]]
        g = [got] if isinstance(got, (str, int)) and q["kind"] != "number" else got
        ok = common.score(q["kind"], q["gold"], [str(x) for x in g] if isinstance(g, list) else [str(g)])
        print(q["id"], "OK " if ok else "BAD", got)
