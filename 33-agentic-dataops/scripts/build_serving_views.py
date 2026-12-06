#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Create serving/saiku.duckdb: a tiny DuckDB file that holds only views over the
published Parquet files. Saiku reads it; the pipeline never writes to it, so
the two never fight over a database lock. Paths are relative ("serving/...").
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    os.chdir(ROOT)
    db = ROOT / "serving" / "saiku.duckdb"
    db.parent.mkdir(parents=True, exist_ok=True)
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))
    con.execute("CREATE VIEW ridership_daily AS SELECT * FROM read_parquet('serving/ridership_daily/*.parquet')")
    con.execute("CREATE VIEW routes AS SELECT * FROM read_parquet('serving/routes.parquet')")
    days, last = con.execute("SELECT count(DISTINCT service_date), max(service_date) FROM ridership_daily").fetchone()
    con.close()
    print(f"ok  serving/saiku.duckdb: 2 views over Parquet ({days} published days, latest {last})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
