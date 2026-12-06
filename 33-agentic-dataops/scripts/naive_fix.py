#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""What a blind "self-healing" step would do: map the renamed column one-to-one and move on.

Runs in a sandbox copy of the warehouse with the same checks as production.
The rename makes the schema check pass, but the fare is now in dollars where the
contract expects cents, so revenue would be 100x too small. The checks catch it.
"""
from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))

from rich.console import Console  # noqa: E402

from tools import Tools  # noqa: E402

console = Console(width=int(os.environ.get("TOUR_WIDTH", "118")))


def show(t: Tools, mult: int) -> None:
    r = t.test_fix("2026-12-01", "fare_amount", "fare_cents", mult)
    console.print(f"[bold]sandbox: fare_amount → fare_cents × {mult}[/]")
    for c in r["checks"]:
        ok = c.startswith("PASS")
        console.print(f"  {'[#8CC7A1]PASS[/]' if ok else '[#D9467A]FAIL[/]'} {c.split(' ', 1)[1]}")
    sr = r.get("sandbox_result", {})
    console.print(f"  revenue for the day: [bold]${sr.get('fare_revenue', 0):,.2f}[/] from {sr.get('boardings', 0):,} boardings")
    console.print("[#8CC7A1]✓ every check passed[/]\n" if r["all_checks_passed"] else
                  "[#D9467A]✗ blocked: this would have published revenue 100x too small[/]\n")


def main() -> int:
    t = Tools()
    console.print("[grey62]Blind fix: the column was renamed, so just map it.[/]")
    show(t, 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
