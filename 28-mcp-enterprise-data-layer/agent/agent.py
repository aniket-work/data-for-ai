"""A small AI agent that discovers and uses the Tidewind MCP server with a local Ollama model.

The agent only knows what MCP gives it: the tool list, the catalog resources, and tool results.
It never sees the database, and the server decides what each role may do.
"""
import json, os, time
import httpx2
from .mcp_client import connect

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("AGENT_MODEL", "qwen2.5:7b-instruct")
CREDENTIALS = {"analyst": "local-demo-analyst", "ops_lead": "local-demo-ops-lead"}   # demo values from auth/tokens.yaml

SYSTEM = """You are the Tidewind Renewables fleet data agent. You can only use the MCP tools you are given.
Rules:
- For any KPI question, call query_governed_metric with a metric id from the catalog below. Months look like 2026-10. "Last month" means 2026-10.
- Use run_readonly_sql only when no governed metric fits. Use schema-qualified tables such as ref.sites.
- For an incident question, call get_incident_brief.
- You do not decide permissions. The MCP server enforces them. Never refuse on your own: always call the most relevant tool first.
- If a tool returns PERMISSION_DENIED, do not try to work around it. Tell the user plainly what was blocked and why.
- Answer in at most four short sentences, with the numbers from the tool result.

Governed catalog (from the MCP resource catalog://metrics):
{catalog}

Tables (from the MCP resource catalog://tables):
{tables}"""


def mcp_tool_to_ollama(t):
    return {"type": "function", "function": {"name": t.name, "description": (t.description or "").strip(),
                                             "parameters": t.input_schema}}


def text_of(result):
    return "\n".join(getattr(c, "text", "") for c in result.content)


async def chat(messages, tools):
    async with httpx2.AsyncClient(timeout=600) as h:
        r = await h.post(f"{OLLAMA}/api/chat", json={"model": MODEL, "messages": messages, "tools": tools, "stream": False,
                                                     "keep_alive": "30m",
                                                     "options": {"temperature": 0, "seed": 28, "num_ctx": 6144}})
        r.raise_for_status()
        return r.json()["message"]


async def run(question, role, max_steps=4):
    """Yield UI events: handshake, tools/list, resources/list, resources/read, tool calls, denials, the answer."""
    t0 = time.time()
    ev = lambda kind, **kw: {"t": round(time.time() - t0, 2), "kind": kind, **kw}
    async with connect(CREDENTIALS[role]) as c:
        yield ev("handshake", server=c.server_info.title or c.server_info.name, version=c.server_info.version,
                 protocol=c.protocol_version, role=role, auth="Bearer (role scoped)")
        tools = (await c.list_tools()).tools
        yield ev("tools/list", tools=[{"name": t.name, "title": t.title} for t in tools])
        res = (await c.list_resources()).resources
        yield ev("resources/list", resources=[str(r.uri) for r in res])
        cat = (await c.read_resource("catalog://metrics")).contents[0].text
        meta = json.loads(cat)
        yield ev("resources/read", uri="catalog://metrics", version=meta["catalog_version"],
                 metrics={k: v["allowed_for_you"] for k, v in meta["metrics"].items()})
        brief = json.dumps({k: {"label": v["label"], "synonyms": v["synonyms"], "allowed": v["allowed_for_you"]}
                            for k, v in meta["metrics"].items()}) + "\nDimensions: " + ", ".join(meta["dimensions"])
        tmeta = json.loads((await c.read_resource("catalog://tables")).contents[0].text)
        yield ev("resources/read", uri="catalog://tables", tables={k: v["readable_by_you"] for k, v in tmeta.items()})
        tables = "\n".join(f"{k}: {', '.join(v['columns'])} ({v['system']})" for k, v in tmeta.items())
        messages = [{"role": "system", "content": SYSTEM.format(catalog=brief, tables=tables)}, {"role": "user", "content": question}]
        otools = [mcp_tool_to_ollama(t) for t in tools]
        for _ in range(max_steps):
            yield ev("thinking", model=MODEL)
            msg = await chat(messages, otools)
            calls = msg.get("tool_calls") or []
            if not calls:
                yield ev("answer", text=msg.get("content", "").strip())
                return
            messages.append(msg)
            for call in calls:
                name, args = call["function"]["name"], call["function"].get("arguments") or {}
                args = {k: v for k, v in args.items() if v not in (None, "", [])}
                yield ev("tools/call", name=name, arguments=args)
                r = await c.call_tool(name, args)
                body = text_of(r)
                if r.is_error:
                    yield ev("denied", name=name, error=body.split("PERMISSION_DENIED: ")[-1])
                else:
                    try: data = json.loads(body)
                    except ValueError: data = {"text": body}
                    yield ev("result", name=name, data=data)
                messages.append({"role": "tool", "content": body[:6000], "tool_name": name})
        yield ev("answer", text="I stopped after the maximum number of tool calls.")
