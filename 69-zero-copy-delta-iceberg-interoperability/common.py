"""Shared paths, deterministic Tidecrest Maritime dataset generator, and storage helpers."""
from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Dict, List

import pyarrow as pa

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LAKEHOUSE_DIR = DATA_DIR / "lakehouse"
ICEBERG_META_DIR = DATA_DIR / "iceberg_meta"
CATALOG_DB = DATA_DIR / "iceberg_catalog.db"
RESULTS_JSON = ROOT / "results.json"

SHIPMENTS_DELTA = LAKEHOUSE_DIR / "shipments"
CORRIDOR_MV_DELTA = LAKEHOUSE_DIR / "corridor_sla_mv"

CORRIDORS = [
    ("Trans-Pacific", ["Shanghai", "Busan", "Shenzhen"], ["Los Angeles", "Seattle", "Long Beach"], 310.0),
    ("Trans-Atlantic", ["Rotterdam", "Antwerp", "Hamburg"], ["New York", "Savannah", "Halifax"], 215.0),
    ("Suez-Europe", ["Singapore", "Colombo", "Jebel Ali"], ["Rotterdam", "Felixstowe", "Valencia"], 360.0),
    ("Intra-Asia", ["Singapore", "Busan", "Yokohama"], ["Shanghai", "Ho Chi Minh", "Kaohsiung"], 96.0),
]

CARGO_CLASSES = [
    ("Cold-Chain Pharma", 4850.0, 4.0, 8.0, 0.032),
    ("Perishable Produce", 3200.0, 2.0, 6.0, 0.055),
    ("Industrial Machinery", 4100.0, 18.0, 24.0, 0.004),
    ("Consumer Electronics", 3650.0, 15.0, 22.0, 0.008),
]

SHIPMENTS_ARROW_SCHEMA = pa.schema([
    pa.field("shipment_id", pa.int64()),
    pa.field("corridor", pa.string()),
    pa.field("origin_port", pa.string()),
    pa.field("dest_port", pa.string()),
    pa.field("cargo_class", pa.string()),
    pa.field("teu_count", pa.int64()),
    pa.field("freight_revenue_usd", pa.float64()),
    pa.field("demurrage_fee_usd", pa.float64()),
    pa.field("reefer_temp_c", pa.float64()),
    pa.field("temp_breach", pa.bool_()),
    pa.field("transit_hours", pa.float64()),
    pa.field("cleared_customs", pa.bool_()),
    pa.field("event_date", pa.string()),
])

MV_ARROW_SCHEMA = pa.schema([
    pa.field("corridor", pa.string()),
    pa.field("cargo_class", pa.string()),
    pa.field("shipment_count", pa.int64()),
    pa.field("total_teus", pa.int64()),
    pa.field("total_freight_revenue_usd", pa.float64()),
    pa.field("total_demurrage_usd", pa.float64()),
    pa.field("temp_breach_count", pa.int64()),
    pa.field("avg_transit_hours", pa.float64()),
])


def generate_shipments_batch(
    start_id: int,
    n_rows: int,
    seed: int,
    corridor_index: int | None = None,
    dates: List[str] | None = None,
) -> pa.Table:
    """Generate deterministic maritime container shipments."""
    rng = random.Random(seed)
    if dates is None:
        dates = [f"2026-11-{d:02d}" for d in range(1, 31)]

    shipment_ids: List[int] = []
    corridors: List[str] = []
    origins: List[str] = []
    dests: List[str] = []
    cargos: List[str] = []
    teus: List[int] = []
    revenues: List[float] = []
    demurrages: List[float] = []
    temps: List[float] = []
    breaches: List[bool] = []
    transits: List[float] = []
    cleared: List[bool] = []
    event_dates: List[str] = []

    for i in range(n_rows):
        cid = corridor_index if corridor_index is not None else (i % len(CORRIDORS))
        cname, orig_list, dest_list, base_hrs = CORRIDORS[cid]
        cargo_name, base_rate, t_low, t_high, breach_prob = CARGO_CLASSES[rng.randrange(len(CARGO_CLASSES))]

        teu = rng.choice([1, 2, 2, 4, 4, 6])
        rev = round(base_rate * teu * rng.uniform(0.88, 1.18), 2)
        delayed = rng.random() < 0.14
        dem = round(rng.uniform(220.0, 1450.0) * teu, 2) if delayed else 0.0
        is_breach = rng.random() < breach_prob
        if is_breach:
            temp = round(t_high + rng.uniform(2.5, 6.5), 1)
        else:
            temp = round(rng.uniform(t_low, t_high), 1)
        hrs = round(base_hrs * rng.uniform(0.88, 1.22) + (36.0 if delayed else 0.0), 1)

        shipment_ids.append(start_id + i)
        corridors.append(cname)
        origins.append(rng.choice(orig_list))
        dests.append(rng.choice(dest_list))
        cargos.append(cargo_name)
        teus.append(teu)
        revenues.append(rev)
        demurrages.append(dem)
        temps.append(temp)
        breaches.append(is_breach)
        transits.append(hrs)
        cleared.append(not delayed or rng.random() < 0.72)
        event_dates.append(rng.choice(dates))

    return pa.table(
        {
            "shipment_id": pa.array(shipment_ids, type=pa.int64()),
            "corridor": pa.array(corridors, type=pa.string()),
            "origin_port": pa.array(origins, type=pa.string()),
            "dest_port": pa.array(dests, type=pa.string()),
            "cargo_class": pa.array(cargos, type=pa.string()),
            "teu_count": pa.array(teus, type=pa.int64()),
            "freight_revenue_usd": pa.array(revenues, type=pa.float64()),
            "demurrage_fee_usd": pa.array(demurrages, type=pa.float64()),
            "reefer_temp_c": pa.array(temps, type=pa.float64()),
            "temp_breach": pa.array(breaches, type=pa.bool_()),
            "transit_hours": pa.array(transits, type=pa.float64()),
            "cleared_customs": pa.array(cleared, type=pa.bool_()),
            "event_date": pa.array(event_dates, type=pa.string()),
        },
        schema=SHIPMENTS_ARROW_SCHEMA,
    )


def dir_size_bytes(path: Path, suffix: str | None = None) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        if p.is_file():
            if suffix is None or p.name.endswith(suffix):
                total += p.stat().st_size
    return total


def file_inode_map(paths: List[str]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for raw in paths:
        clean = raw.replace("file://", "")
        st = os.stat(clean)
        out[os.path.abspath(clean)] = st.st_ino
    return out
