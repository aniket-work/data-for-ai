"""Minimal MCP client (Streamable HTTP, JSON-RPC) for the DataSQRL server."""
import json, os, httpx

MCP_URL = os.environ.get("RECON_MCP_URL", "http://127.0.0.1:8833/v1/mcp")
HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
_id = 0

def _rpc(method, params):
    global _id
    _id += 1
    r = httpx.post(MCP_URL, headers=HEADERS, timeout=30,
                   json={"jsonrpc": "2.0", "id": _id, "method": method, "params": params})
    r.raise_for_status()
    text = r.text
    if text.startswith("event:") or text.startswith("data:"):  # SSE framing
        text = "\n".join(l[5:] for l in text.splitlines() if l.startswith("data:"))
    msg = json.loads(text)
    if "error" in msg:
        raise RuntimeError(msg["error"])
    return msg["result"]

def list_tools():
    return _rpc("tools/list", {})["tools"]

def call_tool(name, args):
    res = _rpc("tools/call", {"name": name, "arguments": args})
    if res.get("isError"):
        raise RuntimeError(res["content"][0]["text"])
    data = json.loads(res["content"][0]["text"])
    if isinstance(data, dict): data = data.get("data", data)
    # GraphQL-shaped payload: {"ReconBreaks": [...]}
    if isinstance(data, dict) and len(data) == 1:
        data = next(iter(data.values()))
    return data or []
