#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Walk up the ladder one level at a time and show what each level can and cannot answer.

  python scripts/ladder.py taxonomy    the is-a tree and two SPARQL questions
  python scripts/ladder.py ontology    classes, relations and rules; what a gear type inherits
  python scripts/ladder.py kg          the facts, one rental as a small graph, and the rules run against every rental
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import graph_answers as ga  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402
from rich.tree import Tree  # noqa: E402

GOLD, ROSE, SLATE = "#FFC145", "#FF7A8A", "#94A3B8"
con = Console(width=118, highlight=False)


def cannot(q: str, why: str) -> None:
    con.print(f"[bold {ROSE}]cannot answer[/]  {q}\n  [{SLATE}]{why}[/]")


def taxonomy() -> None:
    g = common.graph("taxonomy.ttl")
    con.print(f"[bold {GOLD}]TAXONOMY[/]  model/taxonomy.ttl  [{SLATE}]{len(g)} triples, one relation: skos:broader (is a kind of)[/]")
    rows = list(g.query(ga.P + "SELECT ?c ?cl ?p ?top WHERE { ?c a skos:Concept ; skos:prefLabel ?cl . OPTIONAL { ?c skos:broader ?p } OPTIONAL { ?c skos:topConceptOf ?top } }"))
    kids, label = {}, {}
    for r in rows:
        label[str(r.c)] = str(r.cl)
        if r.p is not None:
            kids.setdefault(str(r.p), []).append(str(r.c))
    tops = [str(r.c) for r in rows if r.top is not None]
    t = Tree(f"[bold]Gear[/]")
    def add(node, c):
        n = node.add(label[c] if c not in kids else f"[{GOLD}]{label[c]}[/]")
        for k in kids.get(c, []):
            add(n, k)
    for c in tops:
        add(t, c)
    con.print(t)
    a = ga.taxonomy_answers()
    con.print(f"\n[bold {GOLD}]SPARQL[/] every kind of Watercraft (skos:broader+): {', '.join(a['T1'])}")
    con.print(f"[bold {GOLD}]SPARQL[/] is a Packraft a kind of Touring Watercraft? [bold]{a['T2']}[/]")
    cannot("How many PFDs must a Day Canoe rental include?", "a taxonomy only says what is a kind of what: no seats, no rules, no relations")


def ontology() -> None:
    g = common.graph("ontology.ttl")
    con.print(f"[bold {GOLD}]ONTOLOGY[/]  model/ontology.ttl + rules.shacl.ttl  [{SLATE}]{len(g)} triples: classes, relations, rules[/]")
    rel = Table(header_style=f"bold {GOLD}", border_style="#334155", title="relations (domain -> range)", title_justify="left")
    rel.add_column("relation"); rel.add_column("from"); rel.add_column("to")
    for r in g.query(ga.P + "SELECT ?p ?d ?rg WHERE { ?p rdfs:domain ?d . OPTIONAL { ?p rdfs:range ?rg } } ORDER BY ?d ?p"):
        rel.add_row(str(r.p).split("#")[-1], str(r.d).split("#")[-1], str(r.rg).split("#")[-1] if r.rg else "-")
    con.print(rel)
    for r in g.query(ga.P + "SELECT ?l ?c WHERE { ?r a lmo:Rule ; rdfs:label ?l ; rdfs:comment ?c } ORDER BY ?l"):
        con.print(f"  [{GOLD}]{r.l}[/]: {r.c}")
    inh = Table(header_style=f"bold {GOLD}", border_style="#334155", title="what each gear type inherits (walk up rdfs:subClassOf)", title_justify="left")
    for c in ["gear type", "seats", "certificate needed", "inspection"]:
        inh.add_column(c)
    for cls in ["DayCanoe", "SeaKayak", "Packraft", "LiquidFuelStove", "DomeTent"]:
        cert = ga._nearest(g, cls, "requiresCertificate")
        seats = ga._nearest(g, cls, "seats")
        inh.add_row(cls, str(seats or "-"), cert.split("#")[-1] if cert else "-", ga._nearest(g, cls, "inspectionPolicy"))
    con.print(inh)
    cannot("Which rentals broke the PFD rule last summer?", "an ontology describes kinds of things and rules; it holds no rentals")


def kg() -> None:
    g = common.graph("kg.ttl")
    con.print(f"[bold {GOLD}]KNOWLEDGE GRAPH[/]  data/kg.ttl  [{SLATE}]{len(g):,} triples: 36 members, 4 zones, 60 rentals (instances of the ontology classes)[/]")
    con.print(f"\n[bold]one rental as a small graph[/]")
    for r in g.query(ga.P + """SELECT ?p ?o WHERE { ?r rdfs:label "R-2007" ; ?p ?x . FILTER(?p NOT IN (lmo:hasLine, rdfs:label)) OPTIONAL { ?x rdfs:label ?xl } BIND(COALESCE(?xl, ?x) AS ?o) }"""):
        o = str(r.o).split("#")[-1]
        con.print(f"  R-2007 [{GOLD}]{str(r.p).split('#')[-1]}[/] {o}")
    for r in g.query(ga.P + """SELECT ?t ?q WHERE { ?r rdfs:label "R-2007" ; lmo:hasLine ?l . ?l lmo:gearType ?t ; lmo:quantity ?q }"""):
        con.print(f"  R-2007 [{GOLD}]hasLine[/] {str(r.t).split('#')[-1]} x{r.q}")
    conforms, rows, _ = ga.validate()
    t = Table(header_style=f"bold {GOLD}", border_style="#334155",
              title="SHACL validation: the ontology's rules run against every rental", title_justify="left")
    t.add_column("rental"); t.add_column("rule broken")
    for focus, msg in sorted(rows):
        t.add_row(focus[0] + "-" + focus[1:], msg)
    con.print(t)
    a = ga.kg_answers()
    con.print(f"[bold {GOLD}]SPARQL[/] rentals to Backcountry zones starting in August 2026: [bold]{a['K3']}[/]")
    from questions import questions
    full = ga.answers_by_level()["kg"]
    ok = sum(common.score(q["kind"], q["gold"], [str(x) for x in full[q["id"]]] if isinstance(full[q["id"]], list) else [str(full[q["id"]])])
             for q in questions())
    con.print(f"[bold {ROSE if not conforms else GOLD}]{len(rows)} rentals break a rule[/]  [{SLATE}](all 12 questions answered by plain queries: {ok}/12 match the hand-written gold)[/]")


if __name__ == "__main__":
    {"taxonomy": taxonomy, "ontology": ontology, "kg": kg}[sys.argv[1] if len(sys.argv) > 1 else "taxonomy"]()
