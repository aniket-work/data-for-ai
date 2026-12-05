#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stream connected-appliance fault events into a Delta Lake table.

A small micro-batch writer: each month of events is one append (one Delta
version), the way a streaming job commits small batches to the lakehouse.
"""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
from deltalake import DeltaTable, write_deltalake

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "lakehouse" / "warehouse" / "telemetry" / "fault_events"


def main() -> int:
    delay = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
    if TABLE.exists():
        shutil.rmtree(TABLE)
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    events = pacsv.read_csv(
        ROOT / "data" / "fault_events.csv",
        convert_options=pacsv.ConvertOptions(column_types={"event_count": pa.int32()}),
    )
    for month in sorted(set(events.column("event_month").to_pylist())):
        batch = events.filter(pc.equal(events.column("event_month"), month))
        write_deltalake(str(TABLE), batch, mode="append")
        dt = DeltaTable(str(TABLE))
        print(f"delta    telemetry.fault_events  batch {month}  +{batch.num_rows:>3} rows  -> version {dt.version()}")
        time.sleep(delay)
    return 0


if __name__ == "__main__":
    sys.exit(main())
