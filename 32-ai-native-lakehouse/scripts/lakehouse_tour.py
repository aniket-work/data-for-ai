#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A guided tour of the Northvane lakehouse: open table formats, read by one engine.

  python scripts/lakehouse_tour.py iceberg   Iceberg: snapshots, schema evolution, time travel
  python scripts/lakehouse_tour.py delta     Delta Lake: streamed versions, time travel
  python scripts/lakehouse_tour.py sql       DuckDB reads Iceberg and Delta tables in one query
"""
from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
from rich.console import Console  # noqa: E402
from rich.table import Table  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LAKE = ROOT / "lakehouse"
console = Console(width=int(os.environ.get("TOUR_WIDTH", "118")))
BLUE, CLAY = "#0EA5E9", "#E07A5F"


def iceberg() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_lakehouse import catalog

    tbl = catalog().load_table("northvane.warranty_claims")
    console.print(f"[bold {BLUE}]Iceberg table[/] northvane.warranty_claims   "
                  f"partitioned by [bold]{tbl.spec().fields[0].transform}({tbl.schema().find_field(tbl.spec().fields[0].source_id).name})[/]")
    t = Table(title="Snapshots: every monthly load is an atomic commit", title_justify="left", header_style=f"bold {BLUE}")
    for c in ("#", "snapshot id", "operation", "rows added", "rows total", "schema"):
        t.add_column(c, justify="right" if c in ("#", "rows added", "rows total", "schema") else "left")
    for i, s in enumerate(tbl.snapshots(), 1):
        summ = s.summary
        t.add_row(str(i), str(s.snapshot_id)[:12] + "…", str(summ.operation.value if summ else ""),
                  f"{int(summ['added-records']):,}", f"{int(summ['total-records']):,}", str(s.schema_id))
    console.print(t)
    schemas = tbl.metadata.schemas
    first, last = schemas[0], schemas[-1]
    added = [f.name for f in last.fields if f.name not in {x.name for x in first.fields}]
    console.print(f"[bold {BLUE}]Schema evolution:[/] schema {first.schema_id} → schema {last.schema_id}, "
                  f"added column [bold]{', '.join(added)}[/] in July. No rewrite of old files.")
    snaps = tbl.snapshots()
    june = snaps[5]
    old = tbl.scan(snapshot_id=june.snapshot_id).to_arrow()
    now = tbl.scan().to_arrow()
    console.print(f"[bold {BLUE}]Time travel:[/] as of snapshot 6 (end of June) → {old.num_rows:,} claims, "
                  f"{len(old.schema)} columns.  Current → {now.num_rows:,} claims, {len(now.schema)} columns.")


def delta() -> None:
    from deltalake import DeltaTable

    path = str(LAKE / "warehouse" / "telemetry" / "fault_events")
    dt = DeltaTable(path)
    console.print(f"[bold {BLUE}]Delta Lake table[/] telemetry/fault_events   (connected-appliance fault codes, streamed in micro-batches)")
    t = Table(title="Transaction log: _delta_log/ holds one JSON commit per micro-batch", title_justify="left", header_style=f"bold {BLUE}")
    for c in ("version", "operation", "rows added", "files"):
        t.add_column(c, justify="right" if c != "operation" else "left")
    for h in sorted(dt.history(), key=lambda h: h["version"]):
        m = h.get("operationMetrics") or {}
        t.add_row(str(h["version"]), h["operation"], f"{int(m.get('num_added_rows', 0)):,}", str(m.get("num_added_files", "")))
    console.print(t)
    v5 = DeltaTable(path, version=5).to_pyarrow_table()
    now = dt.to_pyarrow_table()
    console.print(f"[bold {BLUE}]Time travel:[/] version 5 → {v5.num_rows:,} rows.  Latest version {dt.version()} → {now.num_rows:,} rows.")


def sql() -> None:
    import duckdb

    os.chdir(ROOT)
    con = duckdb.connect(str(LAKE / "serving" / "northvane.duckdb"), read_only=True,
                          config={"extension_directory": ".runtime/duckdb_extensions"})
    q = """
SELECT p.product_id,
       round(1000.0 * count(*) FILTER (WHERE quarter(w.claim_date) = 2) / any_value(s.q2), 2) AS q2_claims_per_1000,
       round(1000.0 * count(*) FILTER (WHERE quarter(w.claim_date) = 3) / any_value(s.q3), 2) AS q3_claims_per_1000,
       any_value(f.e24_q3) AS e24_faults_q3_telemetry
FROM warranty_claims w                                   -- Apache Iceberg
JOIN products p USING (product_id)                       -- Apache Iceberg
JOIN (SELECT product_id,
             sum(units_shipped) FILTER (WHERE quarter(ship_month) = 2) AS q2,
             sum(units_shipped) FILTER (WHERE quarter(ship_month) = 3) AS q3
      FROM shipments GROUP BY 1) s USING (product_id)      -- Apache Iceberg
LEFT JOIN (SELECT product_id, sum(event_count) AS e24_q3
           FROM fault_events                             -- Delta Lake
           WHERE fault_code = 'E24' AND event_month BETWEEN '2026-07' AND '2026-09'
           GROUP BY 1) f USING (product_id)
WHERE year(w.claim_date) = 2026
GROUP BY 1 ORDER BY q3_claims_per_1000 DESC LIMIT 5"""
    console.print(f"[{CLAY}]-- one engine (DuckDB), two open table formats, no copy[/]")
    console.print(q.strip(), highlight=False, markup=False)
    rows = con.execute(q).fetchall()
    cols = [d[0] for d in con.description]
    t = Table(header_style=f"bold {BLUE}")
    for c in cols:
        t.add_column(c, justify="left" if c == "product_id" else "right")
    for r in rows:
        t.add_row(*[f"{v:,}" if isinstance(v, int) else (f"{v:.2f}" if isinstance(v, float) else ("–" if v is None else str(v))) for v in r])
    console.print(t)


if __name__ == "__main__":
    {"iceberg": iceberg, "delta": delta, "sql": sql}[(sys.argv[1:] or ["iceberg"])[0]]()
    sys.stdout.flush()
    os._exit(0)  # the deltalake runtime can abort noisily at interpreter shutdown
