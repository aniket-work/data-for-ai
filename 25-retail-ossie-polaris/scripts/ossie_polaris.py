#!/usr/bin/env python3
"""Shared helpers to register, load, update and drop an OSSIE semantic model in Polaris."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
POLARIS = os.environ.get("POLARIS_URL", "http://localhost:8181").rstrip("/")
REALM = os.environ.get("POLARIS_REALM", "POLARIS")
CLIENT_ID = os.environ.get("POLARIS_CLIENT_ID", "demo")
CLIENT_SECRET = os.environ.get("POLARIS_CLIENT_SECRET", "local-demo")
CATALOG = os.environ.get("POLARIS_CATALOG", "ashgrove")
NAMESPACE = os.environ.get("POLARIS_NAMESPACE", "retail")
MODEL = os.environ.get("POLARIS_MODEL", "ashgrove_retail")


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
        return json.loads(resp.read())["access_token"]


def request(method: str, url: str, tok: str, body=None):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Accept": "application/json", "Authorization": f"Bearer {tok}", "Polaris-Realm": REALM}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return exc.code, parsed


def models_url(name: str | None = None) -> str:
    base = f"{POLARIS}/api/catalog/polaris/v1/{CATALOG}/namespaces/{NAMESPACE}/semantic-models"
    return f"{base}/{name}" if name else base


def load_package():
    sm = yaml.safe_load((ROOT / "ossie" / "semantic_model.yaml").read_text())
    ont = yaml.safe_load((ROOT / "ossie" / "ontology.yaml").read_text())
    mapping = yaml.safe_load((ROOT / "ossie" / "mapping.yaml").read_text())
    return sm, ont, mapping


def document_from(sm: dict) -> dict:
    version = sm.get("version") or "0.3.0.dev0"
    return {"version": version, "semantic_model": json.dumps(sm, separators=(",", ":"))}
