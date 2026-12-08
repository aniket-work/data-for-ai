#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The run_sql guard on its own: which statements the data agent may run, and which it may not.

  python scripts/guard_check.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))

from rich.table import Table  # noqa: E402

from common import LAVENDER, SAFFRON, SLATE, console  # noqa: E402
from data_agent import guard_sql  # noqa: E402

CASES = [
    "SELECT property_id, sum(rooms_sold) FROM night_audit WHERE stay_month = '2026-10' GROUP BY 1",
    "SELECT channel_name FROM channels",
    "SELECT first_name, phone FROM guests WHERE loyalty_tier = 'Platinum'",
    "SELECT * FROM reservations r JOIN folio_charges f USING (reservation_id)",
    "DELETE FROM night_audit",
    "SELECT 1; DROP TABLE properties",
]


def short(why: str | None) -> str:
    if not why:
        return "certified view"
    if why.startswith("table"):
        return "not a certified view: " + why.split(" are not")[0].removeprefix("table(s) ")
    return why


def main() -> int:
    t = Table(title="run_sql guard · certified serving views only, one read-only SELECT", title_justify="left",
              header_style="bold", border_style="#334155")
    t.add_column("statement the model might write")
    t.add_column("verdict", justify="center")
    t.add_column("why", style=SLATE)
    for sql in CASES:
        why = guard_sql(sql)
        t.add_row(sql, f"[bold {LAVENDER}]DENIED[/]" if why else f"[bold {SAFFRON}]allowed[/]", short(why))
    console.print(t)
    console.print(f"[{SLATE}]Second line of defence: run_sql runs in an in-memory DuckDB that holds only the certified views, "
                  "with file access switched off.[/]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
