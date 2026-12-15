# SPDX-License-Identifier: MIT
"""Shared helpers: load the three artifacts, build LLM contexts, call the local LLM, score answers."""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "model"
LLM = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8891/v1").rstrip("/")
LEVELS = ["none", "taxonomy", "ontology", "kg"]
LEVEL_NAME = {"none": "no context", "taxonomy": "taxonomy", "ontology": "taxonomy + ontology",
              "kg": "taxonomy + ontology + knowledge graph"}


def graph(*names: str):
    import rdflib
    g = rdflib.Graph()
    for n in names:
        path = ROOT / "data" / n if n == "kg.ttl" else MODEL_DIR / n
        g.parse(path, format="turtle")
    return g


def _strip_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#") and line.strip())


def kg_fact_lines() -> str:
    """The knowledge graph as compact fact lines, read back from the triples in data/kg.ttl."""
    g = graph("kg.ttl", "ontology.ttl")
    q = """
    PREFIX lmo: <https://example.com/larchmere/ontology#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    SELECT ?rl ?ml ?zl ?zk ?d ?n (GROUP_CONCAT(CONCAT(?tl, " x", STR(?q)); separator=", ") AS ?gear) WHERE {
      ?r a lmo:Rental ; rdfs:label ?rl ; lmo:rentedBy/rdfs:label ?ml ; lmo:tripZone ?z ; lmo:startDate ?d ; lmo:days ?n ; lmo:hasLine ?l .
      ?z rdfs:label ?zl ; a ?zc . ?zc rdfs:label ?zk . ?l lmo:gearType/rdfs:label ?tl ; lmo:quantity ?q .
    } GROUP BY ?rl ?ml ?zl ?zk ?d ?n ORDER BY ?rl"""
    rows = [f"{r.rl} | member {r.ml} | {r.zl} ({r.zk}) | starts {r.d} | {r.n} days | {r.gear}" for r in g.query(q)]
    mq = """PREFIX lmo: <https://example.com/larchmere/ontology#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    SELECT ?ml ?c WHERE { ?m a lmo:Member ; rdfs:label ?ml . OPTIONAL { ?m lmo:holds ?c } } ORDER BY ?ml"""
    members = [f"{r.ml}: {'holds Open Water certificate' if r.c is not None else 'no certificate'}" for r in g.query(mq)]
    return ("MEMBERS\n" + "\n".join(members) + "\n\nRENTALS (rental | member | zone (zone type) | start | days | gear x quantity)\n"
            + "\n".join(rows))


def context(level: str) -> str:
    parts = []
    if level in ("taxonomy", "ontology", "kg"):
        parts.append("TAXONOMY (Turtle, SKOS)\n" + _strip_comments((MODEL_DIR / "taxonomy.ttl").read_text()))
    if level in ("ontology", "kg"):
        parts.append("ONTOLOGY (Turtle, OWL)\n" + _strip_comments((MODEL_DIR / "ontology.ttl").read_text()))
    if level == "kg":
        parts.append("KNOWLEDGE GRAPH (facts)\n" + kg_fact_lines())
    return "\n\n".join(parts) if parts else "(no context)"


SYSTEM = ("You answer questions about Larchmere Outfitters, an outdoor gear rental club. Use ONLY the context below, "
          "not outside knowledge. If the context does not contain what you need, answer [\"unknown\"].\n"
          "Answer formats: a list question gets every item as its own string; yes/no gets [\"yes\"] or [\"no\"]; "
          "a count gets [\"<number>\"]; ids are written exactly as in the context, for example R-2001 or M-101.\n\n")

SCHEMA = {"type": "object", "properties": {"answer": {"type": "array", "items": {"type": "string"}, "maxItems": 12}},
          "required": ["answer"]}


def ask_llm(level: str, question: str, temperature: float = 0.2, seed: int = 0) -> tuple[list[str], dict]:
    body = {"model": "local", "temperature": temperature, "seed": seed, "max_tokens": 220,
            "messages": [{"role": "system", "content": SYSTEM + "CONTEXT\n" + context(level)},
                         {"role": "user", "content": question}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": SCHEMA}}}
    req = urllib.request.Request(LLM + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        out = json.loads(resp.read().decode())
    text = out["choices"][0]["message"]["content"]
    try:
        ans = json.loads(text).get("answer") or []
    except json.JSONDecodeError:
        ans = re.findall(r'"([^"]+)"', text)[1:]
    usage = out.get("usage") or {}
    return [str(a) for a in ans], {"prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")}


def norm(s: str) -> str:
    s = s.lower().replace("life jacket", "pfd").replace("personal flotation device", "pfd")
    return re.sub(r"[^a-z0-9]", "", s)


WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def score(kind: str, gold, answer: list[str]) -> bool:
    if kind == "set":
        return {norm(a) for a in answer if norm(a)} == {norm(g) for g in gold}
    if kind == "yesno":
        got = {norm(a) for a in answer}
        return got == {gold}
    if kind == "number":
        nums = []
        for a in answer:
            nums += [int(x) for x in re.findall(r"\d+", a)] + [WORDS[w] for w in re.findall(r"[a-z]+", a.lower()) if w in WORDS]
        return len(nums) >= 1 and nums[0] == int(gold) and len(set(nums)) == 1
    if kind == "contains":  # every required token group appears somewhere in the answer
        blob = " ".join(answer).lower()
        return all(any(alt in blob for alt in group) for group in gold)
    raise ValueError(kind)
