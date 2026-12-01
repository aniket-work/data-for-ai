#!/usr/bin/env python3
"""Create the Ashgrove catalog, the retail namespace, Iceberg tables, and a demo role.

Local demo only. Default client id/secret are the obviously local values
from docker-compose.yml (demo / local-demo).
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

POLARIS = os.environ.get("POLARIS_URL", "http://localhost:8181").rstrip("/")
REALM = os.environ.get("POLARIS_REALM", "POLARIS")
CLIENT_ID = os.environ.get("POLARIS_CLIENT_ID", "demo")
CLIENT_SECRET = os.environ.get("POLARIS_CLIENT_SECRET", "local-demo")
CATALOG = os.environ.get("POLARIS_CATALOG", "ashgrove")
NAMESPACE = os.environ.get("POLARIS_NAMESPACE", "retail")


def request(method: str, url: str, token: str | None = None, body=None, timeout=30):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    headers["Polaris-Realm"] = REALM
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return exc.code, parsed


def must(status, payload, ok, what):
    if status not in ok:
        print(f"ERROR {what}: HTTP {status}", json.dumps(payload)[:800], file=sys.stderr)
        sys.exit(1)
    print(f"OK {what}: HTTP {status}")
    return payload


def token() -> str:
    body = (
        f"grant_type=client_credentials&client_id={CLIENT_ID}"
        f"&client_secret={CLIENT_SECRET}&scope=PRINCIPAL_ROLE:ALL"
    ).encode()
    req = urllib.request.Request(
        f"{POLARIS}/api/catalog/v1/oauth/tokens",
        data=body,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "Polaris-Realm": REALM},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read())
    t = payload.get("access_token")
    if not t:
        print("ERROR: no access token", payload, file=sys.stderr)
        sys.exit(1)
    return t


def wait_healthy(seconds=90):
    url = os.environ.get("POLARIS_HEALTH_URL", "http://localhost:8182/q/health")
    for i in range(seconds):
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                if resp.status == 200:
                    print("Polaris is healthy")
                    return
        except Exception:
            pass
        time.sleep(1)
    print("ERROR: Polaris did not become healthy", file=sys.stderr)
    sys.exit(1)


TABLES = {
    "sales_result": [
        ("order_id", "string", True),
        ("line_id", "string", True),
        ("product_id", "string", False),
        ("customer_id", "string", False),
        ("channel_id", "string", False),
        ("order_date", "date", False),
        ("qty", "long", False),
        ("net_amount", "double", False),
        ("cogs_amount", "double", False),
        ("on_time", "long", False),
    ],
    "orders": [
        ("order_id", "string", True),
        ("customer_id", "string", False),
        ("channel_id", "string", False),
        ("order_date", "date", False),
        ("status", "string", False),
        ("net_amount", "double", False),
        ("on_time", "long", False),
    ],
    "order_lines": [
        ("order_id", "string", True),
        ("line_id", "string", True),
        ("product_id", "string", False),
        ("qty", "long", False),
        ("unit_price", "double", False),
        ("line_amount", "double", False),
    ],
    "products": [
        ("product_id", "string", True),
        ("product_name", "string", False),
        ("category", "string", False),
        ("unit_cost", "double", False),
    ],
    "channels": [
        ("channel_id", "string", True),
        ("channel_name", "string", False),
        ("channel_type", "string", False),
    ],
    "customers": [
        ("customer_id", "string", True),
        ("customer_name", "string", False),
        ("segment", "string", False),
    ],
    "returns": [
        ("return_id", "string", True),
        ("order_id", "string", False),
        ("product_id", "string", False),
        ("return_date", "date", False),
        ("return_amount", "double", False),
        ("qty_returned", "long", False),
    ],
    "inventory_positions": [
        ("product_id", "string", True),
        ("on_hand", "long", False),
        ("units_sold_q3", "long", False),
    ],
}


def iceberg_schema(cols):
    fields = []
    for i, (name, typ, req) in enumerate(cols, start=1):
        fields.append({"id": i, "name": name, "required": req, "type": typ})
    return {"type": "struct", "fields": fields}


def main():
    wait_healthy()
    tok = token()
    print("Obtained access token")

    status, payload = request(
        "POST",
        f"{POLARIS}/api/management/v1/catalogs",
        tok,
        {
            "catalog": {
                "name": CATALOG,
                "type": "INTERNAL",
                "readOnly": False,
                "properties": {"default-base-location": "s3://ashgrove"},
                "storageConfigInfo": {
                    "storageType": "S3",
                    "allowedLocations": ["s3://ashgrove"],
                    "endpoint": "http://localhost:9000",
                    "endpointInternal": "http://rustfs:9000",
                    "pathStyleAccess": True,
                    "region": "us-west-2",
                },
            }
        },
    )
    if status in (200, 201):
        print(f"OK created catalog {CATALOG}")
    elif status in (409, 400) and "already" in json.dumps(payload).lower():
        print(f"OK catalog {CATALOG} already exists")
    elif status == 409:
        print(f"OK catalog {CATALOG} already exists")
    else:
        # A second run often returns 409 or a similar conflict
        print(f"catalog create HTTP {status}: {payload}")
        if status not in (200, 201, 409):
            # Continue if list shows it
            s2, listed = request("GET", f"{POLARIS}/api/management/v1/catalogs", tok)
            names = [c.get("name") for c in (listed.get("catalogs") or listed if isinstance(listed, list) else [])]
            if CATALOG not in json.dumps(listed):
                must(status, payload, (200, 201, 409), f"create catalog {CATALOG}")

    # Role + grant so the demo principal can manage content (root already can)
    request("POST", f"{POLARIS}/api/management/v1/principal-roles", tok, {"principalRole": {"name": "demo_role", "properties": {}}})
    request("POST", f"{POLARIS}/api/management/v1/catalogs/{CATALOG}/catalog-roles", tok, {"catalogRole": {"name": "demo_catalog_role", "properties": {}}})
    request("PUT", f"{POLARIS}/api/management/v1/principals/{CLIENT_ID}/principal-roles", tok, {"principalRole": {"name": "demo_role"}})
    request("PUT", f"{POLARIS}/api/management/v1/principal-roles/demo_role/catalog-roles/{CATALOG}", tok, {"catalogRole": {"name": "demo_catalog_role"}})
    request(
        "PUT",
        f"{POLARIS}/api/management/v1/catalogs/{CATALOG}/catalog-roles/demo_catalog_role/grants",
        tok,
        {"type": "catalog", "privilege": "CATALOG_MANAGE_CONTENT"},
    )

    status, payload = request(
        "POST",
        f"{POLARIS}/api/catalog/v1/{CATALOG}/namespaces",
        tok,
        {"namespace": [NAMESPACE], "properties": {}},
    )
    if status in (200, 201, 409):
        print(f"OK namespace {NAMESPACE} (HTTP {status})")
    else:
        must(status, payload, (200, 201, 409), f"create namespace {NAMESPACE}")

    for name, cols in TABLES.items():
        status, payload = request(
            "POST",
            f"{POLARIS}/api/catalog/v1/{CATALOG}/namespaces/{NAMESPACE}/tables",
            tok,
            {"name": name, "schema": iceberg_schema(cols)},
        )
        if status in (200, 201, 409):
            print(f"OK table {NAMESPACE}.{name} (HTTP {status})")
        else:
            must(status, payload, (200, 201, 409), f"create table {name}")

    status, payload = request(
        "GET", f"{POLARIS}/api/catalog/v1/{CATALOG}/namespaces/{NAMESPACE}/tables", tok
    )
    must(status, payload, (200,), "list tables")
    names = sorted(i["name"] for i in payload.get("identifiers") or [])
    print("tables:", ", ".join(names))
    missing = sorted(set(TABLES) - set(names))
    if missing:
        print("ERROR missing tables:", missing, file=sys.stderr)
        sys.exit(1)
    print("Bootstrap complete.")
    print(f"  Catalog:   {CATALOG}")
    print(f"  Namespace: {NAMESPACE}")
    print(f"  Console:   http://localhost:8080")
    print(f"  Explorer:  http://localhost:8280")
    print("  Client:    demo / local-demo  (local demo values only)")


if __name__ == "__main__":
    main()
