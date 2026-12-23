"""3-Experiment Local CPU Benchmark: JSON REST vs Streaming NDJSON vs Apache Arrow Flight.

Runs against a live Apache Arrow Flight gRPC server (port 8816) and FastAPI REST server (port 8608).
Latency is measured cleanly without tracemalloc overhead; peak client memory is measured in a separate pass.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import gc
import json
import socket
import threading
import time
import tracemalloc

import duckdb
import httpx
import pyarrow as pa
import pyarrow.flight as flight
import uvicorn
from fastapi import FastAPI

from dataset import DATA_DIR, HUBS, ensure_dataset
from flight_server import DEFAULT_FLIGHT_HOST, DEFAULT_FLIGHT_PORT, MeridianFlightServer
from rest_server import router as rest_router

RESULTS_PATH = DATA_DIR / "benchmark_results.json"
REST_HOST = "127.0.0.1"
REST_PORT = 8608
FLIGHT_URI = f"grpc://{DEFAULT_FLIGHT_HOST}:{DEFAULT_FLIGHT_PORT}"
REST_BASE = f"http://{REST_HOST}:{REST_PORT}"


def _port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def _ensure_servers():
    flight_srv = None
    uvicorn_srv = None

    if not _port_open(DEFAULT_FLIGHT_HOST, DEFAULT_FLIGHT_PORT):
        flight_srv = MeridianFlightServer(FLIGHT_URI)
        t = threading.Thread(target=flight_srv.serve, daemon=True)
        t.start()
        for _ in range(50):
            if _port_open(DEFAULT_FLIGHT_HOST, DEFAULT_FLIGHT_PORT):
                break
            time.sleep(0.05)

    if not _port_open(REST_HOST, REST_PORT):
        mini = FastAPI()
        mini.include_router(rest_router)
        cfg = uvicorn.Config(mini, host=REST_HOST, port=REST_PORT, log_level="error")
        uvicorn_srv = uvicorn.Server(cfg)
        t2 = threading.Thread(target=uvicorn_srv.run, daemon=True)
        t2.start()
        for _ in range(50):
            if _port_open(REST_HOST, REST_PORT):
                break
            time.sleep(0.05)

    return flight_srv, uvicorn_srv


def _measure_ipc_wire_bytes(table: pa.Table) -> int:
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        for batch in table.to_batches(max_chunksize=65_536):
            writer.write_batch(batch)
    return sink.getvalue().size


def _flight_fetch_single(client: flight.FlightClient, rows: int, columns=None, sla_breach_only=False) -> pa.Table:
    spec = {"dataset": "shipment_telemetry", "rows": rows, "partitions": 1, "columns": columns, "sla_breach_only": sla_breach_only}
    info = client.get_flight_info(flight.FlightDescriptor.for_command(json.dumps(spec).encode("utf-8")))
    reader = client.do_get(info.endpoints[0].ticket)
    return reader.read_all()


def _flight_fetch_parallel(
    clients: list[flight.FlightClient],
    rows: int,
    columns=None,
    sla_breach_only=False,
    partitions: int = 4,
) -> tuple[pa.Table, list[dict]]:
    spec = {"dataset": "shipment_telemetry", "rows": rows, "partitions": partitions, "columns": columns, "sla_breach_only": sla_breach_only}
    info = clients[0].get_flight_info(flight.FlightDescriptor.for_command(json.dumps(spec).encode("utf-8")))

    def _pull(idx_ep: tuple[int, flight.FlightEndpoint]) -> tuple[pa.Table, dict]:
        idx, ep = idx_ep
        c = clients[idx % len(clients)]
        t0 = time.perf_counter()
        tbl = c.do_get(ep.ticket).read_all()
        dt = (time.perf_counter() - t0) * 1000.0
        tk = json.loads(ep.ticket.ticket.decode("utf-8"))
        return tbl, {"hub": tk.get("hub"), "rows": tbl.num_rows, "latency_ms": round(dt, 2), "nbytes": tbl.nbytes}

    with ThreadPoolExecutor(max_workers=len(info.endpoints)) as pool:
        results = list(pool.map(_pull, enumerate(info.endpoints)))

    tables = [r[0] for r in results]
    endpoints_meta = [r[1] for r in results]
    return pa.concat_tables(tables), endpoints_meta


def _measure_peak_mem_json(http: httpx.Client, n: int) -> int:
    gc.collect()
    tracemalloc.start()
    resp = http.get(f"{REST_BASE}/api/rest/telemetry?rows={n}")
    parsed = resp.json()["rows"]
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del parsed, resp
    return peak


def _measure_peak_mem_ndjson(http: httpx.Client, n: int) -> int:
    gc.collect()
    tracemalloc.start()
    nd_rows = []
    with http.stream("GET", f"{REST_BASE}/api/ndjson/telemetry?rows={n}") as sresp:
        for line in sresp.iter_lines():
            if line:
                nd_rows.append(json.loads(line))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del nd_rows
    return peak


def _measure_peak_mem_flight(fclient: flight.FlightClient, n: int) -> int:
    gc.collect()
    tracemalloc.start()
    tbl = _flight_fetch_single(fclient, n)
    _, py_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    total = py_peak + tbl.nbytes
    del tbl
    return total


def run_exp1(http: httpx.Client, fclient: flight.FlightClient) -> list[dict]:
    """Exp 1: Transport & Serialization Tax across 50k, 250k, 500k rows."""
    sizes = [50_000, 250_000, 500_000]
    rows_out = []

    # Warmup
    _flight_fetch_single(fclient, 5_000)
    http.get(f"{REST_BASE}/api/rest/telemetry?rows=5000")

    for n in sizes:
        # 1) Classic JSON REST (clean timing, no tracemalloc)
        gc.collect()
        t0 = time.perf_counter()
        resp = http.get(f"{REST_BASE}/api/rest/telemetry?rows={n}")
        resp.raise_for_status()
        wire_json = len(resp.content)
        parsed = resp.json()["rows"]
        lat_json = (time.perf_counter() - t0) * 1000.0
        assert len(parsed) == n
        del parsed, resp

        # 2) Streaming NDJSON (clean timing, no tracemalloc)
        gc.collect()
        t0 = time.perf_counter()
        wire_ndjson = 0
        nd_rows = []
        with http.stream("GET", f"{REST_BASE}/api/ndjson/telemetry?rows={n}") as sresp:
            sresp.raise_for_status()
            for line in sresp.iter_lines():
                if line:
                    wire_ndjson += len(line.encode("utf-8")) + 1
                    nd_rows.append(json.loads(line))
        lat_ndjson = (time.perf_counter() - t0) * 1000.0
        assert len(nd_rows) == n
        del nd_rows

        # 3) Apache Arrow Flight gRPC DoGet (clean timing, no tracemalloc)
        gc.collect()
        t0 = time.perf_counter()
        tbl = _flight_fetch_single(fclient, n)
        lat_flight = (time.perf_counter() - t0) * 1000.0
        assert tbl.num_rows == n
        wire_flight = _measure_ipc_wire_bytes(tbl)
        del tbl

        # Separate peak memory measurement pass
        peak_json = _measure_peak_mem_json(http, n)
        peak_ndjson = _measure_peak_mem_ndjson(http, n)
        peak_flight = _measure_peak_mem_flight(fclient, n)

        rows_out.append({
            "rows": n,
            "json_rest": {
                "latency_ms": round(lat_json, 2),
                "wire_mb": round(wire_json / 1e6, 2),
                "peak_mem_mb": round(peak_json / 1e6, 2),
                "throughput_rps": round(n / (lat_json / 1000.0)),
            },
            "ndjson": {
                "latency_ms": round(lat_ndjson, 2),
                "wire_mb": round(wire_ndjson / 1e6, 2),
                "peak_mem_mb": round(peak_ndjson / 1e6, 2),
                "throughput_rps": round(n / (lat_ndjson / 1000.0)),
            },
            "arrow_flight": {
                "latency_ms": round(lat_flight, 2),
                "wire_mb": round(wire_flight / 1e6, 2),
                "peak_mem_mb": round(peak_flight / 1e6, 2),
                "throughput_rps": round(n / (lat_flight / 1000.0)),
            },
            "flight_vs_json_speedup": round(lat_json / max(lat_flight, 0.01), 1),
            "wire_reduction_pct": round((1.0 - wire_flight / wire_json) * 100.0, 1),
            "mem_reduction_pct": round((1.0 - peak_flight / max(peak_json, 1)) * 100.0, 1),
        })
    return rows_out


def run_exp2(http: httpx.Client, fclient: flight.FlightClient, fpool: list[flight.FlightClient]) -> dict:
    """Exp 2: Full JSON REST vs Single Arrow Flight vs 4-Partition Parallel Arrow Flight + Pushdown."""
    n = 500_000
    proj_cols = ["shipment_id", "hub_code", "cargo_class", "transit_delay_min", "freight_cost_usd", "sla_breach"]

    # Warmup pooled Flight clients
    _flight_fetch_parallel(fpool, rows=4_000, columns=proj_cols, sla_breach_only=True, partitions=4)

    # Mode A: Full JSON REST fetch + client-side Python filter & projection
    gc.collect()
    t0 = time.perf_counter()
    resp = http.get(f"{REST_BASE}/api/rest/telemetry?rows={n}")
    resp.raise_for_status()
    wire_a = len(resp.content)
    all_rows = resp.json()["rows"]
    filtered_a = [{k: r[k] for k in proj_cols} for r in all_rows if r["sla_breach"] == 1]
    lat_a = (time.perf_counter() - t0) * 1000.0
    breach_count_a = len(filtered_a)
    del all_rows, filtered_a, resp

    # Mode B: Single-stream full Arrow Flight (500k rows, 12 cols)
    gc.collect()
    t0 = time.perf_counter()
    tbl_b = _flight_fetch_single(fclient, n)
    lat_b = (time.perf_counter() - t0) * 1000.0
    wire_b = _measure_ipc_wire_bytes(tbl_b)
    del tbl_b

    # Mode C: 4-Partition Parallel Arrow Flight (GetFlightInfo) + Column Projection + Predicate Pushdown
    gc.collect()
    t0 = time.perf_counter()
    tbl_c, ep_meta = _flight_fetch_parallel(fpool, rows=n, columns=proj_cols, sla_breach_only=True, partitions=4)
    lat_c = (time.perf_counter() - t0) * 1000.0
    wire_c = _measure_ipc_wire_bytes(tbl_c)
    breach_count_c = tbl_c.num_rows
    assert breach_count_a == breach_count_c, f"Breach count mismatch: {breach_count_a} vs {breach_count_c}"

    return {
        "total_rows_scanned": n,
        "sla_breach_rows": breach_count_c,
        "projected_columns": proj_cols,
        "full_json_client_filter": {
            "latency_ms": round(lat_a, 2),
            "wire_mb": round(wire_a / 1e6, 2),
            "rows_transferred": n,
        },
        "single_flight_full": {
            "latency_ms": round(lat_b, 2),
            "wire_mb": round(wire_b / 1e6, 2),
            "rows_transferred": n,
        },
        "parallel_4part_flight_pushdown": {
            "latency_ms": round(lat_c, 2),
            "wire_mb": round(wire_c / 1e6, 2),
            "rows_transferred": breach_count_c,
            "partitions": ep_meta,
        },
        "speedup_vs_json": round(lat_a / max(lat_c, 0.01), 1),
        "speedup_vs_single_flight": round(lat_b / max(lat_c, 0.01), 1),
        "wire_reduction_vs_json_pct": round((1.0 - wire_c / wire_a) * 100.0, 1),
        "wire_reduction_vs_single_flight_pct": round((1.0 - wire_c / wire_b) * 100.0, 1),
    }


def run_exp3(http: httpx.Client, fclient: flight.FlightClient) -> dict:
    """Exp 3: Zero-Copy Arrow -> DuckDB Agent Analytical Queries vs JSON-Deserialized Python Dicts."""
    n = 500_000
    queries = [
        {
            "id": "Q1",
            "name": "Hub SLA Breach Rate & Cost Exposure",
            "sql": """
                SELECT hub_code,
                       COUNT(*) AS shipments,
                       SUM(sla_breach) AS breaches,
                       ROUND(100.0 * AVG(sla_breach), 2) AS breach_pct,
                       ROUND(SUM(CASE WHEN sla_breach = 1 THEN freight_cost_usd ELSE 0 END), 2) AS breach_cost_usd
                FROM telemetry
                GROUP BY hub_code
                ORDER BY breach_cost_usd DESC
            """,
        },
        {
            "id": "Q2",
            "name": "Cold-Chain Pharma/Biologics Temp Anomaly by Carrier",
            "sql": """
                SELECT carrier_tier,
                       COUNT(*) AS cold_shipments,
                       ROUND(AVG(temp_c), 2) AS avg_temp_c,
                       SUM(CASE WHEN temp_c > 8.5 THEN 1 ELSE 0 END) AS excursions
                FROM telemetry
                WHERE cargo_class IN ('PHARMA', 'BIOLOGICS')
                GROUP BY carrier_tier
                ORDER BY excursions DESC
            """,
        },
        {
            "id": "Q3",
            "name": "Top-5 Hub x Cargo Delay Hotspots (p95 Delay)",
            "sql": """
                SELECT hub_code, cargo_class,
                       COUNT(*) AS shipments,
                       ROUND(AVG(transit_delay_min), 2) AS avg_delay_min,
                       QUANTILE_CONT(transit_delay_min, 0.95) AS p95_delay_min
                FROM telemetry
                GROUP BY hub_code, cargo_class
                ORDER BY p95_delay_min DESC, avg_delay_min DESC
                LIMIT 5
            """,
        },
    ]

    # Path A: JSON REST -> Python dicts -> Materialize into Arrow/DuckDB
    gc.collect()
    t0 = time.perf_counter()
    resp = http.get(f"{REST_BASE}/api/rest/telemetry?rows={n}")
    resp.raise_for_status()
    py_rows = resp.json()["rows"]
    json_fetch_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    json_table = pa.Table.from_pylist(py_rows)
    con_json = duckdb.connect()
    con_json.register("telemetry", json_table)
    json_mat_ms = (time.perf_counter() - t1) * 1000.0

    # Path B: Apache Arrow Flight -> Zero-Copy DuckDB registration
    gc.collect()
    t2 = time.perf_counter()
    arrow_table = _flight_fetch_single(fclient, n)
    flight_fetch_ms = (time.perf_counter() - t2) * 1000.0

    t3 = time.perf_counter()
    con_arrow = duckdb.connect()
    con_arrow.register("telemetry", arrow_table)
    zero_copy_reg_ms = (time.perf_counter() - t3) * 1000.0

    query_results = []
    for q in queries:
        ta = time.perf_counter()
        res_a = con_json.execute(q["sql"]).fetchall()
        sql_a_ms = (time.perf_counter() - ta) * 1000.0

        tb = time.perf_counter()
        res_b = con_arrow.execute(q["sql"]).fetchall()
        sql_b_ms = (time.perf_counter() - tb) * 1000.0

        assert res_a == res_b, f"Result mismatch on {q['id']}"

        e2e_json_ms = json_fetch_ms + json_mat_ms + sql_a_ms
        e2e_flight_ms = flight_fetch_ms + zero_copy_reg_ms + sql_b_ms

        query_results.append({
            "id": q["id"],
            "name": q["name"],
            "json_e2e_ms": round(e2e_json_ms, 2),
            "flight_duckdb_e2e_ms": round(e2e_flight_ms, 2),
            "json_fetch_ms": round(json_fetch_ms, 2),
            "json_materialize_ms": round(json_mat_ms, 2),
            "flight_fetch_ms": round(flight_fetch_ms, 2),
            "zero_copy_register_ms": round(zero_copy_reg_ms, 3),
            "duckdb_sql_ms": round(sql_b_ms, 2),
            "e2e_speedup": round(e2e_json_ms / max(e2e_flight_ms, 0.01), 1),
            "exact_parity": True,
            "sample_rows": [[str(v) for v in row] for row in res_b[:4]],
        })

    con_json.close()
    con_arrow.close()
    return {
        "rows": n,
        "json_fetch_ms": round(json_fetch_ms, 2),
        "json_materialize_ms": round(json_mat_ms, 2),
        "flight_fetch_ms": round(flight_fetch_ms, 2),
        "zero_copy_register_ms": round(zero_copy_reg_ms, 3),
        "queries": query_results,
        "all_exact_parity": all(q["exact_parity"] for q in query_results),
    }


def run_all_benchmarks() -> dict:
    ensure_dataset()
    flight_srv, uvicorn_srv = _ensure_servers()
    try:
        with httpx.Client(timeout=120.0) as http:
            fclient = flight.FlightClient(FLIGHT_URI)
            fpool = [flight.FlightClient(FLIGHT_URI) for _ in range(4)]
            exp1 = run_exp1(http, fclient)
            exp2 = run_exp2(http, fclient, fpool)
            exp3 = run_exp3(http, fclient)

        out = {
            "enterprise": "Meridian Telemetry & Freight Systems",
            "dataset": "shipment_telemetry",
            "total_rows": 500_000,
            "columns": 12,
            "hubs": HUBS,
            "exp1": exp1,
            "exp2": exp2,
            "exp3": exp3,
        }
        RESULTS_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out
    finally:
        if flight_srv is not None:
            flight_srv.shutdown()
        if uvicorn_srv is not None:
            uvicorn_srv.should_exit = True


if __name__ == "__main__":
    res = run_all_benchmarks()
    e1_500 = res["exp1"][-1]
    e2 = res["exp2"]
    print("=== EXP 1 (500k rows) ===")
    for r in res["exp1"]:
        print(f"  {r['rows']:>7,} rows | JSON {r['json_rest']['latency_ms']:>7.2f} ms | NDJSON {r['ndjson']['latency_ms']:>7.2f} ms | Flight {r['arrow_flight']['latency_ms']:>6.2f} ms | {r['flight_vs_json_speedup']}x | wire -{r['wire_reduction_pct']}% | mem -{r['mem_reduction_pct']}%")
    print("=== EXP 2 (Parallel 4-Part Flight + Pushdown) ===")
    print(f"  Full JSON: {e2['full_json_client_filter']['latency_ms']} ms ({e2['full_json_client_filter']['wire_mb']} MB)")
    print(f"  Single Flight: {e2['single_flight_full']['latency_ms']} ms ({e2['single_flight_full']['wire_mb']} MB)")
    print(f"  4-Part Parallel Flight + Pushdown: {e2['parallel_4part_flight_pushdown']['latency_ms']} ms ({e2['parallel_4part_flight_pushdown']['wire_mb']} MB) | {e2['speedup_vs_json']}x vs JSON | {e2['speedup_vs_single_flight']}x vs Single Flight | -{e2['wire_reduction_vs_json_pct']}% wire")
    print("=== EXP 3 (Zero-Copy Arrow -> DuckDB) ===")
    for q in res["exp3"]["queries"]:
        print(f"  {q['id']}: JSON E2E {q['json_e2e_ms']} ms vs Flight+DuckDB E2E {q['flight_duckdb_e2e_ms']} ms (SQL {q['duckdb_sql_ms']} ms, {q['e2e_speedup']}x, parity={q['exact_parity']})")
