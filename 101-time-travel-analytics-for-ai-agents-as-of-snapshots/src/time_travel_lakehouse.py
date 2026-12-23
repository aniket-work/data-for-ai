"""
Vespera Maritime Logistics — Immutable Snapshot Lakehouse & Time-Travel SQL Engine
100% local CPU implementation using DuckDB + immutable Parquet snapshots + JSON manifest log.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

TRADE_LANES = [
    ("Trans-Pacific", 0.30, 4800.0),
    ("Asia-Europe", 0.26, 4200.0),
    ("Trans-Atlantic", 0.18, 3600.0),
    ("Intra-Asia", 0.16, 2100.0),
    ("Latin-America", 0.10, 2900.0),
]

CURRENCIES = ["USD", "EUR", "GBP", "JPY"]
TIERS = ["Enterprise", "Mid-Market", "Strategic", "Spot"]

SNAPSHOT_EVENTS = [
    (1, "2026-01-31T23:59:00Z", "2026-01-31", "January Close — Initial 30,000 shipments"),
    (2, "2026-02-28T23:59:00Z", "2026-02-28", "February Close + 420 late Jan demurrage credits"),
    (3, "2026-03-31T23:59:00Z", "2026-03-31", "Q1 Board Close (Official Q1 Reported Numbers)"),
    (4, "2026-04-15T18:00:00Z", "2026-04-15", "Retroactive Q1 FX restatement on 2,850 EUR/JPY rows + Apr batch 1"),
    (5, "2026-04-30T23:59:00Z", "2026-04-30", "Late Q1 customs refunds on 1,150 rows + Apr batch 2"),
    (6, "2026-05-31T23:59:00Z", "2026-05-31", "May Close + carrier fuel surcharge backfill on 900 Q1 rows"),
    (7, "2026-06-30T23:59:00Z", "2026-06-30", "Q2 Board Close + 1,600 Q1/Q2 customer rebate true-ups"),
    (8, "2026-07-31T23:59:00Z", "2026-07-31", "July Close — 120,000 rows clean baseline"),
    (9, "2026-08-14T09:15:00Z", "2026-08-14", "INCIDENT: Bad FX ETL push corrupts 4,100 rows (+45% Asia-Europe)"),
    (10, "2026-08-14T11:20:00Z", "2026-08-14", "ROLLBACK: Zero-copy manifest pointer restored to v8"),
    (11, "2026-09-30T23:59:00Z", "2026-09-30", "Q3 Board Close — Fixed FX job + 2,100 late Q2 credit memos"),
    (12, "2026-10-31T23:59:00Z", "2026-10-31", "Latest State — Q3 port-fee reclassification on 1,950 rows"),
]


def _make_batch(rng: np.random.Generator, start_id: int, count: int, month_start: str, days_in_month: int) -> dict[str, np.ndarray]:
    ids = np.arange(start_id, start_id + count, dtype=np.int64)
    lane_probs = [x[1] for x in TRADE_LANES]
    lane_idx = rng.choice(len(TRADE_LANES), size=count, p=lane_probs)
    lanes = np.array([TRADE_LANES[i][0] for i in lane_idx], dtype=object)
    base_rev = np.array([TRADE_LANES[i][2] for i in lane_idx], dtype=np.float64)

    currencies = rng.choice(CURRENCIES, size=count, p=[0.48, 0.24, 0.12, 0.16])
    tiers = rng.choice(TIERS, size=count, p=[0.35, 0.30, 0.20, 0.15])
    customer_ids = rng.integers(1001, 1401, size=count, dtype=np.int64)

    # Generate event_date strings YYYY-MM-DD
    day_offsets = rng.integers(1, days_in_month + 1, size=count)
    event_dates = np.array([f"{month_start}-{d:02d}" for d in day_offsets], dtype=object)

    containers = rng.integers(1, 9, size=count, dtype=np.int64)
    gross_rev = np.round(base_rev * containers * rng.uniform(0.75, 1.35, size=count), 2)
    discount = np.round(gross_rev * rng.uniform(0.02, 0.12, size=count), 2)
    net_rev = np.round(gross_rev - discount, 2)
    cost = np.round(net_rev * rng.uniform(0.62, 0.80, size=count), 2)
    margin = np.round(net_rev - cost, 2)
    status = np.full(count, "SETTLED", dtype=object)

    return {
        "shipment_id": ids,
        "event_date": event_dates,
        "trade_lane": lanes,
        "currency": currencies,
        "customer_tier": tiers,
        "customer_id": customer_ids,
        "containers": containers,
        "gross_revenue_usd": gross_rev,
        "net_revenue_usd": net_rev,
        "margin_usd": margin,
        "status": status,
    }


def _concat_dicts(a: dict[str, np.ndarray], b: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    return {k: np.concatenate([a[k], b[k]]) for k in a}


def _write_snapshot(data: dict[str, np.ndarray], path: Path) -> tuple[int, float, float, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table({
        "shipment_id": pa.array(data["shipment_id"], type=pa.int64()),
        "event_date": pa.array(data["event_date"], type=pa.string()),
        "trade_lane": pa.array(data["trade_lane"], type=pa.string()),
        "currency": pa.array(data["currency"], type=pa.string()),
        "customer_tier": pa.array(data["customer_tier"], type=pa.string()),
        "customer_id": pa.array(data["customer_id"], type=pa.int64()),
        "containers": pa.array(data["containers"], type=pa.int64()),
        "gross_revenue_usd": pa.array(data["gross_revenue_usd"], type=pa.float64()),
        "net_revenue_usd": pa.array(data["net_revenue_usd"], type=pa.float64()),
        "margin_usd": pa.array(data["margin_usd"], type=pa.float64()),
        "status": pa.array(data["status"], type=pa.string()),
    })
    pq.write_table(table, path, compression="zstd")
    total_rev = float(np.round(np.sum(data["net_revenue_usd"]), 2))
    total_margin = float(np.round(np.sum(data["margin_usd"]), 2))
    # Deterministic row-level checksum over shipment_id + net_revenue_usd + margin_usd
    h = hashlib.sha256()
    h.update(data["shipment_id"].tobytes())
    h.update(data["net_revenue_usd"].tobytes())
    h.update(data["margin_usd"].tobytes())
    return len(data["shipment_id"]), total_rev, total_margin, h.hexdigest()[:16]


def build_lakehouse(root_dir: str | Path, seed: int = 101) -> dict[str, Any]:
    root = Path(root_dir)
    snap_dir = root / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    manifest_entries: list[dict[str, Any]] = []
    saved_v8_data: dict[str, np.ndarray] | None = None
    saved_v8_path: str = ""
    saved_v8_meta: tuple[int, float, float, str] = (0, 0.0, 0.0, "")

    # v1: Jan (30,000 rows)
    data = _make_batch(rng, 1, 30_000, "2026-01", 31)
    next_id = 30_001

    def record(ver: int, custom_path: Path | None = None, zero_copy_of: int | None = None, note_extra: dict | None = None):
        ev = SNAPSHOT_EVENTS[ver - 1]
        if custom_path is not None and zero_copy_of is not None:
            rel_path = str(custom_path.relative_to(root))
            rows, rev, margin, csum = saved_v8_meta
        else:
            p = snap_dir / f"v{ver:03d}" / "part.parquet"
            rows, rev, margin, csum = _write_snapshot(data, p)
            rel_path = str(p.relative_to(root))
        entry = {
            "version": ver,
            "snapshot_id": f"snap-{ver:03d}-{csum[:8]}",
            "committed_at": ev[1],
            "as_of_date": ev[2],
            "description": ev[3],
            "parquet_relpath": rel_path,
            "row_count": rows,
            "total_net_revenue_usd": rev,
            "total_margin_usd": margin,
            "checksum": csum,
            "zero_copy_rollback_of": zero_copy_of,
        }
        if note_extra:
            entry.update(note_extra)
        manifest_entries.append(entry)

    record(1)

    # v2: Feb (+20,000 = 50,000) + 420 late Jan demurrage credits
    data = _concat_dicts(data, _make_batch(rng, next_id, 20_000, "2026-02", 28))
    next_id += 20_000
    jan_mask = np.where(np.char.startswith(data["event_date"].astype(str), "2026-01"))[0]
    idx = rng.choice(jan_mask, size=420, replace=False)
    delta = np.round(data["net_revenue_usd"][idx] * rng.uniform(0.06, 0.14, size=420), 2)
    data["net_revenue_usd"][idx] = np.round(data["net_revenue_usd"][idx] - delta, 2)
    data["margin_usd"][idx] = np.round(data["margin_usd"][idx] - delta, 2)
    data["status"][idx] = "CREDIT_ADJUSTED"
    record(2)

    # v3: Q1 Board Close (+20,000 = 70,000)
    data = _concat_dicts(data, _make_batch(rng, next_id, 20_000, "2026-03", 31))
    next_id += 20_000
    record(3, note_extra={"milestone": "Q1_BOARD_CLOSE"})

    # v4: Retroactive Q1 FX restatement on 2,850 EUR/JPY rows + 10,000 Apr rows (80,000)
    q1_fx_mask = np.where(
        (data["event_date"] <= "2026-03-31")
        & np.isin(data["currency"], ["EUR", "JPY"])
    )[0]
    idx = rng.choice(q1_fx_mask, size=2850, replace=False)
    fx_factor = rng.uniform(0.91, 0.96, size=2850)
    old_rev = data["net_revenue_usd"][idx].copy()
    new_rev = np.round(old_rev * fx_factor, 2)
    data["net_revenue_usd"][idx] = new_rev
    data["margin_usd"][idx] = np.round(data["margin_usd"][idx] - (old_rev - new_rev), 2)
    data["status"][idx] = "FX_RESTATED"
    data = _concat_dicts(data, _make_batch(rng, next_id, 10_000, "2026-04", 15))
    next_id += 10_000
    record(4)

    # v5: Late Q1 customs refunds on 1,150 rows + 10,000 Apr rows (90,000)
    q1_mask = np.where(data["event_date"] <= "2026-03-31")[0]
    idx = rng.choice(q1_mask, size=1150, replace=False)
    refund = np.round(data["net_revenue_usd"][idx] * rng.uniform(0.10, 0.25, size=1150), 2)
    data["net_revenue_usd"][idx] = np.round(data["net_revenue_usd"][idx] - refund, 2)
    data["margin_usd"][idx] = np.round(data["margin_usd"][idx] - refund, 2)
    data["status"][idx] = "REFUNDED"
    apr2 = _make_batch(rng, next_id, 10_000, "2026-04", 30)
    data = _concat_dicts(data, apr2)
    next_id += 10_000
    record(5)

    # v6: May (+10,000 = 100,000) + fuel surcharge backfill on 900 Feb/Mar rows
    feb_mar = np.where((data["event_date"] >= "2026-02-01") & (data["event_date"] <= "2026-03-31"))[0]
    idx = rng.choice(feb_mar, size=900, replace=False)
    surcharge = np.round(data["net_revenue_usd"][idx] * rng.uniform(0.05, 0.11, size=900), 2)
    data["net_revenue_usd"][idx] = np.round(data["net_revenue_usd"][idx] + surcharge, 2)
    data["margin_usd"][idx] = np.round(data["margin_usd"][idx] + surcharge * 0.65, 2)
    data["status"][idx] = "BACKFILL_SURCHARGE"
    data = _concat_dicts(data, _make_batch(rng, next_id, 10_000, "2026-05", 31))
    next_id += 10_000
    record(6)

    # v7: Q2 Board Close (+10,000 = 110,000) + 1,600 Q1/Q2 customer rebate true-ups
    q12 = np.where(data["event_date"] <= "2026-05-31")[0]
    idx = rng.choice(q12, size=1600, replace=False)
    rebate = np.round(data["net_revenue_usd"][idx] * rng.uniform(0.04, 0.09, size=1600), 2)
    data["net_revenue_usd"][idx] = np.round(data["net_revenue_usd"][idx] - rebate, 2)
    data["margin_usd"][idx] = np.round(data["margin_usd"][idx] - rebate, 2)
    data["status"][idx] = "REBATE_TRUEUP"
    data = _concat_dicts(data, _make_batch(rng, next_id, 10_000, "2026-06", 30))
    next_id += 10_000
    record(7, note_extra={"milestone": "Q2_BOARD_CLOSE"})

    # v8: July Close (+10,000 = 120,000) — clean baseline before bad ETL
    data = _concat_dicts(data, _make_batch(rng, next_id, 10_000, "2026-07", 31))
    next_id += 10_000
    record(8)
    saved_v8_data = {k: v.copy() for k, v in data.items()}
    v8_entry = manifest_entries[-1]
    saved_v8_path = v8_entry["parquet_relpath"]
    saved_v8_meta = (
        v8_entry["row_count"],
        v8_entry["total_net_revenue_usd"],
        v8_entry["total_margin_usd"],
        v8_entry["checksum"],
    )

    # v9: BAD ETL PUSH — corrupts 3,420 Asia-Europe rows (+45% net_revenue_usd) & 680 Trans-Pacific rows (margin zeroed)
    ae_idx = np.where(data["trade_lane"] == "Asia-Europe")[0]
    bad_ae = rng.choice(ae_idx, size=3420, replace=False)
    data["net_revenue_usd"][bad_ae] = np.round(data["net_revenue_usd"][bad_ae] * 1.45, 2)
    data["status"][bad_ae] = "ETL_FX_BUG"

    tp_idx = np.where(data["trade_lane"] == "Trans-Pacific")[0]
    bad_tp = rng.choice(tp_idx, size=680, replace=False)
    data["margin_usd"][bad_tp] = 0.0
    data["status"][bad_tp] = "ETL_MARGIN_BUG"
    record(9, note_extra={"milestone": "BAD_ETL_INCIDENT", "corrupted_rows": 4100})

    # v10: ZERO-COPY ROLLBACK to v8 (manifest points to v008/part.parquet)
    data = {k: v.copy() for k, v in saved_v8_data.items()}
    record(10, custom_path=root / saved_v8_path, zero_copy_of=8, note_extra={"milestone": "ZERO_COPY_ROLLBACK"})

    # v11: Q3 Board Close — 2,100 late Q2 credit memos
    q2_mask = np.where((data["event_date"] >= "2026-04-01") & (data["event_date"] <= "2026-06-30"))[0]
    idx = rng.choice(q2_mask, size=2100, replace=False)
    credit = np.round(data["net_revenue_usd"][idx] * rng.uniform(0.07, 0.16, size=2100), 2)
    data["net_revenue_usd"][idx] = np.round(data["net_revenue_usd"][idx] - credit, 2)
    data["margin_usd"][idx] = np.round(data["margin_usd"][idx] - credit, 2)
    data["status"][idx] = "Q2_CREDIT_MEMO"
    record(11, note_extra={"milestone": "Q3_BOARD_CLOSE"})

    # v12: Latest State — 1,950 Q3 port-fee restatements
    q3_mask = np.where((data["event_date"] >= "2026-07-01") & (data["event_date"] <= "2026-07-31"))[0]
    idx = rng.choice(q3_mask, size=1950, replace=False)
    fee = np.round(data["net_revenue_usd"][idx] * rng.uniform(0.05, 0.12, size=1950), 2)
    data["net_revenue_usd"][idx] = np.round(data["net_revenue_usd"][idx] - fee, 2)
    data["margin_usd"][idx] = np.round(data["margin_usd"][idx] - fee, 2)
    data["status"][idx] = "PORT_FEE_RESTATED"
    record(12, note_extra={"milestone": "LATEST_STATE"})

    # Also write mutable_latest.parquet (simulates a standard mutable overwrite warehouse table)
    _write_snapshot(data, root / "mutable_latest.parquet")

    manifest = {
        "company": "Vespera Maritime Logistics",
        "table": "freight_revenue_ledger",
        "format": "immutable-parquet-manifest-v1",
        "latest_version": 12,
        "snapshots": manifest_entries,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


class PinnedAgentSession:
    """Pins an immutable snapshot version for the entire multi-step agent investigation."""

    def __init__(self, lakehouse: "TimeTravelLakehouse", version: int):
        self.lakehouse = lakehouse
        self.version = version
        self.snapshot = lakehouse.get_snapshot(version)
        self.parquet_path = str(lakehouse.root / self.snapshot["parquet_relpath"])

    def query(self, sql: str) -> tuple[list[dict[str, Any]], float]:
        t0 = time.perf_counter()
        con = duckdb.connect(":memory:")
        try:
            con.execute(f"CREATE VIEW freight_revenue_ledger AS SELECT * FROM read_parquet('{self.parquet_path}')")
            cur = con.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        finally:
            con.close()
        return rows, (time.perf_counter() - t0) * 1000.0


class TimeTravelLakehouse:
    """DuckDB-backed Time-Travel SQL Engine over immutable Parquet snapshots."""

    def __init__(self, root_dir: str | Path):
        self.root = Path(root_dir)
        self.manifest_path = self.root / "manifest.json"
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.by_version = {s["version"]: s for s in self.manifest["snapshots"]}
        self.mutable_path = str(self.root / "mutable_latest.parquet")

    def list_snapshots(self) -> list[dict[str, Any]]:
        return self.manifest["snapshots"]

    def get_snapshot(self, version: int) -> dict[str, Any]:
        if version not in self.by_version:
            raise ValueError(f"Unknown snapshot version: {version}")
        return self.by_version[version]

    def resolve_timestamp(self, iso_ts: str) -> dict[str, Any]:
        eligible = [s for s in self.manifest["snapshots"] if s["committed_at"] <= iso_ts]
        if not eligible:
            raise ValueError(f"No snapshot exists at or before {iso_ts}")
        return eligible[-1]

    def pin_session(self, version: int) -> PinnedAgentSession:
        return PinnedAgentSession(self, version)

    def query_as_of_version(self, sql: str, version: int) -> tuple[list[dict[str, Any]], float]:
        return self.pin_session(version).query(sql)

    def query_as_of_timestamp(self, sql: str, iso_ts: str) -> tuple[dict[str, Any], list[dict[str, Any]], float]:
        snap = self.resolve_timestamp(iso_ts)
        rows, ms = self.query_as_of_version(sql, snap["version"])
        return snap, rows, ms

    def query_mutable(self, sql: str) -> tuple[list[dict[str, Any]], float]:
        t0 = time.perf_counter()
        con = duckdb.connect(":memory:")
        try:
            con.execute(f"CREATE VIEW freight_revenue_ledger AS SELECT * FROM read_parquet('{self.mutable_path}')")
            cur = con.execute(sql)
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        finally:
            con.close()
        return rows, (time.perf_counter() - t0) * 1000.0

    def diff_snapshots(self, v_from: int, v_to: int, sample_limit: int = 12) -> dict[str, Any]:
        p_from = str(self.root / self.get_snapshot(v_from)["parquet_relpath"])
        p_to = str(self.root / self.get_snapshot(v_to)["parquet_relpath"])
        t0 = time.perf_counter()
        con = duckdb.connect(":memory:")
        try:
            con.execute(f"CREATE VIEW a AS SELECT * FROM read_parquet('{p_from}')")
            con.execute(f"CREATE VIEW b AS SELECT * FROM read_parquet('{p_to}')")
            summary = con.execute("""
                WITH joined AS (
                    SELECT
                        COALESCE(a.shipment_id, b.shipment_id) AS shipment_id,
                        COALESCE(b.trade_lane, a.trade_lane) AS trade_lane,
                        a.net_revenue_usd AS rev_a,
                        b.net_revenue_usd AS rev_b,
                        a.margin_usd AS mar_a,
                        b.margin_usd AS mar_b,
                        a.status AS status_a,
                        b.status AS status_b,
                        CASE
                            WHEN a.shipment_id IS NULL THEN 'INSERTED'
                            WHEN b.shipment_id IS NULL THEN 'DELETED'
                            WHEN a.net_revenue_usd <> b.net_revenue_usd
                              OR a.margin_usd <> b.margin_usd
                              OR a.status <> b.status THEN 'MODIFIED'
                            ELSE 'UNCHANGED'
                        END AS change_type
                    FROM a FULL OUTER JOIN b ON a.shipment_id = b.shipment_id
                )
                SELECT
                    change_type,
                    COUNT(*) AS row_count,
                    ROUND(SUM(COALESCE(rev_b, 0) - COALESCE(rev_a, 0)), 2) AS net_rev_delta_usd,
                    ROUND(SUM(COALESCE(mar_b, 0) - COALESCE(mar_a, 0)), 2) AS margin_delta_usd
                FROM joined
                WHERE change_type <> 'UNCHANGED'
                GROUP BY change_type
                ORDER BY change_type
            """).fetchall()

            by_lane = con.execute("""
                SELECT
                    COALESCE(b.trade_lane, a.trade_lane) AS trade_lane,
                    COUNT(*) AS changed_rows,
                    ROUND(SUM(COALESCE(b.net_revenue_usd, 0) - COALESCE(a.net_revenue_usd, 0)), 2) AS net_rev_delta_usd,
                    ROUND(SUM(COALESCE(b.margin_usd, 0) - COALESCE(a.margin_usd, 0)), 2) AS margin_delta_usd
                FROM a FULL OUTER JOIN b ON a.shipment_id = b.shipment_id
                WHERE a.shipment_id IS NULL OR b.shipment_id IS NULL
                   OR a.net_revenue_usd <> b.net_revenue_usd
                   OR a.margin_usd <> b.margin_usd
                   OR a.status <> b.status
                GROUP BY 1
                ORDER BY ABS(net_rev_delta_usd) DESC, changed_rows DESC
            """).fetchall()

            samples = con.execute(f"""
                SELECT
                    COALESCE(a.shipment_id, b.shipment_id) AS shipment_id,
                    COALESCE(b.event_date, a.event_date) AS event_date,
                    COALESCE(b.trade_lane, a.trade_lane) AS trade_lane,
                    a.net_revenue_usd AS rev_before,
                    b.net_revenue_usd AS rev_after,
                    ROUND(COALESCE(b.net_revenue_usd, 0) - COALESCE(a.net_revenue_usd, 0), 2) AS rev_delta,
                    a.margin_usd AS margin_before,
                    b.margin_usd AS margin_after,
                    b.status AS status_after
                FROM a FULL OUTER JOIN b ON a.shipment_id = b.shipment_id
                WHERE a.shipment_id IS NULL OR b.shipment_id IS NULL
                   OR a.net_revenue_usd <> b.net_revenue_usd
                   OR a.margin_usd <> b.margin_usd
                   OR a.status <> b.status
                ORDER BY ABS(COALESCE(b.net_revenue_usd, 0) - COALESCE(a.net_revenue_usd, 0)) DESC
                LIMIT {sample_limit}
            """).fetchall()
        finally:
            con.close()
        ms = (time.perf_counter() - t0) * 1000.0
        return {
            "v_from": v_from,
            "v_to": v_to,
            "latency_ms": round(ms, 2),
            "summary": [
                {"change_type": r[0], "row_count": int(r[1]), "net_rev_delta_usd": float(r[2]), "margin_delta_usd": float(r[3])}
                for r in summary
            ],
            "by_lane": [
                {"trade_lane": r[0], "changed_rows": int(r[1]), "net_rev_delta_usd": float(r[2]), "margin_delta_usd": float(r[3])}
                for r in by_lane
            ],
            "samples": [
                {
                    "shipment_id": int(r[0]),
                    "event_date": r[1],
                    "trade_lane": r[2],
                    "rev_before": float(r[3]) if r[3] is not None else None,
                    "rev_after": float(r[4]) if r[4] is not None else None,
                    "rev_delta": float(r[5]),
                    "margin_before": float(r[6]) if r[6] is not None else None,
                    "margin_after": float(r[7]) if r[7] is not None else None,
                    "status_after": r[8],
                }
                for r in samples
            ],
        }


if __name__ == "__main__":
    out_dir = Path(__file__).resolve().parent.parent / "data" / "lakehouse"
    m = build_lakehouse(out_dir)
    print(f"Built Vespera Maritime Logistics lakehouse: {len(m['snapshots'])} snapshots")
    for s in m["snapshots"]:
        print(
            f"  v{s['version']:02d} ({s['as_of_date']}) | rows={s['row_count']:>7,} | "
            f"net_rev=${s['total_net_revenue_usd']:>14,.2f} | {s['description']}"
        )
