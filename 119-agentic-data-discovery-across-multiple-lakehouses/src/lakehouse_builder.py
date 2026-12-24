"""Build the Tidewater Logistics 3-Zone Multi-Lakehouse environment on local disk.

Creates 36 datasets (~110,000 rows total, including 12 stale/deprecated shadow decoy tables)
across 3 distinct storage zones:
  1. fabric_onelake/  — Microsoft Fabric / OneLake Delta-style (_delta_log JSON + Parquet)
  2. apache_iceberg/  — Apache Iceberg catalog (metadata/v1.metadata.json + manifests + Parquet)
  3. object_storage/  — S3/ADLS raw partitioned Parquet & NDJSON with sidecar manifests

Zero cloud calls, 100% deterministic local CPU generation.
"""
from __future__ import annotations

import json
import random
import shutil
import uuid
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "lakehouses"
Z_FABRIC = DATA_DIR / "fabric_onelake"
Z_ICEBERG = DATA_DIR / "apache_iceberg"
Z_OBJECT = DATA_DIR / "object_storage"

SEED = 1192026

REGIONS = ["North America", "Europe", "Asia Pacific", "Latin America"]
TIERS = ["Enterprise", "Mid-Market", "Strategic", "Growth"]
SERVICE_LINES = ["Ocean Freight", "Air Cargo", "Cold Chain", "Customs Brokerage"]
HUBS = [
    ("ROT", "Rotterdam Gateway", "Europe"),
    ("SGP", "Singapore Tuas", "Asia Pacific"),
    ("LAX", "Los Angeles Pier", "North America"),
    ("SAV", "Savannah Terminal", "North America"),
    ("HAM", "Hamburg North", "Europe"),
    ("BUS", "Busan Deepwater", "Asia Pacific"),
    ("SAN", "Santos Atlantic", "Latin America"),
    ("ANT", "Antwerp Logistics", "Europe"),
    ("HOU", "Houston Bayport", "North America"),
    ("HKG", "Hong Kong Kwai", "Asia Pacific"),
]
CARRIERS = [
    ("CAR-01", "Pacific Crest Lines", "Ocean"),
    ("CAR-02", "Nordic Star Cargo", "Ocean"),
    ("CAR-03", "SkyBridge Airfreight", "Air"),
    ("CAR-04", "ColdWave Express", "Cold Chain"),
    ("CAR-05", "Atlantic Bulk Carrier", "Ocean"),
    ("CAR-06", "Atlas Aero Logistics", "Air"),
    ("CAR-07", "Southern Cross Maritime", "Ocean"),
    ("CAR-08", "PolarGuard Reefer", "Cold Chain"),
]
COUNTRIES = ["US", "DE", "NL", "SG", "JP", "BR", "GB", "KR"]
QUARTERS = ["2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]


def _write_delta_table(
    table_name: str,
    rows: list[dict[str, Any]],
    *,
    description: str,
    domain: str,
    owner: str,
    updated_at: str,
    lifecycle: str = "production",
    unit_notes: dict[str, str] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    tdir = Z_FABRIC / table_name
    log_dir = tdir / "_delta_log"
    log_dir.mkdir(parents=True, exist_ok=True)
    pq_file = tdir / "part-00000-snappy.parquet"
    tbl = pa.Table.from_pylist(rows)
    pq.write_table(tbl, pq_file, compression="snappy")

    schema_fields = [
        {"name": f.name, "type": str(f.type), "nullable": True, "metadata": {}}
        for f in tbl.schema
    ]
    commit_lines = [
        json.dumps({"protocol": {"minReaderVersion": 1, "minWriterVersion": 2}}),
        json.dumps({
            "metaData": {
                "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"fabric.{table_name}")),
                "name": table_name,
                "description": description,
                "format": {"provider": "parquet", "options": {}},
                "schemaString": json.dumps({"type": "struct", "fields": schema_fields}),
                "partitionColumns": [],
                "configuration": {
                    "zone": "fabric_onelake",
                    "domain": domain,
                    "owner": owner,
                    "lifecycle": lifecycle,
                    "updated_at": updated_at,
                    "unit_notes": json.dumps(unit_notes or {}),
                    "tags": json.dumps(tags or []),
                },
            }
        }),
        json.dumps({
            "add": {
                "path": pq_file.name,
                "size": pq_file.stat().st_size,
                "modificationTime": updated_at,
                "dataChange": True,
                "stats": json.dumps({"numRecords": len(rows)}),
            }
        }),
    ]
    (log_dir / "00000000000000000000.json").write_text("\n".join(commit_lines) + "\n", encoding="utf-8")
    return {"zone": "fabric_onelake", "table": table_name, "rows": len(rows), "lifecycle": lifecycle}


def _write_iceberg_table(
    table_name: str,
    rows: list[dict[str, Any]],
    *,
    description: str,
    domain: str,
    owner: str,
    updated_at: str,
    lifecycle: str = "production",
    unit_notes: dict[str, str] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    tdir = Z_ICEBERG / table_name
    meta_dir = tdir / "metadata"
    data_dir = tdir / "data"
    meta_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    pq_file = data_dir / "00000-0-data.parquet"
    tbl = pa.Table.from_pylist(rows)
    pq.write_table(tbl, pq_file, compression="snappy")

    snap_id = abs(hash(f"iceberg.{table_name}")) % (10**12)
    fields = [
        {"id": i + 1, "name": f.name, "required": False, "type": str(f.type)}
        for i, f in enumerate(tbl.schema)
    ]
    manifest = {
        "snapshot_id": snap_id,
        "entries": [
            {
                "status": 1,
                "data_file": {
                    "file_path": f"data/{pq_file.name}",
                    "file_format": "PARQUET",
                    "record_count": len(rows),
                    "file_size_in_bytes": pq_file.stat().st_size,
                },
            }
        ],
    }
    (meta_dir / f"snap-{snap_id}-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    metadata = {
        "format-version": 2,
        "table-uuid": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"iceberg.{table_name}")),
        "location": str(tdir.relative_to(DATA_DIR)),
        "last-updated-ms": updated_at,
        "current-schema-id": 0,
        "schemas": [{"schema-id": 0, "type": "struct", "fields": fields}],
        "current-snapshot-id": snap_id,
        "snapshots": [
            {
                "snapshot-id": snap_id,
                "timestamp": updated_at,
                "manifest-list": f"metadata/snap-{snap_id}-manifest.json",
                "summary": {"total-records": str(len(rows))},
            }
        ],
        "properties": {
            "zone": "apache_iceberg",
            "table_name": table_name,
            "description": description,
            "domain": domain,
            "owner": owner,
            "lifecycle": lifecycle,
            "updated_at": updated_at,
            "unit_notes": json.dumps(unit_notes or {}),
            "tags": json.dumps(tags or []),
        },
    }
    (meta_dir / "v1.metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return {"zone": "apache_iceberg", "table": table_name, "rows": len(rows), "lifecycle": lifecycle}


def _write_object_table(
    table_name: str,
    rows: list[dict[str, Any]],
    *,
    fmt: str,
    description: str,
    domain: str,
    owner: str,
    updated_at: str,
    lifecycle: str = "production",
    unit_notes: dict[str, str] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    tdir = Z_OBJECT / table_name
    part_dir = tdir / "year=2026"
    part_dir.mkdir(parents=True, exist_ok=True)
    if fmt == "parquet":
        data_file = part_dir / "part-000.parquet"
        tbl = pa.Table.from_pylist(rows)
        pq.write_table(tbl, data_file, compression="snappy")
        schema_fields = [{"name": f.name, "type": str(f.type)} for f in tbl.schema]
        glob_pattern = "year=2026/*.parquet"
    elif fmt == "ndjson":
        data_file = part_dir / "part-000.ndjson"
        with data_file.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        sample = rows[0] if rows else {}
        schema_fields = [{"name": k, "type": type(v).__name__} for k, v in sample.items()]
        glob_pattern = "year=2026/*.ndjson"
    else:
        raise ValueError(f"Unsupported format: {fmt}")

    manifest = {
        "zone": "object_storage",
        "table_name": table_name,
        "format": fmt,
        "glob_pattern": glob_pattern,
        "record_count": len(rows),
        "description": description,
        "domain": domain,
        "owner": owner,
        "lifecycle": lifecycle,
        "updated_at": updated_at,
        "unit_notes": unit_notes or {},
        "tags": tags or [],
        "schema": schema_fields,
    }
    (tdir / "_catalog_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"zone": "object_storage", "table": table_name, "rows": len(rows), "lifecycle": lifecycle}


def build_all() -> dict[str, Any]:
    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)
    for z in (Z_FABRIC, Z_ICEBERG, Z_OBJECT):
        z.mkdir(parents=True, exist_ok=True)

    rng = random.Random(SEED)
    summary: list[dict[str, Any]] = []

    cust_ids = [f"TW-C-{i:05d}" for i in range(1, 2001)]
    ship_ids = [f"SHP-26-{i:06d}" for i in range(1, 14001)]
    hub_codes = [h[0] for h in HUBS]
    carrier_codes = [c[0] for c in CARRIERS]

    ship_meta = {}
    for sid in ship_ids:
        ship_meta[sid] = (
            rng.choice(cust_ids),
            rng.choice(carrier_codes),
            rng.choice(hub_codes),
            rng.choice(COUNTRIES),
            rng.choice(QUARTERS),
        )

    # ZONE 1: FABRIC / ONELAKE (8 production + 4 shadow decoys)
    fl_customers = [
        {
            "cust_id": cid,
            "company_name": f"Client Corp {i:04d}",
            "tier": rng.choice(TIERS),
            "region": rng.choice(REGIONS),
            "credit_limit_usd": round(rng.uniform(50000, 1200000), 2),
            "account_manager": f"AM-{(i % 25) + 1:02d}",
        }
        for i, cid in enumerate(cust_ids, start=1)
    ]
    summary.append(_write_delta_table(
        "fl_customers", fl_customers,
        description="Authoritative Tidewater Logistics customer master records with tier, region, and credit limits.",
        domain="commercial", owner="revenue-ops", updated_at="2026-12-22T06:00:00Z",
        tags=["customer", "account", "tier", "region", "master", "client"],
    ))

    fl_contracts = [
        {
            "contract_id": f"CTR-{i:05d}",
            "cust_id": rng.choice(cust_ids),
            "service_line": rng.choice(SERVICE_LINES),
            "annual_commitment_usd": round(rng.uniform(40000, 850000), 2),
            "sla_hours": rng.choice([24, 48, 72, 96]),
            "status": rng.choice(["active", "active", "active", "renewal"]),
        }
        for i in range(1, 3501)
    ]
    summary.append(_write_delta_table(
        "fl_contracts", fl_contracts,
        description="Active customer service agreements, annual commitments, and SLA hour guarantees.",
        domain="commercial", owner="legal-ops", updated_at="2026-12-22T06:10:00Z",
        tags=["contract", "commitment", "sla", "service_line", "agreement"],
    ))

    fl_invoices = []
    for i, sid in enumerate(ship_ids, start=1):
        cid, _, _, _, qtr = ship_meta[sid]
        fl_invoices.append({
            "invoice_id": f"INV-{i:06d}",
            "cust_id": cid,
            "shipment_ref": sid,
            "fiscal_quarter": qtr,
            "billed_amount_usd": round(rng.uniform(650.0, 18500.0), 2),
            "payment_status": rng.choice(["paid", "paid", "paid", "open", "overdue"]),
        })
    summary.append(_write_delta_table(
        "fl_invoices", fl_invoices,
        description="Production customer billing invoices linked to shipments with USD billed amounts and payment status.",
        domain="finance", owner="billing-team", updated_at="2026-12-22T07:00:00Z",
        unit_notes={"billed_amount_usd": "USD"},
        tags=["invoice", "billing", "revenue", "payment", "overdue", "usd"],
    ))

    fl_sla_penalties = []
    for i in range(1, 3001):
        sid = ship_ids[(i * 4) % len(ship_ids)]
        cid, _, _, _, qtr = ship_meta[sid]
        delay = round(rng.uniform(4.0, 72.0), 1)
        fl_sla_penalties.append({
            "penalty_id": f"PEN-{i:05d}",
            "cust_id": cid,
            "shipment_ref": sid,
            "delay_hours": delay,
            "penalty_usd": round(delay * rng.uniform(35.0, 120.0), 2),
            "quarter": qtr,
        })
    summary.append(_write_delta_table(
        "fl_sla_penalties", fl_sla_penalties,
        description="Approved SLA breach penalties issued to customers for delayed shipments.",
        domain="finance", owner="billing-team", updated_at="2026-12-22T07:15:00Z",
        unit_notes={"penalty_usd": "USD"},
        tags=["sla", "penalty", "delay", "breach", "credit"],
    ))

    fl_account_health = [
        {
            "cust_id": cid,
            "nps_score": rng.randint(-20, 90),
            "churn_risk_band": rng.choice(["Low", "Low", "Medium", "High"]),
            "open_escalations": rng.randint(0, 6),
            "renewal_quarter": rng.choice(QUARTERS),
        }
        for cid in cust_ids
    ]
    summary.append(_write_delta_table(
        "fl_account_health", fl_account_health,
        description="Customer account health scores, NPS, churn risk band, and open escalations.",
        domain="commercial", owner="customer-success", updated_at="2026-12-22T06:30:00Z",
        tags=["health", "nps", "churn", "risk", "escalation", "retention"],
    ))

    fl_revenue_allocations = [
        {
            "alloc_id": f"RAL-{i:05d}",
            "cust_id": rng.choice(cust_ids),
            "cost_center": rng.choice(["CC-OCEAN", "CC-AIR", "CC-COLD", "CC-CUSTOMS"]),
            "fiscal_quarter": rng.choice(QUARTERS),
            "recognized_rev_usd": round(rng.uniform(5000.0, 95000.0), 2),
            "margin_pct": round(rng.uniform(12.0, 44.0), 2),
        }
        for i in range(1, 4501)
    ]
    summary.append(_write_delta_table(
        "fl_revenue_allocations", fl_revenue_allocations,
        description="Quarterly recognized revenue and gross margin allocations by customer and cost center.",
        domain="finance", owner="fp-and-a", updated_at="2026-12-22T07:30:00Z",
        unit_notes={"recognized_rev_usd": "USD"},
        tags=["revenue", "margin", "allocation", "cost_center", "recognized"],
    ))

    fl_carrier_agreements = [
        {
            "carrier_code": code,
            "carrier_name": name,
            "mode": mode,
            "base_rate_usd_per_kg": round(rng.uniform(1.4, 8.9), 2),
            "preferred_tier": rng.choice(["Gold", "Silver", "Bronze"]),
        }
        for code, name, mode in CARRIERS
    ] + [
        {
            "carrier_code": f"CAR-{i:02d}",
            "carrier_name": f"Regional Carrier {i:02d}",
            "mode": rng.choice(["Ocean", "Air", "Cold Chain"]),
            "base_rate_usd_per_kg": round(rng.uniform(1.2, 9.5), 2),
            "preferred_tier": rng.choice(["Silver", "Bronze"]),
        }
        for i in range(9, 409)
    ]
    summary.append(_write_delta_table(
        "fl_carrier_agreements", fl_carrier_agreements,
        description="Master carrier procurement contracts, transport mode, and negotiated base rates per kg.",
        domain="procurement", owner="carrier-ops", updated_at="2026-12-22T05:45:00Z",
        tags=["carrier", "procurement", "rate", "mode", "vendor"],
    ))

    fl_hub_budgets = [
        {
            "hub_code": h[0],
            "hub_name": h[1],
            "region": h[2],
            "quarter": q,
            "quarterly_opex_usd": round(rng.uniform(450000.0, 2400000.0), 2),
            "target_utilization_pct": round(rng.uniform(75.0, 92.0), 1),
        }
        for h in HUBS for q in QUARTERS
    ]
    summary.append(_write_delta_table(
        "fl_hub_budgets", fl_hub_budgets,
        description="Quarterly operating budgets and utilization targets for every Tidewater hub terminal.",
        domain="finance", owner="fp-and-a", updated_at="2026-12-22T06:45:00Z",
        unit_notes={"quarterly_opex_usd": "USD"},
        tags=["hub", "port", "facility", "budget", "opex", "utilization"],
    ))

    # 4 Fabric Shadow Decoys
    summary.append(_write_delta_table(
        "fl_customers_v1_backup",
        [{**r, "tier": "Legacy", "credit_limit_usd": round(r["credit_limit_usd"] * 0.4, 2)} for r in fl_customers[:1500]],
        description="DEPRECATED 2024 customer backup table. Do not use for production reporting.",
        domain="commercial", owner="legacy-etl", updated_at="2024-03-11T00:00:00Z",
        lifecycle="deprecated", tags=["customer", "backup", "legacy"],
    ))
    summary.append(_write_delta_table(
        "fl_invoices_legacy_2024",
        [{**r, "billed_amount_usd": round(r["billed_amount_usd"] * 1.85, 2)} for r in fl_invoices[:4500]],
        description="STALE 2024 legacy invoice export before FX rebasing.",
        domain="finance", owner="legacy-etl", updated_at="2024-11-30T00:00:00Z",
        lifecycle="stale", tags=["invoice", "billing", "legacy"],
    ))
    summary.append(_write_delta_table(
        "fl_contracts_draft_copy",
        [{**r, "annual_commitment_usd": round(r["annual_commitment_usd"] * 2.2, 2)} for r in fl_contracts[:1500]],
        description="DRAFT unapproved contract copy for sandbox testing only.",
        domain="commercial", owner="sandbox-user", updated_at="2025-02-14T00:00:00Z",
        lifecycle="draft", tags=["contract", "draft", "sandbox"],
    ))
    summary.append(_write_delta_table(
        "fl_sla_penalties_old",
        [{**r, "penalty_usd": round(r["penalty_usd"] * 0.25, 2)} for r in fl_sla_penalties[:1500]],
        description="DEPRECATED pre-recalculation SLA penalties snapshot.",
        domain="finance", owner="legacy-etl", updated_at="2024-09-01T00:00:00Z",
        lifecycle="deprecated", tags=["sla", "penalty", "old"],
    ))

    # ZONE 2: APACHE ICEBERG (8 production + 4 shadow decoys)
    ic_shipments = []
    for sid in ship_ids:
        cid, car, hub, _, qtr = ship_meta[sid]
        ic_shipments.append({
            "ship_id": sid,
            "account_uuid": cid,
            "carrier_id": car,
            "origin_port": hub,
            "dest_port": rng.choice(hub_codes),
            "weight_kg": round(rng.uniform(120.0, 22000.0), 1),
            "freight_cost_cents": int(round(rng.uniform(450.0, 14000.0) * 100)),
            "transit_hours": round(rng.uniform(18.0, 320.0), 1),
            "on_time_flag": 1 if rng.random() > 0.16 else 0,
            "ship_quarter": qtr,
        })
    summary.append(_write_iceberg_table(
        "ic_shipments", ic_shipments,
        description="Core Iceberg shipment ledger with transit times, weights, on-time status, and freight cost in USD cents.",
        domain="operations", owner="logistics-eng", updated_at="2026-12-22T07:10:00Z",
        unit_notes={"freight_cost_cents": "USD_CENTS (divide by 100 for USD)", "weight_kg": "KG"},
        tags=["shipment", "freight", "transit", "on_time", "weight", "logistics"],
    ))

    ic_customs = []
    for i, sid in enumerate(ship_ids[:9000], start=1):
        _, _, _, ctry, _ = ship_meta[sid]
        ic_customs.append({
            "clearance_id": f"CUS-{i:06d}",
            "ship_id": sid,
            "country": ctry,
            "broker_code": f"BRK-{(i % 15) + 1:02d}",
            "duty_eur": round(rng.uniform(80.0, 4200.0), 2),
            "clearance_hours": round(rng.uniform(2.0, 48.0), 1),
            "inspection_flag": 1 if rng.random() < 0.22 else 0,
        })
    summary.append(_write_iceberg_table(
        "ic_customs_clearances", ic_customs,
        description="Customs clearance events per shipment with broker, inspection flags, and customs duties billed in EUR.",
        domain="compliance", owner="customs-eng", updated_at="2026-12-22T07:05:00Z",
        unit_notes={"duty_eur": "EUR (multiply by 1.08 for USD)"},
        tags=["customs", "duty", "clearance", "inspection", "broker", "country", "eur"],
    ))

    ic_warehouse = [
        {
            "inv_id": f"WHS-{i:05d}",
            "port_id": rng.choice(hub_codes),
            "sku_group": rng.choice(["Pharma-Cold", "Electronics", "Auto-Parts", "Fresh-Produce", "Industrial"]),
            "cold_chain_flag": 1 if (i % 3 == 0) else 0,
            "pallets_stored": rng.randint(25, 1400),
            "holding_cost_usd": round(rng.uniform(900.0, 28000.0), 2),
            "quarter": rng.choice(QUARTERS),
        }
        for i in range(1, 3501)
    ]
    summary.append(_write_iceberg_table(
        "ic_warehouse_inventory", ic_warehouse,
        description="Hub warehouse pallet inventory, cold-chain storage flags, and holding costs by port.",
        domain="warehousing", owner="warehouse-eng", updated_at="2026-12-22T06:50:00Z",
        unit_notes={"holding_cost_usd": "USD"},
        tags=["warehouse", "inventory", "pallet", "holding_cost", "cold_chain", "storage"],
    ))

    ic_carrier_perf = [
        {
            "perf_id": f"CPF-{i:05d}",
            "carrier_id": rng.choice(carrier_codes),
            "quarter": rng.choice(QUARTERS),
            "on_time_pct": round(rng.uniform(76.0, 99.2), 2),
            "damage_claims": rng.randint(0, 18),
            "fuel_surcharge_usd": round(rng.uniform(1200.0, 38000.0), 2),
        }
        for i in range(1, 2501)
    ]
    summary.append(_write_iceberg_table(
        "ic_carrier_performance", ic_carrier_perf,
        description="Quarterly carrier operational KPIs including on-time delivery percentage, damage claims, and fuel surcharges.",
        domain="operations", owner="carrier-ops", updated_at="2026-12-22T06:55:00Z",
        unit_notes={"fuel_surcharge_usd": "USD"},
        tags=["carrier", "performance", "on_time", "damage", "fuel", "surcharge"],
    ))

    ic_emissions = []
    for i, sid in enumerate(ship_ids[:4500], start=1):
        _, _, hub, _, _ = ship_meta[sid]
        dist = round(rng.uniform(400.0, 14500.0), 1)
        ic_emissions.append({
            "emission_id": f"EMI-{i:05d}",
            "ship_id": sid,
            "origin_port": hub,
            "distance_km": dist,
            "co2_grams": int(round(dist * rng.uniform(85.0, 420.0))),
            "mode": rng.choice(["Ocean", "Air", "Cold Chain"]),
        })
    summary.append(_write_iceberg_table(
        "ic_route_emissions", ic_emissions,
        description="Carbon emissions ledger per shipment recording route distance in km and CO2 emissions in grams.",
        domain="sustainability", owner="esg-analytics", updated_at="2026-12-22T06:40:00Z",
        unit_notes={"co2_grams": "GRAMS (divide by 1000 for kg CO2)"},
        tags=["emissions", "co2", "carbon", "sustainability", "distance", "route"],
    ))

    ic_cold_chain = []
    for i in range(1, 2201):
        sid = ship_ids[(i * 6) % len(ship_ids)]
        cid, _, _, _, _ = ship_meta[sid]
        ic_cold_chain.append({
            "exc_id": f"EXC-{i:05d}",
            "ship_id": sid,
            "account_uuid": cid,
            "max_temp_c": round(rng.uniform(4.5, 14.8), 2),
            "threshold_c": 4.0,
            "spoilage_loss_usd": round(rng.uniform(450.0, 24000.0), 2),
        })
    summary.append(_write_iceberg_table(
        "ic_cold_chain_excursions", ic_cold_chain,
        description="Temperature threshold breach events on cold-chain shipments and estimated spoilage loss in USD.",
        domain="quality", owner="coldchain-ops", updated_at="2026-12-22T07:12:00Z",
        unit_notes={"spoilage_loss_usd": "USD"},
        tags=["cold_chain", "temperature", "excursion", "spoilage", "quality"],
    ))

    ic_fleet_maint = [
        {
            "maint_id": f"MNT-{i:05d}",
            "port_id": rng.choice(hub_codes),
            "asset_class": rng.choice(["Reefer-Container", "Gantry-Crane", "Yard-Tractor", "Cargo-Loader"]),
            "downtime_hours": round(rng.uniform(1.5, 64.0), 1),
            "repair_cost_usd": round(rng.uniform(600.0, 32000.0), 2),
            "quarter": rng.choice(QUARTERS),
        }
        for i in range(1, 1801)
    ]
    summary.append(_write_iceberg_table(
        "ic_fleet_maintenance", ic_fleet_maint,
        description="Terminal fleet and container maintenance logs with downtime hours and repair costs per port.",
        domain="operations", owner="fleet-ops", updated_at="2026-12-22T06:20:00Z",
        unit_notes={"repair_cost_usd": "USD"},
        tags=["fleet", "maintenance", "downtime", "repair", "asset", "port"],
    ))

    ic_port_congestion = [
        {
            "cong_id": f"CNG-{i:05d}",
            "port_id": rng.choice(hub_codes),
            "quarter": rng.choice(QUARTERS),
            "avg_berth_wait_hours": round(rng.uniform(3.0, 58.0), 1),
            "vessel_queue_count": rng.randint(1, 34),
            "congestion_tier": rng.choice(["Low", "Moderate", "Severe"]),
        }
        for i in range(1, 1801)
    ]
    summary.append(_write_iceberg_table(
        "ic_port_congestion", ic_port_congestion,
        description="Port berth wait times, vessel queue counts, and congestion severity indices across global hubs.",
        domain="operations", owner="port-analytics", updated_at="2026-12-22T07:02:00Z",
        tags=["port", "congestion", "berth", "wait", "vessel", "queue"],
    ))

    # 4 Iceberg Shadow Decoys
    summary.append(_write_iceberg_table(
        "ic_shipments_staging_bak",
        [{**r, "freight_cost_cents": r["freight_cost_cents"] * 3} for r in ic_shipments[:4000]],
        description="STALE staging backup of shipments from 2024 migration. Superseded by ic_shipments.",
        domain="operations", owner="legacy-etl", updated_at="2024-06-15T00:00:00Z",
        lifecycle="stale", tags=["shipment", "staging", "backup"],
    ))
    summary.append(_write_iceberg_table(
        "ic_customs_old_eur",
        [{**r, "duty_eur": round(r["duty_eur"] * 2.4, 2)} for r in ic_customs[:2500]],
        description="DEPRECATED old customs table with unverified duty calculations.",
        domain="compliance", owner="legacy-etl", updated_at="2024-08-10T00:00:00Z",
        lifecycle="deprecated", tags=["customs", "duty", "old"],
    ))
    summary.append(_write_iceberg_table(
        "ic_route_emissions_v0",
        [{**r, "co2_grams": int(r["co2_grams"] * 0.45)} for r in ic_emissions[:1800]],
        description="DEPRECATED v0 emission factors before 2026 GLEC update.",
        domain="sustainability", owner="esg-legacy", updated_at="2024-04-20T00:00:00Z",
        lifecycle="deprecated", tags=["emissions", "co2", "v0"],
    ))
    summary.append(_write_iceberg_table(
        "ic_warehouse_temp_dump",
        [{**r, "holding_cost_usd": round(r["holding_cost_usd"] * 3.1, 2)} for r in ic_warehouse[:1200]],
        description="UNVERIFIED temporary warehouse dump. Do not query in production.",
        domain="warehousing", owner="sandbox-user", updated_at="2025-01-05T00:00:00Z",
        lifecycle="draft", tags=["warehouse", "temp", "dump"],
    ))

    # ZONE 3: OBJECT STORAGE (8 production + 4 shadow decoys)
    os_iot = []
    for sid in ship_ids[:6500]:
        os_iot.append({
            "tracking_no": sid,
            "avg_temp_c": round(rng.uniform(-4.0, 12.5), 2),
            "shock_events": rng.randint(0, 9),
            "gps_pings": rng.randint(40, 480),
            "battery_pct": round(rng.uniform(32.0, 100.0), 1),
        })
    summary.append(_write_object_table(
        "os_iot_telemetry", os_iot, fmt="parquet",
        description="Container IoT sensor telemetry in partitioned Parquet: temperatures, shock events, GPS pings, and battery.",
        domain="telemetry", owner="iot-platform", updated_at="2026-12-22T07:20:00Z",
        tags=["iot", "telemetry", "sensor", "shock", "temperature", "gps", "container"],
    ))

    os_tickets = []
    for i in range(1, 3801):
        sid = ship_ids[(i * 3) % len(ship_ids)]
        cid, _, _, _, _ = ship_meta[sid]
        os_tickets.append({
            "ticket_id": f"TKT-{i:05d}",
            "client_key": cid,
            "tracking_no": sid,
            "category": rng.choice(["Delay", "Damage", "Billing", "Customs-Hold", "Temp-Alert"]),
            "severity": rng.choice(["P1", "P2", "P3"]),
            "resolution_hours": round(rng.uniform(1.0, 96.0), 1),
        })
    summary.append(_write_object_table(
        "os_support_tickets", os_tickets, fmt="ndjson",
        description="Customer support tickets streamed as NDJSON logs with severity, category, and resolution time.",
        domain="support", owner="cx-data", updated_at="2026-12-22T07:18:00Z",
        tags=["support", "ticket", "incident", "severity", "resolution", "customer"],
    ))

    os_claims = []
    for i in range(1, 2201):
        sid = ship_ids[(i * 5) % len(ship_ids)]
        cid, _, _, _, _ = ship_meta[sid]
        claimed = round(rng.uniform(500.0, 28000.0), 2)
        os_claims.append({
            "claim_id": f"CLM-{i:05d}",
            "client_key": cid,
            "tracking_no": sid,
            "claim_type": rng.choice(["Cargo-Damage", "Spoilage", "Loss", "Delay-Claim"]),
            "claimed_usd": claimed,
            "settled_usd": round(claimed * rng.uniform(0.35, 0.95), 2),
            "status": rng.choice(["settled", "settled", "pending", "disputed"]),
        })
    summary.append(_write_object_table(
        "os_claims_settlements", os_claims, fmt="parquet",
        description="Freight insurance claims and settlement payouts stored in object storage Parquet.",
        domain="risk", owner="claims-ops", updated_at="2026-12-22T07:08:00Z",
        unit_notes={"claimed_usd": "USD", "settled_usd": "USD"},
        tags=["claim", "settlement", "insurance", "payout", "damage", "loss"],
    ))

    os_weather = [
        {
            "event_id": f"WTH-{i:05d}",
            "facility_code": rng.choice(hub_codes),
            "quarter": rng.choice(QUARTERS),
            "storm_days": rng.randint(0, 14),
            "severity_index": round(rng.uniform(1.0, 9.8), 2),
            "est_delay_hours": round(rng.uniform(2.0, 48.0), 1),
        }
        for i in range(1, 1601)
    ]
    summary.append(_write_object_table(
        "os_weather_disruptions", os_weather, fmt="ndjson",
        description="External weather disruption feeds in NDJSON tracking storm days and estimated terminal delays.",
        domain="operations", owner="weather-ingest", updated_at="2026-12-22T06:58:00Z",
        tags=["weather", "storm", "disruption", "delay", "facility"],
    ))

    os_fuel = [
        {
            "rate_id": f"FUL-{i:05d}",
            "vendor_code": rng.choice(carrier_codes),
            "quarter": rng.choice(QUARTERS),
            "spot_index_usd": round(rng.uniform(520.0, 940.0), 2),
            "bunker_delta_pct": round(rng.uniform(-8.5, 19.5), 2),
        }
        for i in range(1, 1001)
    ]
    summary.append(_write_object_table(
        "os_fuel_spot_rates", os_fuel, fmt="parquet",
        description="Carrier bunker fuel spot index rates and quarterly percentage deltas in Parquet.",
        domain="procurement", owner="market-feeds", updated_at="2026-12-22T06:35:00Z",
        tags=["fuel", "spot", "bunker", "carrier", "index", "rate"],
    ))

    os_dock = [
        {
            "log_id": f"DCK-{i:05d}",
            "facility_code": rng.choice(hub_codes),
            "quarter": rng.choice(QUARTERS),
            "avg_turnaround_min": round(rng.uniform(28.0, 165.0), 1),
            "utilization_pct": round(rng.uniform(52.0, 98.5), 1),
            "queue_alerts": rng.randint(0, 22),
        }
        for i in range(1, 2401)
    ]
    summary.append(_write_object_table(
        "os_dock_sensor_logs", os_dock, fmt="parquet",
        description="Terminal dock gate sensor logs measuring truck turnaround time, utilization, and queue alerts.",
        domain="telemetry", owner="iot-platform", updated_at="2026-12-22T07:16:00Z",
        tags=["dock", "sensor", "turnaround", "utilization", "queue", "facility"],
    ))

    os_feedback = [
        {
            "fb_id": f"FDB-{i:05d}",
            "client_key": rng.choice(cust_ids),
            "quarter": rng.choice(QUARTERS),
            "csat_score": round(rng.uniform(1.5, 5.0), 2),
            "escalation_flag": 1 if rng.random() < 0.18 else 0,
            "channel": rng.choice(["Portal", "Email", "QBR", "Phone"]),
        }
        for i in range(1, 1801)
    ]
    summary.append(_write_object_table(
        "os_partner_feedback", os_feedback, fmt="ndjson",
        description="Customer satisfaction surveys and escalation flags collected via NDJSON webhook streams.",
        domain="support", owner="cx-data", updated_at="2026-12-22T07:04:00Z",
        tags=["feedback", "csat", "survey", "satisfaction", "escalation", "customer"],
    ))

    os_tariffs = [
        {
            "tariff_id": f"TRF-{i:04d}",
            "country": rng.choice(COUNTRIES),
            "hs_category": rng.choice(["Pharma", "Semiconductors", "Machinery", "Food", "Chemicals"]),
            "tariff_rate_pct": round(rng.uniform(1.5, 18.5), 2),
            "effective_quarter": rng.choice(QUARTERS),
        }
        for i in range(1, 801)
    ]
    summary.append(_write_object_table(
        "os_tariffs_updates", os_tariffs, fmt="ndjson",
        description="International trade tariff rate updates by country and harmonized system category.",
        domain="compliance", owner="trade-intel", updated_at="2026-12-22T06:25:00Z",
        tags=["tariff", "trade", "country", "duty", "compliance"],
    ))

    # 4 Object Storage Shadow Decoys
    summary.append(_write_object_table(
        "os_support_tickets_archive_2024", os_tickets[:1200], fmt="ndjson",
        description="ARCHIVE 2024 support tickets dump. Stale historical data.",
        domain="support", owner="legacy-etl", updated_at="2024-12-31T00:00:00Z",
        lifecycle="stale", tags=["support", "ticket", "archive"],
    ))
    summary.append(_write_object_table(
        "os_iot_telemetry_corrupt",
        [{**r, "shock_events": r["shock_events"] + 50} for r in os_iot[:1200]], fmt="parquet",
        description="DEPRECATED corrupt telemetry dump with broken accelerometer calibration.",
        domain="telemetry", owner="iot-legacy", updated_at="2024-07-19T00:00:00Z",
        lifecycle="deprecated", tags=["iot", "telemetry", "corrupt"],
    ))
    summary.append(_write_object_table(
        "os_claims_sandbox_test",
        [{**r, "settled_usd": round(r["settled_usd"] * 4.0, 2)} for r in os_claims[:1000]], fmt="parquet",
        description="SANDBOX synthetic test claims — do not include in financial reporting.",
        domain="risk", owner="sandbox-user", updated_at="2025-03-01T00:00:00Z",
        lifecycle="draft", tags=["claim", "sandbox", "test"],
    ))
    summary.append(_write_object_table(
        "os_weather_legacy_feed",
        [{**r, "storm_days": r["storm_days"] + 12} for r in os_weather[:800]], fmt="ndjson",
        description="DEPRECATED legacy weather feed replaced in 2025.",
        domain="operations", owner="legacy-etl", updated_at="2024-10-12T00:00:00Z",
        lifecycle="deprecated", tags=["weather", "legacy", "feed"],
    ))

    total_rows = sum(s["rows"] for s in summary)
    prod_count = sum(1 for s in summary if s["lifecycle"] == "production")
    decoy_count = len(summary) - prod_count
    result = {
        "enterprise": "Tidewater Logistics",
        "zones": 3,
        "total_datasets": len(summary),
        "production_datasets": prod_count,
        "shadow_decoy_datasets": decoy_count,
        "total_rows": total_rows,
        "datasets": summary,
    }
    (ROOT / "data" / "lakehouse_summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    res = build_all()
    print(json.dumps({k: v for k, v in res.items() if k != "datasets"}, indent=2))
