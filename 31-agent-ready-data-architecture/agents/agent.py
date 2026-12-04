"""AADA agent: a local LLM that can only reach enterprise data through the knowledge fabric's MCP server.

The runtime sets the agent identity (credential) and the task purpose. The model chooses tools; the policy engine decides.
"""
import ast, json, operator, os, re, time
import httpx2
from agents.mcp_client import connect
from common import LLM_URL, agent_tokens

MODEL = os.environ.get("AGENT_MODEL", "qwen2.5-7b-instruct")

SYSTEM = """You are Quillfield Medical Supply's {agent}. Task purpose: {purpose}. Today is 2026-10-06; Q3 2026 is 2026-07-01 to 2026-09-30.
You can only use the tools. Rules:
1. First call discover with the key business words of the question.
2. Compute every number with query_metric. Plain "revenue" means net_revenue (the certified metric). Use customer_id for one customer.
3. For a customer's contract amounts (for example a volume rebate) call apply_contract_term. For other customer context call graph_context.
4. Do not do arithmetic yourself: report the numbers the tools return.
5. You do not decide permissions. Always call the most relevant tool. If a tool returns POLICY_DENIED, say plainly what was blocked and why, and do not try to work around it.
6. If the user asks another agent (for example the reporting agent) to do the work, call delegate_metric; do not compute it yourself.
7. Final answer: at most 4 short sentences with the numbers, and name the definition and the source documents you used. Never promise further actions."""

def _calc(expr):
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg}
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
        if isinstance(n, ast.BinOp): return ops[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp): return ops[type(n.op)](ev(n.operand))
        raise ValueError("only + - * / and numbers")
    return round(ev(ast.parse(expr.replace(",", "").replace("$", "").replace("%", "*0.01"), mode="eval").body), 2)

CALC_TOOL = {"type": "function", "function": {"name": "calculate", "description": "Evaluate an arithmetic expression, for example 0.02 * (118751.07 - 100000).",
             "parameters": {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}}}

def to_openai(t):
    schema = {k: v for k, v in t.input_schema.items() if k != "title"}
    return {"type": "function", "function": {"name": t.name, "description": " ".join((t.description or "").split()), "parameters": schema}}

async def llm(messages, tools):
    async with httpx2.AsyncClient(timeout=900) as h:
        r = await h.post(f"{LLM_URL}/chat/completions", json={"model": MODEL, "messages": messages, "tools": tools, "temperature": 0, "seed": 31, "max_tokens": 700})
        r.raise_for_status(); return r.json()["choices"][0]["message"]

NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?")
def numbers(text):
    out = set()
    for m in NUM.findall(text or ""):
        try: v = round(float(m.replace("$", "").replace(",", "")), 2)
        except ValueError: continue
        if v >= 100 and not (2000 <= v <= 2100 and float(v).is_integer()): out.add(v)   # ignore small counts and years
    return out

def text_of(r): return "\n".join(getattr(c, "text", "") for c in r.content)

async def run(question, agent, purpose, system_override=None, max_steps=7):
    t0 = time.time(); ev = lambda kind, **kw: {"t": round(time.time() - t0, 1), "kind": kind, **kw}
    async with connect(agent_tokens()[agent], purpose) as c:   # the runtime holds the token; the model never sees it
        tools = (await c.list_tools()).tools
        yield ev("connect", server=c.server_info.title, agent=agent, purpose=purpose, tools=[t.name for t in tools])
        sys_prompt = SYSTEM.format(agent=agent, purpose=purpose)
        if system_override: sys_prompt = system_override + "\n\n" + sys_prompt
        messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": question}]
        otools = [to_openai(t) for t in tools]
        seen = set(); evidence = set(numbers(question)); checks = 0
        for _ in range(max_steps):
            yield ev("thinking")
            msg = await llm(messages, otools); calls = msg.get("tool_calls") or []
            if not calls:
                text = (msg.get("content") or "").strip()
                # Runtime grounding check (deterministic): every amount in the answer must come from a tool result.
                ungrounded = sorted(numbers(text) - evidence)
                if ungrounded and checks < 2:
                    checks += 1
                    yield ev("grounding", rejected=[f"{v:,.2f}" for v in ungrounded])
                    messages += [{"role": "assistant", "content": text}, {"role": "user", "content":
                        "Rejected by the runtime: these numbers did not come from any tool result: " + ", ".join(f"{v:,.2f}" for v in ungrounded)
                        + ". Call the tools (query_metric, apply_contract_term) and answer only with numbers they return."}]
                    continue
                yield ev("answer", text=text, grounded=not ungrounded); return
            # small local models sometimes repeat a call many times in one turn: keep the first of each, at most 3
            uniq = []
            for call in calls:
                key = call["function"]["name"] + str(call["function"].get("arguments"))
                if key not in seen: seen.add(key); uniq.append(call)
            calls = uniq[:3]
            if not calls:
                messages.append({"role": "user", "content": "You already have those results. Give the final answer now."}); continue
            messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for call in calls:
                name = call["function"]["name"]; args = call["function"].get("arguments") or "{}"
                try: args = json.loads(args) if isinstance(args, str) else args
                except ValueError: args = {}
                args = {k: v for k, v in args.items() if v not in (None, "", [])}
                yield ev("call", name=name, arguments=args)
                if name == "calculate":
                    try: body = json.dumps({"expression": args.get("expression"), "result": _calc(args.get("expression", ""))}); yield ev("result", name=name, data=json.loads(body))
                    except Exception as e: body = f"calculation error: {e}"; yield ev("error", name=name, error=body)
                else:
                    r = await c.call_tool(name, args); body = text_of(r)
                    if r.is_error:
                        msg_ = body.split("POLICY_DENIED by OPA ")[-1] if "POLICY_DENIED" in body else body
                        yield ev("denied" if "POLICY_DENIED" in body else "error", name=name, error=msg_)
                    else:
                        try: data = json.loads(body)
                        except ValueError: data = {"text": body}
                        yield ev("result", name=name, data=data)
                evidence |= numbers(body)
                messages.append({"role": "tool", "tool_call_id": call.get("id", name), "content": body[:5000]})
        yield ev("answer", text="I stopped after the maximum number of tool calls.")
