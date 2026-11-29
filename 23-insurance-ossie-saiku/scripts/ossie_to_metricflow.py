#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate MetricFlow semantic_manifest.json from Apache OSSIE (official converter).

This script must NOT re-implement Ossie→MetricFlow metric translation. It only:

1. Calls ``ossie-dbt`` / ``OssieToMSIConverter`` (apache-ossie-dbt /
   https://github.com/apache/ossie-converters/tree/main/dbt).
2. Applies a thin **warehouse binding**: rewrite ``node_relation`` to local DuckDB
   views that expose OSSIE field names (created by ``load_duckdb.py``).
3. Clears physical-SQL dimension ``expr`` overrides so MetricFlow reads the view
   columns (OSSIE field names) rather than raw CSV headers.

DuckDB / MetricFlow do not create those tables — ``load_duckdb.py`` does.
"""

from __future__ import annotations

import argparse
import os
import json
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    print("error: PyYAML required (see requirements.txt)", file=sys.stderr)
    sys.exit(1)

try:
    from ossie import OssieSemanticModel
    from ossie_dbt import OssieToMSIConverter
except ImportError:  # pragma: no cover
    print(
        "error: apache-ossie + apache-ossie-dbt are required.\n"
        "  pip install \"apache-ossie @ git+https://github.com/apache/ossie.git#subdirectory=python\"\n"
        "  pip install \"apache-ossie-dbt @ git+https://github.com/apache/ossie-converters.git#subdirectory=dbt\"",
        file=sys.stderr,
    )
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_OSSIE_METRICS = frozenset(
    {
        "avg_settlement_days",
        "open_claims_count",
        "sla_breach_rate",
    }
)

# OSSIE dataset name → DuckDB view created by load_duckdb.py
DATASET_VIEW: dict[str, str] = {
    "adjuster": "adjuster",
    "claim": "claim",
    "customer": "customer",
    "incident": "incident",
    "insurance_policy": "insurance_policy",
}

# MetricFlow requires an aggregation time dimension on models that host measures.
# Promote these OSSIE Date fields (converter emitted them as categorical).
TIME_DIMENSIONS: dict[str, str] = {
    # semantic_model → preferred agg_time_dimension
    "claim": "filed_date",
    "incident": "occurrence_date",
    "insurance_policy": "effective_date",
}
TIME_DIMENSION_NAMES = frozenset(
    {
        "filed_date",
        "settlement_date",
        "occurrence_date",
        "effective_date",
    }
)


def _require_ossie_metrics(sm_doc: dict[str, Any]) -> None:
    names = {
        str(m.get("name"))
        for m in (sm_doc.get("metrics") or [])
        if isinstance(m, dict) and m.get("name")
    }
    missing = sorted(REQUIRED_OSSIE_METRICS - names)
    if missing:
        raise SystemExit(
            "error: OSSIE semantic_model.yaml missing required metrics: "
            + ", ".join(missing)
            + " — fix ossie/semantic_model.yaml; do not invent MetricFlow measures."
        )


def _manifest_dict(result_output: Any) -> dict[str, Any]:
    if hasattr(result_output, "json"):
        return json.loads(result_output.json())
    if hasattr(result_output, "dict"):
        return result_output.dict()
    raise TypeError(f"unsupported MSI output type: {type(result_output)!r}")


def _bind_node_relation(manifest: dict[str, Any]) -> list[str]:
    """Rewrite node_relation to DuckDB views (warehouse binding only)."""
    notes: list[str] = []
    for sm in manifest.get("semantic_models") or []:
        if not isinstance(sm, dict):
            continue
        name = str(sm.get("name") or "")
        view = DATASET_VIEW.get(name, name)
        sm["node_relation"] = {
            "alias": view,
            "schema_name": "main",
            "database": None,
            "relation_name": f"main.{view}",
        }
        notes.append(f"bound semantic_model {name!r} → DuckDB view {view!r}")
        # Physical expr (CSV headers) break against OSSIE-named views.
        for dim in sm.get("dimensions") or []:
            if not isinstance(dim, dict):
                continue
            if dim.get("expr"):
                notes.append(
                    f"cleared dimension expr {sm.get('name')}.{dim.get('name')} "
                    f"(was {dim.get('expr')!r})"
                )
                dim.pop("expr", None)
            dim_name = str(dim.get("name") or "")
            if dim_name in TIME_DIMENSION_NAMES:
                dim["type"] = "time"
                dim["type_params"] = {
                    "time_granularity": "day",
                }
                notes.append(f"promoted dimension {name}.{dim_name} → time/day")
        preferred = TIME_DIMENSIONS.get(name)
        if preferred:
            defaults = sm.setdefault("defaults", {})
            if not isinstance(defaults, dict):
                defaults = {}
                sm["defaults"] = defaults
            defaults["agg_time_dimension"] = preferred
            notes.append(f"set {name}.defaults.agg_time_dimension={preferred}")
    return notes


def _ensure_time_spine(manifest: dict[str, Any]) -> None:
    """Attach MetricFlow time spine pointing at DuckDB ``mf_time_spine``."""
    pc = manifest.setdefault("project_configuration", {})
    if not isinstance(pc, dict):
        pc = {}
        manifest["project_configuration"] = pc
    pc["time_spines"] = [
        {
            "node_relation": {
                "alias": "mf_time_spine",
                "schema_name": "main",
                "database": None,
                "relation_name": "main.mf_time_spine",
            },
            "primary_column": {"name": "date_day", "time_granularity": "day"},
            "custom_granularities": [],
        }
    ]
    # Legacy field some validators still read.
    pc.setdefault("time_spine_table_configurations", [])


def _require_msi_metrics(manifest: dict[str, Any]) -> None:
    names = {
        str(m.get("name"))
        for m in (manifest.get("metrics") or [])
        if isinstance(m, dict) and m.get("name")
    }
    missing = sorted(REQUIRED_OSSIE_METRICS - names)
    if missing:
        raise SystemExit(
            "error: official ossie-to-msi dropped required metrics: "
            + ", ".join(missing)
            + " — fix the OSSIE expressions; do not hand-author MetricFlow YAML."
        )


def convert(ossie_dir: Path, out_path: Path, issues_path: Path | None = None) -> dict[str, Any]:
    sm_path = ossie_dir / "semantic_model.yaml"
    if not sm_path.is_file():
        raise SystemExit(f"error: missing {sm_path}")
    sm_doc = yaml.safe_load(sm_path.read_text(encoding="utf-8"))
    if not isinstance(sm_doc, dict):
        raise SystemExit("error: semantic_model.yaml is not a mapping")
    _require_ossie_metrics(sm_doc)

    document = OssieSemanticModel.model_validate(sm_doc)
    result = OssieToMSIConverter().convert(document)
    issues = [
        {
            "issue_type": getattr(i.issue_type, "value", str(i.issue_type)),
            "element_name": getattr(i, "element_name", None),
            "detail": str(i),
        }
        for i in (result.issues or [])
    ]
    if issues_path is not None:
        issues_path.parent.mkdir(parents=True, exist_ok=True)
        issues_path.write_text(json.dumps(issues, indent=2) + "\n", encoding="utf-8")
        for item in issues:
            print(
                f"  warning: {item['issue_type']} {item.get('element_name') or ''}".rstrip(),
                file=sys.stderr,
            )

    manifest = _manifest_dict(result.output)
    bind_notes = _bind_node_relation(manifest)
    _ensure_time_spine(manifest)
    _require_msi_metrics(manifest)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for note in bind_notes:
        print(f"  {note}")
    print(f"ok  metricflow manifest → {os.path.relpath(out_path)}")
    print(
        "  metrics: "
        + ", ".join(
            sorted(
                str(m.get("name"))
                for m in (manifest.get("metrics") or [])
                if isinstance(m, dict) and m.get("name")
            )
        )
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ossie-dir",
        type=Path,
        default=ROOT / "ossie",
        help="Directory with semantic_model.yaml",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "metricflow" / "semantic_manifest.json",
        help="Output MSI semantic_manifest.json",
    )
    parser.add_argument(
        "--issues-out",
        type=Path,
        default=ROOT / "metricflow" / "conversion_issues.json",
        help="Write converter warnings JSON here",
    )
    args = parser.parse_args()
    convert(args.ossie_dir.resolve(), args.out.resolve(), args.issues_out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
