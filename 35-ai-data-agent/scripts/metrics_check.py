#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Trust, but verify: RevPAR, ADR and occupancy per hotel and month from Saiku's governed
OSSIE metrics (MCP run_ossie_query), checked against hand-reviewed SQL on the RAW warehouse
(agent/gold.py), which does not use the serving layer at all."""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))

from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

import gold  # noqa: E402
from saiku import CONNECTION, MODEL, SaikuMCP  # noqa: E402

SAFFRON, LAVENDER, SLATE = "#F5A524", "#B79CED", "#94A3B8"
console = Console(width=140, highlight=False)
MONTHS = {"2026-07": ("2026-07-01", "2026-07-31"), "2026-08": ("2026-08-01", "2026-08-31"),
          "2026-09": ("2026-09-01", "2026-09-30"), "2026-10": ("2026-10-01", "2026-10-31")}


def main() -> int:
    res = SaikuMCP().call("run_ossie_query", {
        "connection": CONNECTION, "model": MODEL,
        "rows": [{"dataset": "property", "field": "property_name"}, {"dataset": "night_audit", "field": "stay_month"}],
        "values": [{"metric": "revpar"}, {"metric": "adr"}, {"metric": "occupancy"}], "limit": 100})
    if "records" not in res:
        console.print(f"error: {res}")
        return 1
    saiku = {}
    for r in res["records"]:
        v = {k.split(".", 1)[-1]: (x["value"] if isinstance(x, dict) else x) for k, x in r.items()}
        saiku[(v["property_name"], v["stay_month"])] = v
    c = gold.con()
    t = Table(title="RevPAR (CAD) per hotel and month · Saiku governed metric over MCP vs hand-written SQL on the raw tables",
              title_justify="left", header_style=f"bold {SAFFRON}", border_style="#334155")
    t.add_column("hotel")
    for m in MONTHS:
        t.add_column(m, justify="right")
    t.add_column("revpar, adr, occupancy", justify="right")
    ok_all, cells = True, 0
    hotels = sorted({h for h, _ in saiku})
    for h in hotels:
        row, same = [], True
        for m, (a, b) in MONTHS.items():
            ref = gold.kpis_by_property(c, a, b)[h]
            s = saiku.get((h, m))
            for k in ("revpar", "adr", "occupancy"):
                same &= s is not None and abs(float(s[k]) - ref[k]) < 1e-6
                cells += 1
            row.append(f"{float(s['revpar']):,.2f}" if s else "-")
        ok_all &= same
        t.add_row(h, *row, f"[{SAFFRON}]all match[/]" if same else f"[{LAVENDER}]DIFF[/]")
    console.print(t)
    (ROOT / "checks" / "metrics_check.json").write_text(json.dumps(
        {"cells_checked": cells, "all_match": ok_all,
         "saiku": [dict(hotel=h, month=m, **{k: saiku[(h, m)][k] for k in ("revpar", "adr", "occupancy")}) for h, m in sorted(saiku)]},
        indent=2) + "\n")
    console.print(f"[bold {SAFFRON if ok_all else LAVENDER}]{'PASS' if ok_all else 'FAIL'}[/]: {cells} metric values, "
                  f"Saiku and raw SQL {'agree' if ok_all else 'disagree'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
