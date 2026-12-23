"""Apache Arrow Flight gRPC Server for Meridian Telemetry & Freight Systems (port 8816)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.flight as flight
import pyarrow.parquet as pq

from dataset import HUBS, ensure_dataset

DEFAULT_FLIGHT_HOST = "127.0.0.1"
DEFAULT_FLIGHT_PORT = 8816
BATCH_SIZE = 65_536


class MeridianFlightServer(flight.FlightServerBase):
    """High-throughput Arrow Flight gRPC server supporting partitioned endpoints & pushdown."""

    def __init__(self, location: str, data_dir: Path | None = None):
        super().__init__(location)
        self.location_uri = location
        paths = ensure_dataset() if data_dir is None else ensure_dataset(data_dir)
        self.full_table: pa.Table = pq.read_table(paths["combined"]).combine_chunks()
        self.hub_tables: dict[str, pa.Table] = {
            hub: pq.read_table(paths[hub]).combine_chunks() for hub in HUBS
        }

    def _apply_pushdown(
        self,
        table: pa.Table,
        columns: list[str] | None = None,
        sla_breach_only: bool = False,
        rows: int | None = None,
    ) -> pa.Table:
        t = table
        if rows is not None and rows < t.num_rows:
            t = t.slice(0, rows)
        if sla_breach_only:
            mask = pc.equal(t["sla_breach"], pa.scalar(1, type=pa.int8()))
            t = t.filter(mask)
        if columns:
            valid = [c for c in columns if c in t.column_names]
            if valid:
                t = t.select(valid)
        return t

    def list_flights(self, context, criteria):
        desc = flight.FlightDescriptor.for_path("shipment_telemetry")
        ticket = flight.Ticket(json.dumps({"dataset": "shipment_telemetry", "rows": self.full_table.num_rows}).encode())
        ep = flight.FlightEndpoint(ticket, [self.location_uri])
        yield flight.FlightInfo(self.full_table.schema, desc, [ep], self.full_table.num_rows, self.full_table.nbytes)

    def get_flight_info(self, context, descriptor: flight.FlightDescriptor) -> flight.FlightInfo:
        if descriptor.command:
            spec = json.loads(descriptor.command.decode("utf-8"))
        else:
            spec = {"dataset": "shipment_telemetry", "rows": self.full_table.num_rows, "partitions": 1}

        partitions = int(spec.get("partitions", 1))
        columns = spec.get("columns")
        sla_breach_only = bool(spec.get("sla_breach_only", False))
        rows = spec.get("rows")

        schema = self.full_table.schema
        if columns:
            schema = pa.schema([schema.field(c) for c in columns if c in schema.names])

        endpoints: list[flight.FlightEndpoint] = []
        total_rows = 0
        total_bytes = 0

        if partitions > 1:
            hubs = spec.get("hubs") or HUBS
            per_hub_rows = (int(rows) // len(hubs)) if rows else None
            for hub in hubs:
                sub = self._apply_pushdown(self.hub_tables[hub], columns=columns, sla_breach_only=sla_breach_only, rows=per_hub_rows)
                total_rows += sub.num_rows
                total_bytes += sub.nbytes
                ticket_payload = {
                    "hub": hub,
                    "columns": columns,
                    "sla_breach_only": sla_breach_only,
                    "rows": per_hub_rows,
                }
                endpoints.append(
                    flight.FlightEndpoint(
                        flight.Ticket(json.dumps(ticket_payload).encode("utf-8")),
                        [self.location_uri],
                    )
                )
        else:
            sub = self._apply_pushdown(self.full_table, columns=columns, sla_breach_only=sla_breach_only, rows=int(rows) if rows else None)
            total_rows = sub.num_rows
            total_bytes = sub.nbytes
            ticket_payload = {
                "hub": None,
                "columns": columns,
                "sla_breach_only": sla_breach_only,
                "rows": int(rows) if rows else None,
            }
            endpoints.append(
                flight.FlightEndpoint(
                    flight.Ticket(json.dumps(ticket_payload).encode("utf-8")),
                    [self.location_uri],
                )
            )

        return flight.FlightInfo(schema, descriptor, endpoints, total_rows, total_bytes)

    def do_get(self, context, ticket: flight.Ticket) -> flight.FlightDataStream:
        spec = json.loads(ticket.ticket.decode("utf-8"))
        hub = spec.get("hub")
        base = self.hub_tables[hub] if hub else self.full_table
        result = self._apply_pushdown(
            base,
            columns=spec.get("columns"),
            sla_breach_only=bool(spec.get("sla_breach_only", False)),
            rows=spec.get("rows"),
        )
        batches = result.to_batches(max_chunksize=BATCH_SIZE)
        if not batches:
            batches = [pa.RecordBatch.from_pydict({f.name: [] for f in result.schema}, schema=result.schema)]
        return flight.RecordBatchStream(pa.Table.from_batches(batches, schema=result.schema))


def run_server(host: str = DEFAULT_FLIGHT_HOST, port: int = DEFAULT_FLIGHT_PORT) -> None:
    location = f"grpc://{host}:{port}"
    server = MeridianFlightServer(location)
    print(f"Meridian Arrow Flight gRPC Server listening on {location} ({server.full_table.num_rows:,} rows)", flush=True)
    server.serve()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=DEFAULT_FLIGHT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_FLIGHT_PORT)
    args = parser.parse_args()
    run_server(args.host, args.port)
