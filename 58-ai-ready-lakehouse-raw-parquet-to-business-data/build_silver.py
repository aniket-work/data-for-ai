"""Bronze -> Silver: curate the raw Parquet drops into a validated Silver table, written to BOTH
Delta Lake and Apache Iceberg, with bad records routed to a Quarantine table.

Usage: python build_silver.py
"""
from __future__ import annotations

import glob
import json
import os
import shutil

import pyarrow as pa
import pyarrow.parquet as pq
from deltalake import write_deltalake
from pyiceberg.catalog.sql import SqlCatalog

HERE = os.path.dirname(os.path.abspath(__file__))
BRONZE = os.path.join(HERE, "bronze")
SILVER = os.path.join(HERE, "silver")
CONTRACT = json.load(open(os.path.join(HERE, "contracts", "silver_dispatch_events.json")))

VALID_SITES = CONTRACT["valid_site_ids"]
VALID_STATUS = CONTRACT["valid_status"]


def bronze_files():
    return sorted(glob.glob(os.path.join(BRONZE, "shipments_batch_*.parquet")))


def read_bronze():
    """Read every Bronze drop and remember which file each row came from (union_by_name handles schema drift)."""
    files = bronze_files()
    parts = []
    for f in files:
        t0 = pq.read_table(f)
        if "market" not in t0.column_names:
            t0 = t0.append_column("market", pa.array([None] * t0.num_rows, pa.string()))
        t0 = t0.append_column("source_file", pa.array([os.path.basename(f)] * t0.num_rows, pa.string()))
        parts.append(t0.select(["event_id", "site_id", "event_ts", "energy_mwh", "price_usd_per_mwh", "status", "market", "source_file"]))
    t = pa.concat_tables(parts)
    return t


def curate(raw: pa.Table):
    rows = raw.to_pylist()
    rows.sort(key=lambda r: (r["source_file"], r["event_id"]))
    seen, silver, quarantine, duplicates = set(), [], [], []
    for r in rows:
        eid = r["event_id"]
        if eid in seen:
            duplicates.append(dict(r, quarantine_reason="duplicate_event_id"))
            continue
        seen.add(eid)
        reasons = []
        ts = None
        try:
            import datetime as dt
            ts = dt.datetime.strptime(r["event_ts"], "%Y-%m-%dT%H:%M:%S") if r["event_ts"] is not None else None
        except ValueError:
            ts = None
        if r["event_ts"] is None:
            reasons.append("missing_timestamp")
        elif ts is None:
            reasons.append("unparseable_timestamp")
        if r["energy_mwh"] is None or r["energy_mwh"] < 0:
            reasons.append("negative_energy_mwh")
        if r["price_usd_per_mwh"] is None or r["price_usd_per_mwh"] < 0:
            reasons.append("negative_price")
        if r["site_id"] not in VALID_SITES:
            reasons.append("unknown_site_id")
        if r["status"] not in VALID_STATUS:
            reasons.append("unknown_status")
        if reasons:
            quarantine.append(dict(r, quarantine_reason=";".join(reasons)))
            continue
        silver.append(dict(
            event_id=eid, site_id=r["site_id"], event_ts=ts,
            energy_mwh=round(r["energy_mwh"], 2), price_usd_per_mwh=round(r["price_usd_per_mwh"], 2),
            revenue_usd=round(r["energy_mwh"] * r["price_usd_per_mwh"], 2),
            status=r["status"], market=r.get("market") or "NOT_REPORTED",
            source_file=r["source_file"]))
    return silver, quarantine, duplicates


SILVER_SCHEMA = pa.schema([
    ("event_id", pa.string()), ("site_id", pa.string()), ("event_ts", pa.timestamp("us")),
    ("energy_mwh", pa.float64()), ("price_usd_per_mwh", pa.float64()), ("revenue_usd", pa.float64()),
    ("status", pa.string()), ("market", pa.string()), ("source_file", pa.string())])
QUAR_SCHEMA = pa.schema([
    ("event_id", pa.string()), ("site_id", pa.string()), ("event_ts", pa.string()),
    ("energy_mwh", pa.float64()), ("price_usd_per_mwh", pa.float64()), ("status", pa.string()),
    ("market", pa.string()), ("source_file", pa.string()), ("quarantine_reason", pa.string())])


def to_table(rows, schema):
    return pa.Table.from_pylist([{f.name: r.get(f.name) for f in schema} for r in rows], schema=schema)


def iceberg_catalog():
    wh = os.path.join(SILVER, "iceberg_warehouse")
    return SqlCatalog("cindercrest", uri=f"sqlite:///{os.path.join(SILVER, 'iceberg_catalog.db')}", warehouse=f"file://{wh}")


def main():
    if os.path.exists(SILVER):
        shutil.rmtree(SILVER)
    os.makedirs(SILVER)
    raw = read_bronze()
    silver, quarantine, duplicates = curate(raw)
    quar_all = quarantine + duplicates
    s_tbl = to_table(silver, SILVER_SCHEMA)
    q_tbl = to_table(sorted(quar_all, key=lambda r: (r["quarantine_reason"], r["event_id"])), QUAR_SCHEMA)

    # 1) plain Parquet copy of Silver (the baseline file format)
    os.makedirs(os.path.join(SILVER, "parquet"))
    pq.write_table(s_tbl, os.path.join(SILVER, "parquet", "dispatch_events.parquet"))

    # 2) real Delta Lake table
    dl = os.path.join(SILVER, "delta", "dispatch_events")
    write_deltalake(dl, s_tbl, mode="overwrite")

    # 3) real Apache Iceberg table in a SQL catalog
    cat = iceberg_catalog()
    cat.create_namespace_if_not_exists("silver")
    it = cat.create_table("silver.dispatch_events", schema=SILVER_SCHEMA)
    it.append(s_tbl)

    # Quarantine: Delta Lake table
    write_deltalake(os.path.join(SILVER, "delta", "quarantine_dispatch_events"), q_tbl, mode="overwrite")
    pq.write_table(q_tbl, os.path.join(SILVER, "parquet", "quarantine_dispatch_events.parquet"))

    stats = dict(bronze_rows=raw.num_rows, silver_rows=len(silver), quarantine_invalid=len(quarantine),
                 duplicates_removed=len(duplicates), quarantine_total=len(quar_all))
    json.dump(stats, open(os.path.join(SILVER, "curation_stats.json"), "w"), indent=2)
    print(f"Bronze raw rows read          : {raw.num_rows}")
    print(f"Duplicate rows removed        : {len(duplicates)}")
    print(f"Invalid rows quarantined      : {len(quarantine)}")
    print(f"Quarantine table rows (total) : {len(quar_all)}")
    print(f"Silver curated rows           : {len(silver)}")
    print("Silver written to: silver/parquet/, silver/delta/dispatch_events/ (Delta Lake), Iceberg silver.dispatch_events")


if __name__ == "__main__":
    main()
