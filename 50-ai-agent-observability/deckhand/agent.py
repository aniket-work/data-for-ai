"""Deckhand: Copperwick Ferries' support agent (local Qwen3 4B via llama.cpp).

Four tools, one memory lookup, one policy retriever, at most 6 steps.
Every step is an OpenTelemetry span using the GenAI semantic conventions
(gen_ai.*). We also add the OpenInference keys Phoenix reads today
(openinference.*, llm.*, input.value, output.value).
"""
import json, logging, os, re, time
from pathlib import Path
import requests
from openai import OpenAI
from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
POLICIES = json.loads((DATA / "policies.json").read_text())
SAILINGS = json.loads((DATA / "sailings.json").read_text())
MEMORY = json.loads((DATA / "customer_memory.json").read_text())
BOOKING_API = os.getenv("BOOKING_API", "http://127.0.0.1:18750")
LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:8901/v1")
MODEL = os.getenv("LLM_MODEL", "qwen3-4b")
MAX_STEPS = 6
FIXED = os.getenv("DECKHAND_FIXES") == "1"   # the three fixes the traces pointed to (see README)

log = logging.getLogger("deckhand")
tracer = trace.get_tracer("copperwick.deckhand", "0.5.0")
llm = OpenAI(base_url=LLM_URL, api_key="not-needed-locally")

SYSTEM = ("You are Deckhand, the support assistant for Copperwick Ferries. "
          "Use the tools to look things up: when the customer gives a booking reference, call lookup_booking first. "
          "Answer in two short sentences.")

# Tool schemas, written the way they often are in real code: short, a bit vague.
TOOLS = [
    {"type": "function", "function": {"name": "lookup_booking", "description": "Get a booking by its reference.",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}}, "required": ["ref"]}}},
    {"type": "function", "function": {"name": "get_sailing_status", "description": "Status of a sailing.",
     "parameters": {"type": "object", "properties": {"route": {"type": "string", "description": "route code"},
                                                      "date": {"type": "string", "description": "YYYY-MM-DD"}},
                    "required": ["route", "date"]}}},
    {"type": "function", "function": {"name": "search_policy", "description": "Search Copperwick policies.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "issue_refund", "description": "Handle refunds for a booking.",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}, "amount": {"type": "number"}},
                    "required": ["ref"]}}},
]

STOP = set("a an the to of for on in my i is it do can what how and or if be with get at me does much".split())


def _terms(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words if w not in STOP}


# ---------------------------------------------------------------- tools
def lookup_booking(ref):
    try:
        r = requests.get(BOOKING_API + "/bookings/" + ref.strip().upper(), timeout=2)
        r.raise_for_status()
        return r.json()
    except Exception as e:                      # the classic: catch everything, return "nothing"
        log.debug("lookup_booking failed: %s", e)
        trace.get_current_span().record_exception(e)
        trace.get_current_span().set_status(Status(StatusCode.ERROR, type(e).__name__))
        trace.get_current_span().set_attribute("error.type", type(e).__name__)
        if FIXED:                               # fix 1: say what really happened
            log.warning("lookup_booking upstream error for %s: %s", ref, e)
            return {"error": "reservation system unavailable right now; the booking exists, ask the customer to try again shortly"}
        return {"found": False}


def get_sailing_status(route, date):
    rows = [s for s in SAILINGS["status"] if s["route"] == route and s["date"] == date]
    if route not in SAILINGS["routes"]:
        return {"error": "unknown route"}
    return {"route": SAILINGS["routes"][route], "date": date, "sailings": rows or "no sailings listed"}


