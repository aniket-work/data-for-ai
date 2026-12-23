"""Deterministic 500,000-row analytical dataset generator for Meridian Telemetry & Freight Systems."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HUBS = ["NA-EAST", "NA-WEST", "EU-CENTRAL", "APAC-SOUTH"]
CARRIERS = ["PRIME", "STANDARD", "EXPRESS", "COLD_CHAIN"]
CARGOS = ["PHARMA", "BIOLOGICS", "PRODUCE", "ELECTRONICS", "INDUSTRIAL"]
STATUSES = ["OK", "WARN", "ALERT"]

TOTAL_ROWS = 500_000
ROWS_PER_HUB = TOTAL_ROWS // len(HUBS)


def generate_hub_table(hub_idx: int, hub_code: str, n_rows: int = ROWS_PER_HUB, seed: int = 106) -> pa.Table:
    rng = np.random.default_rng(seed + hub_idx * 97)
    base_id = hub_idx * n_rows + 1
    event_id = np.arange(base_id, base_id + n_rows, dtype=np.int64)
    shipment_nums = rng.integers(100000, 999999, size=n_rows)
    shipment_id = pa.array([f"MRD-{x}" for x in shipment_nums], type=pa.string())
    hub_arr = pa.array([hub_code] * n_rows, type=pa.string())

    carrier_idx = rng.choice(len(CARRIERS), size=n_rows, p=[0.28, 0.34, 0.18, 0.20])
    cargo_idx = rng.choice(len(CARGOS), size=n_rows, p=[0.22, 0.14, 0.24, 0.22, 0.18])
    carrier_tier = pa.array(np.array(CARRIERS)[carrier_idx], type=pa.string())
    cargo_class = pa.array(np.array(CARGOS)[cargo_idx], type=pa.string())

    # Cold-chain pharma/biologics run near 4 C; others ambient 18 C
    is_cold = (cargo_idx <= 1) | (carrier_idx == 3)
    temp_base = np.where(is_cold, 4.2, 18.5)
    temp_c = np.round(temp_base + rng.normal(0.0, 2.4, size=n_rows), 2)
    humidity_pct = np.round(np.clip(rng.normal(54.0, 11.5, size=n_rows), 15.0, 98.0), 1)

    hub_delay_bias = [6.0, 9.0, 4.5, 11.5][hub_idx]
    transit_delay_min = np.clip(rng.gamma(shape=2.1, scale=hub_delay_bias, size=n_rows).astype(np.int32), 0, 480)
    freight_cost_usd = np.round(rng.uniform(420.0, 9800.0, size=n_rows), 2)

    # SLA breach if delay > 45 min or cold cargo temp > 8.5 C (~11-15% of rows)
    sla_breach = ((transit_delay_min > 45) | (is_cold & (temp_c > 8.5))).astype(np.int8)
    event_day = rng.integers(1, 91, size=n_rows, dtype=np.int32)

    status_idx = np.where(sla_breach == 1, 2, np.where(transit_delay_min > 25, 1, 0))
    sensor_status = pa.array(np.array(STATUSES)[status_idx], type=pa.string())

    return pa.table(
        {
            "event_id": pa.array(event_id, type=pa.int64()),
            "shipment_id": shipment_id,
            "hub_code": hub_arr,
            "carrier_tier": carrier_tier,
            "cargo_class": cargo_class,
            "temp_c": pa.array(temp_c, type=pa.float64()),
            "humidity_pct": pa.array(humidity_pct, type=pa.float64()),
            "transit_delay_min": pa.array(transit_delay_min, type=pa.int32()),
            "freight_cost_usd": pa.array(freight_cost_usd, type=pa.float64()),
            "sla_breach": pa.array(sla_breach, type=pa.int8()),
            "event_day": pa.array(event_day, type=pa.int32()),
            "sensor_status": sensor_status,
        }
    )


def ensure_dataset(data_dir: Path = DATA_DIR) -> dict[str, Path]:
    data_dir.mkdir(parents=True, exist_ok=True)
    part_dir = data_dir / "partitions"
    part_dir.mkdir(parents=True, exist_ok=True)
    combined_path = data_dir / "shipment_telemetry.parquet"

    part_paths = {hub: part_dir / f"hub_{hub}.parquet" for hub in HUBS}
    if combined_path.exists() and all(p.exists() for p in part_paths.values()):
        return {"combined": combined_path, **part_paths}

    tables = []
    for idx, hub in enumerate(HUBS):
        tbl = generate_hub_table(idx, hub)
        pq.write_table(tbl, part_paths[hub], compression="snappy")
        tables.append(tbl)

    full = pa.concat_tables(tables)
    pq.write_table(full, combined_path, compression="snappy")
    return {"combined": combined_path, **part_paths}


if __name__ == "__main__":
    paths = ensure_dataset()
    full = pq.read_table(paths["combined"])
    print(f"Dataset ready: {full.num_rows:,} rows x {full.num_columns} cols ({paths['combined'].stat().st_size / 1e6:.2f} MB Parquet)")
