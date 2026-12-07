#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Numbers come from the semantic model, not from the graph: battery thermal warranty claims by bike
model and quarter, from Saiku's governed OSSIE metrics (MCP run_ossie_query), checked against plain
DuckDB SQL on the same Parquet files."""
from __future__ import annotations

import json
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "graphrag"))

import duckdb  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

from saiku import CONNECTION, MODEL, SaikuMCP  # noqa: E402

GOLD, BLUE, SLATE = "#F2B33D", "#6C9BD2", "#94A3B8"
console = Console(width=134, highlight=False)


def main() -> int:
    os.chdir(ROOT)
    res = SaikuMCP().call("run_ossie_query", {
        "connection": CONNECTION, "model": MODEL,
        "rows": [{"dataset": "bike_model", "field": "model_name"}, {"dataset": "warranty_claims", "field": "claim_quarter"}],
        "values": [{"metric": "claims"}, {"metric": "claim_cost"}],
        "filters": [{"dataset": "warranty_claims", "field": "failure_category", "op": "EQ", "value": "Battery thermal"}],
        "limit": 50})
    if "records" not in res:
        console.print(f"error: {res}")
        return 1
    rows = [{k.split(".", 1)[-1]: (v["value"] if isinstance(v, dict) else v) for k, v in r.items()} for r in res["records"]]
    con = duckdb.connect()
    direct = {(r[0], r[1]): r[2:] for r in con.execute("""
        SELECT m.model_name, c.claim_quarter, count(*), round(sum(c.claim_cost_usd), 2)
        FROM read_parquet('serving/warranty_claims.parquet') c JOIN read_parquet('serving/bike_models.parquet') m USING (model_id)
        WHERE c.failure_category = 'Battery thermal' GROUP BY ALL""").fetchall()}
    quarters = sorted({r["claim_quarter"] for r in rows}); models = sorted({r["model_name"] for r in rows})
    cell = {(r["model_name"], r["claim_quarter"]): r for r in rows}
    t = Table(title="Battery thermal warranty claims · Saiku (Apache OSSIE metric 'claims', MCP) vs DuckDB SQL",
              title_justify="left", header_style=f"bold {GOLD}", border_style="#334155")
    t.add_column("bike model")
    for q in quarters:
        t.add_column(q, justify="right")
    t.add_column("match", justify="right")
    ok = True
    for mdl in models:
        vals, same = [], True
        for q in quarters:
            r = cell.get((mdl, q)); d = direct.get((mdl, q))
            n = int(r["claims"]) if r else 0
            same &= (d is None and r is None) or (d is not None and r is not None and int(d[0]) == n and abs(float(d[1]) - float(r["claim_cost"])) < 0.01)
            vals.append(f"{n}")
        ok &= same
        t.add_row(mdl, *vals, "ok" if same else "DIFF")
    console.print(t)
    console.print(f"[{SLATE}]The dealer portal records the model and part number PX-48, but not the internal pack revision.[/]")
    (ROOT / "checks" / "claims_check.json").write_text(json.dumps({"saiku": rows, "all_match": ok}, indent=2) + "\n")
    console.print(f"[bold {GOLD if ok else BLUE}]{'PASS' if ok else 'FAIL'}[/]: Saiku and DuckDB {'agree' if ok else 'disagree'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
