# SPDX-License-Identifier: MIT
"""The pipeline's steps as plain functions.

Dagster (pipeline/definitions.py) calls them for production runs. The agent's
sandbox calls the same functions against a copy of the warehouse, so a proposed
fix is tested with exactly the code and checks that production uses.
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
TYPES = {"string": "VARCHAR", "timestamp": "TIMESTAMP", "integer": "INTEGER"}


@dataclass
class Env:
    """Where a run reads and writes. Production and the agent's sandbox differ only here."""
    root: Path = ROOT
    warehouse: Path = ROOT / "warehouse" / "lumenford.duckdb"
    raw_dir: Path = ROOT / "warehouse" / "raw" / "fare_taps"
    serving: Path = ROOT / "serving"
    contract_path: Path = ROOT / "contracts" / "fare_taps.yaml"
    contract: dict = field(default_factory=dict)

    def load_contract(self) -> dict:
        if not self.contract:
            self.contract = yaml.safe_load(self.contract_path.read_text())
        return self.contract

    def connect(self) -> duckdb.DuckDBPyConnection:
        self.warehouse.parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect(str(self.warehouse))
        con.execute("CREATE SCHEMA IF NOT EXISTS staging; CREATE SCHEMA IF NOT EXISTS marts")
        return con


def manifest(env: Env, day: str) -> dict:
    p = env.root / "landing" / "fare_taps" / f"{day}.manifest.json"
    return json.loads(p.read_text()) if p.exists() else {}


# ---------------------------------------------------------------- raw
def load_raw(env: Env, day: str) -> dict:
    src = env.root / "landing" / "fare_taps" / f"{day}.csv"
    if not src.exists():
        raise FileNotFoundError(f"no vendor export for {day}")
    env.raw_dir.mkdir(parents=True, exist_ok=True)
    out = env.raw_dir / f"{day}.parquet"
    con = duckdb.connect()
    con.execute(f"COPY (SELECT * FROM read_csv('{src}', all_varchar=true, header=true)) TO '{out}' (FORMAT parquet)")
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{out}')").fetchall()]
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{out}')").fetchone()[0]
    return {"rows": rows, "columns": cols, "export_version": manifest(env, day).get("export_version", "?")}


def check_schema(env: Env, day: str) -> dict:
    """Blocking check: every required contract column must arrive (directly or through an approved adapter)."""
    c = env.load_contract()
    con = duckdb.connect()
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{env.raw_dir / (day + '.parquet')}')").fetchall()]
    adapted = {a["target"]: a["source"] for a in c.get("adapters") or []}
    missing = [k for k, v in c["columns"].items() if v.get("required") and k not in cols
               and adapted.get(k) not in cols]
    expected = set(c["columns"]) | set(adapted.values())
    unexpected = [x for x in cols if x not in expected]
    return {"passed": not missing, "missing": missing, "unexpected": unexpected,
            "export_version": manifest(env, day).get("export_version", "?")}


# ---------------------------------------------------------------- staging
def select_list(c: dict, cols: list[str]) -> str:
    adapters = {a["target"]: a for a in c.get("adapters") or []}
    out = []
    for name, spec in c["columns"].items():
        typ = TYPES[spec["type"]]
        if name in cols:
            out.append(f"TRY_CAST({name} AS {typ}) AS {name}")
        elif name in adapters:
            a = adapters[name]
            expr = f"TRY_CAST({a['source']} AS DOUBLE)"
            if a.get("multiply_by", 1) != 1:
                expr = f"round({expr} * {a['multiply_by']})"
            out.append(f"TRY_CAST({expr} AS {typ}) AS {name}")
        else:
            out.append(f"CAST(NULL AS {typ}) AS {name}")
    return ", ".join(out)


def build_staging(env: Env, day: str) -> dict:
    c = env.load_contract()
    src = env.raw_dir / f"{day}.parquet"
    con = env.connect()
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}')").fetchall()]
    con.execute("CREATE TABLE IF NOT EXISTS staging.fare_taps (service_date DATE, tap_id VARCHAR, tap_ts TIMESTAMP, "
                "card_id VARCHAR, route_id VARCHAR, stop_id VARCHAR, fare_product VARCHAR, fare_cents INTEGER, device_id VARCHAR)")
    con.execute("DELETE FROM staging.fare_taps WHERE service_date = ?", [day])
    con.execute(f"INSERT INTO staging.fare_taps SELECT DATE '{day}', {select_list(c, cols)} FROM read_parquet('{src}')")
    n = con.execute("SELECT count(*) FROM staging.fare_taps WHERE service_date = ?", [day]).fetchone()[0]
    con.close()
    return {"rows": n}


def check_staging(env: Env, day: str) -> list[dict]:
    c = env.load_contract()
    lo, hi = c["quality"]["paid_fare_median_cents"]
    con = env.connect()
    q = lambda s: con.execute(s, [day]).fetchone()  # noqa: E731
    nulls = q("SELECT count(*) FROM staging.fare_taps WHERE service_date = ? AND (fare_cents IS NULL OR route_id IS NULL OR tap_ts IS NULL)")[0]
    med = q("SELECT median(fare_cents) FROM staging.fare_taps WHERE service_date = ? AND fare_cents > 0")[0]
    unknown = q("SELECT count(*) FROM staging.fare_taps t WHERE service_date = ? AND route_id NOT IN (SELECT route_id FROM marts.routes)")[0]
    dup = q("SELECT count(*) - count(DISTINCT tap_id) FROM staging.fare_taps WHERE service_date = ?")[0]
    con.close()
    med = float(med) if med is not None else None
    return [
        {"check": "required_not_null", "passed": nulls == 0, "detail": f"{nulls} rows with null fare_cents, route_id or tap_ts"},
        {"check": "fare_in_range", "passed": med is not None and lo <= med <= hi,
         "detail": f"median paid fare {med if med is None else round(med)} cents, contract range {lo}-{hi} cents"},
        {"check": "known_routes", "passed": unknown == 0, "detail": f"{unknown} taps on unknown routes"},
        {"check": "unique_tap_id", "passed": dup == 0, "detail": f"{dup} duplicate tap ids"},
    ]


