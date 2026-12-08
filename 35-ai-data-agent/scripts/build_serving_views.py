#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the certified serving layer from the raw warehouse.

serving/night_audit.parquet  one row per sold or complimentary room night, plus one
                             inventory row per hotel per day (rooms available).
serving/properties.parquet, serving/channels.parquet
serving/saiku.duckdb         a tiny DuckDB file with views over the Parquet files (Saiku reads it)

Definitions (the same ones the Apache OSSIE semantic model documents):
  room night sold   a night of a checked-out or in-house reservation, rate code not COMP or STAFF
  room revenue      the nightly rate of every room night sold, on the night it was stayed (CAD)
  rooms available   rooms_total minus rooms out of order, per hotel per day
Cancelled and no-show reservations never occupy a room.
"""
from __future__ import annotations

import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
START, END = "2026-07-01", "2026-10-31"

NIGHT_AUDIT = f"""
WITH nights AS (
  SELECT r.res_id, r.property_id, r.channel_id, r.rate_code,
         coalesce(nullif(g.loyalty_tier, ''), 'None') AS loyalty_tier,
         CAST(n.d AS DATE) AS stay_date, r.nightly_rate
  FROM wh.reservations r
  JOIN wh.guests g USING (guest_id),
  LATERAL (SELECT unnest(generate_series(r.arrival_date, r.departure_date - INTERVAL 1 DAY, INTERVAL 1 DAY)) AS d) n
  WHERE r.status IN ('checked_out', 'in_house')
)
SELECT stay_date, strftime(stay_date, '%Y-%m') AS stay_month,
       strftime(stay_date, '%Y') || '-Q' || quarter(stay_date) AS stay_quarter,
       property_id, channel_id, rate_code, loyalty_tier,
       CASE WHEN rate_code IN ('COMP', 'STAFF') THEN 0 ELSE 1 END AS rooms_sold,
       CASE WHEN rate_code IN ('COMP', 'STAFF') THEN 1 ELSE 0 END AS comp_rooms,
       CASE WHEN rate_code IN ('COMP', 'STAFF') THEN 0 ELSE nightly_rate END AS room_revenue_cad,
       0 AS rooms_available
FROM nights WHERE stay_date BETWEEN DATE '{START}' AND DATE '{END}'
UNION ALL
SELECT inv_date, strftime(inv_date, '%Y-%m'), strftime(inv_date, '%Y') || '-Q' || quarter(inv_date),
       property_id, 'INV', 'n/a', 'n/a', 0, 0, 0.0, rooms_total - rooms_out_of_order
FROM wh.room_inventory WHERE inv_date BETWEEN DATE '{START}' AND DATE '{END}'
"""


def main() -> int:
    os.chdir(ROOT)
    out = ROOT / "serving"
    out.mkdir(exist_ok=True)
    con = duckdb.connect()
    con.execute("ATTACH 'warehouse/wrenfield.duckdb' AS wh (READ_ONLY)")
    con.execute(f"COPY ({NIGHT_AUDIT} ORDER BY 1, 4) TO 'serving/night_audit.parquet' (FORMAT parquet)")
    con.execute("COPY (SELECT * FROM wh.properties) TO 'serving/properties.parquet' (FORMAT parquet)")
    con.execute("COPY (SELECT * FROM wh.channels UNION ALL SELECT 'INV', '(room inventory row)') TO 'serving/channels.parquet' (FORMAT parquet)")
    n = con.execute("SELECT count(*) FILTER (WHERE rooms_sold + comp_rooms > 0), count(*) FILTER (WHERE rooms_available > 0) "
                    "FROM 'serving/night_audit.parquet'").fetchone()
    con.close()
    db = out / "saiku.duckdb"
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))
    for view in ["night_audit", "properties", "channels"]:
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM read_parquet('serving/{view}.parquet')")
    con.close()
    print(f"ok  serving/: night_audit ({n[0]:,} room nights + {n[1]:,} inventory days), properties, channels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
