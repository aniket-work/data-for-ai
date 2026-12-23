"""FastAPI REST & Streaming NDJSON comparison endpoints for Meridian Telemetry & Freight Systems."""
from __future__ import annotations

import json
from typing import Iterator
from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from dataset import ensure_dataset

router = APIRouter(prefix="/api", tags=["rest-comparison"])
_FULL_TABLE: pa.Table | None = None


def get_full_table() -> pa.Table:
    global _FULL_TABLE
    if _FULL_TABLE is None:
        paths = ensure_dataset()
        _FULL_TABLE = pq.read_table(paths["combined"]).combine_chunks()
    return _FULL_TABLE


def _slice_table(rows: int, columns: list[str] | None = None, sla_breach_only: bool = False) -> pa.Table:
    tbl = get_full_table()
    if rows < tbl.num_rows:
        tbl = tbl.slice(0, rows)
    if sla_breach_only:
        tbl = tbl.filter(pc.equal(tbl["sla_breach"], pa.scalar(1, type=pa.int8())))
    if columns:
        valid = [c for c in columns if c in tbl.column_names]
        if valid:
            tbl = tbl.select(valid)
    return tbl


@router.get("/rest/telemetry")
def get_telemetry_json(
    rows: int = Query(50000, ge=1, le=500000),
    columns: str | None = Query(None),
    sla_breach_only: bool = Query(False),
) -> Response:
    cols = [c.strip() for c in columns.split(",")] if columns else None
    tbl = _slice_table(rows, cols, sla_breach_only)
    records = tbl.to_pylist()
    payload = json.dumps({"dataset": "shipment_telemetry", "row_count": len(records), "rows": records}).encode("utf-8")
    return Response(content=payload, media_type="application/json")


@router.get("/ndjson/telemetry")
def get_telemetry_ndjson(
    rows: int = Query(50000, ge=1, le=500000),
    columns: str | None = Query(None),
    sla_breach_only: bool = Query(False),
) -> StreamingResponse:
    cols = [c.strip() for c in columns.split(",")] if columns else None
    tbl = _slice_table(rows, cols, sla_breach_only)

    def _stream() -> Iterator[bytes]:
        for batch in tbl.to_batches(max_chunksize=10_000):
            recs = batch.to_pylist()
            chunk = "\n".join(json.dumps(r) for r in recs) + "\n"
            yield chunk.encode("utf-8")

    return StreamingResponse(_stream(), media_type="application/x-ndjson")
