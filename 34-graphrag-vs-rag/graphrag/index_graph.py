#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""GraphRAG index, built locally in five steps:

1. schema      the entity and relationship types come from the Apache OSSIE ontology, read from Saiku
               (GET /rest/saiku/api/ai/ossie/ontology/{connection}/{model})
2. extract     the local LLM reads every chunk and returns typed entity and relationship records
3. graph       entities with the same name are merged; NetworkX holds the knowledge graph
4. communities Leiden community detection (igraph + leidenalg)
5. reports     the LLM writes one summary report per community; entities are embedded for local search
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GOLD, INDEX, SLATE, Usage, chat, chat_json, embed_passages, load_chunks  # noqa: E402
from rich.console import Console  # noqa: E402

console = Console(width=132, highlight=False)
GENERIC = {"the", "plant", "cells", "cell", "pack", "packs", "inc", "co", "bike", "bikes", "of", "and"}
REVISION = re.compile(r"\S+ revision [a-z]$")
PLACEHOLDER = re.compile(r"^(none|unknown|n ?a|not specified|tbd)\b")


# ---------------------------------------------------------------- 1. schema from the ontology
def ontology_schema(offline: bool) -> dict:
    cache = INDEX / "schema.json"
    if offline and cache.is_file():
        return json.loads(cache.read_text())
    from saiku import CONNECTION, MODEL, SaikuMCP
    payload = SaikuMCP().get_ontology()
    concepts = [e["concept"]["name"] if isinstance(e.get("concept"), dict) else e["concept"] for e in payload["ontology"]]
    rels = []
    for e in payload["ontology"]:
        src = e["concept"]["name"] if isinstance(e.get("concept"), dict) else e["concept"]
        for r in e.get("relationships") or []:
            tgt = (r.get("roles") or [{}])[0].get("concept")
            if tgt in concepts:
                rels.append({"source_type": src, "relation": r["name"], "target_type": tgt,
                             "verbalizes": (r.get("verbalizes") or [""])[0]})
    schema = {"connection": CONNECTION, "model": MODEL, "entity_types": concepts, "relationship_types": rels}
    INDEX.mkdir(exist_ok=True)
    cache.write_text(json.dumps(schema, indent=2) + "\n")
    return schema


# ---------------------------------------------------------------- 2. extraction
EXAMPLE = """Example document:
# Supplier audit QA-2025-007
Site: Norhaven Metals, Dock Road plant. The plant makes the ZX-9 cell used in the TR-20 pack. Finding: weld spatter. Action CAPA-12 is due in May.

Example output:
E | QA-2025-007 | QualityAudit | supplier audit with a weld spatter finding
E | Norhaven Metals | Supplier | supplier that runs the Dock Road plant
E | Dock Road plant | Plant | Norhaven Metals plant that makes ZX-9 cells
E | ZX-9 | CellModel | cell made at the Dock Road plant
E | TR-20 | BatteryPack | battery pack that uses ZX-9 cells
E | CAPA-12 | CorrectiveAction | corrective action due in May
R | QA-2025-007 | audits | Dock Road plant | audit of the Dock Road plant
R | Norhaven Metals | operates | Dock Road plant | Norhaven Metals runs the plant
R | Dock Road plant | produces | ZX-9 | the plant makes ZX-9 cells
R | TR-20 | uses_cell | ZX-9 | TR-20 packs use ZX-9 cells
R | QA-2025-007 | raises | CAPA-12 | the audit requires CAPA-12
R | CAPA-12 | assigned_to | Norhaven Metals | Norhaven Metals must complete it"""


def extraction_prompt(schema: dict) -> str:
    rels = "\n".join(f"- {r['verbalizes'].replace('{', '').replace('}', '')}   [relation: {r['relation']}]"
                     for r in schema["relationship_types"])
    return f"""You turn one company document into knowledge graph records.

Entity types: {", ".join(schema["entity_types"])}.
Allowed relationships (source, then target):
{rels}

Output format, one record per line and nothing else:
E | name | type | short description
R | source name | relation | target name | short description

Rules:
- Only things the document itself states. Never copy facts from the example.
- Both ends of a relationship are concrete names from the document, never a type name.
- Name things as the document does. Part numbers of battery packs are BatteryPack; cell codes are CellModel; a pack revision is named like "<pack> revision <letter>".
- Descriptions: at most 12 words.

{EXAMPLE}"""


