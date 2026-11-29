#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Smoke the three insurance KPIs through Saiku's OSSIE AI Query API."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ROOT / "checks" / "expected_kpis.json"
OUT = ROOT / "checks" / "saiku_results.json"
BASE = "http://127.0.0.1:18080"
USER = "admin"
PW_FILE = ROOT / ".runtime" / "saiku_admin_password"


def _password() -> str:
    """Local demo password: SAIKU_ADMIN_PASSWORD or the file run-local.sh generated (never printed)."""
    pw = os.environ.get("SAIKU_ADMIN_PASSWORD") or (PW_FILE.read_text().strip() if PW_FILE.is_file() else "")
    if not pw:
        raise SystemExit("error: set SAIKU_ADMIN_PASSWORD or run ./run-local.sh first")
    return pw
REQUIRED = ("open_claims_count", "avg_settlement_days", "sla_breach_rate")


def _request(
    opener: urllib.request.OpenerDirector,
    method: str,
    url: str,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with opener.open(req, timeout=60) as resp:
            return resp.getcode() or 200, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def main() -> int:
    expected_doc = json.loads(EXPECTED.read_text(encoding="utf-8"))
    expected_metrics = expected_doc.get("metrics") or expected_doc
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    code, _ = _request(
        opener,
        "POST",
        f"{BASE}/rest/saiku/session",
        data=urllib.parse.urlencode(
            {"username": USER, "password": _password()}
        ).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if code != 200:
        print(f"error: Saiku login failed HTTP {code}", file=sys.stderr)
        return 1

    xsrf = next((c.value for c in jar if c.name == "XSRF-TOKEN"), "")
    body = json.dumps(
        {
            "connection": "Insurance Claims SLA",
            "model": "insurance_claims_sla",
            "values": [{"metric": name} for name in REQUIRED],
        }
    ).encode()
    code, raw = _request(
        opener,
        "POST",
        f"{BASE}/rest/saiku/api/ai/ossie/query",
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-XSRF-TOKEN": xsrf,
        },
    )
    if code != 200:
        print(f"error: OSSIE query HTTP {code}: {raw[:500]!r}", file=sys.stderr)
        return 1

    payload = json.loads(raw.decode())
    records = payload.get("records") or []
    if not records:
        print("error: empty Saiku result", file=sys.stderr)
        return 1
    row = records[0]
    metrics: dict[str, dict[str, float]] = {}
    ok = True
    for name in REQUIRED:
        cell = row.get(name) or {}
        got = float(cell.get("value"))
        spec = expected_metrics[name]
        exp = float(spec.get("expected", spec.get("value")))
        tol = float(spec.get("tolerance", 0.0))
        metrics[name] = {"value": got}
        status = "ok" if abs(got - exp) <= tol else "FAIL"
        if status != "ok":
            ok = False
        print(f"{status} {name}: got={got} expected={exp} (±{tol})")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(
            {
                "ui": f"{BASE}/ui/",
                "api": f"{BASE}/rest/saiku/api/ai/ossie/query",
                "metrics": metrics,
                "raw": payload,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"ok  wrote {os.path.relpath(OUT)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
