"""Four ways to give the same small local agent context, plus a combined route.
skill  : the agent sees skill names + descriptions, picks one, then loads its SKILL.md (a reusable procedure)
mcp    : the agent calls live tools on an MCP server (describe_schema, run_sql over SQLite)
rag    : retrieve the top 4 document chunks by embedding similarity
memory : recall the top 4 facts saved from earlier sessions
combined: all of the above as tools; the agent decides what to use"""
import os, json, glob, re, sys, asyncio
import numpy as np
from .common import ROOT, SYSTEM, Meter, chat, embed
# ---------------------------------------------------------------- skills
def skills():
    out = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md"))):
        txt = open(p).read(); fm = txt.split("---")[1]
        name = re.search(r"name:\s*(.+)", fm).group(1).strip(); desc = re.search(r"description:\s*(.+)", fm).group(1).strip()
        out[name] = dict(description=desc, body=txt.split("---", 2)[2].strip())
    return out
def skill_index(): return "\n".join(f"- {n}: {s['description']}" for n, s in skills().items())
def route_skill(q, m, seed=1):
    pick = chat([{"role": "system", "content": "You choose which skill to load. Available skills:\n" + skill_index() +
                  "\nReply with only the skill name, or NONE if no skill fits."}, {"role": "user", "content": q}], m, max_tokens=12, seed=seed)["content"].strip()
    name = next((n for n in skills() if n in pick), None); m.trace.append(("load_skill", name or "NONE"))
    ctx = f"Skill loaded ({name}):\n{skills()[name]['body']}" if name else "No skill loaded."
    return chat([{"role": "system", "content": SYSTEM + "\n\n" + ctx}, {"role": "user", "content": q}], m, seed=seed)["content"].strip()
# ---------------------------------------------------------------- RAG
IDX = os.path.join(ROOT, "rag_index.npz")
def chunks():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "docs", "*.md"))):
        txt = open(p).read(); title = txt.splitlines()[0].lstrip("# ").strip()
        for part in re.split(r"\n(?=## )", txt):
            body = part.strip()
            if body.startswith("# "): body = "\n".join(body.splitlines()[1:]).strip()
            if body: out.append(dict(doc=os.path.basename(p), text=f"[{title}]\n{body}"))
    return out
def build_index():
    cs = chunks(); v = embed([c["text"] for c in cs]); np.savez(IDX, v=v, meta=json.dumps(cs)); return len(cs)
def search_docs(q, k=4):
    if not os.path.exists(IDX): build_index()
    z = np.load(IDX); v = z["v"]; meta = json.loads(str(z["meta"])); s = v @ embed([q])[0]
    return [meta[i] | dict(score=float(s[i])) for i in np.argsort(-s)[:k]]
def route_rag(q, m, seed=1):
    hits = search_docs(q); m.trace.append(("search_docs", ", ".join(f"{h['doc']} {h['score']:.2f}" for h in hits)))
    ctx = "\n\n".join(h["text"] for h in hits)
    return chat([{"role": "system", "content": SYSTEM + "\n\nRetrieved documents:\n" + ctx}, {"role": "user", "content": q}], m, seed=seed)["content"].strip()
# ---------------------------------------------------------------- memory
MEM = [os.path.join(ROOT, "memory", "past_sessions.jsonl"), os.path.join(ROOT, "memory", "new_sessions.jsonl")]
def memories():
    out = []
    for p in MEM:
        if os.path.exists(p): out += [json.loads(l) for l in open(p) if l.strip()]
    return out
def recall_memory(q, k=4):
    ms = memories(); v = embed([f"{x['fact']}" for x in ms]); s = v @ embed([q])[0]
    return [ms[i] | dict(score=float(s[i])) for i in np.argsort(-s)[:k]]
def remember(transcript, m):
    """Write path: the model extracts durable facts from a finished session; we append them with today's date."""
    r = chat([{"role": "system", "content": "Extract durable facts worth remembering for future sessions (decisions, preferences, agreements). "
               "Return a JSON list of short strings. Skip small talk and one-off questions."}, {"role": "user", "content": transcript}], m, max_tokens=200)["content"]
    try: facts = json.loads(r[r.find("["):r.rfind("]") + 1])
    except Exception: facts = []
    with open(MEM[1], "a") as f:
        for x in facts: f.write(json.dumps({"date": "2026-12-14", "fact": x}) + "\n")
    return facts
def route_memory(q, m, seed=1):
    hits = recall_memory(q); m.trace.append(("recall_memory", ", ".join(f"{h['date']} {h['score']:.2f}" for h in hits)))
    ctx = "\n".join(f"- ({h['date']}) {h['fact']}" for h in hits)
    return chat([{"role": "system", "content": SYSTEM + "\n\nMemories from earlier sessions:\n" + ctx}, {"role": "user", "content": q}], m, seed=seed)["content"].strip()
