#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check that Saiku's governed OSSIE metrics match plain DuckDB SQL on the published Parquet files.

Saiku side:  MCP run_ossie_query (boardings, fare_revenue, avg_fare_per_boarding by route and month)
DuckDB side: plain SQL over serving/ridership_daily/*.parquet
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

from saiku_mcp import CONNECTION, MODEL, SaikuMCP  # noqa: E402

SAGE, RASP = "#8CC7A1", "#D9467A"
console = Console(width=int(os.environ.get("TOUR_WIDTH", "118")))


def main() -> int:
    os.chdir(ROOT)
    res = SaikuMCP().call("run_ossie_query", {
        "connection": CONNECTION, "model": MODEL,
        "rows": [{"dataset": "ridership_daily", "field": "month_label"}, {"dataset": "ridership_daily", "field": "mode"}],
        "values": [{"metric": "boardings"}, {"metric": "fare_revenue"}, {"metric": "avg_fare_per_boarding"}],
        "filters": [], "limit": 50})
    if "records" not in res:
        console.print(f"[{RASP}]error:[/] {res}")
        return 1
    rows = [{k.split(".", 1)[-1]: (v["value"] if isinstance(v, dict) else v) for k, v in r.items()} for r in res["records"]]
    rows.sort(key=lambda r: (r["month_label"], r["mode"]))
    con = duckdb.connect()
    direct = {(r[0], r[1]): r[2:] for r in con.execute("""
        SELECT month_label, mode, sum(boardings), round(sum(fare_revenue), 2), sum(fare_revenue) / sum(boardings)
        FROM read_parquet('serving/ridership_daily/*.parquet') GROUP BY ALL""").fetchall()}
    last = con.execute("SELECT max(service_date) FROM read_parquet('serving/ridership_daily/*.parquet')").fetchone()[0]
    t = Table(title=f"Saiku (OSSIE metrics, MCP) vs DuckDB (plain SQL on published Parquet) · data through {last}",
              title_justify="left", header_style=f"bold {SAGE}")
    for c in ("month", "mode", "boardings (Saiku)", "fare revenue (Saiku)", "DuckDB", "$ / boarding", "match"):
        t.add_column(c, justify="left" if c in ("month", "mode") else "right")
    ok = True
    for r in rows:
        d = direct.get((r["month_label"], r["mode"]))
        same = d is not None and int(d[0]) == int(r["boardings"]) and abs(float(d[1]) - float(r["fare_revenue"])) < 0.01
        ok &= same
        t.add_row(r["month_label"], r["mode"], f"{int(r['boardings']):,}", f"${float(r['fare_revenue']):,.2f}",
                  f"${float(d[1]):,.2f}" if d else "-", f"${float(r['avg_fare_per_boarding']):.2f}",
                  f"[{SAGE}]ok[/]" if same else f"[{RASP}]DIFF[/]")
    console.print(t)
    (ROOT / "checks" / "metrics_check.json").write_text(json.dumps({"saiku": rows, "data_through": str(last), "all_match": ok}, indent=2) + "\n")
    console.print(f"[bold {SAGE if ok else RASP}]{'PASS' if ok else 'FAIL'}[/]: {len(rows)} rows, Saiku and DuckDB "
                  f"{'agree' if ok else 'disagree'}  (wrote checks/metrics_check.json)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
