#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Create serving/: Parquet copies of data/*.csv and serving/saiku.duckdb, a tiny DuckDB
file that holds only views over them. Saiku reads it. Paths are relative ("serving/...")."""
from __future__ import annotations

import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
TABLES = {"warranty_claims": "warranty_claims", "bike_models": "bike_models", "retailers": "retailers"}


def main() -> int:
    os.chdir(ROOT)
    out = ROOT / "serving"
    out.mkdir(exist_ok=True)
    con = duckdb.connect()
    for name in TABLES:
        con.execute(f"COPY (SELECT * FROM read_csv_auto('data/{name}.csv', header=true)) TO 'serving/{name}.parquet' (FORMAT parquet)")
    con.close()
    db = out / "saiku.duckdb"
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))
    for view, name in TABLES.items():
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM read_parquet('serving/{name}.parquet')")
    n = con.execute("SELECT count(*) FROM warranty_claims").fetchone()[0]
    con.close()
    print(f"ok  serving/saiku.duckdb: 3 views over Parquet ({n} warranty claims)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
