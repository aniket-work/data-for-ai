#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check that Saiku's governed OSSIE metrics match DuckDB reading the Iceberg + Delta tables directly.

Saiku side:  MCP run_ossie_query (claim_rate_per_1000, warranty_claims, drain_fault_claims by product and quarter)
DuckDB side: plain SQL over the same open tables (lakehouse/serving/northvane.duckdb views)
"""
from __future__ import annotations

import json
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))

import duckdb  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

from tools import Tools  # noqa: E402

BLUE, CLAY = "#0EA5E9", "#E07A5F"
console = Console(width=int(os.environ.get("TOUR_WIDTH", "118")))
QUARTERS = ["Q2 2026", "Q3 2026"]


def main() -> int:
    os.chdir(ROOT)
    saiku = Tools().query_metrics(["claim_rate_per_1000", "warranty_claims", "drain_fault_claims"],
                                  ["product_id"], QUARTERS)
    if "rows" not in saiku:
        console.print(f"[{CLAY}]error:[/] {saiku}")
        return 1
    con = duckdb.connect(str(ROOT / "lakehouse" / "serving" / "northvane.duckdb"), read_only=True,
                          config={"extension_directory": ".runtime/duckdb_extensions"})
    direct = {(r[0], r[1]): r[2:] for r in con.execute("""
        SELECT product_id, quarter_label,
               round(1000.0 * sum(warranty_claims) / sum(units_shipped), 2), sum(warranty_claims), sum(drain_fault_claims)
        FROM product_quality WHERE quarter_label IN ('Q2 2026', 'Q3 2026') GROUP BY ALL""").fetchall()}
    t = Table(title="Saiku (OSSIE metrics, MCP) vs DuckDB (direct SQL on Iceberg + Delta)", title_justify="left",
              header_style=f"bold {BLUE}")
    for c in ("product", "quarter", "claims / 1,000 (Saiku)", "DuckDB", "claims", "E24 drain", "match"):
        t.add_column(c, justify="left" if c in ("product", "quarter") else "right")
    ok = True
    for r in saiku["rows"]:
        d = direct.get((r["product_id"], r["quarter_label"]))
        same = d is not None and abs(float(d[0]) - float(r["claim_rate_per_1000"])) < 0.006 and int(d[1]) == int(r["warranty_claims"])
        ok &= same
        t.add_row(r["product_id"], r["quarter_label"], f"{r['claim_rate_per_1000']:.2f}", f"{float(d[0]):.2f}" if d else "-",
                  f"{int(r['warranty_claims']):,}", f"{int(r['drain_fault_claims']):,}",
                  f"[{BLUE}]ok[/]" if same else f"[{CLAY}]DIFF[/]")
    console.print(t)
    out = ROOT / "checks" / "metrics_check.json"
    out.write_text(json.dumps({"saiku": saiku["rows"], "all_match": ok}, indent=2) + "\n")
    console.print(f"[bold {BLUE if ok else CLAY}]{'PASS' if ok else 'FAIL'}[/]: {len(saiku['rows'])} rows, "
                  f"Saiku and DuckDB {'agree' if ok else 'disagree'}  (wrote checks/metrics_check.json)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
