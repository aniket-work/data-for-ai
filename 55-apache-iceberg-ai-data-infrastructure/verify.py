"""Deterministic, independent verification for Lesson 55.

It re-derives every number the console shows from the raw files on disk (metadata.json, Avro manifests,
Parquet), from PyIceberg, from DuckDB and from Trino, and checks that they agree.
    python verify.py
"""
from __future__ import annotations

import glob
import json
import os
import struct
import sys

import fastavro
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

import lake

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def local(p):
    return p.replace("file://", "").replace("file:", "")


def manifest_files(md, sid):
    snap = next(s for s in md["snapshots"] if s["snapshot-id"] == sid)
    out = []
    with open(local(snap["manifest-list"]), "rb") as f:
        for m in fastavro.reader(f):
            with open(local(m["manifest_path"]), "rb") as g:
                for e in fastavro.reader(g):
                    if e["status"] != 2:
                        out.append(e["data_file"])
    return out


def raw_rows(files, schema_names):
    """Read Parquet files directly with pyarrow (no Iceberg library), add missing columns as null."""
    tabs = []
    for d in files:
        t = pq.read_table(local(d["file_path"]))
        for n in schema_names:
            if n not in t.column_names:
                t = t.append_column(n, pa.nulls(t.num_rows, pa.float64()))
        tabs.append(t.select(schema_names))
    return pa.concat_tables(tabs, promote_options="permissive").sort_by([("leg_id", "ascending")])