# ---------------------------------------------------------------- MCP (live tools)
class McpTools:
    """Opens one stdio session to mcp_server.py and exposes its tools in OpenAI tool format."""
    async def __aenter__(self):
        from contextlib import AsyncExitStack
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self._stack = AsyncExitStack(); await self._stack.__aenter__()
        r, w = await self._stack.enter_async_context(stdio_client(StdioServerParameters(command=sys.executable, args=[os.path.join(ROOT, "mcp_server.py")])))
        self._s = await self._stack.enter_async_context(ClientSession(r, w)); await self._s.initialize()
        self.tools = [{"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema}}
                      for t in (await self._s.list_tools()).tools]
        return self
    async def call(self, name, args):
        res = await self._s.call_tool(name, args); return "\n".join(getattr(c, "text", "") for c in res.content)
    async def __aexit__(self, *a):
        await self._stack.__aexit__(*a)
LOCAL_TOOLS = [
 {"type": "function", "function": {"name": "load_skill", "description": "Load a skill (a reusable procedure) by name.", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
 {"type": "function", "function": {"name": "search_docs", "description": "Search company documents: policies, guides, reports.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
 {"type": "function", "function": {"name": "recall_memory", "description": "Recall facts, decisions and preferences saved from earlier sessions.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}}]
async def tool_loop(q, m, mcp, tools, system, seed=1, steps=6):
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": q}]
    for step in range(steps):
        msg = chat(msgs, m, tools=tools, seed=seed)
        calls = msg.get("tool_calls") or []
        if not calls: return (msg.get("content") or "").strip()
        msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            name = c["function"]["name"]
            try: args = json.loads(c["function"].get("arguments") or "{}")
            except Exception: args = {}
            if name == "load_skill": out = skills().get(args.get("name", ""), {}).get("body", "error: unknown skill. Available: " + ", ".join(skills()))
            elif name == "search_docs": out = "\n\n".join(h["text"] for h in search_docs(args.get("query", q)))
            elif name == "recall_memory": out = "\n".join(f"- ({h['date']}) {h['fact']}" for h in recall_memory(args.get("query", q)))
            else: out = await mcp.call(name, args)
            m.trace.append((name, json.dumps(args)[:140])); msgs.append({"role": "tool", "tool_call_id": c.get("id", name), "content": out[:2500]})
    return (chat(msgs, m, seed=seed).get("content") or "").strip()
async def route_mcp(q, m, mcp, seed=1):
    return await tool_loop(q, m, mcp, mcp.tools, SYSTEM + "\nYou start with no data. Call describe_schema, then run_sql, to read the live database before answering.", seed)
async def route_combined(q, m, mcp, seed=1):
    """Router + tools: the model first picks which kinds of context the question needs, we fetch them,
    and if it picked live data it then runs the same MCP tool loop with that context already in its prompt."""
    pick = chat([{"role": "system", "content": "Pick the context sources this question needs. Sources:\n"
                  "- data: the live database (stock, orders, subscriptions, prices, sales), via MCP tools\n"
                  "- docs: company documents (policies, shipping, returns, brewing guide, reports)\n"
                  "- memory: earlier sessions (decisions, preferences, customer agreements, team nicknames)\n"
                  "- skill:<name>: a procedure or definition. Skills:\n" + skill_index() +
                  "\nReply with a comma separated list only, for example: skill:net-revenue, data"}, {"role": "user", "content": q}], m, max_tokens=30, seed=seed)["content"].lower()
    ctx = []
    for n in skills():
        if n in pick: ctx.append(f"Skill loaded ({n}):\n{skills()[n]['body']}"); m.trace.append(("load_skill", n))
    if "docs" in pick:
        hits = search_docs(q); ctx.append("Retrieved documents:\n" + "\n\n".join(h["text"] for h in hits)); m.trace.append(("search_docs", hits[0]["doc"]))
    if "memory" in pick:
        hits = recall_memory(q); ctx.append("Memories from earlier sessions:\n" + "\n".join(f"- ({h['date']}) {h['fact']}" for h in hits)); m.trace.append(("recall_memory", hits[0]["date"]))
    sysm = SYSTEM + ("\n\n" + "\n\n".join(ctx) if ctx else "")
    if "data" in pick or not ctx:   # nothing recognised: fall back to live data
        return await tool_loop(q, m, mcp, mcp.tools, sysm + "\nYou start with no live data. Call describe_schema, then run_sql, to read the live database before answering.", seed)
    return chat([{"role": "system", "content": sysm}, {"role": "user", "content": q}], m, seed=seed)["content"].strip()
ROUTES = ["skill", "mcp", "rag", "memory", "combined"]
async def ask(route, q, mcp=None, seed=1):
    m = Meter()
    if route == "skill": a = route_skill(q, m, seed)
    elif route == "rag": a = route_rag(q, m, seed)
    elif route == "memory": a = route_memory(q, m, seed)
    elif route == "mcp": a = await route_mcp(q, m, mcp, seed)
    else: a = await route_combined(q, m, mcp, seed)
    return dict(route=route, answer=a, tokens=m.tokens, prompt_tokens=m.prompt, completion_tokens=m.completion, calls=m.calls, seconds=m.secs(), trace=m.trace)
