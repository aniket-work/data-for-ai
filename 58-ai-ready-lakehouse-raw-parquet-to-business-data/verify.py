"""Verify every gold number, the Bronze vs Gold discrepancy, the real Delta Lake _delta_log, the real Iceberg
metadata.json, the quarantine counts and the column-level lineage.

Usage: python verify.py
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys

import duckdb
import pyarrow.parquet as pq
from deltalake import DeltaTable

HERE = os.path.dirname(os.path.abspath(__file__))
passed = failed = 0


def check(name, got, want):
    global passed, failed
    ok = got == want
    passed += ok
    failed += (not ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {got}" + ("" if ok else f"  (expected {want})"))


def P(*a):
    return os.path.join(HERE, *a)


def rebuild():
    for s in ("make_bronze.py", "build_silver.py", "build_gold.py"):
        subprocess.run([sys.executable, P(s)], check=True, capture_output=True, cwd=HERE)


def main():
    rebuild()
    con = duckdb.connect()
    Q = lambda sql: con.sql(sql)
    raw_glob = P("bronze", "shipments_batch_0*.parquet")
    con.sql(f"CREATE VIEW raw AS SELECT *, regexp_extract(filename, '[^/]+$') AS source_file FROM read_parquet('{raw_glob}', union_by_name = true, filename = true)")

    # ---- Bronze
    files = sorted(os.path.basename(f) for f in glob.glob(raw_glob))
    check("Bronze drops present", files, ["shipments_batch_01.parquet", "shipments_batch_02.parquet", "shipments_batch_03.parquet"])
    check("Bronze rows per drop", [pq.read_metadata(P("bronze", f)).num_rows for f in files], [159, 336, 182])
    check("Bronze total rows", Q("SELECT count(*) FROM raw").fetchall()[0][0], 677)
    check("Bronze distinct event_id", Q("SELECT count(DISTINCT event_id) FROM raw").fetchall()[0][0], 494)
    check("Bronze duplicated rows", Q("SELECT count(*) - count(DISTINCT event_id) FROM raw").fetchall()[0][0], 183)
    check("batch 3 has the drift column market", "market" in pq.read_schema(P("bronze", "shipments_batch_03.parquet")).names, True)
    check("batch 1 has no market column", "market" in pq.read_schema(P("bronze", "shipments_batch_01.parquet")).names, False)
    check("Bronze negative energy rows", Q("SELECT count(*) FROM raw WHERE energy_mwh < 0").fetchall()[0][0], 5)
    check("Bronze negative price rows", Q("SELECT count(*) FROM raw WHERE price_usd_per_mwh < 0").fetchall()[0][0], 2)
    check("Bronze NULL timestamps", Q("SELECT count(*) FROM raw WHERE event_ts IS NULL").fetchall()[0][0], 3)
    check("Bronze unparseable timestamps", Q("SELECT count(*) FROM raw WHERE event_ts IS NOT NULL AND try_strptime(event_ts, '%Y-%m-%dT%H:%M:%S') IS NULL").fetchall()[0][0], 5)
    check("Bronze unknown site rows", Q("SELECT count(*) FROM raw WHERE site_id = 'CDS-99'").fetchall()[0][0], 1)
    raw_rev = Q("SELECT round(sum(energy_mwh * price_usd_per_mwh), 2) FROM raw").fetchall()[0][0]
    check("raw Bronze agent answer (dispatch revenue)", raw_rev, 1476077.87)

    # ---- Silver
    stats = json.load(open(P("silver", "curation_stats.json")))
    check("Silver curated rows", stats["silver_rows"], 478)
    check("duplicates removed", stats["duplicates_removed"], 183)
    check("invalid rows quarantined", stats["quarantine_invalid"], 16)
    d = DeltaTable(P("silver", "delta", "dispatch_events")).to_pyarrow_table(engine="datafusion")
    con.register("dl", d)
    q = DeltaTable(P("silver", "delta", "quarantine_dispatch_events")).to_pyarrow_table(engine="datafusion")
    con.register("qu", q)
    check("Delta Lake Silver rows", Q("SELECT count(*) FROM dl").fetchall()[0][0], 478)
    check("Silver event_id unique", Q("SELECT count(*) = count(DISTINCT event_id) FROM dl").fetchall()[0][0], True)
    check("Silver has no negative energy or price", Q("SELECT count(*) FROM dl WHERE energy_mwh < 0 OR price_usd_per_mwh < 0").fetchall()[0][0], 0)
    check("Silver timestamps all parsed", str(d.schema.field("event_ts").type).startswith("timestamp"), True)
    check("Silver market filled for schema drift", Q("SELECT count(*) FROM dl WHERE market IS NULL").fetchall()[0][0], 0)
    check("Silver source_file kept for lineage", sorted(r[0] for r in Q("SELECT DISTINCT source_file FROM dl").fetchall()), files)
    check("Quarantine rows (Delta Lake)", Q("SELECT count(*) FROM qu").fetchall()[0][0], 199)
    reasons = dict(Q("SELECT quarantine_reason, count(*) FROM qu GROUP BY 1").fetchall())
    check("Quarantine reasons", reasons, {"duplicate_event_id": 183, "negative_energy_mwh": 5, "unparseable_timestamp": 5, "missing_timestamp": 3, "negative_price": 2, "unknown_site_id": 1})
    check("reconciliation Silver + Quarantine = Bronze", 478 + 199, Q("SELECT count(*) FROM raw").fetchall()[0][0])
    check("quarantined event ids never appear in Silver", Q("SELECT count(*) FROM qu JOIN dl USING (event_id) WHERE qu.quarantine_reason <> 'duplicate_event_id'").fetchall()[0][0], 0)

    # ---- Delta Lake transaction log
    log = P("silver", "delta", "dispatch_events", "_delta_log", "00000000000000000000.json")
    check("Delta _delta_log/00000000000000000000.json exists", os.path.exists(log), True)
    actions = [json.loads(l) for l in open(log)]
    kinds = [list(a)[0] for a in actions]
    check("Delta log actions", kinds, ["commitInfo", "protocol", "metaData", "add"])
    meta = [a for a in actions if "metaData" in a][0]["metaData"]
    schema = json.loads(meta["schemaString"])
    check("Delta metaData schema columns", [f["name"] for f in schema["fields"]], ["event_id", "site_id", "event_ts", "energy_mwh", "price_usd_per_mwh", "revenue_usd", "status", "market", "source_file"])
    add = [a for a in actions if "add" in a][0]["add"]
    check("Delta add action numRecords", json.loads(add["stats"])["numRecords"], 478)
    check("Delta add action points to a Parquet data file", add["path"].endswith(".parquet") and os.path.exists(P("silver", "delta", "dispatch_events", add["path"])), True)

    # ---- Iceberg metadata
    from build_silver import iceberg_catalog
    it = iceberg_catalog().load_table("silver.dispatch_events")
    mp = it.metadata_location.replace("file://", "")
    check("Iceberg metadata.json exists", os.path.exists(mp) and mp.endswith(".metadata.json"), True)
    md = json.load(open(mp))
    check("Iceberg format-version", md["format-version"], 2)
    check("Iceberg schema columns", [f["name"] for f in md["schemas"][0]["fields"]], ["event_id", "site_id", "event_ts", "energy_mwh", "price_usd_per_mwh", "revenue_usd", "status", "market", "source_file"])
    snap = [s for s in md["snapshots"] if s["snapshot-id"] == md["current-snapshot-id"]][0]
    check("Iceberg current snapshot total-records", int(snap["summary"]["total-records"]), 478)
    check("Iceberg snapshot manifest-list exists", os.path.exists(snap["manifest-list"].replace("file://", "")), True)
    mans = list(it.metadata.snapshot_by_id(it.metadata.current_snapshot_id).manifests(it.io))
    entries = [e for m in mans for e in m.fetch_manifest_entry(it.io)]
    check("Iceberg manifests list data files", len(entries) >= 1, True)
    check("Iceberg manifest record count", sum(e.data_file.record_count for e in entries), 478)

    # ---- parity
    con.register("pq", pq.read_table(P("silver", "parquet", "dispatch_events.parquet")))
    con.register("ic", it.scan().to_arrow())
    sig = lambda v: Q(f"SELECT count(*), round(sum(energy_mwh), 2), round(sum(revenue_usd), 2), round(sum(revenue_usd) FILTER (WHERE status = 'SETTLED'), 2) FROM {v}").fetchall()[0]
    a, b, c = sig("pq"), sig("dl"), sig("ic")
    check("Silver signature from plain Parquet", a, (478, 15722.09, 1052468.26, 987624.65))
    check("Delta Lake Silver identical to Parquet", b, a)
    check("Iceberg Silver identical to Parquet", c, a)

    # ---- Gold
    g = duckdb.connect(P("gold", "serving.duckdb"), read_only=True)
    kpi = g.execute("SELECT settled_events, settled_energy_mwh, settled_revenue_usd, avg_settled_price_usd_per_mwh FROM gold_monthly_kpis").fetchall()[0]
    check("Gold settled events", kpi[0], 447)
    check("Gold settled energy MWh", kpi[1], 14704.39)
    check("Gold settled revenue USD", kpi[2], 987624.65)
    check("Gold average settled price", kpi[3], 67.17)
    check("Gold by site revenue", dict(g.execute("SELECT site_id, settled_revenue_usd FROM gold_revenue_by_site").fetchall()),
          {"CDS-01": 241325.67, "CDS-02": 252128.77, "CDS-03": 248511.99, "CDS-04": 245658.22})
    check("Gold by region revenue", dict(g.execute("SELECT region, settled_revenue_usd FROM gold_revenue_by_region").fetchall()),
          {"North": 493454.44, "South": 248511.99, "West": 245658.22})
    check("Gold sites add up to the monthly KPI", round(g.execute("SELECT sum(settled_revenue_usd) FROM gold_revenue_by_site").fetchall()[0][0], 2), 987624.65)
    check("Gold regions add up to the monthly KPI", round(g.execute("SELECT sum(settled_revenue_usd) FROM gold_revenue_by_region").fetchall()[0][0], 2), 987624.65)
    check("Gold parquet files match DuckDB tables", pq.read_table(P("gold", "monthly_kpis.parquet")).to_pylist()[0]["settled_revenue_usd"], 987624.65)
    check("Bronze vs Gold discrepancy USD", round(raw_rev - kpi[2], 2), 488453.22)
    check("Bronze over Gold, percent", round((raw_rev - kpi[2]) / kpi[2] * 100, 1), 49.5)
    gates = json.load(open(P("gold", "gold_summary.json")))["gates"]
    check("Gold quality gates all pass", all(gates.values()) and len(gates) == 5, True)

    # ---- catalog and lineage
    cat = json.load(open(P("catalog", "data_catalog.json")))
    ds = {x["id"]: x for x in cat["datasets"]}
    check("catalog datasets", sorted(ds), ["bronze.shipments_raw", "gold.monthly_kpis", "gold.revenue_by_region", "gold.revenue_by_site", "silver.dispatch_events", "silver.quarantine_dispatch_events"])
    check("catalog: bronze and quarantine not certified, agent denied", (ds["bronze.shipments_raw"]["certified"], ds["bronze.shipments_raw"]["agent_access"], ds["silver.quarantine_dispatch_events"]["certified"]), (False, "denied", False))
    check("catalog: gold certified with freshness SLA and quality flag", (ds["gold.monthly_kpis"]["certified"], ds["gold.monthly_kpis"]["freshness_sla_hours"], ds["gold.monthly_kpis"]["quality_passed"]), (True, 24, True))
    check("catalog: business definition for settled revenue", "SETTLED" in ds["gold.monthly_kpis"]["metrics"]["settled_revenue_usd"], True)
    lin = json.load(open(P("catalog", "lineage.json")))

    def leaves(col):
        node = lin["columns"].get(col)
        if node is None:
            return {col}
        s = set()
        for u in node["upstream"]:
            s |= leaves(u)
        return s
    lv = leaves("gold.monthly_kpis.settled_revenue_usd")
    want = {f"bronze/{f}:{c}" for f in files for c in ("energy_mwh", "price_usd_per_mwh", "status")}
    check("lineage: Gold revenue traces to the 3 Bronze files x 3 columns", lv, want)
    check("lineage: every Gold metric column has an entry", all(k in lin["columns"] for k in ("gold.monthly_kpis.settled_revenue_usd", "gold.monthly_kpis.settled_energy_mwh", "gold.monthly_kpis.avg_settled_price_usd_per_mwh")), True)
    check("lineage: Silver keeps source_file pointing at Bronze files", sorted(lin["columns"]["silver.dispatch_events.source_file"]["upstream"]), [f"bronze/{f}" for f in files])

    # ---- agent serving
    sys.path.insert(0, HERE)
    import agent_serving_demo as ag
    for bad in ("bronze.shipments_raw", "silver.quarantine_dispatch_events"):
        try:
            ag.check_access(bad); refused = False
        except ag.AccessDenied:
            refused = True
        check(f"agent refused {bad}", refused, True)
    check("agent allowed gold.monthly_kpis", ag.check_access("gold.monthly_kpis")["id"], "gold.monthly_kpis")
    check("agent Bronze sources for the metric", sorted(ag.bronze_sources("gold.monthly_kpis.settled_revenue_usd")), [f"bronze/{f}" for f in files])

    print(f"\n{passed} of {passed + failed} checks passed")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
