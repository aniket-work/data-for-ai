#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read the deployed OSSIE ontology from Saiku (REST + MCP) and optionally ask a local LLM.

Saiku makes the ontology accessible to agents for understanding business concepts.
It does not run an OWL reasoner and it does not execute regulatory rules.

Authentication uses the local demo password from SAIKU_ADMIN_PASSWORD or
.runtime/saiku_admin_password (never printed).
"""

from __future__ import annotations

import argparse
import re
import textwrap
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("SAIKU_URL", "http://127.0.0.1:18084").rstrip("/")
USER = "admin"
PW_FILE = ROOT / ".runtime" / "saiku_admin_password"
EXPECTED = ROOT / "checks" / "expected_ontology.json"
OUT_API = ROOT / "checks" / "ontology_api.json"
OUT_MCP = ROOT / "checks" / "ontology_mcp.json"
OUT_ANSWER = ROOT / "checks" / "ontology_answer.md"


def _password() -> str:
    pw = os.environ.get("SAIKU_ADMIN_PASSWORD") or (PW_FILE.read_text().strip() if PW_FILE.is_file() else "")
    if not pw:
        raise SystemExit("error: set SAIKU_ADMIN_PASSWORD or run ./run-local.sh first")
    return pw


def _request(opener, method, url, *, data=None, headers=None) -> tuple[int, bytes, dict]:
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with opener.open(req, timeout=60) as resp:
            return resp.getcode() or 200, resp.read(), dict(resp.headers.items())
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers.items()) if exc.headers else {}


def _session(opener, jar: CookieJar, password: str) -> str:
    code, _, _ = _request(
        opener,
        "POST",
        f"{BASE}/rest/saiku/session",
        data=urllib.parse.urlencode({"username": USER, "password": password}).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if code != 200:
        raise SystemExit(f"error: Saiku login failed HTTP {code}")
    return next((c.value for c in jar if c.name == "XSRF-TOKEN"), "")


def _concept_name(entry) -> str:
    if not isinstance(entry, dict):
        return ""
    concept = entry.get("concept")
    if isinstance(concept, dict):
        return str(concept.get("name") or concept.get("concept") or "")
    return str(concept or "")


def _extends(entry) -> list[str]:
    if not isinstance(entry, dict):
        return []
    concept = entry.get("concept") if isinstance(entry.get("concept"), dict) else entry
    ext = (concept or {}).get("extends") if isinstance(concept, dict) else entry.get("extends")
    if ext is None:
        return []
    if isinstance(ext, str):
        return [ext]
    return [str(x) for x in ext]


def _verbalizations(entry) -> list[str]:
    out: list[str] = []
    rels = []
    if isinstance(entry, dict):
        if isinstance(entry.get("relationships"), list):
            rels = entry["relationships"]
        elif isinstance(entry.get("concept"), dict) and isinstance(entry["concept"].get("relationships"), list):
            rels = entry["concept"]["relationships"]
    for rel in rels:
        if isinstance(rel, dict):
            for v in rel.get("verbalizes") or []:
                out.append(str(v))
    return out


def check_ontology(payload: dict, expected: dict, label: str) -> bool:
    ontology = payload.get("ontology") or []
    names = [_concept_name(e) for e in ontology]
    ok = True
    min_c = int(expected.get("min_concepts") or 1)
    if len(ontology) < min_c:
        print(f"FAIL {label}: only {len(ontology)} concepts (need >= {min_c})", file=sys.stderr)
        ok = False
    else:
        print(f"ok  {label}: {len(ontology)} concepts")
    for req in expected.get("required_concepts") or []:
        if req not in names:
            print(f"FAIL {label}: missing concept {req}", file=sys.stderr)
            ok = False
    by_name = {_concept_name(e): e for e in ontology}
    for child, parent in (expected.get("required_extends") or {}).items():
        entry = by_name.get(child)
        if parent not in _extends(entry or {}):
            # Some payloads nest extends on concept.type objects; also search raw JSON text.
            raw = json.dumps(entry or {})
            if parent not in raw:
                print(f"FAIL {label}: {child} does not extend {parent}", file=sys.stderr)
                ok = False
            else:
                print(f"ok  {label}: {child} extends {parent}")
        else:
            print(f"ok  {label}: {child} extends {parent}")
    verbs = []
    for e in ontology:
        verbs.extend(_verbalizations(e))
    for v in expected.get("required_verbalizations") or []:
        if v not in verbs:
            print(f"FAIL {label}: missing verbalization {v!r}", file=sys.stderr)
            ok = False
        else:
            print(f"ok  {label}: verbalization {v!r}")
    return ok


def fetch_rest(opener, xsrf: str, connection: str, model: str) -> dict:
    conn_q = urllib.parse.quote(connection, safe="")
    model_q = urllib.parse.quote(model, safe="")
    url = f"{BASE}/rest/saiku/api/ai/ossie/ontology/{conn_q}/{model_q}"
    code, raw, _ = _request(opener, "GET", url, headers={"X-XSRF-TOKEN": xsrf, "Accept": "application/json"})
    if code != 200:
        raise SystemExit(f"error: ontology REST HTTP {code}: {raw[:500]!r}")
    payload = json.loads(raw.decode())
    print(f"ok  REST GET {url}")
    return payload


def mcp_call(opener, xsrf: str, password: str, method: str, params: dict | None, session_id: str | None, rpc_id: int):
    body = {"jsonrpc": "2.0", "id": rpc_id, "method": method}
    if params is not None:
        body["params"] = params
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-XSRF-TOKEN": xsrf,
        "Authorization": "Basic " + base64.b64encode(f"{USER}:{password}".encode()).decode(),
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    code, raw, resp_headers = _request(
        opener,
        "POST",
        f"{BASE}/rest/saiku/api/mcp",
        data=json.dumps(body).encode(),
        headers=headers,
    )
    if code != 200:
        raise SystemExit(f"error: MCP {method} HTTP {code}: {raw[:500]!r}")
    new_sid = resp_headers.get("Mcp-Session-Id") or resp_headers.get("mcp-session-id") or session_id
    payload = json.loads(raw.decode())
    if "error" in payload:
        raise SystemExit(f"error: MCP {method} RPC error: {payload['error']}")
    return payload.get("result") or {}, new_sid


def fetch_mcp(opener, xsrf: str, password: str, connection: str, model: str) -> tuple[dict, list[str]]:
    init, sid = mcp_call(
        opener,
        xsrf,
        password,
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "halden-graphrag-demo", "version": "1.0"},
        },
        None,
        1,
    )
    print(f"ok  MCP initialize (server={((init.get('serverInfo') or {}).get('name') or 'saiku')})")
    listed, sid = mcp_call(opener, xsrf, password, "tools/list", {}, sid, 2)
    tools = [t.get("name") for t in (listed.get("tools") or []) if isinstance(t, dict)]
    print("ok  MCP tools/list: " + ", ".join(tools))
    if "describe_ossie_ontology" not in tools:
        raise SystemExit("error: describe_ossie_ontology is not in MCP tools/list")
    result, sid = mcp_call(
        opener,
        xsrf,
        password,
        "tools/call",
        {"name": "describe_ossie_ontology", "arguments": {"connection": connection, "model": model}},
        sid,
        3,
    )
    # MCP tool results are often {content:[{type:text,text: "...json..."}], structuredContent?: ...}
    payload = result.get("structuredContent") or result
    if "ontology" not in payload:
        for item in result.get("content") or []:
            if isinstance(item, dict) and item.get("type") == "text":
                try:
                    payload = json.loads(item.get("text") or "{}")
                    break
                except json.JSONDecodeError:
                    continue
    if "ontology" not in payload:
        raise SystemExit(f"error: MCP describe_ossie_ontology returned no ontology key: {list(result)[:8]}")
    print("ok  MCP describe_ossie_ontology")
    return payload, tools


def discover_llm() -> tuple[str, str, str] | None:
    """Return (base_url, model, api_key) of a local OpenAI-compatible LLM, or None."""
    key = os.environ.get("LLM_API_KEY") or "local"
    candidates = []
    if os.environ.get("LLM_BASE_URL"):
        candidates.append(os.environ["LLM_BASE_URL"].rstrip("/"))
    candidates += ["http://127.0.0.1:8094/v1", "http://127.0.0.1:11434/v1"]  # llama.cpp, Ollama
    for url in candidates:
        try:
            req = urllib.request.Request(url + "/models", headers={"Authorization": f"Bearer {key}"})
            with urllib.request.urlopen(req, timeout=2) as resp:
                data = json.loads(resp.read().decode())
            models = [m.get("id") or m.get("name") for m in (data.get("data") or data.get("models") or [])]
            chosen = os.environ.get("LLM_MODEL") or next((m for m in models if m), "")
            if chosen:
                print(f"ok  local LLM at {url} model={Path(chosen).name}")
                return url, chosen, key
        except Exception:
            continue
    return None


def compact_ontology(ontology: dict) -> dict:
    """Keep concept names, identifiers, and verbalized links; drop bulky role wrappers."""
    out = []
    for entry in ontology.get("ontology") or ontology.get("concepts") or []:
        concept = entry.get("concept") if isinstance(entry, dict) else entry
        if isinstance(concept, dict):
            item = {"name": concept.get("name"), "type": concept.get("type")}
            if concept.get("identify_by"):
                item["identify_by"] = concept["identify_by"]
        else:
            item = {"name": concept}
        rels = []
        for rel in (entry.get("relationships") or []) if isinstance(entry, dict) else []:
            if not isinstance(rel, dict):
                continue
            names = [r.get("concept") for r in (rel.get("roles") or []) if isinstance(r, dict) and r.get("concept")]
            slim = {"name": rel.get("name"), "to": [n for n in names if n and n != "String"]}
            if rel.get("verbalizes"):
                slim["verbalizes"] = rel["verbalizes"]
            if not slim["to"]:
                slim.pop("to", None)
            rels.append(slim)
        if rels:
            item["relationships"] = rels
        out.append(item)
    return {"connection": ontology.get("connection"), "model": ontology.get("model"), "concepts": out}


def ask_llm(base_url: str, model: str, api_key: str, ontology: dict, question: str) -> str:
    system = (
        "You are helping a learner understand the product and quality ontology of Halden Cycleworks, a fictional e-bike company. "
        "Answer only from the OSSIE ontology JSON the user provides. "
        "Explain concepts and verbalized relationships clearly, step by step. "
        "Do not claim that Saiku inferred or reasoned over the data; Saiku only returned this ontology for you to read. "
        "Do not invent concepts that are not in the JSON. Quote the verbalized relationships you use. "
        "Answer in plain text without markdown headings. Keep the answer under 120 words."
    )
    user = (
        "Here is the ontology returned by Saiku's AI API for the deployed OSSIE package:\n\n"
        f"```json\n{json.dumps(compact_ontology(ontology), indent=2)}\n```\n\n"
        f"Question: {question}"
    )
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
        }
    ).encode()
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:800]
        raise RuntimeError(f"LLM HTTP {exc.code}: {detail}") from exc
    return str(data["choices"][0]["message"]["content"]).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-llm", action="store_true", help="Skip the local LLM question")
    parser.add_argument("--question", default="", help="Override the default ontology question")
    args = parser.parse_args()
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    connection = expected.get("connection") or "Halden Warranty"
    model = expected.get("model") or "halden_warranty"
    question = args.question or expected.get("question") or "What business concepts are defined in this ontology?"

    password = _password()
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    xsrf = _session(opener, jar, password)

    rest = fetch_rest(opener, xsrf, connection, model)
    OUT_API.parent.mkdir(parents=True, exist_ok=True)
    OUT_API.write_text(json.dumps(rest, indent=2) + "\n", encoding="utf-8")
    ok = check_ontology(rest, expected, "REST")

    try:
        mcp_payload, tools = fetch_mcp(opener, xsrf, password, connection, model)
        OUT_MCP.write_text(json.dumps({"tools": tools, "ontology": mcp_payload}, indent=2) + "\n", encoding="utf-8")
        ok = check_ontology(mcp_payload, expected, "MCP") and ok
        rest_names = sorted(_concept_name(e) for e in (rest.get("ontology") or []))
        mcp_names = sorted(_concept_name(e) for e in (mcp_payload.get("ontology") or []))
        if rest_names != mcp_names:
            print("FAIL REST and MCP concept lists differ", file=sys.stderr)
            ok = False
        else:
            print("ok  REST and MCP concept lists match")
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        ok = False

    if not args.no_llm:
        llm = discover_llm()
        if not llm:
            print(
                "note: no local LLM reached (tried llama.cpp :8094 and Ollama :11434). "
                "API/MCP checks still ran. Set LLM_BASE_URL and LLM_MODEL, or start a local model."
            )
        else:
            base_url, llm_model, api_key = llm
            answer = ask_llm(base_url, llm_model, api_key, rest, question)
            OUT_ANSWER.write_text(
                f"# Ontology question (answered from Saiku's AI API payload)\n\n"
                f"**Question:** {question}\n\n"
                f"**Model:** {llm_model} (local)\n\n"
                f"{answer}\n",
                encoding="utf-8",
            )
            shown = re.sub(r"\*\*([^*]+)\*\*", r"\1", answer)
            shown = re.sub(r"\*([^*]+)\*", r"\1", shown)
            shown = "\n\n".join(textwrap.fill(para, width=108) for para in shown.split("\n\n"))
            print("ok  wrote", os.path.relpath(OUT_ANSWER))
            print("--- answer ---")
            print(shown)
            print("--------------")

    print(f"ok  wrote {os.path.relpath(OUT_API)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
