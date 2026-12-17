"""Build the Pellbrook Cold Chain Iceberg table, snapshot by snapshot, and train the model on Snapshot 1.

S1  append Jul-Sep 2026 legs (clean)                        -> tag s1_train_baseline, train excursion-v1
S2  schema evolution: add humidity_pct (no file rewrite),
    append October legs (clean)                             -> tag s2_schema_evolved
S3  November batch lands; one carrier's loggers report
    Fahrenheit after a firmware update                      -> tag s3_bad_batch
    reproduce: retrain from the S1 tag while S3 is live (same data hash, same scores)
S4  roll main back to S2 (S3 stays on disk for forensics)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import sys
import uuid

import numpy as np
import pyarrow as pa
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.transforms import IdentityTransform, MonthTransform
from pyiceberg.types import BooleanType, DateType, DoubleType, LongType, NestedField, StringType, TimestamptzType

import lake

CARRIERS = {  # carrier -> regions it serves
    "Kestrel Reefer Lines": ["Ontario", "Quebec"],
    "Northwind Haulage": ["Ontario", "Prairies", "Atlantic"],
    "Bluefin Logistics": ["Quebec", "Atlantic"],
    "Tamarack Freight": ["Prairies", "Ontario"],
}
PRODUCTS = ["Vaccine", "Insulin", "Biologic"]
BAD_FIRMWARE_FROM = dt.date(2026, 11, 3)


def gen_month(rng, year, month, start_leg, n, with_humidity, corrupt=False):
    days = (dt.date(year + (month == 12), month % 12 + 1, 1) - dt.date(year, month, 1)).days
    season = {7: 29.0, 8: 28.0, 9: 23.0, 10: 15.0, 11: 8.0}[month]
    rows = {k: [] for k in ["leg_id", "ship_date", "region", "carrier", "product_class", "logger_firmware",
                            "transit_hours", "ambient_max_c", "door_open_events", "reefer_age_years",
                            "logger_temp_p95_c", "lot_rejected"]}
    if with_humidity:
        rows["humidity_pct"] = []
    carriers = list(CARRIERS)
    for i in range(n):
        carrier = carriers[rng.choice(4, p=[0.3, 0.3, 0.2, 0.2])]
        region = CARRIERS[carrier][rng.integers(len(CARRIERS[carrier]))]
        day = dt.date(year, month, int(rng.integers(1, days + 1)))
        transit = float(np.clip(rng.gamma(4.0, 8.0), 4, 120))
        ambient = float(season + rng.normal(0, 4.5))
        doors = int(rng.poisson(2.0))
        age = float(rng.uniform(1, 12))
        true_p95 = 4.6 + 0.07 * max(ambient - 18, 0) + 0.28 * doors + 0.09 * age + 0.012 * transit + rng.normal(0, 0.7)
        z = 1.35 * (true_p95 - 6.6) + 0.025 * (transit - 32) + 0.25 * (doors - 2) + rng.normal(0, 0.55)
        rejected = bool(z > 0.9)
        firmware = "4.1"
        logger = true_p95 + rng.normal(0, 0.08)
        if corrupt and carrier == "Kestrel Reefer Lines" and day >= BAD_FIRMWARE_FROM:
            firmware = "4.2"
            logger = logger * 9 / 5 + 32  # the new firmware reports Fahrenheit in a Celsius column
        rows["leg_id"].append(start_leg + i)
        rows["ship_date"].append(day)
        rows["region"].append(region)
        rows["carrier"].append(carrier)
        rows["product_class"].append(PRODUCTS[rng.integers(3)])
        rows["logger_firmware"].append(firmware)
        rows["transit_hours"].append(round(transit, 2))
        rows["ambient_max_c"].append(round(ambient, 2))
        rows["door_open_events"].append(doors)
        rows["reefer_age_years"].append(round(age, 2))
        rows["logger_temp_p95_c"].append(round(float(logger), 2))
        rows["lot_rejected"].append(rejected)
        if with_humidity:
            rows["humidity_pct"].append(round(float(np.clip(rng.normal(62, 9), 30, 95)), 1))
    return rows


def to_arrow(rows, with_humidity):
    fields = [("leg_id", pa.int64()), ("ship_date", pa.date32()), ("region", pa.string()), ("carrier", pa.string()),
              ("product_class", pa.string()), ("logger_firmware", pa.string()), ("transit_hours", pa.float64()),
              ("ambient_max_c", pa.float64()), ("door_open_events", pa.int64()), ("reefer_age_years", pa.float64()),
              ("logger_temp_p95_c", pa.float64()), ("lot_rejected", pa.bool_())]
    if with_humidity:
        fields.append(("humidity_pct", pa.float64()))
    sch = pa.schema(fields)
    return pa.table({n: rows[n] for n, _ in fields}, schema=sch)


def concat(parts):
    out = {k: [] for k in parts[0]}
    for p in parts:
        for k in out:
            out[k] += p[k]
    return out


def main():
    rng = np.random.default_rng(55)
    cat = lake.catalog()
    try:
        cat.create_namespace(lake.NAMESPACE)
    except Exception:
        pass
    for t in (lake.TABLE, lake.RUNS_TABLE):
        try:
            cat.purge_table(t)
        except Exception:
            try:
                cat.drop_table(t)
            except Exception:
                pass
    for t in ("shipment_legs", "model_runs"):
        shutil.rmtree(f"/lakehouse/warehouse/{lake.NAMESPACE}/{t}", ignore_errors=True)
    os.makedirs(lake.RUNS_DIR, exist_ok=True)

    schema = Schema(
        NestedField(1, "leg_id", LongType(), required=False),
        NestedField(2, "ship_date", DateType(), required=False),
        NestedField(3, "region", StringType(), required=False),
        NestedField(4, "carrier", StringType(), required=False),
        NestedField(5, "product_class", StringType(), required=False),
        NestedField(6, "logger_firmware", StringType(), required=False),
        NestedField(7, "transit_hours", DoubleType(), required=False),
        NestedField(8, "ambient_max_c", DoubleType(), required=False),
        NestedField(9, "door_open_events", LongType(), required=False),
        NestedField(10, "reefer_age_years", DoubleType(), required=False),
        NestedField(11, "logger_temp_p95_c", DoubleType(), required=False),
        NestedField(12, "lot_rejected", BooleanType(), required=False),
    )
    spec = PartitionSpec(
        PartitionField(source_id=2, field_id=1000, transform=MonthTransform(), name="ship_month"),
        PartitionField(source_id=3, field_id=1001, transform=IdentityTransform(), name="region"),
    )
    tbl = cat.create_table(lake.TABLE, schema=schema, partition_spec=spec,
                           properties={"comment": "Pellbrook Cold Chain shipment legs (synthetic)"})
    log = {}

    # ---- S1: clean baseline (Jul-Sep) ----
    leg = 1
    parts = []
    for m, n in [(7, 1480), (8, 1520), (9, 1500)]:
        parts.append(gen_month(rng, 2026, m, leg, n, False))
        leg += n
    tbl.append(to_arrow(concat(parts), False), snapshot_properties={"pellbrook.batch": "2026-07..09 baseline"})
    tbl = cat.load_table(lake.TABLE)
    s1 = tbl.current_snapshot().snapshot_id
    tbl.manage_snapshots().create_tag(s1, lake.TAGS["S1"]).commit()
    tbl = cat.load_table(lake.TABLE)

    # train excursion-v1 on S1 by snapshot id
    t1 = lake.read_snapshot(tbl, s1)
    model = lake.train(t1)
    lake.save_model(model, os.path.join(lake.RUNS_DIR, "excursion-v1.pkl"))
    _, hold1 = lake.split(t1)
    m1 = lake.metrics(model, hold1)
    run1 = {"run_id": "run-001", "model_name": "excursion-v1", "purpose": "initial training",
            "source_table": lake.TABLE, "source_snapshot_id": s1, "source_tag": lake.TAGS["S1"],
            "schema_id": tbl.snapshot_by_id(s1).schema_id, "train_rows": int(lake.split(t1)[0].num_rows),
            "data_sha256": lake.data_sha256(t1), **{k: m1[k] for k in ("accuracy", "precision", "recall", "f1")}}
    log["S1"] = {"snapshot_id": s1, "rows": t1.num_rows, "holdout": m1}

    # ---- S2: schema evolution + October ----
    with tbl.update_schema() as u:
        u.add_column("humidity_pct", DoubleType(), doc="Reefer humidity sensor, added Oct 2026")
    tbl = cat.load_table(lake.TABLE)
    oct_rows = gen_month(rng, 2026, 10, leg, 1540, True)
    leg += 1540
    tbl.append(to_arrow(oct_rows, True), snapshot_properties={"pellbrook.batch": "2026-10 clean + humidity"})
    tbl = cat.load_table(lake.TABLE)
    s2 = tbl.current_snapshot().snapshot_id
    tbl.manage_snapshots().create_tag(s2, lake.TAGS["S2"]).commit()
    tbl = cat.load_table(lake.TABLE)

    # ---- S3: bad upstream batch (November) ----
    nov_rows = gen_month(rng, 2026, 11, leg, 1510, True, corrupt=True)
    leg += 1510
    tbl.append(to_arrow(nov_rows, True), snapshot_properties={"pellbrook.batch": "2026-11 logger firmware 4.2"})
    tbl = cat.load_table(lake.TABLE)
    s3 = tbl.current_snapshot().snapshot_id
    tbl.manage_snapshots().create_tag(s3, lake.TAGS["S3"]).commit()
    tbl = cat.load_table(lake.TABLE)

    # reproduce the S1 training run while S3 is the live snapshot
    t1b = lake.read_snapshot(tbl, tbl.metadata.refs[lake.TAGS["S1"]].snapshot_id)
    model_b = lake.train(t1b)
    m1b = lake.metrics(model_b, lake.split(t1b)[1])
    same_pred = bool((model.predict(lake.xy(t1b)[0]) == model_b.predict(lake.xy(t1b)[0])).all())
    run2 = dict(run1, run_id="run-002", purpose="reproduce while s3_bad_batch is live",
                data_sha256=lake.data_sha256(t1b), **{k: m1b[k] for k in ("accuracy", "precision", "recall", "f1")})
    log["reproduce"] = {"live_snapshot": s3, "same_sha256": run2["data_sha256"] == run1["data_sha256"],
                        "same_metrics": m1b == m1, "same_predictions": same_pred}

    # naive nightly retrain on the live (corrupted) table, scored on the clean S2 holdout
    t3 = lake.read_snapshot(tbl, s3)
    model_bad = lake.train(t3)
    hold2 = lake.split(lake.read_snapshot(tbl, s2))[1]
    log["nightly_retrain_on_s3"] = {"clean_holdout_s2": lake.metrics(model_bad, hold2),
                                    "v1_on_same_holdout": lake.metrics(model, hold2)}

    # ---- S4: roll back main to S2 ----
    tbl.manage_snapshots().rollback_to_snapshot(s2).commit()
    tbl = cat.load_table(lake.TABLE)
    log["S4"] = {"current_snapshot_id": tbl.metadata.current_snapshot_id, "equals_s2": tbl.metadata.current_snapshot_id == s2}

    # ---- model lineage as its own Iceberg table ----
    now = dt.datetime.now(dt.timezone.utc)
    runs = [run1, run2]
    rt = pa.table({
        "run_id": [r["run_id"] for r in runs], "model_name": [r["model_name"] for r in runs],
        "purpose": [r["purpose"] for r in runs], "logged_at": [now for _ in runs],
        "source_table": [r["source_table"] for r in runs], "source_snapshot_id": [r["source_snapshot_id"] for r in runs],
        "source_tag": [r["source_tag"] for r in runs], "schema_id": [int(r["schema_id"]) for r in runs],
        "train_rows": [r["train_rows"] for r in runs], "data_sha256": [r["data_sha256"] for r in runs],
        "accuracy": [r["accuracy"] for r in runs], "precision": [r["precision"] for r in runs],
        "recall": [r["recall"] for r in runs], "f1": [r["f1"] for r in runs],
    }, schema=pa.schema([("run_id", pa.string()), ("model_name", pa.string()), ("purpose", pa.string()),
                         ("logged_at", pa.timestamp("us", tz="UTC")), ("source_table", pa.string()),
                         ("source_snapshot_id", pa.int64()), ("source_tag", pa.string()), ("schema_id", pa.int64()),
                         ("train_rows", pa.int64()), ("data_sha256", pa.string()), ("accuracy", pa.float64()),
                         ("precision", pa.float64()), ("recall", pa.float64()), ("f1", pa.float64())]))
    runs_tbl = cat.create_table(lake.RUNS_TABLE, schema=rt.schema)
    runs_tbl.append(rt)

    with open(os.path.join(lake.RUNS_DIR, "build_log.json"), "w") as f:
        json.dump(log, f, indent=2, default=str)
    print(json.dumps(log, indent=2, default=str))


if __name__ == "__main__":
    main()
