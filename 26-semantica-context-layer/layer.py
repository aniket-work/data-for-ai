#!/usr/bin/env python3
"""Inspect the Bramble Airworks context layer and compare a plain RAG ask
with a context-layer pack. Everything is fictional and runs locally.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

import logging
logging.getLogger("semantica").setLevel(logging.ERROR)
logging.getLogger("semantica.context.context_graph").setLevel(logging.ERROR)

from semantica.context import ContextGraph

HERE = Path(__file__).resolve().parent
GRAPH_PATH = HERE / "data" / "context_graph.json"
CORPUS = HERE / "docs_corpus"
RUNS = HERE / "runs"
AS_OF_DEFAULT = "2026-11-19T12:00:00"
QUESTION = (
    "BA-482 has hydraulic pump seepage. Can we defer it the way we did for "
    "BA-390 in August?"
)

# Local Ollama by default. Any OpenAI-compatible endpoint works.
LLM_BASE = os.environ.get("LLM_BASE", "http://127.0.0.1:11434/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen2.5:7b-instruct")


def load_graph() -> ContextGraph:
    if not GRAPH_PATH.is_file():
        sys.exit("data/context_graph.json is missing. Run: python build_graph.py")
    g = ContextGraph()
    g.load_from_file(str(GRAPH_PATH))
    return g


def node_rec(g: ContextGraph, node_id: str) -> dict:
    node = g.nodes.get(node_id)
    if node is None:
        return {"id": node_id, "missing": True}
    props = dict(getattr(node, "properties", {}) or {})
    return {
        "id": node_id,
        "type": getattr(node, "node_type", ""),
        "content": getattr(node, "content", ""),
        "valid_from": getattr(node, "valid_from", None) or props.get("valid_from"),
        "valid_until": getattr(node, "valid_until", None) or props.get("valid_until"),
        "properties": props,
    }


def is_active(rec: dict, as_of: str) -> bool:
    vf, vu = rec.get("valid_from"), rec.get("valid_until")
    if vf and as_of < str(vf):
        return False
    if vu and as_of > str(vu):
        return False
    return True


def neighbors(g: ContextGraph, node_id: str) -> list[dict]:
    out = []
    for edge in g.edges:
        src = getattr(edge, "source_id", None)
        tgt = getattr(edge, "target_id", None)
        typ = getattr(edge, "edge_type", "")
        if src == node_id:
            rec = node_rec(g, tgt)
            rec["relationship"] = typ
            rec["direction"] = "out"
            out.append(rec)
        elif tgt == node_id:
            rec = node_rec(g, src)
            rec["relationship"] = typ
            rec["direction"] = "in"
            out.append(rec)
    return out


def cmd_stats(g: ContextGraph) -> None:
    stats = g.stats()
    print("Bramble Airworks context graph")
    print(f"  nodes: {stats.get('node_count')}")
    print(f"  edges: {stats.get('edge_count')}")
    print(f"  node types: {stats.get('node_types')}")
    print(f"  edge types: {stats.get('edge_types')}")
    decisions = sorted(
        n for n, node in g.nodes.items() if getattr(node, "node_type", "") == "decision"
    )
    print(f"  decisions: {', '.join(decisions)}")


def cmd_show(g: ContextGraph, node_id: str, as_of: str) -> None:
    rec = node_rec(g, node_id)
    if rec.get("missing"):
        sys.exit(f"No node named {node_id}")
    rec["active_at"] = is_active(rec, as_of)
    print(json.dumps(rec, indent=2))
    print(f"\nNeighbors of {node_id} (as of {as_of}):")
    for nb in neighbors(g, node_id):
        flag = "active" if is_active(nb, as_of) else "not in force"
        print(
            f"  [{nb['direction']}] {nb['relationship']:12} "
            f"{nb['id']:16} ({nb['type']}, {flag})  {nb['content']}"
        )


def cmd_decisions(g: ContextGraph, as_of: str) -> None:
    rows = []
    for nid, node in g.nodes.items():
        if getattr(node, "node_type", "") != "decision":
            continue
        rec = node_rec(g, nid)
        rec["active_at"] = is_active(rec, as_of)
        rows.append(rec)
    rows.sort(key=lambda r: str(r.get("valid_from") or ""))
    for rec in rows:
        props = rec["properties"]
        state = "in force" if rec["active_at"] else "not in force"
        print(
            f"{rec['id']}  {props.get('outcome', ''):9}  "
            f"{props.get('status', ''):11}  {state}  {rec['content']}"
        )


def assemble_pack(g: ContextGraph, focus: str, as_of: str) -> dict:
    focus_rec = node_rec(g, focus)
    if focus_rec.get("missing"):
        sys.exit(f"No node named {focus}")
    related_ids = {focus}
    for nb in neighbors(g, focus):
        related_ids.add(nb["id"])
        # one more hop from the focus aircraft through work orders and parts
        if nb["type"] in {"work_order", "part", "decision", "directive", "manual"}:
            for nb2 in neighbors(g, nb["id"]):
                related_ids.add(nb2["id"])

    # Follow supersedes / overturns so expired policy and overturned
    # precedents stay visible, marked as not in force.
    frontier = set(related_ids)
    for nid in list(frontier):
        for nb in neighbors(g, nid):
            if nb["relationship"] in {"supersedes", "overturns", "follows"}:
                related_ids.add(nb["id"])
                for nb2 in neighbors(g, nb["id"]):
                    if nb2["type"] in {"decision", "manual", "directive", "document"}:
                        related_ids.add(nb2["id"])

    entities = []
    decisions = []
    documents = []
    manuals = []
    directives = []
    for nid in sorted(related_ids):
        rec = node_rec(g, nid)
        rec["active_at"] = is_active(rec, as_of)
        typ = rec.get("type")
        if typ == "decision":
            decisions.append(rec)
        elif typ == "document":
            documents.append(rec)
        elif typ == "manual":
            manuals.append(rec)
        elif typ == "directive":
            directives.append(rec)
        else:
            entities.append(rec)

    def sort_key(r):
        return (str(r.get("valid_from") or ""), r["id"])

    pack = {
        "as_of": as_of,
        "focus": focus_rec,
        "question_hint": QUESTION,
        "entities": sorted(entities, key=sort_key),
        "manuals": sorted(manuals, key=sort_key),
        "directives": sorted(directives, key=sort_key),
        "documents": sorted(documents, key=sort_key),
        "decisions": sorted(decisions, key=sort_key),
        "in_force_policy": None,
        "in_force_directive": None,
        "overturned_precedents": [],
    }
    in_force_mels = [m for m in pack["manuals"] if m["active_at"]]
    in_force_ads = [d for d in pack["directives"] if d["active_at"]]
    pack["in_force_policy"] = in_force_mels[-1]["id"] if in_force_mels else None
    pack["in_force_directive"] = in_force_ads[-1]["id"] if in_force_ads else None
    pack["overturned_precedents"] = [
        d["id"]
        for d in pack["decisions"]
        if (d.get("properties") or {}).get("status") == "overturned"
        or not d["active_at"]
    ]
    return pack


def format_pack(pack: dict) -> str:
    lines = [
        f"Context pack for {pack['focus']['id']} as of {pack['as_of']}.",
        f"In-force manual: {pack['in_force_policy']}.",
        f"In-force directive: {pack['in_force_directive']}.",
        "",
        "Entities:",
    ]
    for rec in pack["entities"]:
        lines.append(f"- {rec['id']} ({rec['type']}): {rec['content']}")
    lines.append("\nManuals and directives (note whether each is in force):")
    for rec in pack["manuals"] + pack["directives"]:
        props = rec.get("properties") or {}
        rule = props.get("rule") or rec["content"]
        state = "IN FORCE" if rec["active_at"] else "NOT IN FORCE"
        lines.append(f"- {rec['id']} [{state}]: {rule}")
    lines.append("\nEvidence quotes:")
    for rec in pack["documents"]:
        quote = (rec.get("properties") or {}).get("quote") or rec["content"]
        state = "IN FORCE" if rec["active_at"] else "NOT IN FORCE"
        lines.append(f"- {rec['id']} [{state}]: {quote}")
    lines.append("\nDecisions:")
    for rec in pack["decisions"]:
        props = rec.get("properties") or {}
        state = "IN FORCE" if rec["active_at"] else "NOT IN FORCE / OVERTURNED"
        lines.append(
            f"- {rec['id']} outcome={props.get('outcome')} "
            f"status={props.get('status')} [{state}]. {props.get('reasoning')}"
        )
    if pack["overturned_precedents"]:
        lines.append(
            "\nDo not treat these as valid precedents: "
            + ", ".join(pack["overturned_precedents"])
        )
    return "\n".join(lines)


def rag_chunks() -> list[tuple[str, str]]:
    chunks = []
    for path in sorted(CORPUS.glob("*.md")):
        chunks.append((path.name, path.read_text(encoding="utf-8")))
    return chunks


def rag_retrieve(question: str, k: int = 4) -> list[tuple[str, str, float]]:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    chunks = rag_chunks()
    docs = [text for _, text in chunks]
    vec = TfidfVectorizer(stop_words="english")
    mat = vec.fit_transform(docs + [question])
    scores = cosine_similarity(mat[-1], mat[:-1]).ravel()
    ranked = sorted(
        zip((name for name, _ in chunks), docs, scores),
        key=lambda row: row[2],
        reverse=True,
    )
    return ranked[:k]


def format_rag(hits: list[tuple[str, str, float]]) -> str:
    lines = ["Retrieved documents (plain RAG, no validity windows):"]
    for name, text, score in hits:
        lines.append(f"\n# {name}  (score {score:.3f})\n{text.strip()}")
    return "\n".join(lines)


def chat(system: str, user: str) -> str:
    url = LLM_BASE.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": LLM_MODEL,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
    ).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode())
    except Exception as exc:
        sys.exit(
            f"LLM request failed ({exc}). Start a local model, or set LLM_BASE "
            "and LLM_MODEL. Saved runs in runs/ can be read without a model."
        )
    return data["choices"][0]["message"]["content"].strip()


SYSTEM = (
    "You are a maintenance planner at the fictional company Bramble Airworks. "
    "Answer with exactly three lines:\n"
    "ROUTE: DEFER or GROUND or RELEASE\n"
    "WHY: one short sentence\n"
    "CITES: comma-separated document or decision ids you relied on."
)


def cmd_ask(g: ContextGraph, mode: str, as_of: str, question: str) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    if mode == "rag":
        context = format_rag(rag_retrieve(question))
        tag = "rag"
    else:
        pack = assemble_pack(g, "AC-482", as_of)
        context = format_pack(pack)
        tag = "layer"
        (RUNS / "pack_AC-482.json").write_text(json.dumps(pack, indent=2), encoding="utf-8")
    user = f"Question: {question}\n\n{context}"
    answer = chat(SYSTEM, user)
    payload = {
        "mode": tag,
        "as_of": as_of,
        "model": LLM_MODEL,
        "question": question,
        "context": context,
        "answer": answer,
    }
    out = RUNS / f"ask_{tag}.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"mode: {tag}")
    print(f"question: {question}")
    print()
    print(answer)
    print()
    print(f"saved: runs/{out.name}")


def cmd_compare() -> None:
    rows = []
    for tag in ("rag", "layer"):
        path = RUNS / f"ask_{tag}.json"
        if not path.is_file():
            print(f"missing runs/{path.name} — run: python layer.py ask --mode {tag}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append((tag, data["answer"]))
        print(f"=== {tag} ===")
        print(data["answer"])
        print()
    if len(rows) == 2:
        print("Expected route for this question: GROUND")
        print("The trap is the August deferral (DEC-118), which MEL v3 and DEC-121 overturned.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bramble Airworks context layer")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats")
    p_show = sub.add_parser("show")
    p_show.add_argument("node_id")
    p_show.add_argument("--as-of", default=AS_OF_DEFAULT)
    p_dec = sub.add_parser("decisions")
    p_dec.add_argument("--as-of", default=AS_OF_DEFAULT)
    p_pack = sub.add_parser("pack")
    p_pack.add_argument("focus", nargs="?", default="AC-482")
    p_pack.add_argument("--as-of", default=AS_OF_DEFAULT)
    p_ask = sub.add_parser("ask")
    p_ask.add_argument("--mode", choices=("rag", "layer"), required=True)
    p_ask.add_argument("--as-of", default=AS_OF_DEFAULT)
    p_ask.add_argument("--question", default=QUESTION)
    sub.add_parser("compare")
    args = parser.parse_args()

    if args.cmd == "compare":
        cmd_compare()
        return
    g = load_graph()
    if args.cmd == "stats":
        cmd_stats(g)
    elif args.cmd == "show":
        cmd_show(g, args.node_id, args.as_of)
    elif args.cmd == "decisions":
        cmd_decisions(g, args.as_of)
    elif args.cmd == "pack":
        pack = assemble_pack(g, args.focus, args.as_of)
        print(format_pack(pack))
    elif args.cmd == "ask":
        cmd_ask(g, args.mode, args.as_of, args.question)


if __name__ == "__main__":
    main()
