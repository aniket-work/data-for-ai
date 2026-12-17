"""Walk the real Iceberg metadata tree on disk:
catalog -> metadata.json -> manifest list (.avro) -> manifests (.avro, with column min/max) -> Parquet data files.

    python inspect_tree.py            # current snapshot (main)
    python inspect_tree.py S3         # any snapshot key S1..S4
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import os
import struct
import sys

import fastavro
import requests

import lake

STAT_COLS = {"ship_date", "region", "logger_temp_p95_c", "leg_id"}


def local(path: str) -> str:
    return path.replace("file://", "").replace("file:", "")


def short(path: str) -> str:
    p = local(path)
    return p.split(f"/{lake.NAMESPACE}/")[-1] if f"/{lake.NAMESPACE}/" in p else p


def decode(typ: str, b: bytes):
    if b is None:
        return None
    if typ == "double":
        return round(struct.unpack("<d", b)[0], 2)
    if typ == "long":
        return struct.unpack("<q", b)[0]
    if typ == "date":
        return str(dt.date(1970, 1, 1) + dt.timedelta(days=struct.unpack("<i", b)[0]))
    if typ == "string":
        return b.decode("utf-8", "replace")
    return b.hex()


def tree(key: str = "S4") -> dict:
    # Layer 0: the catalog only stores a pointer to the current metadata.json
    r = requests.get(f"{lake.REST_URI}/v1/namespaces/{lake.NAMESPACE}/tables/shipment_legs", timeout=10).json()
    meta_loc = r["metadata-location"]
    tbl = lake.catalog().load_table(lake.TABLE)
    ids = lake.snapshot_ids(tbl)
    sid = ids[key]

    # Layer 1: metadata.json (read the raw file from disk)
    with open(local(meta_loc)) as f:
        md = json.load(f)
    fields = {f["id"]: f for s in md["schemas"] for f in s["fields"]}
    snap = next(s for s in md["snapshots"] if s["snapshot-id"] == sid)
    meta_dir = os.path.dirname(local(meta_loc))
    layer1 = {
        "path": short(meta_loc), "format_version": md["format-version"], "table_uuid": md["table-uuid"][:8] + "...",
        "current_snapshot_id": md["current-snapshot-id"], "schemas": len(md["schemas"]),
        "current_schema_id": md["current-schema-id"],
        "partition_spec": [f"{p['transform']}({fields[p['source-id']]['name']})" for p in md["partition-specs"][0]["fields"]],
        "snapshots": [{"id": s["snapshot-id"], "parent": s.get("parent-snapshot-id"), "op": s["summary"]["operation"],
                       "added_files": int(s["summary"].get("added-data-files", 0)),
                       "added_rows": int(s["summary"].get("added-records", 0)),
                       "total_rows": int(s["summary"].get("total-records", 0)), "schema_id": s.get("schema-id"),
                       "manifest_list": short(s["manifest-list"])} for s in md["snapshots"]],
        "refs": {k: v["snapshot-id"] for k, v in md.get("refs", {}).items()},
        "snapshot_log": [{"ts": e["timestamp-ms"], "id": e["snapshot-id"]} for e in md.get("snapshot-log", [])],
        "metadata_versions_on_disk": len(glob.glob(os.path.join(meta_dir, "*.metadata.json"))),
    }

    # Layer 2: manifest list for the chosen snapshot (Avro)
    with open(local(snap["manifest-list"]), "rb") as f:
        ml = list(fastavro.reader(f))
    layer2 = {"path": short(snap["manifest-list"]), "snapshot_id": sid, "entries": []}
    # Layer 3 + 4: each manifest and the data files it tracks
    manifests = []
    for m in ml:
        parts = []
        for i, p in enumerate(m.get("partitions") or []):
            lo, hi = p.get("lower_bound"), p.get("upper_bound")
            typ = "int" if i == 0 else "string"
            if typ == "int":
                f = lambda b: (lambda n: f"{1970 + n // 12}-{n % 12 + 1:02d}")(struct.unpack("<i", b)[0]) if b else None
            else:
                f = lambda b: b.decode() if b else None
            parts.append({"field": ["ship_month", "region"][i], "lower": f(lo), "upper": f(hi)})
        layer2["entries"].append({"manifest": short(m["manifest_path"]), "added_snapshot_id": m["added_snapshot_id"],
                                  "added_files": m.get("added_files_count", m.get("added_data_files_count")),
                                  "existing_files": m.get("existing_files_count", m.get("existing_data_files_count")),
                                  "partition_summary": parts})
        with open(local(m["manifest_path"]), "rb") as f:
            entries = list(fastavro.reader(f))
        files = []
        for e in entries:
            d = e["data_file"]
            lows = {x["key"]: x["value"] for x in (d.get("lower_bounds") or [])}
            highs = {x["key"]: x["value"] for x in (d.get("upper_bounds") or [])}
            stats = {}
            for fid, fl in fields.items():
                if fl["name"] in STAT_COLS and fid in lows:
                    stats[fl["name"]] = [decode(fl["type"], lows[fid]), decode(fl["type"], highs.get(fid))]
            pv = d.get("partition") or {}
            files.append({"file": short(d["file_path"]), "status": {0: "EXISTING", 1: "ADDED", 2: "DELETED"}[e["status"]],
                          "rows": d["record_count"], "bytes": d["file_size_in_bytes"],
                          "partition": {"ship_month": (lambda n: f"{1970 + n // 12}-{n % 12 + 1:02d}")(pv.get("ship_month")) if pv.get("ship_month") is not None else None,
                                        "region": pv.get("region")},
                          "min_max": stats,
                          "exists_on_disk": os.path.exists(local(d["file_path"]))})
        files.sort(key=lambda x: (x["partition"]["ship_month"] or "", x["partition"]["region"] or ""))
        manifests.append({"path": short(m["manifest_path"]), "files": files})

    data_root = os.path.join(os.path.dirname(meta_dir), "data")
    on_disk = glob.glob(os.path.join(data_root, "**", "*.parquet"), recursive=True)
    return {"catalog": {"type": "Iceberg REST catalog (SQLite-backed)", "table": lake.TABLE,
                        "metadata_location": short(meta_loc)},
            "metadata_json": layer1, "manifest_list": layer2, "manifests": manifests,
            "parquet_files_on_disk": len(on_disk), "snapshot_key": key, "snapshot_id": sid}


if __name__ == "__main__":
    k = sys.argv[1] if len(sys.argv) > 1 else "S4"
    t = tree(k)
    print("CATALOG        ", t["catalog"]["table"], "->", t["catalog"]["metadata_location"])
    m = t["metadata_json"]
    print("METADATA.JSON  ", m["path"], f"format v{m['format_version']}", "current", m["current_snapshot_id"],
          "schemas", m["schemas"], "spec", m["partition_spec"], "versions on disk", m["metadata_versions_on_disk"])
    for s in m["snapshots"]:
        print("   snapshot", s["id"], s["op"], "+files", s["added_files"], "+rows", s["added_rows"], "total", s["total_rows"], "schema", s["schema_id"])
    print("   refs", m["refs"])
    print("MANIFEST LIST  ", t["manifest_list"]["path"], "for", k, t["snapshot_id"])
    for e, man in zip(t["manifest_list"]["entries"], t["manifests"]):
        print("   MANIFEST", e["manifest"], "added", e["added_files"], "existing", e["existing_files"], e["partition_summary"])
        for f in man["files"]:
            print("      PARQUET", f["file"][-60:], f["partition"], f["rows"], "rows", "p95 min/max", f["min_max"].get("logger_temp_p95_c"))
    print("parquet files on disk:", t["parquet_files_on_disk"])
