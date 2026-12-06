#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the Dagster pipeline for one service day (or a range) and print every step and check.

  python scripts/run_pipeline.py --date 2026-12-01
  python scripts/run_pipeline.py --backfill 2026-11-01 2026-11-30 --quiet

Runs are recorded in the Dagster instance (.runtime/dagster_home), so the Dagster
UI and the agent read the same run logs.
"""
from __future__ import annotations

import argparse
import os
import sys
import warnings
from datetime import date, timedelta
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DAGSTER_HOME", str(ROOT / ".runtime" / "dagster_home"))
Path(os.environ["DAGSTER_HOME"]).mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))

from dagster import DagsterEventType, DagsterInstance, materialize  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

from pipeline.definitions import ASSETS  # noqa: E402

console = Console(width=int(os.environ.get("AGENT_WIDTH", "118")))
ORDER = ["routes", "raw_fare_taps", "stg_fare_taps", "fct_ridership_daily", "published_ridership"]


def summarize(result) -> tuple[list, list]:
    steps, checks = {}, []
    for ev in result.all_events:
        t = ev.event_type
        key = ev.asset_key.to_user_string() if getattr(ev, "asset_key", None) else (ev.step_key or "")
        if t == DagsterEventType.ASSET_MATERIALIZATION:
            md = ev.event_specific_data.materialization.metadata
            steps[key] = ("ok", ", ".join(f"{k} {v.value}" for k, v in md.items() if k in ("rows", "boardings", "fare_revenue", "routes", "file")))
        elif t == DagsterEventType.ASSET_CHECK_EVALUATION:
            e = ev.event_specific_data
            md = e.metadata or {}
            checks.append((e.asset_key.to_user_string(), e.check_name, e.passed, md.get("detail").value if md.get("detail") else ""))
        elif t == DagsterEventType.STEP_SKIPPED:
            steps[ev.step_key] = ("skipped", "upstream blocking check failed")
        elif t == DagsterEventType.STEP_FAILURE:
            steps.setdefault(ev.step_key, ("failed", str(ev.event_specific_data.error.message).strip()[:90]))
    return [(k, *steps.get(k, ("skipped", "upstream blocking check failed"))) for k in ORDER], checks


def run_day(day: str, quiet: bool = False, trigger: str = "schedule") -> bool:
    instance = DagsterInstance.get()
    result = materialize(ASSETS, partition_key=day, instance=instance, raise_on_error=False,
                         tags={"trigger": trigger, "service_date": day},
                         run_config={"loggers": {"console": {"config": {"log_level": "CRITICAL"}}}})
    steps, checks = summarize(result)
    ok = all(c[2] for c in checks) and steps[-1][1] == "ok"
    if quiet:
        bad = [f"{c[1]}" for c in checks if not c[2]]
        console.print(f"  {day}  run {result.run_id[:8]}  " + ("[green]all checks passed, published[/]" if ok else f"[red]FAILED {', '.join(bad)}[/]"))
        return ok
    console.print(f"[bold]Dagster run {result.run_id[:8]}[/]  service day {day}  trigger {trigger}")
    t = Table(show_header=True, header_style="bold", box=None, pad_edge=False, expand=True)
    t.add_column("asset / check", width=30, no_wrap=True)
    t.add_column("status", width=8, no_wrap=True)
    t.add_column("detail", ratio=1)
    for key, status, detail in steps:
        color = {"ok": "green", "skipped": "grey50", "failed": "red"}[status]
        t.add_row(f"[bold]{key}[/]", f"[{color}]{status}[/]", detail)
        for a, name, passed, det in checks:
            if a == key:
                t.add_row(f"  check {name}", "[green]pass[/]" if passed else "[red]FAIL[/]", det)
    console.print(t)
    console.print("[green]✓ published to serving/ for Saiku[/]" if ok else
                  "[red]✗ run failed: nothing published. Saiku still serves the last good day.[/]")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--backfill", nargs=2, metavar=("START", "END"))
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--trigger", default="schedule")
    a = ap.parse_args()
    if a.backfill:
        d, end, ok = date.fromisoformat(a.backfill[0]), date.fromisoformat(a.backfill[1]), True
        while d <= end:
            ok &= run_day(str(d), quiet=a.quiet, trigger="backfill")
            d += timedelta(days=1)
        return 0 if ok else 1
    return 0 if run_day(a.date or "2026-12-01", quiet=a.quiet, trigger=a.trigger) else 1


if __name__ == "__main__":
    sys.exit(main())
