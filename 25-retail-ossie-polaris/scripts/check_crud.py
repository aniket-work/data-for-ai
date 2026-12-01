#!/usr/bin/env python3
"""Verify add, list, load, update (entity-version), delete and re-add against Polaris 1.9.1."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ossie_polaris import MODEL, document_from, load_package, models_url, request, token


def fail(msg):
    print("FAIL:", msg, file=sys.stderr)
    sys.exit(1)


def expect(status, ok, what, payload=None):
    if status not in ok:
        fail(f"{what}: HTTP {status} {payload}")
    print(f"OK {what}: HTTP {status}")


def main():
    sm, ont, _mapping = load_package()
    name = sm.get("name") or MODEL
    tok = token()

    # Start from a clean slate
    status, _ = request("DELETE", models_url(name), tok)
    print(f"pre-clean drop: HTTP {status}")

    # ADD
    status, created = request("POST", models_url(), tok, {"name": name, "document": document_from(sm)})
    expect(status, (200, 201), "create", created)
    v1 = created.get("entity-version")
    if not v1:
        fail("create did not return entity-version")
    stored = created.get("document") or {}
    if set(stored) != {"version", "semantic_model"}:
        fail(f"unexpected document keys: {stored.keys()}")
    model = json.loads(stored["semantic_model"])
    if model.get("name") != name:
        fail(f"stored name {model.get('name')}")
    if len(model.get("metrics") or []) != len(sm["metrics"]):
        fail("metric count mismatch")

    # LIST
    status, listed = request("GET", models_url(), tok)
    expect(status, (200,), "list", listed)
    names = [i["name"] for i in listed.get("identifiers") or []]
    if name not in names:
        fail(f"{name} not in list {names}")

    # SELECT / LOAD
    status, loaded = request("GET", models_url(name), tok)
    expect(status, (200,), "load", loaded)
    if loaded.get("entity-version") != v1:
        fail(f"load version {loaded.get('entity-version')} != {v1}")

    # UPDATE with optimistic entity-version
    updated_sm = json.loads(json.dumps(sm))
    updated_sm["description"] = sm["description"] + " Updated in the catalog check."
    status, updated = request(
        "PUT",
        models_url(name),
        tok,
        {"document": document_from(updated_sm), "entity-version": v1},
    )
    expect(status, (200,), "update", updated)
    v2 = updated.get("entity-version")
    if not v2 or v2 == v1:
        fail(f"entity-version did not change: {v1} -> {v2}")
    new_desc = json.loads(updated["document"]["semantic_model"]).get("description")
    if "Updated in the catalog check" not in (new_desc or ""):
        fail("update did not persist the new description")

    # Stale version should conflict
    status, conflict = request(
        "PUT",
        models_url(name),
        tok,
        {"document": document_from(updated_sm), "entity-version": v1},
    )
    expect(status, (409,), "stale update is 409", conflict)

    # DELETE
    status, deleted = request("DELETE", models_url(name), tok)
    expect(status, (204, 200), "delete", deleted)
    status, missing = request("GET", models_url(name), tok)
    expect(status, (404,), "get after delete is 404", missing)

    # RE-ADD
    status, again = request("POST", models_url(), tok, {"name": name, "document": document_from(sm)})
    expect(status, (200, 201), "re-add", again)

    print()
    print("CRUD check passed.")
    print(f"  model: {name}")
    print(f"  metrics: {len(sm['metrics'])}")
    print(f"  datasets: {len(sm['datasets'])}")
    print(f"  ontology concepts (package, not stored in Polaris): {len(ont.get('ontology') or [])}")
    print(f"  entity-version after first update: {v2}")


if __name__ == "__main__":
    main()
