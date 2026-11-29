#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Query OSSIE metrics via MetricFlow + DuckDB and assert expected KPIs."""

from __future__ import annotations

import argparse
import os
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from duckdb_sql_client import DuckDbSqlClient  # noqa: E402

REQUIRED = ("avg_settlement_days", "open_claims_count", "sla_breach_rate")


def _load_engine(manifest_path: Path, db_path: Path):
    from metricflow.engine.metricflow_engine import MetricFlowEngine
    from metricflow_semantic_interfaces.implementations.semantic_manifest import (
        PydanticSemanticManifest,
    )
    from metricflow_semantic_interfaces.transformations.semantic_manifest_transformer import (
        PydanticSemanticManifestTransformer,
    )
    from metricflow_semantics.model.semantic_manifest_lookup import SemanticManifestLookup

    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest = PydanticSemanticManifestTransformer.transform(
        PydanticSemanticManifest.parse_obj(raw)
    )
    lookup = SemanticManifestLookup(manifest)
    sql = DuckDbSqlClient(str(db_path))
    engine = MetricFlowEngine(semantic_manifest_lookup=lookup, sql_client=sql)
    return engine, sql


def _scalar(result) -> float | int | None:
    table = result.result_df
    if table is None or table.row_count == 0:
        return None
    value = table.get_cell_value(0, 0)
    return value


def query_metrics(engine, names: tuple[str, ...]) -> dict[str, Any]:
    from metricflow.engine.metricflow_engine import MetricFlowQueryRequest

    out: dict[str, Any] = {}
    for name in names:
        req = MetricFlowQueryRequest.create(metric_names=[name])
        result = engine.query(req)
        value = _scalar(result)
        out[name] = {
            "value": value,
            "sql": result.sql,
        }
    return out


def assert_kpis(
    got: dict[str, Any], expected_doc: dict[str, Any]
) -> tuple[list[str], list[str]]:
    oks: list[str] = []
    fails: list[str] = []
    metrics = expected_doc.get("metrics") or {}
    for name in REQUIRED:
        spec = metrics.get(name) or {}
        exp = spec.get("expected")
        tol = float(spec.get("tolerance") or 0)
        actual = got.get(name, {}).get("value")
        if actual is None:
            fails.append(f"fail {name}: no value returned")
            continue
        try:
            ok = abs(float(actual) - float(exp)) <= tol
        except (TypeError, ValueError):
            ok = actual == exp
        line = f"{name}: got={actual} expected={exp}"
        if ok:
            oks.append(f"ok  {line}")
        else:
            fails.append(f"fail {line}")
    return oks, fails


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "metricflow" / "semantic_manifest.json",
    )
    parser.add_argument("--db", type=Path, default=ROOT / "insurance.duckdb")
    parser.add_argument(
        "--expected",
        type=Path,
        default=ROOT / "checks" / "expected_kpis.json",
    )
    parser.add_argument(
        "--results-out",
        type=Path,
        default=ROOT / "checks" / "results.json",
    )
    args = parser.parse_args()

    if not args.manifest.is_file():
        print(f"error: missing {args.manifest} — run ossie_to_metricflow.py first", file=sys.stderr)
        return 1
    if not args.db.is_file():
        print(f"error: missing {args.db} — run load_duckdb.py first", file=sys.stderr)
        return 1

    expected_doc = json.loads(args.expected.read_text(encoding="utf-8"))
    engine, sql = _load_engine(args.manifest, args.db)
    try:
        got = query_metrics(engine, REQUIRED)
    finally:
        sql.close()

    results = {
        "manifest": os.path.relpath(args.manifest, ROOT),
        "duckdb": os.path.relpath(args.db, ROOT),
        "metrics": {k: {"value": v["value"]} for k, v in got.items()},
        "sql": {k: v.get("sql") for k, v in got.items()},
    }
    args.results_out.parent.mkdir(parents=True, exist_ok=True)
    args.results_out.write_text(json.dumps(results, indent=2, default=str) + "\n", encoding="utf-8")

    oks, fails = assert_kpis(got, expected_doc)
    for line in oks:
        print(line)
    for line in fails:
        print(line, file=sys.stderr)
    print(f"results → {os.path.relpath(args.results_out)}")
    if fails:
        print(f"error: {len(fails)} KPI check(s) failed", file=sys.stderr)
        return 1
    print("ok  all KPI checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