def main():
    cat = lake.catalog()
    tbl = cat.load_table(lake.TABLE)
    with open(local(tbl.metadata_location)) as f:
        md = json.load(f)
    ids = lake.snapshot_ids(tbl)
    gold = {"snapshot_ids": {k: str(v) for k, v in ids.items()}}

    # ---------- catalog, tags and snapshot chain ----------
    check("catalog lists table", (lake.NAMESPACE, "shipment_legs") in cat.list_tables(lake.NAMESPACE))
    check("three tags exist", all(t in md["refs"] for t in lake.TAGS.values()), ", ".join(lake.TAGS.values()))
    check("three snapshots in metadata.json", len(md["snapshots"]) == 3)
    by = {s["snapshot-id"]: s for s in md["snapshots"]}
    check("S2 parent is S1", by[ids["S2"]].get("parent-snapshot-id") == ids["S1"])
    check("S3 parent is S2", by[ids["S3"]].get("parent-snapshot-id") == ids["S2"])
    check("rollback: main (S4) points at S2", md["current-snapshot-id"] == ids["S2"] == ids["S4"])
    check("S3 still in snapshot history after rollback", ids["S3"] in by)
    check("snapshot log records the rollback", md["snapshot-log"][-1]["snapshot-id"] == ids["S2"] and
          [e["snapshot-id"] for e in md["snapshot-log"]][-2] == ids["S3"])
    check("format version 2", md["format-version"] == 2)

    # ---------- schema evolution ----------
    sch = {s["schema-id"]: [f["name"] for f in s["fields"]] for s in md["schemas"]}
    check("schema 0 has 12 columns", len(sch[0]) == 12)
    check("schema 1 adds humidity_pct only", sch[1] == sch[0] + ["humidity_pct"])
    check("S1 uses schema 0, S2/S3 use schema 1", by[ids["S1"]]["schema-id"] == 0 and by[ids["S2"]]["schema-id"] == 1
          and by[ids["S3"]]["schema-id"] == 1)

    # ---------- files per snapshot ----------
    files = {k: manifest_files(md, ids[k]) for k in ("S1", "S2", "S3")}
    files["S4"] = files["S2"]
    counts = {k: len(v) for k, v in files.items()}
    gold["data_files"] = counts
    check("data files per snapshot 12/16/20/16", [counts[k] for k in ("S1", "S2", "S3", "S4")] == [12, 16, 20, 16], str(counts))
    p1 = {d["file_path"] for d in files["S1"]}
    p2 = {d["file_path"] for d in files["S2"]}
    p3 = {d["file_path"] for d in files["S3"]}
    check("S1 files reused unchanged by S2 and S3", p1 <= p2 <= p3)
    sizes_ok = all(os.path.getsize(local(d["file_path"])) == d["file_size_in_bytes"] for d in files["S3"])
    check("every manifest file size matches the Parquet file on disk", sizes_ok)
    old_cols = {tuple(pq.read_schema(local(p)).names) for p in p1}
    check("S1 Parquet files were not rewritten (no humidity_pct inside)", all("humidity_pct" not in c for c in old_cols))
    on_disk = glob.glob("/lakehouse/warehouse/cold_chain/shipment_legs/data/**/*.parquet", recursive=True)
    check("zero copy: exactly 20 Parquet files on disk for the table", len(on_disk) == 20, str(len(on_disk)))
    gold["parquet_files_on_disk"] = len(on_disk)
    gold["parquet_bytes_on_disk"] = sum(os.path.getsize(p) for p in on_disk)

    # ---------- row counts: raw Parquet vs PyIceberg vs snapshot summary ----------
    raw = {}
    for k in ("S1", "S2", "S3", "S4"):
        names = sch[by[ids[k]]["schema-id"]]
        raw[k] = raw_rows(files[k], names)
        pyi = lake.read_snapshot(tbl, ids[k])
        summ = int(by[ids[k]]["summary"]["total-records"])
        check(f"{k} rows: raw Parquet == PyIceberg == summary", raw[k].num_rows == pyi.num_rows == summ, str(summ))
        check(f"{k} raw Parquet content == PyIceberg content", lake.data_sha256(raw[k].cast(pyi.schema)) == lake.data_sha256(pyi))
    gold["rows"] = {k: raw[k].num_rows for k in raw}
    s2_all = lake.read_snapshot(tbl, ids["S2"])
    s2_old = s2_all.filter(pc.is_in(s2_all["leg_id"], value_set=raw["S1"]["leg_id"]))
    check("old rows read humidity_pct as null in S2", s2_old.num_rows == 4500 and s2_old["humidity_pct"].null_count == 4500)

    # ---------- bad batch ----------
    s3 = raw["S3"]
    bad = s3.filter(pc.greater(s3["logger_temp_p95_c"], 30.0))
    check("bad rows are exactly the firmware 4.2 rows", bad.num_rows == pc.sum(pc.equal(s3["logger_firmware"], "4.2")).as_py() > 0, str(bad.num_rows))
    check("bad rows come from one carrier", set(bad["carrier"].to_pylist()) == {"Kestrel Reefer Lines"})
    check("bad rows only in Ontario and Quebec", set(bad["region"].to_pylist()) == {"Ontario", "Quebec"})
    check("no impossible readings in S1, S2, S4", all(pc.sum(pc.greater(raw[k]["logger_temp_p95_c"], 30.0)).as_py() in (0, None) for k in ("S1", "S2", "S4")))
    gold["bad_rows"] = bad.num_rows
    gold["bad_avg_p95"] = lake.half_up(pc.mean(bad["logger_temp_p95_c"]).as_py(), 2)

    # ---------- metadata pruning, derived from manifest stats ----------
    fid = {f["name"]: f["id"] for s in md["schemas"] for f in s["fields"]}
    for k in ("S1", "S2", "S3", "S4"):
        hot_temp = 0
        hot_qs = 0
        for d in files[k]:
            ub = {x["key"]: x["value"] for x in d["upper_bounds"]}
            if struct.unpack("<d", ub[fid["logger_temp_p95_c"]])[0] > 30:
                hot_temp += 1
            month = d["partition"]["ship_month"]
            if d["partition"]["region"] == "Quebec" and month == (2026 - 1970) * 12 + 8:
                hot_qs += 1
        v = {p["query"]: p for p in [lake.prune(tbl, ids[k], q) for q in lake.PRUNE_QUERIES]}
        check(f"{k} pruning p95>30: manifest stats == PyIceberg plan", hot_temp == v["impossible_temps"]["files_scanned"],
              f"{hot_temp}/{counts[k]}")
        check(f"{k} pruning Quebec-September: 1 file", hot_qs == v["quebec_september"]["files_scanned"] == 1)
        gold.setdefault("pruning", {})[k] = {q: [v[q]["files_scanned"], v[q]["files_total"], v[q]["matching_rows"]] for q in v}

    # ---------- ML: retrain from scratch and compare with the logged runs ----------
    model = lake.train(raw["S1"].cast(lake.read_snapshot(tbl, ids["S1"]).schema))
    stored = lake.load_model(os.path.join(lake.RUNS_DIR, "excursion-v1.pkl"))
    X1, _ = lake.xy(raw["S1"])
    check("retrained model == stored excursion-v1 (identical predictions)", (model.predict(X1) == stored.predict(X1)).all())
    runs = cat.load_table(lake.RUNS_TABLE).scan().to_arrow().to_pylist()
    runs = sorted(runs, key=lambda r: r["run_id"])
    m1 = lake.metrics(model, lake.split(raw["S1"])[1])
    check("run-001 metrics reproduce", all(abs(runs[0][k] - m1[k]) < 1e-12 for k in ("accuracy", "precision", "recall", "f1")), str(m1["f1"]))
    check("run-001 and run-002 same data hash and metrics", runs[0]["data_sha256"] == runs[1]["data_sha256"] and
          all(runs[0][k] == runs[1][k] for k in ("accuracy", "f1")))
    check("lineage snapshot id == S1 tag", runs[0]["source_snapshot_id"] == ids["S1"] == runs[1]["source_snapshot_id"])
    check("S1 data hash today == logged hash", lake.data_sha256(lake.read_snapshot(tbl, ids["S1"])) == runs[0]["data_sha256"])
    evals = {}
    for k in ("S1", "S2", "S3", "S4"):
        t = raw[k]
        months = pc.strftime(t["ship_date"], format="%Y-%m")
        newest = max(months.to_pylist())
        evals[k] = {"holdout": lake.metrics(stored, lake.split(t)[1]),
                    "newest": {"month": newest, **lake.metrics(stored, t.filter(pc.equal(months, newest)))}}
        view = lake.snapshot_view(k, stored)
        check(f"{k} console eval == independent eval", view["eval_holdout"] == evals[k]["holdout"] and
              view["eval_newest_month"] == evals[k]["newest"])
    gold["eval"] = evals
    check("S3 tanks the newest-month F1 (< 0.6)", evals["S3"]["newest"]["f1"] < 0.6, str(evals["S3"]["newest"]["f1"]))
    check("S3 holdout F1 below S1 baseline", evals["S3"]["holdout"]["f1"] < evals["S1"]["holdout"]["f1"])
    check("S4 eval identical to S2", evals["S4"] == evals["S2"])

    # ---------- cross-engine parity ----------
    for k in ("S1", "S2", "S3", "S4"):
        r = lake.run_engines(ids[k])
        t = raw[k]
        ref = []
        for reg in sorted(set(t["region"].to_pylist())):
            s = t.filter(pc.equal(t["region"], reg))
            ref.append([reg, s.num_rows, int(pc.sum(pc.cast(s["lot_rejected"], pa.int64())).as_py()),
                        pc.mean(s["logger_temp_p95_c"]).as_py(), pc.sum(s["transit_hours"]).as_py()])
        ref = lake.canon(ref)
        check(f"{k} PyIceberg == DuckDB == Trino == raw Parquet", r["identical"] and r["engines"][0]["rows"] == ref,
              r["engines"][0]["sha256"])
        gold.setdefault("engines", {})[k] = {"rows": ref, "sha256": r["engines"][0]["sha256"],
                                             "ms": {e["engine"]: e["ms"] for e in r["engines"]}}
    tc = lake.trino_query(f"SELECT count(*) FROM lake.{lake.TABLE} FOR VERSION AS OF {ids['S3']}")[0][0]
    dc = lake.duck().sql(f"SELECT count(*) FROM lake.{lake.TABLE} AT (VERSION => {ids['S1']})").fetchall()[0][0]
    check("Trino time travel to S3 sees the bad batch rows", tc == raw["S3"].num_rows, str(tc))
    check("DuckDB time travel to S1 sees the baseline", dc == raw["S1"].num_rows, str(dc))
    cur = lake.trino_query(f"SELECT count(*) FROM lake.{lake.TABLE}")[0][0]
    check("Trino current read follows the rollback", cur == raw["S2"].num_rows, str(cur))

    os.makedirs(lake.RUNS_DIR, exist_ok=True)
    with open(os.path.join(lake.RUNS_DIR, "gold.json"), "w") as f:
        json.dump(gold, f, indent=2, default=str)
    n_ok = sum(1 for c in CHECKS if c[1])
    print(f"\n{n_ok}/{len(CHECKS)} checks passed")
    sys.exit(0 if n_ok == len(CHECKS) else 1)


if __name__ == "__main__":
    main()
