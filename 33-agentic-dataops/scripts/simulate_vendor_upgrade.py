#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Simulate the upstream change: the fare vendor ships export format v3 on December 1.

v3 renames fare_cents (integer cents) to fare_amount (decimal dollars), adds a
payment_channel column and reorders the columns. Nothing else changes. Nobody
told the data team.
"""
from __future__ import annotations

import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_data import taps_for, write_export  # noqa: E402

V3_COLUMNS = ["tap_id", "tap_ts", "card_id", "device_id", "route_id", "stop_id", "fare_product", "fare_amount",
              "payment_channel"]


def main() -> int:
    d = date(2026, 12, 1)
    rng = random.Random(3301)
    rows = taps_for(d, rng)
    for r in rows:
        r["fare_amount"] = f"{r['fare_cents'] / 100:.2f}"
        r["payment_channel"] = rng.choices(["card", "mobile", "bank_card"], [70, 22, 8])[0]
    write_export(d, rows, V3_COLUMNS, "3.0")
    print(f"vendor drop: landing/fare_taps/{d:%Y-%m-%d}.csv  export_version 3.0  {len(rows):,} taps")
    print("columns:", ", ".join(V3_COLUMNS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
