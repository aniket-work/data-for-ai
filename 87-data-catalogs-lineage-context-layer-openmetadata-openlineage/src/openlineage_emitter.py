"""Emit real OpenLineage v2.0.2 JSON RunEvents with schema, columnLineage, and dataQualityAssertions facets."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
import duckdb

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "helios_warehouse.duckdb"
EVENTS_DIR = BASE_DIR / "openlineage_events"

NAMESPACE = "duckdb://helios-coldchain-prod/main"
PRODUCER = "https://github.com/aniket-work/data-for-ai/tree/main/87-data-catalogs-lineage-context-layer-openmetadata-openlineage"
SCHEMA_URL = "https://openlineage.io/spec/2-0-2/OpenLineage.json#/$defs/RunEvent"
COL_LINEAGE_SCHEMA = "https://openlineage.io/spec/facets/2-0-0/ColumnLineageDatasetFacet.json#/$defs/ColumnLineageDatasetFacet"
SCHEMA_FACET_URL = "https://openlineage.io/spec/facets/1-1-1/SchemaDatasetFacet.json#/$defs/SchemaDatasetFacet"
DQ_FACET_URL = "https://openlineage.io/spec/facets/1-0-0/DataQualityAssertionsDatasetFacet.json#/$defs/DataQualityAssertionsDatasetFacet"


def _table_schema_facet(con: duckdb.DuckDBPyConnection, table: str) -> dict:
    cols = con.execute(f"DESCRIBE {table}").fetchall()
    return {
        "_producer": PRODUCER,
        "_schemaURL": SCHEMA_FACET_URL,
        "fields": [{"name": c[0], "type": c[1]} for c in cols],
    }


def _col_lineage_facet(mapping: dict[str, list[tuple[str, str, str]]]) -> dict:
    fields = {}
    for out_col, sources in mapping.items():
        fields[out_col] = {
            "inputFields": [
                {
                    "namespace": NAMESPACE,
                    "name": src_tbl,
                    "field": src_col,
                    "transformations": [
                        {"type": ttype, "subtype": "IDENTITY" if ttype == "DIRECT" else "TRANSFORMATION"}
                    ],
                }
                for src_tbl, src_col, ttype in sources
            ]
        }
    return {
        "_producer": PRODUCER,
        "_schemaURL": COL_LINEAGE_SCHEMA,
        "fields": fields,
    }


def _dq_facet(assertions: list[tuple[str, str | None, bool]]) -> dict:
    return {
        "_producer": PRODUCER,
        "_schemaURL": DQ_FACET_URL,
        "assertions": [
            {"assertion": name, "column": col, "success": ok}
            for name, col, ok in assertions
        ],
    }


PIPELINE_JOBS = [
    {
        "job_name": "stg_telemetry_agg_job",
        "inputs": ["raw_sensor_telemetry"],
        "output": "stg_telemetry_agg",
        "event_type": "COMPLETE",
        "col_lineage": {
            "shipment_id": [("raw_sensor_telemetry", "shipment_id", "DIRECT")],
            "max_temp_c": [("raw_sensor_telemetry", "temp_c", "AGGREGATION")],
            "min_temp_c": [("raw_sensor_telemetry", "temp_c", "AGGREGATION")],
            "sensor_readings": [("raw_sensor_telemetry", "reading_id", "AGGREGATION")],
            "avg_battery_pct": [("raw_sensor_telemetry", "battery_pct", "AGGREGATION")],
        },
        "dq": [
            ("not_null", "shipment_id", True),
            ("not_null", "max_temp_c", True),
            ("range_-40_to_40", "max_temp_c", True),
        ],
    },
    {
        "job_name": "stg_clinics_enriched_job",
        "inputs": ["raw_clinics"],
        "output": "stg_clinics_enriched",
        "event_type": "COMPLETE",
        "col_lineage": {
            "clinic_id": [("raw_clinics", "clinic_id", "DIRECT")],
            "clinic_name": [("raw_clinics", "clinic_name", "DIRECT")],
            "tier": [("raw_clinics", "tier", "DIRECT")],
            "region": [("raw_clinics", "region", "DIRECT")],
            "contact_hash": [("raw_clinics", "billing_email", "INDIRECT")],
        },
        "dq": [
            ("unique", "clinic_id", True),
            ("pii_redacted_hash", "contact_hash", True),
        ],
    },
    {
        "job_name": "stg_shipments_clean_job",
        "inputs": ["raw_shipments", "raw_carrier_lanes", "stg_telemetry_agg"],
        "output": "stg_shipments_clean",
        "event_type": "COMPLETE",
        "col_lineage": {
            "shipment_id": [("raw_shipments", "shipment_id", "DIRECT")],
            "clinic_id": [("raw_shipments", "clinic_id", "DIRECT")],
            "lane_id": [("raw_shipments", "lane_id", "DIRECT")],
            "ship_date": [("raw_shipments", "ship_date", "DIRECT")],
            "status": [("raw_shipments", "status", "DIRECT")],
            "freight_usd": [("raw_shipments", "freight_usd", "DIRECT")],
            "penalty_usd": [("raw_shipments", "penalty_usd", "DIRECT")],
            "net_revenue_usd": [
                ("raw_shipments", "freight_usd", "INDIRECT"),
                ("raw_shipments", "penalty_usd", "INDIRECT"),
            ],
            "transit_hours": [("raw_shipments", "transit_hours", "DIRECT")],
            "carrier_name": [("raw_carrier_lanes", "carrier_name", "DIRECT")],
            "transport_mode": [("raw_carrier_lanes", "transport_mode", "DIRECT")],
            "lane_region": [("raw_carrier_lanes", "region", "DIRECT")],
            "sla_max_temp_c": [("raw_carrier_lanes", "sla_max_temp_c", "DIRECT")],
            "sla_hours": [("raw_carrier_lanes", "sla_hours", "DIRECT")],
            "max_temp_c": [("stg_telemetry_agg", "max_temp_c", "DIRECT")],
            "min_temp_c": [("stg_telemetry_agg", "min_temp_c", "DIRECT")],
            "sensor_readings": [("stg_telemetry_agg", "sensor_readings", "DIRECT")],
            "excursion_flag": [
                ("stg_telemetry_agg", "max_temp_c", "INDIRECT"),
                ("raw_carrier_lanes", "sla_max_temp_c", "INDIRECT"),
            ],
            "delivered_on_time": [
                ("raw_shipments", "status", "INDIRECT"),
                ("raw_shipments", "transit_hours", "INDIRECT"),
                ("raw_carrier_lanes", "sla_hours", "INDIRECT"),
            ],
        },
        "dq": [
            ("not_null", "net_revenue_usd", True),
            ("no_canceled_rows", "status", True),
            ("not_null", "excursion_flag", True),
        ],
    },
    {
        "job_name": "gold_coldchain_shipments_job",
        "inputs": ["stg_shipments_clean", "stg_clinics_enriched"],
        "output": "gold_coldchain_shipments",
        "event_type": "COMPLETE",
        "col_lineage": {
            "shipment_id": [("stg_shipments_clean", "shipment_id", "DIRECT")],
            "clinic_id": [("stg_shipments_clean", "clinic_id", "DIRECT")],
            "clinic_name": [("stg_clinics_enriched", "clinic_name", "DIRECT")],
            "tier": [("stg_clinics_enriched", "tier", "DIRECT")],
            "region": [("stg_clinics_enriched", "region", "DIRECT")],
            "lane_id": [("stg_shipments_clean", "lane_id", "DIRECT")],
            "carrier_name": [("stg_shipments_clean", "carrier_name", "DIRECT")],
            "transport_mode": [("stg_shipments_clean", "transport_mode", "DIRECT")],
            "ship_date": [("stg_shipments_clean", "ship_date", "DIRECT")],
            "status": [("stg_shipments_clean", "status", "DIRECT")],
            "freight_usd": [("stg_shipments_clean", "freight_usd", "DIRECT")],
            "penalty_usd": [("stg_shipments_clean", "penalty_usd", "DIRECT")],
            "net_revenue_usd": [("stg_shipments_clean", "net_revenue_usd", "DIRECT")],
            "max_temp_c": [("stg_shipments_clean", "max_temp_c", "DIRECT")],
            "sla_max_temp_c": [("stg_shipments_clean", "sla_max_temp_c", "DIRECT")],
            "excursion_flag": [("stg_shipments_clean", "excursion_flag", "DIRECT")],
            "delivered_on_time": [("stg_shipments_clean", "delivered_on_time", "DIRECT")],
            "transit_hours": [("stg_shipments_clean", "transit_hours", "DIRECT")],
        },
        "dq": [
            ("unique", "shipment_id", True),
            ("not_null", "net_revenue_usd", True),
            ("zero_pii_columns", None, True),
        ],
    },
    {
        "job_name": "gold_lane_sla_daily_job",
        "inputs": ["gold_coldchain_shipments"],
        "output": "gold_lane_sla_daily",
        "event_type": "COMPLETE",
        "col_lineage": {
            "ship_date": [("gold_coldchain_shipments", "ship_date", "DIRECT")],
            "lane_id": [("gold_coldchain_shipments", "lane_id", "DIRECT")],
            "carrier_name": [("gold_coldchain_shipments", "carrier_name", "DIRECT")],
            "region": [("gold_coldchain_shipments", "region", "DIRECT")],
            "shipment_count": [("gold_coldchain_shipments", "shipment_id", "AGGREGATION")],
            "excursion_rate": [("gold_coldchain_shipments", "excursion_flag", "AGGREGATION")],
            "on_time_rate": [("gold_coldchain_shipments", "delivered_on_time", "AGGREGATION")],
            "net_revenue_usd": [("gold_coldchain_shipments", "net_revenue_usd", "AGGREGATION")],
            "total_penalty_usd": [("gold_coldchain_shipments", "penalty_usd", "AGGREGATION")],
        },
        "dq": [
            ("between_0_and_1", "excursion_rate", True),
            ("between_0_and_1", "on_time_rate", True),
        ],
    },
    {
        "job_name": "gold_clinic_retention_job",
        "inputs": ["gold_coldchain_shipments"],
        "output": "gold_clinic_retention",
        "event_type": "COMPLETE",
        "col_lineage": {
            "clinic_id": [("gold_coldchain_shipments", "clinic_id", "DIRECT")],
            "clinic_name": [("gold_coldchain_shipments", "clinic_name", "DIRECT")],
            "tier": [("gold_coldchain_shipments", "tier", "DIRECT")],
            "region": [("gold_coldchain_shipments", "region", "DIRECT")],
            "total_shipments": [("gold_coldchain_shipments", "shipment_id", "AGGREGATION")],
            "excursion_count": [("gold_coldchain_shipments", "excursion_flag", "AGGREGATION")],
            "net_revenue_usd": [("gold_coldchain_shipments", "net_revenue_usd", "AGGREGATION")],
            "churn_risk_score": [
                ("gold_coldchain_shipments", "excursion_flag", "AGGREGATION"),
                ("gold_coldchain_shipments", "delivered_on_time", "AGGREGATION"),
            ],
        },
        "dq": [
            ("unique", "clinic_id", True),
            ("between_0_and_1", "churn_risk_score", True),
        ],
    },
    {
        "job_name": "ml_excursion_risk_features_job",
        "inputs": ["gold_coldchain_shipments"],
        "output": "ml_excursion_risk_features",
        "event_type": "COMPLETE",
        "col_lineage": {
            "shipment_id": [("gold_coldchain_shipments", "shipment_id", "DIRECT")],
            "lane_id": [("gold_coldchain_shipments", "lane_id", "DIRECT")],
            "carrier_name": [("gold_coldchain_shipments", "carrier_name", "DIRECT")],
            "region": [("gold_coldchain_shipments", "region", "DIRECT")],
            "tier": [("gold_coldchain_shipments", "tier", "DIRECT")],
            "transit_hours": [("gold_coldchain_shipments", "transit_hours", "DIRECT")],
            "max_temp_c": [("gold_coldchain_shipments", "max_temp_c", "DIRECT")],
            "temp_margin_c": [
                ("gold_coldchain_shipments", "max_temp_c", "INDIRECT"),
                ("gold_coldchain_shipments", "sla_max_temp_c", "INDIRECT"),
            ],
            "label_excursion": [("gold_coldchain_shipments", "excursion_flag", "DIRECT")],
        },
        "dq": [
            ("not_null", "temp_margin_c", True),
            ("binary_0_1", "label_excursion", True),
        ],
    },
    {
        "job_name": "bi_exec_coldchain_kpis_job",
        "inputs": ["gold_coldchain_shipments"],
        "output": "bi_exec_coldchain_kpis",
        "event_type": "COMPLETE",
        "col_lineage": {
            "region": [("gold_coldchain_shipments", "region", "DIRECT")],
            "tier": [("gold_coldchain_shipments", "tier", "DIRECT")],
            "total_shipments": [("gold_coldchain_shipments", "shipment_id", "AGGREGATION")],
            "net_revenue_usd": [("gold_coldchain_shipments", "net_revenue_usd", "AGGREGATION")],
            "total_penalty_usd": [("gold_coldchain_shipments", "penalty_usd", "AGGREGATION")],
            "excursion_rate": [("gold_coldchain_shipments", "excursion_flag", "AGGREGATION")],
            "sla_compliance_pct": [
                ("gold_coldchain_shipments", "delivered_on_time", "AGGREGATION"),
                ("gold_coldchain_shipments", "excursion_flag", "AGGREGATION"),
            ],
        },
        "dq": [
            ("not_null", "net_revenue_usd", True),
            ("between_0_and_100", "sla_compliance_pct", True),
        ],
    },
    {
        "job_name": "exec_kpis_staging_broken_job",
        "inputs": ["bi_exec_coldchain_kpis"],
        "output": "exec_kpis_staging_broken",
        "event_type": "FAIL",
        "col_lineage": {
            "region": [("bi_exec_coldchain_kpis", "region", "DIRECT")],
            "tier": [("bi_exec_coldchain_kpis", "tier", "DIRECT")],
            "total_shipments": [("bi_exec_coldchain_kpis", "total_shipments", "DIRECT")],
            "net_revenue_usd": [("bi_exec_coldchain_kpis", "net_revenue_usd", "DIRECT")],
            "excursion_rate": [("bi_exec_coldchain_kpis", "excursion_rate", "DIRECT")],
            "sla_compliance_pct": [("bi_exec_coldchain_kpis", "sla_compliance_pct", "DIRECT")],
        },
        "dq": [
            ("not_null", "net_revenue_usd", False),
            ("row_count_match", None, True),
        ],
    },
]

# Downstream BI Dashboards & ML Models (emitted as OpenLineage consumer jobs)
CONSUMER_JOBS = [
    {
        "job_name": "bi_sync_exec_coldchain_overview",
        "inputs": ["bi_exec_coldchain_kpis"],
        "output": "dashboard.exec_coldchain_overview",
        "output_fields": [
            ("kpi_net_revenue", "DOUBLE"),
            ("kpi_excursion_rate", "DOUBLE"),
            ("kpi_sla_compliance", "DOUBLE"),
            ("dim_region", "VARCHAR"),
            ("dim_tier", "VARCHAR"),
        ],
        "col_lineage": {
            "kpi_net_revenue": [("bi_exec_coldchain_kpis", "net_revenue_usd", "DIRECT")],
            "kpi_excursion_rate": [("bi_exec_coldchain_kpis", "excursion_rate", "DIRECT")],
            "kpi_sla_compliance": [("bi_exec_coldchain_kpis", "sla_compliance_pct", "DIRECT")],
            "dim_region": [("bi_exec_coldchain_kpis", "region", "DIRECT")],
            "dim_tier": [("bi_exec_coldchain_kpis", "tier", "DIRECT")],
        },
    },
    {
        "job_name": "bi_sync_carrier_sla_scorecard",
        "inputs": ["gold_lane_sla_daily"],
        "output": "dashboard.carrier_sla_scorecard",
        "output_fields": [
            ("carrier_excursion_rate", "DOUBLE"),
            ("carrier_on_time_rate", "DOUBLE"),
            ("carrier_penalties", "DOUBLE"),
            ("carrier_name", "VARCHAR"),
        ],
        "col_lineage": {
            "carrier_excursion_rate": [("gold_lane_sla_daily", "excursion_rate", "DIRECT")],
            "carrier_on_time_rate": [("gold_lane_sla_daily", "on_time_rate", "DIRECT")],
            "carrier_penalties": [("gold_lane_sla_daily", "total_penalty_usd", "DIRECT")],
            "carrier_name": [("gold_lane_sla_daily", "carrier_name", "DIRECT")],
        },
    },
    {
        "job_name": "ml_train_excursion_risk_xgb_v3",
        "inputs": ["ml_excursion_risk_features"],
        "output": "ml_model.excursion_risk_xgb_v3",
        "output_fields": [
            ("feat_temp_margin_c", "DOUBLE"),
            ("feat_max_temp_c", "DOUBLE"),
            ("feat_transit_hours", "DOUBLE"),
            ("feat_tier", "VARCHAR"),
            ("target_excursion", "INTEGER"),
        ],
        "col_lineage": {
            "feat_temp_margin_c": [("ml_excursion_risk_features", "temp_margin_c", "DIRECT")],
            "feat_max_temp_c": [("ml_excursion_risk_features", "max_temp_c", "DIRECT")],
            "feat_transit_hours": [("ml_excursion_risk_features", "transit_hours", "DIRECT")],
            "feat_tier": [("ml_excursion_risk_features", "tier", "DIRECT")],
            "target_excursion": [("ml_excursion_risk_features", "label_excursion", "DIRECT")],
        },
    },
]


def emit_openlineage_events(db_path: Path = DB_PATH, events_dir: Path = EVENTS_DIR) -> list[Path]:
    events_dir.mkdir(parents=True, exist_ok=True)
    for old in events_dir.glob("*.json"):
        old.unlink()

    con = duckdb.connect(str(db_path), read_only=True)
    written: list[Path] = []
    base_ts = datetime(2026, 12, 23, 6, 0, 0, tzinfo=timezone.utc)

    for idx, job in enumerate(PIPELINE_JOBS, start=1):
        run_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"helios.{job['job_name']}.run1"))
        event_time = base_ts.replace(minute=idx * 3).isoformat().replace("+00:00", "Z")
        event = {
            "eventType": job["event_type"],
            "eventTime": event_time,
            "run": {"runId": run_id},
            "job": {"namespace": "helios-airflow-prod", "name": job["job_name"]},
            "inputs": [
                {
                    "namespace": NAMESPACE,
                    "name": inp,
                    "facets": {"schema": _table_schema_facet(con, inp)},
                }
                for inp in job["inputs"]
            ],
            "outputs": [
                {
                    "namespace": NAMESPACE,
                    "name": job["output"],
                    "facets": {
                        "schema": _table_schema_facet(con, job["output"]),
                        "columnLineage": _col_lineage_facet(job["col_lineage"]),
                        "dataQualityAssertions": _dq_facet(job["dq"]),
                    },
                }
            ],
            "producer": PRODUCER,
            "schemaURL": SCHEMA_URL,
        }
        out_path = events_dir / f"{idx:02d}_{job['job_name']}.json"
        out_path.write_text(json.dumps(event, indent=2), encoding="utf-8")
        written.append(out_path)

    for c_idx, cjob in enumerate(CONSUMER_JOBS, start=len(PIPELINE_JOBS) + 1):
        run_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"helios.{cjob['job_name']}.run1"))
        event_time = base_ts.replace(minute=c_idx * 3).isoformat().replace("+00:00", "Z")
        event = {
            "eventType": "COMPLETE",
            "eventTime": event_time,
            "run": {"runId": run_id},
            "job": {"namespace": "helios-bi-ml-prod", "name": cjob["job_name"]},
            "inputs": [
                {
                    "namespace": NAMESPACE,
                    "name": inp,
                    "facets": {"schema": _table_schema_facet(con, inp)},
                }
                for inp in cjob["inputs"]
            ],
            "outputs": [
                {
                    "namespace": "bi-ml://helios-coldchain-prod",
                    "name": cjob["output"],
                    "facets": {
                        "schema": {
                            "_producer": PRODUCER,
                            "_schemaURL": SCHEMA_FACET_URL,
                            "fields": [{"name": n, "type": t} for n, t in cjob["output_fields"]],
                        },
                        "columnLineage": _col_lineage_facet(cjob["col_lineage"]),
                        "dataQualityAssertions": _dq_facet([("sync_freshness_ok", None, True)]),
                    },
                }
            ],
            "producer": PRODUCER,
            "schemaURL": SCHEMA_URL,
        }
        out_path = events_dir / f"{c_idx:02d}_{cjob['job_name']}.json"
        out_path.write_text(json.dumps(event, indent=2), encoding="utf-8")
        written.append(out_path)

    con.close()
    return written


if __name__ == "__main__":
    files = emit_openlineage_events()
    print(f"Emitted {len(files)} OpenLineage v2.0.2 JSON RunEvents to {EVENTS_DIR.name}/")
