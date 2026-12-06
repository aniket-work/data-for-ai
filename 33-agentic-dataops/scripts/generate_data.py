#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Seeded, fictional source data for Lumenford Transit.

Writes the reference data (routes) and one vendor export per service day for
November 2026 into landing/fare_taps/, exactly as the fare system vendor
(Brisklane Fare Systems, fictional) delivers it: export format v2.4, fare in
integer cents. The December 1 file is NOT written here; the vendor upgrade is
simulated later by scripts/simulate_vendor_upgrade.py.
"""
from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANDING = ROOT / "landing" / "fare_taps"
ROUTES = [  # route_id, route_name, mode, weight
    ("B1", "1 Harbour Loop", "Bus", 14), ("B4", "4 University", "Bus", 16), ("B7", "7 Crosstown", "Bus", 11),
    ("B12", "12 Airport Express", "Bus", 7), ("B22", "22 Northgate", "Bus", 9), ("B30", "30 Night Owl", "Bus", 3),
    ("LRB", "Blue Line", "Light rail", 22), ("LRG", "Green Line", "Light rail", 18),
]
FARES = [("ADULT", 275, 62), ("REDUCED", 135, 18), ("YOUTH", 0, 8), ("TRANSFER", 0, 12)]
V2_COLUMNS = ["tap_id", "tap_ts", "card_id", "route_id", "stop_id", "fare_product", "fare_cents", "device_id"]


def day_volume(d: date, rng: random.Random) -> int:
    base = {5: 3400, 6: 2600}.get(d.weekday(), 5200)
    return int(base * rng.uniform(0.93, 1.07))


def taps_for(d: date, rng: random.Random) -> list[dict]:
    rows = []
    route_ids = [r[0] for r in ROUTES]
    route_w = [r[3] for r in ROUTES]
    fare_names = [f[0] for f in FARES]
    fare_w = [f[2] for f in FARES]
    cents = {f[0]: f[1] for f in FARES}
    for i in range(day_volume(d, rng)):
        route = rng.choices(route_ids, route_w)[0]
        hour = rng.choices(range(5, 25), [2, 6, 10, 9, 6, 5, 5, 5, 5, 6, 8, 10, 9, 6, 4, 3, 2, 2, 1, 1])[0] % 24
        ts = datetime(d.year, d.month, d.day, hour, rng.randrange(60), rng.randrange(60))
        product = rng.choices(fare_names, fare_w)[0]
        rows.append({
            "tap_id": f"T{d:%y%m%d}{i:05d}",
            "tap_ts": ts.strftime("%Y-%m-%dT%H:%M:%S"),
            "card_id": f"C{rng.randrange(1, 42000):06d}",
            "route_id": route,
            "stop_id": f"S{rng.randrange(100, 980):04d}",
            "fare_product": product,
            "fare_cents": cents[product],
            "device_id": f"V{rng.randrange(1, 260):03d}",
        })
    rows.sort(key=lambda r: r["tap_ts"])
    return rows


def write_export(d: date, rows: list[dict], columns: list[str], version: str) -> None:
    LANDING.mkdir(parents=True, exist_ok=True)
    path = LANDING / f"{d:%Y-%m-%d}.csv"
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=columns)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in columns})
    manifest = {"vendor": "Brisklane Fare Systems", "feed": "fare_taps", "service_date": f"{d:%Y-%m-%d}",
                "export_version": version, "rows": len(rows)}
    (LANDING / f"{d:%Y-%m-%d}.manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main() -> int:
    rng = random.Random(33)
    (ROOT / "data").mkdir(exist_ok=True)
    with (ROOT / "data" / "routes.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["route_id", "route_name", "mode"])
        for r in ROUTES:
            w.writerow(r[:3])
    for old in LANDING.glob("*"):
        old.unlink()
    d, total = date(2026, 11, 1), 0
    while d <= date(2026, 11, 30):
        rows = taps_for(d, rng)
        write_export(d, rows, V2_COLUMNS, "2.4")
        total += len(rows)
        d += timedelta(days=1)
    print(f"ok  landing/fare_taps: 30 vendor exports (v2.4, fare in cents), {total:,} taps, Nov 1-30 2026")
    print(f"ok  data/routes.csv: {len(ROUTES)} routes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
