#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Create DuckDB views that read the lakehouse tables in place (no copy).

DuckDB reads Iceberg with iceberg_scan() and Delta Lake with delta_scan().
The current Iceberg metadata file comes from the Iceberg catalog, so the
views point at the latest committed snapshot. Paths are relative
("lakehouse/..."), so the same views work from this folder and from inside
the Saiku container (working directory /app/saiku-home). Two identical small
DuckDB files are written, because one DuckDB file is opened by one process:

  lakehouse/serving/northvane.duckdb   for the scripts and the agent checks
  lakehouse/serving/saiku.duckdb       for Saiku

Neither file holds data rows; both hold only view definitions.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import duckdb
from pyiceberg.catalog.sql import SqlCatalog

ROOT = Path(__file__).resolve().parents[1]
LAKE = ROOT / "lakehouse"
EXT_DIR = ".runtime/duckdb_extensions"  # filled by scripts/stage_saiku_home.sh
TABLES = ["suppliers", "components", "products", "product_components", "failure_modes", "shipments", "warranty_claims"]

DERIVED = """
CREATE OR REPLACE VIEW product_quality AS
WITH c AS (
  SELECT product_id, region, CAST(date_trunc('month', claim_date) AS DATE) AS month,
         COUNT(*) AS warranty_claims, SUM(claim_cost) AS warranty_cost,
         COUNT(*) FILTER (WHERE failure_code = 'E24') AS drain_fault_claims
  FROM warranty_claims GROUP BY ALL),
f AS (
  SELECT product_id, region, CAST(strptime(event_month, '%Y-%m') AS DATE) AS month,
         SUM(event_count) AS fault_events
  FROM fault_events GROUP BY ALL)
SELECT s.ship_month AS month,
       strftime(s.ship_month, '%Y-%m') AS month_label,
       'Q' || CAST(quarter(s.ship_month) AS VARCHAR) || ' ' || CAST(year(s.ship_month) AS VARCHAR) AS quarter_label,
       s.product_id, p.product_name, p.product_line, s.region,
       s.units_shipped,
       COALESCE(c.warranty_claims, 0) AS warranty_claims,
       COALESCE(c.warranty_cost, 0) AS warranty_cost,
       COALESCE(c.drain_fault_claims, 0) AS drain_fault_claims,
       COALESCE(f.fault_events, 0) AS fault_events
FROM shipments s
JOIN products p USING (product_id)
LEFT JOIN c ON c.product_id = s.product_id AND c.region = s.region AND c.month = s.ship_month
LEFT JOIN f ON f.product_id = s.product_id AND f.region = s.region AND f.month = s.ship_month;

CREATE OR REPLACE VIEW warranty_claim AS
SELECT w.claim_id, w.claim_date,
       strftime(w.claim_date, '%Y-%m') AS month_label,
       'Q' || CAST(quarter(w.claim_date) AS VARCHAR) || ' ' || CAST(year(w.claim_date) AS VARCHAR) AS quarter_label,
       w.product_id, p.product_name, p.product_line, w.region,
       w.failure_code, fm.failure_name,
       w.component_id, c.component_name, c.supplier_id, s.supplier_name,
       COALESCE(w.pump_lot, 'not recorded') AS pump_lot,
       w.claim_cost
FROM warranty_claims w
JOIN products p USING (product_id)
JOIN failure_modes fm USING (failure_code)
JOIN components c USING (component_id)
JOIN suppliers s ON s.supplier_id = c.supplier_id;
"""


def current_metadata() -> dict[str, str]:
    cat = SqlCatalog("northvane", uri=f"sqlite:///{LAKE / 'catalog.db'}", warehouse=(LAKE / "warehouse").as_uri())
    out = {}
    for t in TABLES:
        loc = cat.load_table(f"northvane.{t}").metadata_location  # file:///.../metadata/000NN-....metadata.json
        out[t] = loc.split("/lakehouse/", 1)[1]  # path relative to lakehouse/
    return out


def build(db_path: Path, root: str, meta: dict[str, str]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path), config={"extension_directory": EXT_DIR})
    con.sql("LOAD iceberg; LOAD delta;")
    for t, rel in meta.items():
        table_dir, meta_file = rel.split("/metadata/")
        version = meta_file.removesuffix(".metadata.json")
        con.sql(
            f"CREATE VIEW {t} AS SELECT * FROM iceberg_scan('{root}/{table_dir}', "
            f"version = '{version}', allow_moved_paths = true)"
        )
    con.sql(f"CREATE VIEW fault_events AS SELECT * FROM delta_scan('{root}/warehouse/telemetry/fault_events')")
    con.sql(DERIVED)
    con.close()


def main() -> int:
    os.chdir(ROOT)
    meta = current_metadata()
    build(LAKE / "serving" / "northvane.duckdb", "lakehouse", meta)
    build(LAKE / "serving" / "saiku.duckdb", "lakehouse", meta)
    con = duckdb.connect(str(LAKE / "serving" / "northvane.duckdb"), read_only=True,
                         config={"extension_directory": EXT_DIR})
    n = con.execute("SELECT COUNT(*) FROM product_quality").fetchall()[0][0]
    print(f"ok  DuckDB views over Iceberg + Delta (product_quality: {n} rows, 0 rows copied)")
    for t, rel in meta.items():
        print(f"    {t:<20} -> Iceberg metadata v{int(rel.split('/metadata/')[1][:5])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
