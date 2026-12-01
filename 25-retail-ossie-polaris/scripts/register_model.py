#!/usr/bin/env python3
"""Register (or replace) the Ashgrove OSSIE semantic model in Apache Polaris."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ossie_polaris import MODEL, document_from, load_package, models_url, request, token


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replace", action="store_true", help="Drop the model first if it already exists")
    args = parser.parse_args()
    sm, ont, _mapping = load_package()
    tok = token()
    name = sm.get("name") or MODEL
    if args.replace:
        status, _payload = request("DELETE", models_url(name), tok)
        print(f"drop {name}: HTTP {status}")
    status, payload = request(
        "POST",
        models_url(),
        tok,
        {"name": name, "document": document_from(sm)},
    )
    if status not in (200, 201):
        print(f"ERROR create {name}: HTTP {status}", json.dumps(payload)[:800], file=sys.stderr)
        sys.exit(1)
    print(f"Registered {name}  entity-version={payload.get('entity-version')}")
    print(f"Polaris stored document keys: {list((payload.get('document') or {}).keys())}")
    print(f"Ontology stays in the OSSIE package ({ont.get('name')}, {len(ont.get('ontology') or [])} concepts).")


if __name__ == "__main__":
    main()
