#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the serving table Saiku reads: one row per rental line, with the taxonomy levels as columns
and the rule each rental broke (from the SHACL validator over the knowledge graph).

serving/rental_lines.parquet  + serving/saiku.duckdb (a tiny DuckDB file holding a view over the Parquet file)
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import graph_answers  # noqa: E402

ROOT = common.ROOT


def taxonomy_levels() -> dict:
    """gear type id -> (category, subcategory, type) labels, read from the taxonomy."""
    g = common.graph("taxonomy.ttl")
    q = graph_answers.P + """SELECT ?x ?l ?pl ?tl WHERE { ?x skos:prefLabel ?l ; skos:broader ?p . ?p skos:prefLabel ?pl .
       ?x skos:broader+ ?t . ?t skos:topConceptOf lmt:Gear ; skos:prefLabel ?tl . FILTER NOT EXISTS { ?x ^skos:broader ?c } }"""
    return {str(r.x).split("#")[-1]: (str(r.tl), str(r.pl), str(r.l)) for r in g.query(q)}


def main() -> int:
    os.chdir(ROOT)
    f = json.loads((ROOT / "data" / "facts.json").read_text())
    levels = taxonomy_levels()
    _, rows, _ = graph_answers.validate()
    broken: dict[str, str] = {}
    for focus, msg in rows:
        rid = focus[0] + "-" + focus[1:]
        broken[rid] = (broken.get(rid, "") + " + " if rid in broken else "") + msg.split(":")[0]
    recs = []
    for r in f["rentals"]:
        for i, ln in enumerate(r["lines"], 1):
            cat, sub, typ = levels[ln["type"]]
            recs.append((f"{r['id']}-{i}", r["id"], r["member"], r["start"], r["start"][:7], f["zones"][r["zone"]]["label"],
                         f["zones"][r["zone"]]["kind"], cat, sub, typ, ln["qty"], r["days"], ln["qty"] * r["days"],
                         float(ln["qty"] * r["days"] * f["price_per_day_cad"][ln["type"]]), broken.get(r["id"], "none")))
    (ROOT / "serving").mkdir(exist_ok=True)
    con = duckdb.connect()
    con.execute("""CREATE TABLE t (line_id VARCHAR, rental_id VARCHAR, member_id VARCHAR, start_date DATE, start_month VARCHAR,
        zone VARCHAR, zone_type VARCHAR, gear_category VARCHAR, gear_subcategory VARCHAR, gear_type VARCHAR, quantity INTEGER,
        days INTEGER, gear_days INTEGER, revenue_cad DOUBLE, rule_broken VARCHAR)""")
    con.executemany("INSERT INTO t VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", recs)
    con.execute("COPY (SELECT * FROM t ORDER BY line_id) TO 'serving/rental_lines.parquet' (FORMAT parquet)")
    con.close()
    db = ROOT / "serving" / "saiku.duckdb"
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))
    con.execute("CREATE VIEW rental_lines AS SELECT * FROM read_parquet('serving/rental_lines.parquet')")
    con.close()
    print(f"ok  serving/rental_lines: {len(recs)} rental lines, {len(broken)} rentals flagged by the rules")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