def parse_records(text: str, schema: dict) -> tuple[list[dict], list[dict], int]:
    """Parse E/R lines; drop records whose type or relation is not in the ontology."""
    types = set(schema["entity_types"]); rel_names = {r["relation"] for r in schema["relationship_types"]}
    ents, rels, dropped = [], [], 0
    def junk(name: str) -> bool:   # placeholders and fragments are not entities
        n = norm(name)
        return len(n) <= 2 or bool(PLACEHOLDER.match(n))
    for line in text.splitlines():
        parts = [p.strip() for p in line.strip().strip("|").split("|")]
        if len(parts) >= 4 and parts[0] == "E" and junk(parts[1]) or len(parts) >= 5 and parts[0] == "R" and (junk(parts[1]) or junk(parts[3])):
            dropped += 1; continue
        if parts[0] == "E" and len(parts) >= 4 and parts[2] in types and parts[1] and parts[1] not in types:
            ents.append({"name": parts[1], "type": parts[2], "description": parts[3]})
        elif parts[0] == "R" and len(parts) >= 5 and parts[2] in rel_names and parts[1] not in types and parts[3] not in types:
            rels.append({"source": parts[1], "relation": parts[2], "target": parts[3], "description": parts[4]})
        elif parts[0] in ("E", "R"):
            dropped += 1
    return ents, rels, dropped


