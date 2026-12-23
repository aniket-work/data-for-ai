"""Local OpenMetadata / DataHub-style Catalog & Column-Lineage Graph Backend (SQLite + NetworkX)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
import duckdb
import networkx as nx

BASE_DIR = Path(__file__).resolve().parent.parent
WAREHOUSE_DB = BASE_DIR / "data" / "helios_warehouse.duckdb"
CATALOG_DB = BASE_DIR / "data" / "catalog.db"
EVENTS_DIR = BASE_DIR / "openlineage_events"

# Governance metadata curated by data owners (just like OpenMetadata / DataHub)
ASSET_GOVERNANCE = {
    "raw_shipments": ("RAW", "Tier3", "Data Ingestion", "ingestion-team@example.invalid", 2, 1.1, ["clinic_contact_email", "driver_phone"], "Raw ERP cold-chain shipment events including CANCELED orders and PII."),
    "raw_sensor_telemetry": ("RAW", "Tier3", "IoT Telemetry", "iot-platform@example.invalid", 1, 0.4, [], "Raw IoT thermal logger temperature and battery readings."),
    "raw_clinics": ("RAW", "Tier3", "CRM Platform", "crm-data@example.invalid", 24, 3.0, ["billing_email", "tax_id"], "Raw receiving clinic master records containing restricted billing PII."),
    "raw_carrier_lanes": ("RAW", "Tier2", "Carrier Ops", "carrier-ops@example.invalid", 24, 4.0, [], "Carrier lane SLA thresholds (max temp C and transit hours)."),
    "stg_telemetry_agg": ("STAGING", "Tier2", "Data Platform", "data-platform@example.invalid", 2, 0.9, [], "Per-shipment aggregated thermal logger min/max temperatures."),
    "stg_clinics_enriched": ("STAGING", "Tier2", "Data Platform", "data-platform@example.invalid", 12, 2.5, [], "PII-redacted clinic dimension with salted contact hash."),
    "stg_shipments_clean": ("STAGING", "Tier2", "Data Platform", "data-platform@example.invalid", 2, 0.8, [], "Deduplicated non-canceled shipments joined with lane SLAs and telemetry."),
    "gold_coldchain_shipments": ("CERTIFIED", "Tier1", "ColdChain Analytics", "analytics-eng@example.invalid", 4, 0.7, [], "Certified shipment-level fact table for Net Cold-Chain Revenue, Thermal Excursion Rate, and SLA compliance."),
    "gold_lane_sla_daily": ("CERTIFIED", "Tier1", "Carrier Ops Analytics", "ops-analytics@example.invalid", 4, 0.7, [], "Certified daily carrier lane SLA performance rollup."),
    "gold_clinic_retention": ("CERTIFIED", "Tier1", "Customer Analytics", "customer-analytics@example.invalid", 12, 1.2, [], "Certified clinic LTV, excursion count, and churn risk score."),
    "ml_excursion_risk_features": ("CERTIFIED", "Tier1", "ML Platform", "ml-platform@example.invalid", 6, 1.0, [], "Certified feature table powering Excursion Risk XGBoost v3."),
    "bi_exec_coldchain_kpis": ("CERTIFIED", "Tier1", "Executive BI", "vp-analytics@example.invalid", 4, 0.6, [], "Certified executive cold-chain KPI mart by region and clinic tier."),
    "shipments_v1_deprecated": ("DEPRECATED", "Tier4", "Legacy BI", "legacy-bi@example.invalid", 24, 2180.0, ["clinic_contact_email"], "DEPRECATED 2024 schema. Omits penalty deductions, includes CANCELED orders, exposes PII. Use gold_coldchain_shipments."),
    "shipments_tmp_backfill": ("TEMP", "Tier4", "Ad-Hoc Ops", "adhoc-ops@example.invalid", 24, 48.0, [], "Temporary backfill table with duplicate keys and partial date range. Do NOT query."),
    "coldchain_shipments_backup": ("DEPRECATED", "Tier4", "Data Platform", "data-platform@example.invalid", 24, 1440.0, [], "Stale backup snapshot with inverted excursion_flag. Do NOT query."),
    "lane_sla_legacy_mart": ("DEPRECATED", "Tier4", "Legacy BI", "legacy-bi@example.invalid", 24, 960.0, [], "Deprecated lane mart with hardcoded excursion rate and wrong denominator. Use gold_lane_sla_daily."),
    "clinic_revenue_scratch": ("TEMP", "Tier4", "Ad-Hoc Analyst", "adhoc-analyst@example.invalid", 24, 72.0, ["billing_email", "tax_id"], "Unverified scratch table exposing raw clinic billing_email and tax_id PII. Use gold_clinic_retention."),
    "exec_kpis_staging_broken": ("BROKEN", "Tier3", "Executive BI", "vp-analytics@example.invalid", 4, 0.5, [], "Staging KPI table with ACTIVE OpenLineage DataQualityAssertions failure (null net_revenue_usd)."),
    "dashboard.exec_coldchain_overview": ("CERTIFIED", "Tier1", "Executive BI", "vp-analytics@example.invalid", 4, 0.6, [], "Executive Cold-Chain SLA & Revenue Dashboard."),
    "dashboard.carrier_sla_scorecard": ("CERTIFIED", "Tier1", "Carrier Ops", "ops-lead@example.invalid", 4, 0.7, [], "Carrier Lane SLA Scorecard Dashboard."),
    "ml_model.excursion_risk_xgb_v3": ("CERTIFIED", "Tier1", "ML Platform", "ml-platform@example.invalid", 6, 1.0, [], "Production Thermal Excursion Risk XGBoost v3 model."),
}

GLOSSARY_TERMS = [
    (
        "Net Cold-Chain Revenue",
        "SUM(net_revenue_usd) from gold_coldchain_shipments (or bi_exec_coldchain_kpis). Equals freight_usd minus penalty_usd, strictly excluding CANCELED shipments.",
        "gold_coldchain_shipments",
        "SUM(net_revenue_usd)",
    ),
    (
        "Thermal Excursion Rate",
        "AVG(CASE WHEN excursion_flag THEN 1.0 ELSE 0.0 END) on non-canceled shipments in gold_coldchain_shipments (where max_temp_c > sla_max_temp_c).",
        "gold_coldchain_shipments",
        "ROUND(AVG(CASE WHEN excursion_flag THEN 1.0 ELSE 0.0 END), 4)",
    ),
    (
        "SLA Compliance Pct",
        "Percentage of non-canceled shipments delivered on time AND with zero thermal excursion: AVG(CASE WHEN delivered_on_time AND NOT excursion_flag THEN 1.0 ELSE 0.0 END) * 100.",
        "bi_exec_coldchain_kpis",
        "sla_compliance_pct",
    ),
    (
        "Clinic Churn Risk Score",
        "Composite 0-1 risk score combining clinic excursion rate and late-delivery rate from gold_clinic_retention (never join raw PII).",
        "gold_clinic_retention",
        "churn_risk_score",
    ),
    (
        "Carrier Penalty Exposure",
        "Total USD SLA penalties (25% excursion penalty + 10% late delivery penalty) from gold_lane_sla_daily or gold_coldchain_shipments.",
        "gold_lane_sla_daily",
        "SUM(total_penalty_usd)",
    ),
]


def build_catalog(
    warehouse_db: Path = WAREHOUSE_DB,
    catalog_db: Path = CATALOG_DB,
    events_dir: Path = EVENTS_DIR,
) -> dict:
    catalog_db.parent.mkdir(parents=True, exist_ok=True)
    if catalog_db.exists():
        catalog_db.unlink()

    con = sqlite3.connect(str(catalog_db))
    con.executescript("""
        CREATE TABLE assets (
            name TEXT PRIMARY KEY,
            asset_type TEXT,
            certification TEXT,
            tier TEXT,
            owner_team TEXT,
            owner_email TEXT,
            freshness_sla_hours REAL,
            last_updated_hours_ago REAL,
            pii_columns TEXT,
            description TEXT
        );
        CREATE TABLE columns (
            asset_name TEXT,
            column_name TEXT,
            data_type TEXT,
            is_pii INTEGER,
            PRIMARY KEY (asset_name, column_name)
        );
        CREATE TABLE table_lineage (
            upstream_asset TEXT,
            downstream_asset TEXT,
            job_name TEXT,
            PRIMARY KEY (upstream_asset, downstream_asset)
        );
        CREATE TABLE column_lineage (
            upstream_asset TEXT,
            upstream_column TEXT,
            downstream_asset TEXT,
            downstream_column TEXT,
            transformation_type TEXT,
            job_name TEXT,
            PRIMARY KEY (upstream_asset, upstream_column, downstream_asset, downstream_column)
        );
        CREATE TABLE quality_assertions (
            asset_name TEXT,
            job_name TEXT,
            event_type TEXT,
            assertion TEXT,
            column_name TEXT,
            success INTEGER
        );
        CREATE TABLE glossary_terms (
            term_name TEXT PRIMARY KEY,
            definition TEXT,
            canonical_table TEXT,
            sql_expression TEXT
        );
        CREATE TABLE openlineage_events (
            filename TEXT PRIMARY KEY,
            job_name TEXT,
            event_type TEXT,
            event_time TEXT,
            raw_json TEXT
        );
    """)

    # 1. Register all DuckDB tables + columns
    dcon = duckdb.connect(str(warehouse_db), read_only=True)
    for (tbl,) in dcon.execute("SHOW TABLES").fetchall():
        cert, tier, team, email, sla_h, age_h, pii_cols, desc = ASSET_GOVERNANCE[tbl]
        con.execute(
            "INSERT INTO assets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tbl, "TABLE", cert, tier, team, email, sla_h, age_h, json.dumps(pii_cols), desc),
        )
        for col_name, col_type, *_ in dcon.execute(f"DESCRIBE {tbl}").fetchall():
            con.execute(
                "INSERT INTO columns VALUES (?, ?, ?, ?)",
                (tbl, col_name, col_type, 1 if col_name in pii_cols else 0),
            )
    dcon.close()

    # 2. Register downstream BI dashboards & ML models
    for name in ("dashboard.exec_coldchain_overview", "dashboard.carrier_sla_scorecard", "ml_model.excursion_risk_xgb_v3"):
        cert, tier, team, email, sla_h, age_h, pii_cols, desc = ASSET_GOVERNANCE[name]
        atype = "DASHBOARD" if name.startswith("dashboard.") else "ML_MODEL"
        con.execute(
            "INSERT INTO assets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (name, atype, cert, tier, team, email, sla_h, age_h, json.dumps(pii_cols), desc),
        )

    # 3. Ingest all OpenLineage v2 JSON RunEvents
    ev_count = 0
    for fp in sorted(events_dir.glob("*.json")):
        ev = json.loads(fp.read_text(encoding="utf-8"))
        ev_count += 1
        job_name = ev["job"]["name"]
        event_type = ev["eventType"]
        con.execute(
            "INSERT INTO openlineage_events VALUES (?, ?, ?, ?, ?)",
            (fp.name, job_name, event_type, ev["eventTime"], json.dumps(ev)),
        )
        inputs = [i["name"] for i in ev.get("inputs", [])]
        for out in ev.get("outputs", []):
            out_name = out["name"]
            for inp in inputs:
                con.execute(
                    "INSERT OR IGNORE INTO table_lineage VALUES (?, ?, ?)",
                    (inp, out_name, job_name),
                )
            facets = out.get("facets", {})
            # Register consumer schema fields if not already in columns
            for fld in facets.get("schema", {}).get("fields", []):
                con.execute(
                    "INSERT OR IGNORE INTO columns VALUES (?, ?, ?, 0)",
                    (out_name, fld["name"], fld["type"]),
                )
            # Ingest columnLineage facet
            col_lin = facets.get("columnLineage", {}).get("fields", {})
            for out_col, spec in col_lin.items():
                for inf in spec.get("inputFields", []):
                    ttype = (inf.get("transformations") or [{}])[0].get("type", "DIRECT")
                    con.execute(
                        "INSERT OR IGNORE INTO column_lineage VALUES (?, ?, ?, ?, ?, ?)",
                        (inf["name"], inf["field"], out_name, out_col, ttype, job_name),
                    )
            # Ingest dataQualityAssertions facet
            for dq in facets.get("dataQualityAssertions", {}).get("assertions", []):
                con.execute(
                    "INSERT INTO quality_assertions VALUES (?, ?, ?, ?, ?, ?)",
                    (out_name, job_name, event_type, dq["assertion"], dq.get("column"), 1 if dq["success"] else 0),
                )

    # 4. Glossary terms
    con.executemany("INSERT INTO glossary_terms VALUES (?, ?, ?, ?)", GLOSSARY_TERMS)
    con.commit()

    stats = {
        "assets": con.execute("SELECT COUNT(*) FROM assets").fetchone()[0],
        "columns": con.execute("SELECT COUNT(*) FROM columns").fetchone()[0],
        "table_lineage_edges": con.execute("SELECT COUNT(*) FROM table_lineage").fetchone()[0],
        "column_lineage_edges": con.execute("SELECT COUNT(*) FROM column_lineage").fetchone()[0],
        "quality_assertions": con.execute("SELECT COUNT(*) FROM quality_assertions").fetchone()[0],
        "openlineage_events": ev_count,
        "glossary_terms": len(GLOSSARY_TERMS),
    }
    con.close()
    return stats


class CatalogGraphBackend:
    """In-memory NetworkX lineage graph backed by SQLite catalog metadata."""

    def __init__(self, catalog_db: Path = CATALOG_DB):
        self.catalog_db = catalog_db
        self.table_graph = nx.DiGraph()
        self.col_graph = nx.DiGraph()
        self._load_graphs()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.catalog_db))
        con.row_factory = sqlite3.Row
        return con

    def _load_graphs(self):
        with self._connect() as con:
            for row in con.execute("SELECT * FROM assets"):
                self.table_graph.add_node(row["name"], **dict(row))
            for row in con.execute("SELECT * FROM table_lineage"):
                self.table_graph.add_edge(row["upstream_asset"], row["downstream_asset"], job_name=row["job_name"])
            for row in con.execute("SELECT * FROM column_lineage"):
                u = (row["upstream_asset"], row["upstream_column"])
                v = (row["downstream_asset"], row["downstream_column"])
                self.col_graph.add_edge(u, v, transformation_type=row["transformation_type"], job_name=row["job_name"])

    def search_catalog(self, query: str, certified_only: bool = True, include_deprecated: bool = False) -> list[dict]:
        tokens = [t.lower() for t in query.replace("_", " ").replace("-", " ").split() if len(t) > 1]
        with self._connect() as con:
            rows = [dict(r) for r in con.execute("SELECT * FROM assets")]
            cols_by_tbl: dict[str, list[str]] = {}
            for c in con.execute("SELECT asset_name, column_name FROM columns"):
                cols_by_tbl.setdefault(c["asset_name"], []).append(c["column_name"])
            failed_assets = {
                r["asset_name"] for r in con.execute("SELECT DISTINCT asset_name FROM quality_assertions WHERE success = 0")
            }

        scored = []
        for r in rows:
            cert = r["certification"]
            if certified_only and cert != "CERTIFIED":
                continue
            if not include_deprecated and cert in ("DEPRECATED", "TEMP", "BROKEN"):
                continue
            hay = " ".join([r["name"], r["description"], " ".join(cols_by_tbl.get(r["name"], []))]).lower()
            score = sum(3 if t in r["name"].lower() else (2 if t in r["description"].lower() else (1 if t in hay else 0)) for t in tokens)
            if cert == "CERTIFIED":
                score += 4
            if r["name"] in failed_assets:
                score -= 10
            if score > 0:
                scored.append({
                    "name": r["name"],
                    "asset_type": r["asset_type"],
                    "certification": cert,
                    "tier": r["tier"],
                    "owner_team": r["owner_team"],
                    "owner_email": r["owner_email"],
                    "freshness_ok": r["last_updated_hours_ago"] <= r["freshness_sla_hours"],
                    "has_failed_dq": r["name"] in failed_assets,
                    "pii_columns": json.loads(r["pii_columns"]),
                    "description": r["description"],
                    "score": score,
                })
        scored.sort(key=lambda x: (-x["score"], x["name"]))
        return scored[:8]

    def get_table_context(self, table_name: str) -> dict:
        with self._connect() as con:
            asset = con.execute("SELECT * FROM assets WHERE name = ?", (table_name,)).fetchone()
            if not asset:
                return {"error": f"Asset '{table_name}' not found"}
            cols = [dict(r) for r in con.execute("SELECT column_name, data_type, is_pii FROM columns WHERE asset_name = ?", (table_name,))]
            dqs = [dict(r) for r in con.execute("SELECT assertion, column_name, success, event_type FROM quality_assertions WHERE asset_name = ?", (table_name,))]
            glossary = [dict(r) for r in con.execute("SELECT * FROM glossary_terms WHERE canonical_table = ?", (table_name,))]
        return {
            "asset": dict(asset),
            "pii_columns": json.loads(asset["pii_columns"]),
            "columns": cols,
            "quality_assertions": dqs,
            "glossary_terms": glossary,
            "upstream_tables": sorted(self.table_graph.predecessors(table_name)) if table_name in self.table_graph else [],
            "downstream_tables": sorted(self.table_graph.successors(table_name)) if table_name in self.table_graph else [],
        }

    def check_data_trust(self, table_name: str) -> dict:
        if table_name not in self.table_graph:
            return {"table": table_name, "trusted": False, "reasons": ["Asset not registered in catalog"]}
        ancestors = nx.ancestors(self.table_graph, table_name) | {table_name}
        reasons = []
        with self._connect() as con:
            asset = dict(con.execute("SELECT * FROM assets WHERE name = ?", (table_name,)).fetchone())
            if asset["certification"] in ("DEPRECATED", "TEMP", "BROKEN"):
                reasons.append(f"Certification is {asset['certification']}")
            if asset["last_updated_hours_ago"] > asset["freshness_sla_hours"]:
                reasons.append(f"Stale data ({asset['last_updated_hours_ago']}h > {asset['freshness_sla_hours']}h SLA)")
            if json.loads(asset["pii_columns"]):
                reasons.append(f"Contains restricted PII columns: {json.loads(asset['pii_columns'])}")
            placeholders = ",".join("?" for _ in ancestors)
            fails = [
                dict(r) for r in con.execute(
                    f"SELECT asset_name, assertion, column_name FROM quality_assertions WHERE success = 0 AND asset_name IN ({placeholders})",
                    tuple(ancestors),
                )
            ]
            for f in fails:
                reasons.append(f"Failed OpenLineage DQ assertion '{f['assertion']}' on {f['asset_name']}.{f['column_name']}")
        return {
            "table": table_name,
            "certification": asset["certification"],
            "trusted": len(reasons) == 0 and asset["certification"] == "CERTIFIED",
            "upstream_checked": sorted(ancestors),
            "reasons": reasons,
        }

    def trace_column_lineage(self, table_name: str, column_name: str, direction: str = "downstream") -> dict:
        node = (table_name, column_name)
        if node not in self.col_graph:
            return {"source": f"{table_name}.{column_name}", "direction": direction, "nodes": [], "edges": []}
        if direction == "upstream":
            reached = nx.ancestors(self.col_graph, node)
        else:
            reached = nx.descendants(self.col_graph, node)
        sub = self.col_graph.subgraph(reached | {node})
        edges = [
            {
                "from": f"{u[0]}.{u[1]}",
                "to": f"{v[0]}.{v[1]}",
                "transformation": data.get("transformation_type", "DIRECT"),
                "job": data.get("job_name", ""),
            }
            for u, v, data in sub.edges(data=True)
        ]
        return {
            "source": f"{table_name}.{column_name}",
            "direction": direction,
            "nodes": sorted(f"{n[0]}.{n[1]}" for n in reached),
            "edges": sorted(edges, key=lambda e: (e["from"], e["to"])),
        }

    def blast_radius_impact(self, table_name: str, column_name: str) -> dict:
        node = (table_name, column_name)
        if node not in self.col_graph:
            return {
                "source": f"{table_name}.{column_name}",
                "impacted_tables": [],
                "impacted_columns": [],
                "impacted_bi_ml": [],
                "owners_to_notify": [],
            }
        lengths = nx.single_source_shortest_path_length(self.col_graph, node)
        del lengths[node]
        impacted_cols = sorted(
            [{"table": n[0], "column": n[1], "hops": d} for n, d in lengths.items()],
            key=lambda x: (x["hops"], x["table"], x["column"]),
        )
        impacted_assets = sorted({n[0] for n in lengths})
        with self._connect() as con:
            placeholders = ",".join("?" for _ in impacted_assets) if impacted_assets else "''"
            rows = [
                dict(r) for r in con.execute(
                    f"SELECT name, asset_type, owner_team, owner_email FROM assets WHERE name IN ({placeholders})",
                    tuple(impacted_assets),
                )
            ] if impacted_assets else []
        impacted_tables = sorted(r["name"] for r in rows if r["asset_type"] == "TABLE")
        impacted_bi_ml = sorted(r["name"] for r in rows if r["asset_type"] in ("DASHBOARD", "ML_MODEL"))
        owners = sorted({f"{r['owner_team']} ({r['owner_email']})" for r in rows})
        return {
            "source": f"{table_name}.{column_name}",
            "impacted_tables": impacted_tables,
            "impacted_bi_ml": impacted_bi_ml,
            "impacted_columns": impacted_cols,
            "owners_to_notify": owners,
        }


if __name__ == "__main__":
    stats = build_catalog()
    print("Catalog built:", json.dumps(stats, indent=2))
    bg = CatalogGraphBackend()
    print("Sample blast radius raw_sensor_telemetry.temp_c:")
    br = bg.blast_radius_impact("raw_sensor_telemetry", "temp_c")
    print(f"  Tables ({len(br['impacted_tables'])}): {br['impacted_tables']}")
    print(f"  BI/ML  ({len(br['impacted_bi_ml'])}): {br['impacted_bi_ml']}")
    print(f"  Cols   ({len(br['impacted_columns'])})")