# ---------------------------------------------------------------- marts
def load_routes(env: Env) -> int:
    con = env.connect()
    con.execute(f"CREATE OR REPLACE TABLE marts.routes AS SELECT * FROM read_csv('{env.root / 'data' / 'routes.csv'}', header=true)")
    n = con.execute("SELECT count(*) FROM marts.routes").fetchone()[0]
    con.close()
    return n


def build_fact(env: Env, day: str) -> dict:
    con = env.connect()
    con.execute("""CREATE TABLE IF NOT EXISTS marts.ridership_daily (service_date DATE, route_id VARCHAR, boardings BIGINT,
                   paid_boardings BIGINT, fare_revenue DECIMAL(12,2), unique_cards BIGINT)""")
    con.execute("DELETE FROM marts.ridership_daily WHERE service_date = ?", [day])
    con.execute("""INSERT INTO marts.ridership_daily
                   SELECT service_date, route_id, count(*), count(*) FILTER (WHERE fare_cents > 0),
                          CAST(sum(fare_cents) / 100.0 AS DECIMAL(12,2)), count(DISTINCT card_id)
                   FROM staging.fare_taps WHERE service_date = ? GROUP BY ALL""", [day])
    b, r = con.execute("SELECT sum(boardings), sum(fare_revenue) FROM marts.ridership_daily WHERE service_date = ?", [day]).fetchone()
    con.close()
    return {"boardings": int(b or 0), "fare_revenue": float(r or 0)}


def check_fact(env: Env, day: str) -> list[dict]:
    c = env.load_contract()
    lo, hi = c["quality"]["revenue_per_boarding_dollars"]
    tol = c["quality"]["volume_vs_same_weekday"]
    con = env.connect()
    b, r = con.execute("SELECT sum(boardings), sum(fare_revenue) FROM marts.ridership_daily WHERE service_date = ?", [day]).fetchone()
    d = date.fromisoformat(day)
    prior = [str(d - timedelta(days=7 * k)) for k in range(1, 5)]
    hist = con.execute(f"SELECT avg(b) FROM (SELECT sum(boardings) b FROM marts.ridership_daily WHERE CAST(service_date AS VARCHAR) IN ({','.join('?' * 4)}) GROUP BY service_date)", prior).fetchone()[0]
    con.close()
    rpb = float(r) / b if b else 0.0
    out = [{"check": "revenue_per_boarding", "passed": lo <= rpb <= hi,
            "detail": f"${rpb:.2f} per boarding, contract range ${lo:.2f}-${hi:.2f}"}]
    if hist:
        ratio = b / float(hist)
        out.append({"check": "volume_vs_same_weekday", "passed": abs(ratio - 1) <= tol,
                    "detail": f"{b:,} boardings vs {float(hist):,.0f} same-weekday average ({ratio:.2f}x)"})
    else:
        out.append({"check": "volume_vs_same_weekday", "passed": True, "detail": "no same-weekday history yet"})
    return out


# ---------------------------------------------------------------- serving (what Saiku reads)
def publish(env: Env, day: str) -> dict:
    """Copy one checked partition to serving/ as Parquet. Only runs after every blocking check passed."""
    out = env.serving / "ridership_daily"
    out.mkdir(parents=True, exist_ok=True)
    con = env.connect()
    con.execute(f"""COPY (SELECT f.service_date, strftime(f.service_date, '%Y-%m') AS month_label,
                          strftime(f.service_date, '%a') AS weekday, f.route_id, r.route_name, r.mode,
                          f.boardings, f.paid_boardings, CAST(f.fare_revenue AS DOUBLE) AS fare_revenue, f.unique_cards
                   FROM marts.ridership_daily f JOIN marts.routes r USING (route_id) WHERE f.service_date = DATE '{day}')
                   TO '{out / (day + '.parquet')}' (FORMAT parquet)""")
    con.execute(f"COPY (SELECT * FROM marts.routes) TO '{env.serving / 'routes.parquet'}' (FORMAT parquet)")
    con.close()
    return {"file": f"serving/ridership_daily/{day}.parquet"}


def sandbox(env: Env, contract: dict, name: str = "sandbox") -> Env:
    """A throwaway copy of the warehouse with a candidate contract. Never publishes."""
    box = env.root / ".runtime" / name
    if box.exists():
        shutil.rmtree(box)
    (box / "warehouse").mkdir(parents=True)
    shutil.copy(env.warehouse, box / "warehouse" / "lumenford.duckdb")
    return Env(root=env.root, warehouse=box / "warehouse" / "lumenford.duckdb", raw_dir=env.raw_dir,
               serving=box / "serving", contract_path=box / "fare_taps.yaml", contract=contract)


def dry_run(env: Env, day: str) -> dict:
    """Run staging -> fact with every check, inside the given (sandbox) env."""
    schema = check_schema(env, day)
    result = {"schema_contract": schema, "checks": [], "published": False}
    if not schema["passed"]:
        return result
    build_staging(env, day)
    result["checks"] += check_staging(env, day)
    result["fact"] = build_fact(env, day)
    result["checks"] += check_fact(env, day)
    return result
