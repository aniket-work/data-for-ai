# SPDX-License-Identifier: MIT
"""The three ways to answer a question:

rag()          traditional RAG: embed the question, take the top-k chunks, let the LLM answer
local_search() GraphRAG local search: find entities, connect them through the graph, answer from
               entities + relationships + their source text + community reports
global_search() GraphRAG global search: map the question over every community report, reduce the
               best points into one answer
"""
from __future__ import annotations

import itertools
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import INDEX, Usage, chat, embed_query, load_chunks  # noqa: E402

ANSWER_RULES = ("Answer only from the context. If the context does not contain the answer, say so plainly. "
                "Be concise: at most 5 sentences or 6 short bullet points. Name documents or entities you rely on.")


def _table(name: str):
    import lancedb
    return lancedb.connect(str(INDEX / f"{name}.lance")).open_table(name.replace("vector", "chunks"))


# ---------------------------------------------------------------- traditional RAG
def rag(question: str, k: int = 4) -> dict:
    u = Usage()
    hits = _table("vector").search(embed_query(question)).limit(k).to_list()
    context = "\n\n---\n\n".join(h["text"] for h in hits)
    answer = chat([{"role": "system", "content": ANSWER_RULES},
                   {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"}], u, max_tokens=420)
    return {"answer": answer, "evidence": [h["doc"] for h in hits], "usage": u.as_dict(), "usage_short": u.short(),
            "context_chars": len(context)}


# ---------------------------------------------------------------- GraphRAG
_G = None


def graph():
    global _G
    if _G is None:
        import networkx as nx
        _G = nx.node_link_graph(json.loads((INDEX / "graph.json").read_text()), edges="links", multigraph=True, directed=True)
    return _G


def reports() -> list[dict]:
    return json.loads((INDEX / "communities.json").read_text())


def _rel_line(G, a, b, d) -> str:
    return f"{G.nodes[a]['name']} --{d['relation']}--> {G.nodes[b]['name']}" + (f": {d['description']}" if d.get("description") else "")


def local_search(question: str, n_seeds: int = 8, max_hops: int = 5) -> dict:
    import networkx as nx
    G = graph(); U = G.to_undirected(as_view=True); u = Usage()
    ql = question.lower()
    named = [n for n in G.nodes if len(G.nodes[n]["name"]) >= 4 and G.nodes[n]["name"].lower() in ql]
    hits = _table("entities").search(embed_query(question)).limit(n_seeds).to_list()
    seeds = list(dict.fromkeys(named + [h["key"] for h in hits if h["key"] in G]))[: n_seeds + len(named)]
    # connect the dots: shortest paths between every pair of seed entities (up to max_hops)
    nodes, paths = set(seeds), []
    for a, b in itertools.combinations(seeds, 2):
        try:
            p = nx.shortest_path(U, a, b)
        except nx.NetworkXNoPath:
            continue
        if 2 < len(p) <= max_hops + 1:
            paths.append(p); nodes.update(p)
    for n in named:   # entities named in the question: add their direct neighbours
        nodes.update(list(U.neighbors(n))[:8])
    # relationships between the selected entities, then those that leave a seed entity (strongest first)
    rels = [(a, b, d) for a, b, d in G.edges(data=True) if a in nodes and b in nodes]
    out = sorted(((a, b, d) for a, b, d in G.edges(data=True) if (a in seeds) != (b in seeds) and not (a in nodes and b in nodes)),
                 key=lambda t: -t[2].get("weight", 1))
    for a, b, d in out[: max(0, 60 - len(rels))]:
        rels.append((a, b, d)); nodes.update((a, b))
    ent_lines = [f"- {G.nodes[n]['name']} ({G.nodes[n]['type']}): {G.nodes[n]['description'][:200]}" for n in nodes]
    rel_lines = [f"- {_rel_line(G, a, b, d)}" for a, b, d in rels]
    # source text units: the chunks that mention the most selected entities
    from collections import Counter
    cs = Counter(c for n in seeds for c in G.nodes[n]["chunks"])        # chunks behind the seed entities first,
    cc = Counter(c for n in nodes for c in G.nodes[n]["chunks"])        # then behind the whole neighbourhood
    chunks = {c["id"]: c for c in load_chunks()}
    ranked = sorted(cc, key=lambda c: (-(c in {x for n in named for x in G.nodes[n]["chunks"]}), -cs[c], -cc[c]))
    texts = [chunks[c]["text"] for c in ranked[:3] if c in chunks]
    comm = Counter(G.nodes[n].get("community") for n in seeds)
    reps = [r for r in reports() if r["community"] in {c for c, _ in comm.most_common(2)}]
    context = ("Entities:\n" + "\n".join(ent_lines[:40]) + "\n\nRelationships:\n" + "\n".join(rel_lines[:60])
               + "\n\nCommunity reports:\n" + "\n".join(f"- {r['title']}: {r['summary']}" for r in reps)
               + "\n\nSource text:\n" + "\n---\n".join(texts))
    answer = chat([{"role": "system", "content": ANSWER_RULES + " Follow relationship chains across entities to connect facts."},
                   {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"}], u, max_tokens=420)
    shown_paths = []
    for p in sorted(paths, key=len, reverse=True)[:4]:
        hop = [G.nodes[p[0]]["name"]]
        for a, b in zip(p, p[1:]):
            d = G.get_edge_data(a, b) or {}
            if d:
                hop.append(f"-{next(iter(d.values()))['relation']}->"); hop.append(G.nodes[b]["name"])
            else:
                hop.append(f"<-{next(iter(G.get_edge_data(b, a).values()))['relation']}-"); hop.append(G.nodes[b]["name"])
        shown_paths.append(" ".join(hop))
    return {"answer": answer, "evidence": {"seeds": [G.nodes[n]["name"] for n in seeds], "entities": len(nodes),
            "relationships": len(rels), "paths": shown_paths, "communities": [r["title"] for r in reps]},
            "usage": u.as_dict(), "usage_short": u.short(), "context_chars": len(context)}


def global_search(question: str, top_points: int = 14) -> dict:
    from concurrent.futures import ThreadPoolExecutor
    u = Usage(); reps = reports()

    G = graph(); types = {G.nodes[n]["name"]: G.nodes[n]["type"] for n in G.nodes}

    def one(r):
        uu = Usage()
        text = (f"Title: {r['title']}\nEntities: " + ", ".join(f"{e} ({types.get(e, '?')})" for e in r["entities"])
                + f"\nSummary: {r['summary']}\nFindings:\n" + "\n".join(f"- {f}" for f in r.get("findings") or []))
        # plain JSON in the prompt: with a grammar, the small model tends to return an empty list
        raw = chat([{"role": "user", "content": f"Community report:\n{text}\n\nQuestion: {question}\n\n"
                     "List up to 3 points from this report that help answer the question, each with a score from 0 "
                     "(irrelevant) to 100 (essential), as JSON {\"points\": [{\"point\": \"...\", \"score\": 0}]}. "
                     "Return {\"points\": []} if the report is irrelevant."}], uu, max_tokens=360)
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            out = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            out = {}
        return r, out.get("points") or [], uu

    pts = []
    with ThreadPoolExecutor(2) as pool:
        for r, points, uu in pool.map(one, reps):
            u.add(uu)
            pts += [{**p, "community": r["title"]} for p in points if isinstance(p, dict) and p.get("point")]
    pts = sorted(pts, key=lambda p: -int(p.get("score") or 0))
    keep = [p for p in pts if int(p.get("score") or 0) > 0][:top_points]
    context = "\n".join(f"- ({p['score']}) {p['point']}  [from: {p['community']}]" for p in keep)
    G = graph(); org = ", ".join(sorted({G.nodes[n]["name"] for n in G.nodes if G.nodes[n]["type"] == "Company"})[:3])
    answer = chat([{"role": "system", "content": ANSWER_RULES + " Group the answer into themes."},
                   {"role": "user", "content": f"Key points from the community reports of the knowledge graph built from the company's documents (company: {org}):\n{context}\n\nQuestion: {question}"}],
                  u, max_tokens=480)
    used = list(dict.fromkeys(p["community"] for p in keep))
    return {"answer": answer, "evidence": {"communities_mapped": len(reps), "points": len(pts), "points_kept": len(keep),
            "communities_used": used}, "usage": u.as_dict(), "usage_short": u.short(), "context_chars": len(context)}
