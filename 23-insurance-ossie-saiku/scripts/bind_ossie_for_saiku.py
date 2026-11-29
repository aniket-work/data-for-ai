#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Warehouse-bind OSSIE semantic_model for Saiku → DuckDB.

Rewrites dataset ``source`` from the model's warehouse table names to the
DuckDB views created by ``load_duckdb.py`` (OSSIE field names). Does **not**
re-author metrics — same rule as Cube/MetricFlow sql_table binding.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("error: PyYAML required", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]

# OSSIE dataset name → DuckDB view (load_duckdb.py)
DATASET_VIEW: dict[str, str] = {
    "adjuster": "adjuster",
    "claim": "claim",
    "customer": "customer",
    "incident": "incident",
    "insurance_policy": "insurance_policy",
}


def _saiku_calcite_ansi(sql: str) -> str:
    """Minimal Calcite-safe packaging of the OSSIE metric SQL (same logic).

    Saiku's Calcite adapter integer-divides ``SUM/SUM`` and truncates ``AVG`` of
    integer columns; bare boolean columns in ``AND`` also fail to push down.
    These rewrites keep the metric formulas and only fix dialect behavior.
    """
    out = sql.strip()
    # Boolean truth test (DuckDB BOOLEAN via JDBC → Calcite).
    out = out.replace(
        "claim.service_level_agreement_breached",
        "(claim.service_level_agreement_breached IS TRUE)",
    )
    # Floating AVG over integer settlement days.
    if "AVG(" in out.upper() and "CAST(" not in out.upper():
        out = out.replace(
            "THEN claim.days_to_settlement ELSE NULL END",
            "THEN CAST(claim.days_to_settlement AS DOUBLE) ELSE NULL END",
        )
    # Floating division for rates (Calcite keeps INTEGER otherwise → 0).
    if "/" in out and "CAST(" not in out.split("/", 1)[0].upper():
        left, right = out.split("/", 1)
        out = f"CAST(({left.strip()}) AS DOUBLE) / {right.strip()}"
    return out



def bind(sm_path: Path, out_path: Path) -> None:
    """Bind sources and wrap the flat OSSIE document into Saiku's expected shape.

    OSSIE 0.3 / apache-ossie-dbt use a flat document root (``name``, ``datasets``,
    ``metrics``). Saiku 4.9's OSSIE schema loader still reads the v0.2-style
    ``semantic_model: [ { name, datasets, metrics, ... } ]`` wrapper (see
    spiculedata/saiku ``docs/dbt-hookup/orders.ossie.yaml``). Wrapping is consumer
    packaging only — metrics stay verbatim from ossie/semantic_model.yaml.
    """
    doc = yaml.safe_load(sm_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise SystemExit("error: semantic_model.yaml is not a mapping")

    # Already wrapped (idempotent).
    if isinstance(doc.get("semantic_model"), list) and doc["semantic_model"]:
        models = doc["semantic_model"]
    else:
        model_name = str(doc.get("name") or "default")
        model: dict = {
            "name": model_name,
            "description": doc.get("description") or model_name,
        }
        for key in (
            "datasets",
            "relationships",
            "metrics",
            "ai_context",
            "nonportable_extensions",
        ):
            if key in doc:
                model[key] = doc[key]
        models = [model]
        doc = {
            "version": doc.get("version") or "0.2.0.dev0",
            "semantic_model": models,
        }

    for model in models:
        if not isinstance(model, dict):
            continue
        # Claim is the fact for the three SLA metrics. Saiku's metrics-only
        # shelf SQL uses the first dataset as FROM when rows/columns are empty.
        datasets = model.get("datasets")
        if isinstance(datasets, list) and datasets:
            claim_idx = next(
                (
                    i
                    for i, ds in enumerate(datasets)
                    if isinstance(ds, dict) and str(ds.get("name") or "") == "claim"
                ),
                None,
            )
            if claim_idx is not None and claim_idx != 0:
                claim_ds = datasets.pop(claim_idx)
                datasets.insert(0, claim_ds)
                model["datasets"] = datasets
                print("  fact order: claim → first dataset (Saiku metrics-only FROM)")

        for ds in model.get("datasets") or []:
            if not isinstance(ds, dict):
                continue
            name = str(ds.get("name") or "")
            view = DATASET_VIEW.get(name)
            if not view:
                print(
                    f"  warn: no DuckDB view for dataset {name!r}; leaving source",
                    file=sys.stderr,
                )
                continue
            old = ds.get("source")
            # Unqualified view in main schema — Saiku DuckDB JDBC resolves it.
            ds["source"] = view
            # Field dialect expressions often still use physical CSV headers;
            # views expose OSSIE field names — prefer the field name as SQL expr.
            for field in ds.get("fields") or []:
                if not isinstance(field, dict) or not field.get("name"):
                    continue
                fname = str(field["name"])
                field["expression"] = {
                    "dialects": [{"dialect": "ANSI_SQL", "expression": fname}]
                }
            print(f"  bound {name}: {old!r} → {view!r}")

        # Saiku OssieShelfSqlTranslator requires metric ANSI_SQL dialects.
        # The OSSIE package stores expression.sql — reshape only (same SQL).
        for metric in model.get("metrics") or []:
            if not isinstance(metric, dict):
                continue
            mname = str(metric.get("name") or "?")
            expr = metric.get("expression")
            if not isinstance(expr, dict):
                print(
                    f"  warn: metric {mname!r} has no expression mapping",
                    file=sys.stderr,
                )
                continue
            dialects = expr.get("dialects")
            if isinstance(dialects, list) and any(
                isinstance(d, dict)
                and str(d.get("dialect") or "").upper() in {"ANSI_SQL", "ANSI", "SQL"}
                and d.get("expression")
                for d in dialects
            ):
                continue
            sql = expr.get("sql")
            if not isinstance(sql, str) or not sql.strip():
                print(
                    f"  warn: metric {mname!r} missing ANSI_SQL / sql expression",
                    file=sys.stderr,
                )
                continue
            ansi = _saiku_calcite_ansi(sql)
            metric["expression"] = {
                "dialects": [
                    {"dialect": "ANSI_SQL", "expression": ansi},
                ]
            }
            print(f"  metric {mname}: expression.sql → dialects[ANSI_SQL] (Calcite-safe)")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=1_000_000),
        encoding="utf-8",
    )
    print(f"ok  saiku-bound OSSIE → {os.path.relpath(out_path)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ossie-dir",
        type=Path,
        default=ROOT / "ossie",
        help="Apache OSSIE package directory",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "saiku" / "ossie-bound" / "semantic_model.yaml",
        help="Bound semantic_model for Saiku",
    )
    args = parser.parse_args()
    sm = args.ossie_dir / "semantic_model.yaml"
    if not sm.is_file():
        print(f"error: missing {sm}", file=sys.stderr)
        return 1
    bind(sm.resolve(), args.out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
