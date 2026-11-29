#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Warehouse-bind the OSSIE package for Saiku → DuckDB.

Rewrites dataset sources to the DuckDB views created by load_duckdb.py,
wraps the flat OSSIE 0.3 document in the semantic_model list Saiku 4.9
expects, packages metric SQL as ANSI_SQL, and copies the ontology block
into the same YAML Saiku loads (required for GET .../ontology and the
describe_ossie_ontology MCP tool).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("error: PyYAML required", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[1]

DATASET_VIEW = {
    "policy_result": "policy_result",
    "insurance_policy": "insurance_policy",
    "product": "product",
    "coverage": "coverage",
    "peril": "peril",
    "party": "party",
    "party_role": "party_role",
    "policy_coverage": "policy_coverage",
    "claim": "claim",
    "expense": "expense",
}


def _saiku_ontology_entries(official: list) -> list:
    """Reshape official OSSIE 0.3 ontology entries for Saiku's ossie-core 0.1.0.

    Official documents use ``concept: Party`` (a string) plus sibling keys.
    Saiku 4.9's Java reader expects ``concept: {name, type, identify_by}`` and
    ``relationships`` as a sibling of that object. ``extends`` is not a field
    on Saiku's OntologyConcept, so it is also written as a verbalized
    relationship (``{Child} extends {Parent}``) that agents can read.
    """
    out: list[dict] = []
    for entry in official:
        if not isinstance(entry, dict):
            continue
        concept = entry.get("concept")
        rels = list(entry.get("relationships") or [])
        if isinstance(concept, str):
            name = concept
            concept_obj: dict = {
                "name": name,
                "type": entry.get("type") or "EntityType",
            }
            if entry.get("identify_by"):
                concept_obj["identify_by"] = entry["identify_by"]
            # Harmless extras if the mapper ignores unknown properties; stripped
            # automatically if a later Saiku run rejects them.
            for key in ("description", "iri", "extends"):
                if entry.get(key):
                    concept_obj[key] = entry[key]
            parents = entry.get("extends") or []
            if isinstance(parents, str):
                parents = [parents]
            for parent in parents:
                rels.append(
                    {
                        "name": "extends",
                        "roles": [{"concept": parent}],
                        "multiplicity": "ManyToOne",
                        "verbalizes": [f"{{{name}}} extends {{{parent}}}"],
                    }
                )
            out.append({"concept": concept_obj, "relationships": rels})
        elif isinstance(concept, dict):
            out.append(entry)
    return out


BOOLEAN_FIELDS = (
    "policy_result.renewal_eligible",
    "policy_result.renewed",
)


def _quote_dataset_idents(sql: str, datasets: list[str] | None = None) -> str:
    """Quote dataset names so Calcite does not uppercase policy_result to POLICY_RESULT."""
    names = datasets or []
    out = sql
    for name in sorted(set(names), key=len, reverse=True):
        out = re.sub(rf'(?<!["\\])\b{re.escape(name)}\.', f'"{name}".', out)
    return out


def _saiku_calcite_ansi(sql: str) -> str:
    """Calcite-safe packaging of the OSSIE metric SQL (same logic)."""
    out = sql.strip()
    for field in BOOLEAN_FIELDS:
        out = out.replace(field, f"({field} IS TRUE)")
        out = out.replace(f"(({field} IS TRUE) IS TRUE)", f"({field} IS TRUE)")
    # Wrap each division numerator so Calcite does not integer-divide.
    # combined_ratio is the sum of two ratios; split on + first so we do not
    # rewrite "a / b + c / d" as a single chained division.
    if "/" in out and "CAST(" not in out.upper():
        chunks: list[str] = []
        for chunk in re.split(r"(\s+\+\s+)", out):
            if re.fullmatch(r"\s+\+\s+", chunk) or "/" not in chunk:
                chunks.append(chunk)
                continue
            left, right = chunk.split("/", 1)
            chunks.append(f"CAST(({left.strip()}) AS DOUBLE) / {right.strip()}")
        out = "".join(chunks)
    # Quote dataset qualifiers so Calcite does not rewrite policy_result as POLICY_RESULT.
    out = _quote_dataset_idents(
        out,
        [
            "policy_result",
            "insurance_policy",
            "product",
            "coverage",
            "peril",
            "party",
            "party_role",
            "policy_coverage",
            "claim",
            "expense",
        ],
    )
    return out


def bind(ossie_dir: Path, out_path: Path) -> None:
    sm_path = ossie_dir / "semantic_model.yaml"
    ont_path = ossie_dir / "ontology.yaml"
    doc = yaml.safe_load(sm_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise SystemExit("error: semantic_model.yaml is not a mapping")

    if isinstance(doc.get("semantic_model"), list) and doc["semantic_model"]:
        models = doc["semantic_model"]
        wrapper = doc
    else:
        model_name = str(doc.get("name") or "default")
        model: dict = {
            "name": model_name,
            "description": doc.get("description") or model_name,
        }
        for key in ("datasets", "relationships", "metrics", "ai_context", "nonportable_extensions"):
            if key in doc:
                model[key] = doc[key]
        models = [model]
        wrapper = {
            "version": doc.get("version") or "0.3.0.dev0",
            "name": model_name,
            "description": doc.get("description") or model_name,
            "semantic_model": models,
        }

    # Merge the ontology so Saiku's document-level getOntology() is not empty.
    if ont_path.is_file():
        ont_doc = yaml.safe_load(ont_path.read_text(encoding="utf-8")) or {}
        ontology = ont_doc.get("ontology")
        if ontology:
            wrapper["ontology"] = _saiku_ontology_entries(ontology)
            print(f"  ontology: {len(wrapper['ontology'])} concepts copied and shaped for Saiku")
        prefixes = ont_doc.get("prefixes")
        if prefixes and "prefixes" not in wrapper:
            wrapper["prefixes"] = prefixes

    for model in models:
        if not isinstance(model, dict):
            continue
        datasets = model.get("datasets")
        if isinstance(datasets, list) and datasets:
            fact_idx = next(
                (
                    i
                    for i, ds in enumerate(datasets)
                    if isinstance(ds, dict) and str(ds.get("name") or "") == "policy_result"
                ),
                None,
            )
            if fact_idx is not None and fact_idx != 0:
                fact = datasets.pop(fact_idx)
                datasets.insert(0, fact)
                model["datasets"] = datasets
                print("  fact order: policy_result → first dataset (Saiku metrics-only FROM)")

        for ds in model.get("datasets") or []:
            if not isinstance(ds, dict):
                continue
            name = str(ds.get("name") or "")
            view = DATASET_VIEW.get(name)
            if not view:
                print(f"  warn: no DuckDB view for dataset {name!r}; leaving source", file=sys.stderr)
                continue
            old = ds.get("source")
            ds["source"] = view
            for field in ds.get("fields") or []:
                if not isinstance(field, dict) or not field.get("name"):
                    continue
                fname = str(field["name"])
                field["expression"] = {"dialects": [{"dialect": "ANSI_SQL", "expression": fname}]}
            print(f"  bound {name}: {old!r} → {view!r}")

        for metric in model.get("metrics") or []:
            if not isinstance(metric, dict):
                continue
            mname = str(metric.get("name") or "?")
            expr = metric.get("expression")
            if not isinstance(expr, dict):
                print(f"  warn: metric {mname!r} has no expression mapping", file=sys.stderr)
                continue
            dialects = expr.get("dialects")
            if isinstance(dialects, list) and any(
                isinstance(d, dict)
                and str(d.get("dialect") or "").upper() in {"ANSI_SQL", "ANSI", "SQL"}
                and d.get("expression")
                for d in dialects
            ):
                # Still apply boolean packaging to existing ANSI_SQL.
                for d in dialects:
                    if isinstance(d, dict) and d.get("expression"):
                        d["expression"] = _saiku_calcite_ansi(str(d["expression"]))
                continue
            sql = expr.get("sql")
            if not isinstance(sql, str) or not sql.strip():
                print(f"  warn: metric {mname!r} missing ANSI_SQL / sql expression", file=sys.stderr)
                continue
            metric["expression"] = {
                "dialects": [{"dialect": "ANSI_SQL", "expression": _saiku_calcite_ansi(sql)}]
            }
            print(f"  metric {mname}: expression.sql → dialects[ANSI_SQL] (Calcite-safe)")

    class NoAliasDumper(yaml.SafeDumper):
        def ignore_aliases(self, data):  # noqa: ARG002
            return True

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        yaml.dump(
            wrapper,
            Dumper=NoAliasDumper,
            allow_unicode=True,
            sort_keys=False,
            width=1_000_000,
        ),
        encoding="utf-8",
    )
    print(f"ok  saiku-bound OSSIE → {os.path.relpath(out_path)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ossie-dir", type=Path, default=ROOT / "ossie")
    parser.add_argument("--out", type=Path, default=ROOT / "saiku" / "ossie-bound" / "semantic_model.yaml")
    args = parser.parse_args()
    if not (args.ossie_dir / "semantic_model.yaml").is_file():
        print(f"error: missing {args.ossie_dir / 'semantic_model.yaml'}", file=sys.stderr)
        return 1
    bind(args.ossie_dir.resolve(), args.out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
