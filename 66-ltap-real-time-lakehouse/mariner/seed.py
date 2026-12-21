"""Seed Mariner Harbor Energy's single governed Delta Lake tables."""
from __future__ import annotations
import json
import random
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
from deltalake import write_deltalake

ROOT = Path(__file__).resolve().parent.parent
LAKEHOUSE = ROOT / "lakehouse"
DELTA_DIR = LAKEHOUSE / "delta"
REPORTS_DIR = ROOT / "reports"

REGIONS = ["NORTH-COVE", "HARBOR-BAY", "SOUTH-REEF", "WEST-INLET"]


def seed_all() -> dict:
    t0 = time.perf_counter()
    if LAKEHOUSE.exists():
        shutil.rmtree(LAKEHOUSE)
    DELTA_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    rng = random.Random(66)
    now = datetime(2026, 7, 14, 18, 15, 0, tzinfo=timezone.utc)

    # 1. Substations table (60 coastal microgrid battery banks)
    substations = []
    for idx in range(1, 61):
        region = REGIONS[(idx - 1) % len(REGIONS)]
        sub_id = f"SUB-{region.split('-')[0]}-{idx:02d}"
        if idx == 4:
            sub_id = "SUB-HARBOR-04"
            region = "HARBOR-BAY"
            max_cap = 80.0
            avail = 12.0  # Tight heat-wave headroom!
            tariff = 550.0
        elif idx <= 12:
            max_cap = 80.0
            avail = round(rng.uniform(14.0, 26.0), 1)
            tariff = round(rng.uniform(420.0, 560.0), 1)
        else:
            max_cap = 100.0
            avail = round(rng.uniform(45.0, 92.0), 1)
            tariff = round(rng.uniform(180.0, 320.0), 1)

        substations.append(
            {
                "substation_id": sub_id,
                "region": region,
                "max_capacity_mwh": max_cap,
                "available_mwh": avail,
                "reserved_mwh": round(max_cap - avail, 1),
                "tariff_usd_per_mwh": tariff,
                "status": "PEAK_WATCH" if avail < 20.0 else "NORMAL",
                "operator_email": f"ops-{idx:02d}@mariner-harbor.example.com",
                "updated_at": now.isoformat(),
            }
        )

    sub_table = pa.Table.from_pylist(substations)
    write_deltalake(str(DELTA_DIR / "substations"), sub_table, mode="overwrite")

    # 2. Telemetry events table (24,000 rows: 400 readings per substation)
    telemetry = []
    for s in substations:
        base_load = 72.0 if s["available_mwh"] < 20.0 else 48.0
        for step in range(400):
            ts = now - timedelta(seconds=step * 15)
            telemetry.append(
                {
                    "substation_id": s["substation_id"],
                    "region": s["region"],
                    "recorded_at": ts.isoformat(),
                    "load_mw": round(base_load + rng.uniform(-6.5, 9.5), 2),
                    "battery_temp_c": round(28.0 + rng.uniform(0.0, 11.5), 1),
                    "grid_freq_hz": round(60.0 + rng.uniform(-0.08, 0.08), 3),
                }
            )
    tel_table = pa.Table.from_pylist(telemetry)
    write_deltalake(str(DELTA_DIR / "telemetry_events"), tel_table, mode="overwrite")

    # 3. Empty dispatch_orders Delta table (transactional ledger)
    orders_schema = pa.schema(
        [
            ("order_id", pa.string()),
            ("agent_id", pa.string()),
            ("substation_id", pa.string()),
            ("region", pa.string()),
            ("requested_mwh", pa.float64()),
            ("status", pa.string()),
            ("reason", pa.string()),
            ("latency_ms", pa.float64()),
            ("committed_at", pa.string()),
        ]
    )
    empty_orders = pa.Table.from_pylist([], schema=orders_schema)
    write_deltalake(str(DELTA_DIR / "dispatch_orders"), empty_orders, mode="overwrite")

    # 4. Open-format interoperability descriptor (Delta + Iceberg unified catalog metadata)
    interop_dir = LAKEHOUSE / "iceberg_interop"
    interop_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "catalog": "mariner_unified_catalog",
        "single_copy_root": str(DELTA_DIR),
        "open_formats": ["delta-lake-3.x", "apache-iceberg-v2-uniform"],
        "tables": {
            "substations": {"rows": len(substations), "primary_key": "substation_id"},
            "telemetry_events": {"rows": len(telemetry), "partition_hint": "region"},
            "dispatch_orders": {"rows": 0, "acid_mode": "optimistic_concurrency"},
        },
        "governance": {
            "single_policy_point": True,
            "roles": ["grid_operator", "dispatch_agent", "compliance_auditor"],
            "pii_columns": ["operator_email"],
        },
    }
    (interop_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    summary = {
        "substations_rows": len(substations),
        "telemetry_rows": len(telemetry),
        "dispatch_orders_rows": 0,
        "harbor04_initial_mwh": 12.0,
        "seed_ms": elapsed_ms,
    }
    (REPORTS_DIR / "01_seed.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
