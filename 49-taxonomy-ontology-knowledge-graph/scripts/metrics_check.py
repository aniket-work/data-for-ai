#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Trust, but verify: rentals, revenue and rule-breaking rentals per gear category from Saiku's governed
OSSIE metrics (MCP run_ossie_query), checked against plain Python over data/facts.json."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_serving  # noqa: E402
import graph_answers  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402
from saiku import CONNECTION, MODEL, SaikuMCP  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GOLD, ROSE = "#FFC145", "#FF7A8A"
console = Console(width=118, highlight=False)


def reference() -> dict:
    f = json.loads((ROOT / "data" / "facts.json").read_text())
    levels = build_serving.taxonomy_levels()
    _, rows, _ = graph_answers.validate()
    flagged = {r[0][0] + "-" + r[0][1:] for r in rows}
    ref = defaultdict(lambda: {"rentals": set(), "revenue_cad": 0.0, "rule": set()})
    for r in f["rentals"]:
        for ln in r["lines"]:
            cat = levels[ln["type"]][0]
            ref[cat]["rentals"].add(r["id"])
            ref[cat]["revenue_cad"] += ln["qty"] * r["days"] * f["price_per_day_cad"][ln["type"]]
            if r["id"] in flagged:
                ref[cat]["rule"].add(r["id"])
    return {k: {"rentals": len(v["rentals"]), "revenue_cad": round(v["revenue_cad"], 2), "rule_breaking_rentals": len(v["rule"])}
            for k, v in ref.items()}


def main() -> int:
    res = SaikuMCP().call("run_ossie_query", {
        "connection": CONNECTION, "model": MODEL, "rows": [{"dataset": "rental_lines", "field": "gear_category"}],
        "values": [{"metric": "rentals"}, {"metric": "revenue_cad"}, {"metric": "rule_breaking_rentals"}], "limit": 50})
    if "records" not in res:
        console.print(f"error: {res}")
        return 1
    ref = reference()
    t = Table(title="Per gear category: Saiku governed metrics over MCP vs plain Python on the raw facts", title_justify="left",
              header_style=f"bold {GOLD}", border_style="#334155")
    for c in ["gear category", "rentals", "revenue CAD", "rule-breaking rentals", "check"]:
        t.add_column(c, justify="left" if c == "gear category" else "right")
    ok_all, cells, out = True, 0, []
    for r in res["records"]:
        v = {k.split(".", 1)[-1]: (x["value"] if isinstance(x, dict) else x) for k, x in r.items()}
        cat = v["gear_category"]
        same = all(abs(float(v[m]) - ref[cat][m]) < 1e-6 for m in ("rentals", "revenue_cad", "rule_breaking_rentals"))
        cells += 3
        ok_all &= same
        out.append(v)
        t.add_row(cat, f"{int(float(v['rentals']))}", f"{float(v['revenue_cad']):,.2f}", f"{int(float(v['rule_breaking_rentals']))}",
                  f"[{GOLD}]match[/]" if same else f"[{ROSE}]DIFF[/]")
    console.print(t)
    (ROOT / "checks" / "metrics_check.json").write_text(json.dumps({"cells_checked": cells, "all_match": ok_all, "saiku": out}, indent=2) + "\n")
    console.print(f"[bold {GOLD if ok_all else ROSE}]{'PASS' if ok_all else 'FAIL'}[/]: {cells} metric values, Saiku and plain Python {'agree' if ok_all else 'disagree'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