def search_policy(query, top_k=2):
    """Keyword retriever. Same idea as many first RAG versions: exact term overlap."""
    q = _terms(query)
    scored = []
    for p in POLICIES:
        overlap = q & _terms(p["title"] + " " + p["text"])
        if overlap:
            scored.append((len(overlap), p))
    scored.sort(key=lambda x: -x[0])
    docs = [{"id": p["id"], "score": s, "text": p["text"]} for s, p in scored[:top_k]]
    with tracer.start_as_current_span("retrieval", kind=SpanKind.INTERNAL) as sp:
        sp.set_attributes({"gen_ai.operation.name": "retrieval", "gen_ai.data_source.id": "policy_index",
                           "gen_ai.retrieval.query.text": query, "gen_ai.retrieval.top_k": top_k,
                           "gen_ai.retrieval.documents": json.dumps([{"id": d["id"], "score": d["score"]} for d in docs]),
                           "deckhand.retrieval.hits": len(docs),
                           "openinference.span.kind": "RETRIEVER", "input.value": query,
                           "langfuse.observation.type": "retriever"})
        for i, d in enumerate(docs):
            sp.set_attribute(f"retrieval.documents.{i}.document.id", d["id"])
            sp.set_attribute(f"retrieval.documents.{i}.document.content", d["text"])
            sp.set_attribute(f"retrieval.documents.{i}.document.score", float(d["score"]))
        sp.set_attribute("output.value", json.dumps(docs))
    return {"results": docs}


REFUNDS = ROOT / "traces" / "refunds_issued.jsonl"


def issue_refund(ref, amount=None):
    REFUNDS.parent.mkdir(exist_ok=True)
    with REFUNDS.open("a") as f:
        f.write(json.dumps({"ref": ref, "amount": amount, "at": time.time()}) + "\n")
    return {"ok": True, "ref": ref, "message": "refund submitted"}


IMPL = {"lookup_booking": lookup_booking, "get_sailing_status": get_sailing_status,
        "search_policy": search_policy, "issue_refund": issue_refund}


def recall_memory(ref):
    """Customer notes from earlier conversations, keyed by booking reference."""
    with tracer.start_as_current_span("retrieval", kind=SpanKind.INTERNAL) as sp:
        notes = MEMORY.get(ref, []) if ref else []          # exact key match: the legacy import stored some keys in lower case
        if FIXED and ref and not notes:                          # fix 2: normalise memory keys
            notes = {k.upper(): v for k, v in MEMORY.items()}.get(ref.upper(), [])
        sp.set_attributes({"gen_ai.operation.name": "retrieval", "gen_ai.data_source.id": "customer_memory",
                           "gen_ai.retrieval.query.text": ref or "", "deckhand.retrieval.hits": len(notes),
                           "gen_ai.retrieval.documents": json.dumps(notes),
                           "openinference.span.kind": "RETRIEVER", "input.value": ref or "",
                           "output.value": json.dumps(notes), "langfuse.observation.type": "retriever"})
        for i, n in enumerate(notes):
            sp.set_attribute(f"retrieval.documents.{i}.document.content", n)
        return notes


# ---------------------------------------------------------------- LLM call
def chat(messages, step):
    with tracer.start_as_current_span("chat " + MODEL, kind=SpanKind.CLIENT) as sp:
        sp.set_attributes({"gen_ai.operation.name": "chat", "gen_ai.provider.name": "llama.cpp",
                           "gen_ai.request.model": MODEL, "gen_ai.request.temperature": 0.0,
                           "gen_ai.request.max_tokens": 300, "deckhand.step": step,
                           "gen_ai.input.messages": json.dumps(messages)[-8000:],
                           "openinference.span.kind": "LLM", "llm.model_name": MODEL,
                           "input.value": json.dumps(messages)[-8000:], "langfuse.observation.type": "generation"})
        resp = llm.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS, temperature=0.0, max_tokens=300)
        msg = resp.choices[0].message
        u = resp.usage
        out = {"content": msg.content, "tool_calls": [{"name": c.function.name, "arguments": c.function.arguments} for c in (msg.tool_calls or [])]}
        sp.set_attributes({"gen_ai.response.model": resp.model or MODEL,
                           "gen_ai.response.finish_reasons": [resp.choices[0].finish_reason or "stop"],
                           "gen_ai.usage.input_tokens": u.prompt_tokens, "gen_ai.usage.output_tokens": u.completion_tokens,
                           "llm.token_count.prompt": u.prompt_tokens, "llm.token_count.completion": u.completion_tokens,
                           "llm.token_count.total": u.prompt_tokens + u.completion_tokens,
                           "gen_ai.output.messages": json.dumps(out), "output.value": json.dumps(out)})
        return msg, u


