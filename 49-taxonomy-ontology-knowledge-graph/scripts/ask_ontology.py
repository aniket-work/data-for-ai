#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read the ontology that Saiku serves from the Apache OSSIE package (REST and MCP), then let a local
LLM answer rule questions with it as context.

Saiku hands over context (concepts, is-a links, verbalized relationships). It does not reason:
the answer comes from the LLM reading that context, and the checks over real rentals ran in the
SHACL validator before the data reached Saiku.

  python scripts/ask_ontology.py            fetch, summarize, ask
  python scripts/ask_ontology.py --no-llm   fetch and summarize only
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
from rich.console import Console  # noqa: E402
from saiku import CONNECTION, MODEL, SaikuMCP  # noqa: E402

GOLD, ROSE, SLATE = "#FFC145", "#FF7A8A", "#94A3B8"
con = Console(width=118, highlight=False)
QUESTIONS = [
    "A member without the Open Water certificate wants an Expedition Canoe for a trip to Ridge Lakes, a Backcountry zone. "
    "List every rule that applies and what the rental must include.",
    "How often must a Packraft be inspected, and why?",
]


def lines(ontology: list) -> list[str]:
    out = []
    for e in ontology:
        c = e.get("concept") or {}
        name = c.get("name") if isinstance(c, dict) else c
        for r in e.get("relationships") or []:
            for v in r.get("verbalizes") or []:
                out.append(v.replace("{", "").replace("}", ""))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args()
    s = SaikuMCP()
    rest = s.get_ontology()
    tools = s.list_tools()
    mcp = s.call("describe_ossie_ontology", {"connection": CONNECTION, "model": MODEL})
    onto = mcp.get("ontology") or rest.get("ontology") or []
    facts = lines(onto)
    (common.ROOT / "checks").mkdir(exist_ok=True)
    (common.ROOT / "checks" / "ontology_mcp.json").write_text(json.dumps(mcp, indent=2) + "\n")
    con.print(f"[{SLATE}]GET /rest/saiku/api/ai/ossie/ontology/{CONNECTION}/{MODEL}[/]  ->  {len(rest.get('ontology') or [])} concepts")
    con.print(f"[{SLATE}]MCP tools/call describe_ossie_ontology[/]  ->  {len(onto)} concepts, {len(facts)} verbalized relationships "
              f"({len(tools)} MCP tools on this Saiku)")
    for f in [x for x in facts if any(k in x for k in ("PFD", "Certificate", "Bear", "inspected", "extends TouringWatercraft"))][:9]:
        con.print(f"  [{GOLD}]·[/] {f}")
    if a.no_llm:
        return 0
    ctx = "ONTOLOGY FROM SAIKU (verbalized)\n" + "\n".join(facts)
    for q in QUESTIONS:
        body = {"model": "local", "temperature": 0.2, "seed": 1, "max_tokens": 260,
                "messages": [{"role": "system", "content": "You answer questions about Larchmere Outfitters, a gear rental club, "
                              "using ONLY the ontology below. A class inherits the rules of the classes it extends. Be brief: at most 8 short lines, plain text.\n\n" + ctx},
                             {"role": "user", "content": q}]}
        req = urllib.request.Request(common.LLM + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as resp:
            ans = json.loads(resp.read().decode())["choices"][0]["message"]["content"].strip().replace("**", "")
        con.print(f"\n[bold {ROSE}]Q[/] {q}\n[bold {GOLD}]A[/] {ans}")
    con.print(f"\n[{SLATE}]Saiku supplied the context. The local LLM did the reading. Rule checks on real rentals ran in the SHACL validator.[/]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