# ---------------------------------------------------------------- 3. entity resolution
def norm(name: str) -> str:
    s = name.lower().replace("&", " and ")
    s = re.sub(r"\brev(ision)?\.?\s*", "revision ", s)
    s = re.sub(r"[^a-z0-9\- ]+", " ", s)
    s = re.sub(r"^the\s+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def resolve(mentions: list[dict]) -> dict[str, str]:
    """Map each normalized mention to a canonical key: same name, or a shorter name of the same type
    whose distinctive words are all inside a longer one (\"Voltaris\" -> \"Voltaris Energy\")."""
    types = defaultdict(Counter)
    for m in mentions:
        types[norm(m["name"])][m["type"]] += 1
    keys = sorted(types, key=lambda k: (-len(k.split()), k))
    canon = {k: k for k in keys}
    for short in keys:
        st = set(short.split()) - GENERIC
        if not st:
            continue
        ttype = types[short].most_common(1)[0][0]
        for long in keys:
            if long == short or len(long.split()) <= len(short.split()) or "revision" in long and "revision" not in short:
                continue
            if types[long].most_common(1)[0][0] == ttype and st <= set(long.split()):
                canon[short] = canon[long]; break
    return canon


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse", action="store_true", help="reuse cached extractions in index/extract/")
    args = ap.parse_args()
    import igraph as ig
    import lancedb
    import leidenalg
    import networkx as nx

    t_start = time.time(); usage = Usage()
    console.print(f"[bold {GOLD}]GraphRAG index[/]")
    schema = ontology_schema(offline=False)
    console.print(f"[{GOLD}]1 schema[/]      from the Apache OSSIE ontology in Saiku: {len(schema['entity_types'])} entity types, "
                  f"{len(schema['relationship_types'])} relationship types")
    chunks = load_chunks()
    exdir = INDEX / "extract"
    if not args.reuse and exdir.exists():
        shutil.rmtree(exdir)
    exdir.mkdir(parents=True, exist_ok=True)
    system = extraction_prompt(schema)
    console.print(f"[{GOLD}]2 extract[/]     the local LLM reads {len(chunks)} chunks (2 at a time)")
    raw_e, raw_r = [], []

    def extract(c: dict):
        f = exdir / (c["id"].replace("#", "_") + ".txt")
        u = Usage()
        if f.is_file():
            text = f.read_text()
        else:
            text = chat([{"role": "system", "content": system}, {"role": "user", "content": c["text"]}], u, max_tokens=800)
            f.write_text(text)
        return c, u, text

    with ThreadPoolExecutor(2) as pool:
        for i, (c, u, text) in enumerate(pool.map(extract, chunks), 1):
            usage.add(u)
            ents, rels, dropped = parse_records(text, schema)
            raw_e += [{**e, "chunk": c["id"]} for e in ents]
            raw_r += [{**r, "chunk": c["id"]} for r in rels]
            console.print(f"[{SLATE}]  [{i:2d}/{len(chunks)}] {c['doc']:<28}[/] {len(ents):2d} entities  {len(rels):2d} relationships"
                          + (f"[{SLATE}]  ({dropped} off-ontology dropped)[/]" if dropped else ""))
    t_extract = time.time() - t_start

    # 3. graph
    rel_types = {r["relation"]: r for r in schema["relationship_types"]}
    mentions = [{**e, "w": 2} for e in raw_e]
    for r in raw_r:   # endpoints the model did not list as entities: type them from the ontology
        spec = rel_types[r["relation"]]
        mentions.append({"name": r["source"], "type": spec["source_type"], "description": "", "chunk": r["chunk"], "w": 1})
        mentions.append({"name": r["target"], "type": spec["target_type"], "description": "", "chunk": r["chunk"], "w": 1})
    canon = resolve(mentions)
    ents: dict[str, dict] = {}
    for m in mentions:
        k = canon[norm(m["name"])]
        e = ents.setdefault(k, {"key": k, "names": Counter(), "types": Counter(), "descriptions": [], "chunks": set()})
        e["names"][m["name"]] += 1; e["types"][m["type"]] += m["w"]; e["chunks"].add(m["chunk"])
        d = (m.get("description") or "").strip()
        if d and d not in e["descriptions"]:
            e["descriptions"].append(d)
    G = nx.MultiDiGraph()
    for k, e in ents.items():
        names = e["names"].most_common()
        e["name"] = max((n for n, c in names if c == names[0][1]), key=len)
        e["type"] = e["types"].most_common(1)[0][0]
        if REVISION.search(k) and "PackRevision" in schema["entity_types"]:   # the naming rule from the prompt
            e["type"] = "PackRevision"
        G.add_node(k, name=e["name"], type=e["type"], description=" ".join(e["descriptions"][:3]), chunks=sorted(e["chunks"]))
    seen = set(); flipped = dropped = 0
    for r in raw_r:
        a, b = canon[norm(r["source"])], canon[norm(r["target"])]
        spec = rel_types[r["relation"]]
        ta, tb = G.nodes[a]["type"], G.nodes[b]["type"]
        if (ta, tb) != (spec["source_type"], spec["target_type"]):
            if (tb, ta) == (spec["source_type"], spec["target_type"]):
                a, b = b, a; flipped += 1
            else:
                dropped += 1; continue
        if a == b:
            continue
        key = (a, r["relation"], b)
        if key in seen:
            G[a][b][r["relation"]]["weight"] += 1
            G[a][b][r["relation"]]["chunks"] = sorted(set(G[a][b][r["relation"]]["chunks"]) | {r["chunk"]})
            continue
        seen.add(key)
        G.add_edge(a, b, key=r["relation"], relation=r["relation"], description=r.get("description", ""), weight=1, chunks=[r["chunk"]])
    G.remove_nodes_from([n for n in list(G.nodes) if G.degree(n) == 0 and len(G.nodes[n]["chunks"]) == 1 and not G.nodes[n]["description"]])
    console.print(f"[{GOLD}]3 graph[/]       {len(raw_e)} entity mentions → {G.number_of_nodes()} entities after merging names, "
                  f"{G.number_of_edges()} relationships ({flipped} reversed, {dropped} dropped by the ontology's type check)")

    # 4. communities (Leiden on the undirected, weighted graph)
    U = nx.Graph()
    U.add_nodes_from(G.nodes)
    for a, b, d in G.edges(data=True):
        w = U[a][b]["weight"] + d["weight"] if U.has_edge(a, b) else d["weight"]
        U.add_edge(a, b, weight=w)
    nodes = list(U.nodes); idx = {n: i for i, n in enumerate(nodes)}
    g = ig.Graph(n=len(nodes), edges=[(idx[a], idx[b]) for a, b in U.edges()])
    g.es["weight"] = [U[a][b]["weight"] for a, b in U.edges()]
    part = leidenalg.find_partition(g, leidenalg.ModularityVertexPartition, weights="weight", seed=34)
    comm_of = {nodes[i]: cid for cid, members in enumerate(part) for i in members}
    nx.set_node_attributes(G, comm_of, "community")
    sizes = Counter(comm_of.values())
    big = [c for c, n in sizes.most_common() if n >= 3]
    console.print(f"[{GOLD}]4 communities[/] Leiden: {len(part)} communities (modularity {part.modularity:.2f}); "
                  f"{len(big)} with 3+ entities get a report")

    # 5. community reports + entity embeddings
    rep_schema = {"type": "object", "required": ["title", "summary", "findings", "importance"], "properties": {
        "title": {"type": "string", "maxLength": 90}, "summary": {"type": "string", "maxLength": 700},
        "findings": {"type": "array", "items": {"type": "string", "maxLength": 240}, "minItems": 3, "maxItems": 5},
        "importance": {"type": "integer", "minimum": 1, "maximum": 10}}}
    def report(cid: int):
        members = [n for n, c in comm_of.items() if c == cid]
        lines = [f"- {G.nodes[n]['name']} ({G.nodes[n]['type']}): {G.nodes[n]['description'][:220]}" for n in members]
        rl = [f"- {G.nodes[a]['name']} --{d['relation']}--> {G.nodes[b]['name']}: {d['description'][:160]}"
              for a, b, d in G.edges(data=True) if comm_of[a] == cid or comm_of[b] == cid]
        prompt = ("Write a community report for this part of a company knowledge graph.\nEntities:\n" + "\n".join(lines)
                  + "\nRelationships:\n" + "\n".join(rl[:60])
                  + "\n\nReturn a short title, a 3-4 sentence summary, 3-5 key findings (risks, open issues, connections), "
                    "and importance from 1 (minor) to 10 (critical). Use only the facts above.")
        u = Usage()
        rep = chat_json([{"role": "user", "content": prompt}], rep_schema, u, max_tokens=900)
        if not rep.get("title"):   # rare: retry once with a shorter context
            rep = chat_json([{"role": "user", "content": prompt.replace("\n".join(rl[:60]), "\n".join(rl[:30]))}], rep_schema, u, max_tokens=900)
        rep.update({"community": cid, "size": len(members), "entities": [G.nodes[n]["name"] for n in members]})
        return rep, u

    reports = []
    with ThreadPoolExecutor(2) as pool:
        for rep, u in pool.map(report, big):
            usage.add(u); reports.append(rep)
            console.print(f"[{SLATE}]  community {rep['community']:2d} ({rep['size']:2d} entities)[/] {str(rep.get('title', '?'))[:72]}")
    keys = list(G.nodes)
    vecs = embed_passages([f"{G.nodes[k]['name']} ({G.nodes[k]['type']}): {G.nodes[k]['description']}" for k in keys])
    epath = INDEX / "entities.lance"
    if epath.exists():
        shutil.rmtree(epath)
    lancedb.connect(str(epath)).create_table("entities", data=[
        {"key": k, "name": G.nodes[k]["name"], "type": G.nodes[k]["type"], "vector": v} for k, v in zip(keys, vecs)])
    (INDEX / "graph.json").write_text(json.dumps(nx.node_link_data(G, edges="links"), indent=1, default=list))
    (INDEX / "communities.json").write_text(json.dumps(reports, indent=2) + "\n")
    dt = time.time() - t_start
    stats = {"chunks": len(chunks), "entities": G.number_of_nodes(), "relationships": G.number_of_edges(),
             "communities": len(part), "reports": len(reports), "modularity": round(part.modularity, 3),
             **usage.as_dict(), "extract_seconds": round(t_extract, 1), "seconds": round(dt, 1)}
    (INDEX / "graph_stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    console.print(f"[{GOLD}]5 reports[/]     {len(reports)} community reports, {len(keys)} entity embeddings")
    console.print(f"[bold {GOLD}]  cost: {usage.calls} LLM calls · {usage.tokens:,} tokens · {dt / 60:.1f} min[/]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