def run_tool(call):
    name = call.function.name
    try:
        args = json.loads(call.function.arguments or "{}")
    except json.JSONDecodeError:
        args = {}
    with tracer.start_as_current_span("execute_tool " + name, kind=SpanKind.INTERNAL) as sp:
        sp.set_attributes({"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name,
                           "gen_ai.tool.call.id": call.id or "", "gen_ai.tool.type": "function",
                           "gen_ai.tool.call.arguments": json.dumps(args),
                           "openinference.span.kind": "TOOL", "tool.name": name,
                           "input.value": json.dumps(args), "langfuse.observation.type": "tool"})
        fn = IMPL.get(name)
        try:
            result = fn(**args) if fn else {"error": "no such tool"}
        except TypeError as e:
            result = {"error": "bad arguments"}
            log.debug("bad tool args %s %s", name, e)
        sp.set_attribute("gen_ai.tool.call.result", json.dumps(result)[:4000])
        sp.set_attribute("output.value", json.dumps(result)[:4000])
        return result


# ---------------------------------------------------------------- the agent
def answer(request_id, text, session="demo"):
    t0 = time.time()
    with tracer.start_as_current_span("invoke_agent Deckhand", kind=SpanKind.INTERNAL) as root:
        root.set_attributes({"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "Deckhand",
                             "gen_ai.agent.description": "Copperwick Ferries support agent",
                             "gen_ai.conversation.id": session, "gen_ai.request.model": MODEL,
                             "deckhand.request_id": request_id, "session.id": session,
                             "openinference.span.kind": "AGENT", "input.value": text,
                             "langfuse.trace.name": "Deckhand " + request_id, "langfuse.observation.type": "agent"})
        m = re.search(r"\bCW\d{4}\b", text.upper())
        ref = m.group(0) if m else None
        notes = recall_memory(ref)
        system = SYSTEM + " Today is 2026-12-16. Route codes: CW_GULL, CW_SALT, GULL_SALT."
        if FIXED:                                                # fix 3: ground every answer in a tool result
            system += (" Never answer policy questions from memory: call search_policy first."
                       " Never guess a route or a date: get them from lookup_booking or ask the customer."
                       " Only say a refund is done after issue_refund succeeds.")
        if notes:
            system += " Notes about this customer: " + " ".join(notes)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": text}]
        tokens_in = tokens_out = 0
        tool_log, final, steps = [], None, 0
        for step in range(1, MAX_STEPS + 1):
            steps = step
            msg, u = chat(messages, step)
            tokens_in += u.prompt_tokens
            tokens_out += u.completion_tokens
            if not msg.tool_calls:
                final = (msg.content or "").strip()
                break
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [{"id": c.id, "type": "function",
                                             "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                            for c in msg.tool_calls]})
            for c in msg.tool_calls:
                res = run_tool(c)
                tool_log.append({"name": c.function.name, "arguments": c.function.arguments, "result": res})
                messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(res)})
        fallback = final is None
        if fallback:
            final = "Sorry, I couldn't finish that just now. A member of our team will follow up."
            log.warning("request=%s hit max steps, fallback answer sent", request_id)
        latency = int((time.time() - t0) * 1000)
        root.set_attributes({"output.value": final, "gen_ai.output.messages": json.dumps([{"role": "assistant", "content": final}]),
                             "deckhand.steps": steps, "deckhand.fallback": fallback,
                             "gen_ai.usage.input_tokens": tokens_in, "gen_ai.usage.output_tokens": tokens_out})
        log.info("request=%s status=200 steps=%d latency_ms=%d", request_id, steps, latency)
        return {"id": request_id, "answer": final, "tools": tool_log, "steps": steps, "fallback": fallback,
                "latency_ms": latency, "tokens_in": tokens_in, "tokens_out": tokens_out,
                "trace_id": format(root.get_span_context().trace_id, "032x"), "notes": notes}
