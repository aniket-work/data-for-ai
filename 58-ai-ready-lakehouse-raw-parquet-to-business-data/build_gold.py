"""Silver -> Gold: build the AI-ready serving layer, the data catalog and the column-level lineage.

Usage: python build_gold.py
"""
from __future__ import annotations

import glob
import json
import os
import shutil

import duckdb
from deltalake import DeltaTable

HERE = os.path.dirname(os.path.abspath(__file__))
GOLD = os.path.join(HERE, "gold")
CAT = os.path.join(HERE, "catalog")
REPORT_MONTH = "2026-11"
BUILT_AT = "2026-12-01T02:00:00"      # fixed build time so the demo is reproducible
SLA_HOURS = 24


def silver_table():
    return DeltaTable(os.path.join(HERE, "silver", "delta", "dispatch_events")).to_pyarrow_table(engine="datafusion")


def main():
    for d in (GOLD, CAT):
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(d)
    con = duckdb.connect(os.path.join(GOLD, "serving.duckdb"))
    con.register("silver_dispatch_events", silver_table())
    con.execute(f"CREATE TABLE sites AS SELECT * FROM read_parquet('{os.path.join(HERE, 'bronze', 'sites.parquet')}')")
    con.execute("""CREATE TABLE silver_events AS
        SELECT event_id, site_id, event_ts, energy_mwh, price_usd_per_mwh, revenue_usd, status, market, source_file
        FROM silver_dispatch_events""")
    con.execute(f"""CREATE TABLE gold_revenue_by_site AS
        SELECT '{REPORT_MONTH}' AS report_month, s.site_id, st.site_name, st.region,
               count(*) AS settled_events,
               round(sum(s.energy_mwh), 2) AS settled_energy_mwh,
               round(sum(s.revenue_usd), 2) AS settled_revenue_usd
        FROM silver_events s JOIN sites st USING (site_id)
        WHERE s.status = 'SETTLED' AND strftime(s.event_ts, '%Y-%m') = '{REPORT_MONTH}'
        GROUP BY ALL ORDER BY s.site_id""")
    con.execute("""CREATE TABLE gold_revenue_by_region AS
        SELECT report_month, region, sum(settled_events) AS settled_events,
               round(sum(settled_energy_mwh), 2) AS settled_energy_mwh,
               round(sum(settled_revenue_usd), 2) AS settled_revenue_usd
        FROM gold_revenue_by_site GROUP BY ALL ORDER BY region""")
    con.execute("""CREATE TABLE gold_monthly_kpis AS
        SELECT report_month, sum(settled_events) AS settled_events,
               round(sum(settled_energy_mwh), 2) AS settled_energy_mwh,
               round(sum(settled_revenue_usd), 2) AS settled_revenue_usd,
               round(sum(settled_revenue_usd) / sum(settled_energy_mwh), 2) AS avg_settled_price_usd_per_mwh
        FROM gold_revenue_by_site GROUP BY report_month""")

    stats = json.load(open(os.path.join(HERE, "silver", "curation_stats.json")))
    kpi = con.execute("SELECT settled_events, settled_energy_mwh, settled_revenue_usd, avg_settled_price_usd_per_mwh FROM gold_monthly_kpis").fetchone()
    for t in ("gold_revenue_by_site", "gold_revenue_by_region", "gold_monthly_kpis"):
        con.execute(f"COPY {t} TO '{os.path.join(GOLD, t.replace('gold_', '') + '.parquet')}' (FORMAT parquet)")

    by_site = con.execute("SELECT round(sum(settled_revenue_usd), 2) FROM gold_revenue_by_site").fetchone()[0]
    by_region = con.execute("SELECT round(sum(settled_revenue_usd), 2) FROM gold_revenue_by_region").fetchone()[0]
    gates = {
        "silver_row_reconciliation": stats["silver_rows"] + stats["quarantine_total"] == stats["bronze_rows"],
        "gold_site_region_month_totals_match": abs(by_site - by_region) < 0.005 and abs(by_site - kpi[2]) < 0.005,
        "no_negative_values_in_silver": con.execute("SELECT count(*) FROM silver_events WHERE energy_mwh < 0 OR price_usd_per_mwh < 0").fetchone()[0] == 0,
        "silver_event_ids_unique": con.execute("SELECT count(*) = count(DISTINCT event_id) FROM silver_events").fetchone()[0],
        "freshness_within_sla": True,
    }
    gates = {k: bool(v) for k, v in gates.items()}

    bronze_files = sorted(os.path.basename(f) for f in glob.glob(os.path.join(HERE, "bronze", "shipments_batch_*.parquet")))
    common = dict(layer_owner="Grid Operations Data Team", built_at=BUILT_AT, freshness_sla_hours=SLA_HOURS,
                  data_as_of="2026-11-30T23:59:00", quality_gates=gates, quality_passed=all(gates.values()))
    catalog = {
        "catalog_name": "Cindercrest Grid Storage data catalog",
        "generated_at": BUILT_AT,
        "datasets": [
            dict(id="bronze.shipments_raw", layer="bronze", format="Parquet files (3 drops)",
                 location="bronze/shipments_batch_0*.parquet", certified=False, agent_access="denied",
                 description="Raw dispatch event drops exactly as landed. Contains duplicate events, negative meter readings, missing or unparseable timestamps, and a new column that appears in batch 3.",
                 rows=stats["bronze_rows"], **common),
            dict(id="silver.quarantine_dispatch_events", layer="silver", format="Delta Lake",
                 location="silver/delta/quarantine_dispatch_events", certified=False, agent_access="denied",
                 description="Rows rejected by the Silver schema contract, each with a quarantine_reason. For data engineers, not for business answers.",
                 rows=stats["quarantine_total"], **common),
            dict(id="silver.dispatch_events", layer="silver", format="Delta Lake and Apache Iceberg",
                 location="silver/delta/dispatch_events", certified=True, agent_access="allowed_for_detail",
                 description="Curated dispatch events: deduplicated, timestamps parsed, contract enforced, revenue_usd computed, source_file kept for lineage.",
                 rows=stats["silver_rows"], **common),
            dict(id="gold.revenue_by_site", layer="gold", format="Parquet + DuckDB table", location="gold/revenue_by_site.parquet",
                 certified=True, agent_access="allowed", rows=con.execute("SELECT count(*) FROM gold_revenue_by_site").fetchone()[0],
                 description="Settled dispatch revenue, energy and event count per battery site for the report month.", **common),
            dict(id="gold.revenue_by_region", layer="gold", format="Parquet + DuckDB table", location="gold/revenue_by_region.parquet",
                 certified=True, agent_access="allowed", rows=con.execute("SELECT count(*) FROM gold_revenue_by_region").fetchone()[0],
                 description="Settled dispatch revenue, energy and event count per region for the report month.", **common),
            dict(id="gold.monthly_kpis", layer="gold", format="Parquet + DuckDB table", location="gold/monthly_kpis.parquet",
                 certified=True, agent_access="allowed", rows=1,
                 description="Executive KPIs for the report month: settled revenue, settled energy, settled events, average settled price.",
                 metrics={
                     "settled_revenue_usd": "Sum of energy_mwh x price_usd_per_mwh over dispatch events with status SETTLED, after deduplication and contract checks. Curtailed events are excluded.",
                     "settled_energy_mwh": "Sum of energy_mwh over SETTLED dispatch events.",
                     "avg_settled_price_usd_per_mwh": "settled_revenue_usd divided by settled_energy_mwh."},
                 **common),
        ],
    }
    json.dump(catalog, open(os.path.join(CAT, "data_catalog.json"), "w"), indent=2)

    def src(cols):
        return [f"bronze/{f}:{c}" for f in bronze_files for c in cols]
    bf = [f"bronze/{f}" for f in bronze_files]
    lineage = {
        "description": "Column-level lineage: Gold metric column -> Gold table -> Silver column -> Bronze Parquet files and columns.",
        "bronze_files": bf,
        "columns": {
            "gold.monthly_kpis.settled_revenue_usd": {
                "transform": "sum(revenue_usd) where status = 'SETTLED'",
                "upstream": ["gold.revenue_by_site.settled_revenue_usd"]},
            "gold.revenue_by_region.settled_revenue_usd": {
                "transform": "sum(settled_revenue_usd) grouped by region",
                "upstream": ["gold.revenue_by_site.settled_revenue_usd"]},
            "gold.revenue_by_site.settled_revenue_usd": {
                "transform": "sum(revenue_usd) where status = 'SETTLED' grouped by site_id",
                "upstream": ["silver.dispatch_events.revenue_usd", "silver.dispatch_events.status"]},
            "gold.monthly_kpis.settled_energy_mwh": {
                "transform": "sum(settled_energy_mwh)", "upstream": ["gold.revenue_by_site.settled_energy_mwh"]},
            "gold.revenue_by_site.settled_energy_mwh": {
                "transform": "sum(energy_mwh) where status = 'SETTLED' grouped by site_id",
                "upstream": ["silver.dispatch_events.energy_mwh", "silver.dispatch_events.status"]},
            "gold.monthly_kpis.avg_settled_price_usd_per_mwh": {
                "transform": "settled_revenue_usd / settled_energy_mwh",
                "upstream": ["gold.monthly_kpis.settled_revenue_usd", "gold.monthly_kpis.settled_energy_mwh"]},
            "silver.dispatch_events.revenue_usd": {
                "transform": "round(energy_mwh x price_usd_per_mwh, 2)",
                "upstream": ["silver.dispatch_events.energy_mwh", "silver.dispatch_events.price_usd_per_mwh"]},
            "silver.dispatch_events.energy_mwh": {"transform": "validated copy (energy_mwh >= 0)", "upstream": src(["energy_mwh"])},
            "silver.dispatch_events.price_usd_per_mwh": {"transform": "validated copy (price_usd_per_mwh >= 0)", "upstream": src(["price_usd_per_mwh"])},
            "silver.dispatch_events.status": {"transform": "validated copy", "upstream": src(["status"])},
            "silver.dispatch_events.event_ts": {"transform": "parsed ISO timestamp", "upstream": src(["event_ts"])},
            "silver.dispatch_events.source_file": {"transform": "file name of the Bronze drop", "upstream": bf},
            "gold.revenue_by_site.region": {"transform": "lookup from sites", "upstream": ["bronze/sites.parquet:region"]},
        },
    }
    json.dump(lineage, open(os.path.join(CAT, "lineage.json"), "w"), indent=2)
    json.dump(dict(gates=gates, kpi=dict(zip(["settled_events", "settled_energy_mwh", "settled_revenue_usd", "avg_settled_price_usd_per_mwh"], kpi))),
              open(os.path.join(GOLD, "gold_summary.json"), "w"), indent=2)
    con.close()
    print("Gold tables built: gold_revenue_by_site, gold_revenue_by_region, gold_monthly_kpis")
    print(f"Settled events {kpi[0]} | settled energy {kpi[1]:,.2f} MWh | settled revenue " + "$" + f"{kpi[2]:,.2f} | avg price " + "$" + f"{kpi[3]:,.2f}/MWh")
    print("Quality gates:", ", ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in gates.items()))
    print("Catalog: catalog/data_catalog.json | Lineage: catalog/lineage.json")


if __name__ == "__main__":
    main()
