# SPDX-License-Identifier: MIT
"""Tiny MCP client for Saiku's MCP endpoint (JSON-RPC over HTTP POST /rest/saiku/api/mcp).

Uses the local demo password from SAIKU_ADMIN_PASSWORD or .runtime/saiku_admin_password.
The password is never printed.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("SAIKU_URL", "http://127.0.0.1:18085").rstrip("/")
CONNECTION = "Wrenfield Hotels"
MODEL = "wrenfield_hotel_kpis"


class SaikuMCP:
    def __init__(self) -> None:
        pw_file = ROOT / ".runtime" / "saiku_admin_password"
        self._pw = os.environ.get("SAIKU_ADMIN_PASSWORD") or (pw_file.read_text().strip() if pw_file.is_file() else "")
        if not self._pw:
            raise SystemExit("error: run ./run-local.sh first (no Saiku password)")
        self._jar = CookieJar()
        self._op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar))
        self._sid: str | None = None
        self._id = 0
        self._post_form("/rest/saiku/session", {"username": "admin", "password": self._pw})
        self.server = self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                               "clientInfo": {"name": "wrenfield-data-agent", "version": "1.0"}})

    def _xsrf(self) -> str:
        return next((c.value for c in self._jar if c.name == "XSRF-TOKEN"), "")

    def _post_form(self, path: str, form: dict) -> None:
        req = urllib.request.Request(BASE + path, data=urllib.parse.urlencode(form).encode(), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with self._op.open(req, timeout=30):
            pass

    def _rpc(self, method: str, params: dict) -> dict:
        self._id += 1
        headers = {"Content-Type": "application/json", "Accept": "application/json", "X-XSRF-TOKEN": self._xsrf(),
                   "Authorization": "Basic " + base64.b64encode(f"admin:{self._pw}".encode()).decode()}
        if self._sid:
            headers["Mcp-Session-Id"] = self._sid
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params}).encode()
        req = urllib.request.Request(BASE + "/rest/saiku/api/mcp", data=body, method="POST", headers=headers)
        try:
            with self._op.open(req, timeout=120) as resp:
                self._sid = resp.headers.get("Mcp-Session-Id") or self._sid
                payload = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            return {"error": f"HTTP {exc.code}"}
        if "error" in payload:
            return {"error": payload["error"]}
        return payload.get("result") or {}

    def get_ontology(self) -> dict:
        """REST: GET /rest/saiku/api/ai/ossie/ontology/{connection}/{model}"""
        url = f"{BASE}/rest/saiku/api/ai/ossie/ontology/{urllib.parse.quote(CONNECTION, safe='')}/{urllib.parse.quote(MODEL, safe='')}"
        req = urllib.request.Request(url, method="GET", headers={"X-XSRF-TOKEN": self._xsrf(), "Accept": "application/json"})
        with self._op.open(req, timeout=60) as resp:
            return json.loads(resp.read().decode())

    def list_tools(self) -> list[str]:
        return [t.get("name") for t in self._rpc("tools/list", {}).get("tools") or []]

    def call(self, name: str, arguments: dict) -> dict:
        result = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if "error" in result:
            return result
        if isinstance(result.get("structuredContent"), dict):
            return result["structuredContent"]
        for item in result.get("content") or []:
            if item.get("type") == "text":
                try:
                    return json.loads(item.get("text") or "{}")
                except json.JSONDecodeError:
                    return {"text": item.get("text")}
        return result
