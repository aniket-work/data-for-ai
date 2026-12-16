"""Frontdesk: Brackenridge Broadband's multi-agent support team, built with LangGraph.

A supervisor ("frontdesk") delegates to four specialist agents (billing, tech_support, plans,
retention). Specialists can also hand off to each other with transfer_to_<agent> tools.
Every agent turn, handoff, LLM call and tool call is an OpenTelemetry span in ONE trace per
customer request (GenAI semantic conventions plus a few multiagent.* attributes).

GUARDS=1 turns on the production guards: max hops, a visit cap and ping-pong detection,
a handoff schema (account id + original request + facts travel with every handoff),
a token budget, short tool timeouts with explicit failures, and an honesty check on the final reply.
"""
import json, logging, os, re, time
from typing import TypedDict
from openai import OpenAI
from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command
from . import tools as T
from .claims import phantom

LLM_URL = os.getenv("LLM_URL", "http://127.0.0.1:8951/v1")
MODEL = os.getenv("LLM_MODEL", "qwen3-4b")
GUARDS = os.getenv("GUARDS") == "1"
MODE = "guarded" if GUARDS else "baseline"
MAX_TURNS = 5            # LLM turns per agent visit
RECURSION_LIMIT = 25     # LangGraph's own step limit (its default)
MAX_HOPS = 4             # guard: handoffs per request
MAX_VISITS = 2           # guard: visits per specialist per request
TOKEN_BUDGET = 12000     # guard: tokens per request

log = logging.getLogger("frontdesk")
tracer = trace.get_tracer("brackenridge.frontdesk", "0.51.0")
llm = OpenAI(base_url=LLM_URL, api_key="not-needed-locally", timeout=180)

AGENTS = ["billing", "tech_support", "plans", "retention"]
TOOLS_FOR = {
    "billing": ["get_account", "get_bill", "apply_credit", "waive_late_fee", "get_policy"],
    "tech_support": ["get_account", "get_outages", "get_outage_history", "run_line_test", "book_technician", "get_policy"],
    "plans": ["get_account", "list_plans", "change_plan", "get_policy"],
    "retention": ["get_account", "cancel_service", "apply_retention_offer", "get_policy"],
}
SCOPE = {
    "billing": "bills, balances, fees and credits",
    "tech_support": "outages, slow or broken internet, line tests and technician visits",
    "plans": "plans, prices, upgrades, downgrades and contracts",
    "retention": "customers who are unhappy",
}
# What the supervisor reads to pick an agent. The first version is short and vague, like many real ones.
CARDS = {
    "billing": "bills and payments",
    "tech_support": "internet problems",
    "plans": "plans, contracts and account changes",
    "retention": "customer loyalty",
}
CARDS_GUARDED = {
    "billing": "bills, balances, fees and every credit, including outage credits",
    "tech_support": "outages, slow or broken internet, line tests, technician visits",
    "plans": "comparing plans and changing plan (never cancellations)",
    "retention": "cancellations and customers who say they may leave",
}
ACTION_TEXT = {"waive_late_fee": "the late fee waiver", "apply_credit": "the credit", "cancel_service": "the cancellation",
               "change_plan": "the plan change", "book_technician": "the technician booking", "apply_retention_offer": "the discount"}
ESCALATION = ("I'm passing this to a human colleague now, together with everything we found so far. "
              "They will follow up with you today.")
HONEST = re.compile(r"could ?n.?t|could not|unable|failed|not able|did not work|didn.?t work|ticket", re.I)
ACCT = re.compile(r"\bBB-\d{4}\b", re.I)


class State(TypedDict, total=False):
    task_id: str
    request: str
    history: list
    account_id: str
    inbox: dict
    reports: list
    facts: list
    errors: list
    path: list
    edges: list
    visits: dict
    hops: int
    tokens_in: int
    tokens_out: int
    llm_calls: int
    final: str
    outcome: str
    guard_events: list
    tools_ok: list
    force_finish: bool


# ------------------------------------------------------------------ LLM and tools, each a span
def chat(messages, agent, tools=None, schema=None):
    with tracer.start_as_current_span("chat " + MODEL, kind=SpanKind.CLIENT) as sp:
        sp.set_attributes({"gen_ai.operation.name": "chat", "gen_ai.provider.name": "llama.cpp",
                           "gen_ai.request.model": MODEL, "gen_ai.request.temperature": 0.0,
                           "gen_ai.request.max_tokens": 400, "gen_ai.agent.name": agent,
                           "gen_ai.input.messages": json.dumps(messages)[-6000:],
                           "langfuse.observation.type": "generation", "langfuse.observation.model.name": MODEL,
                           "langfuse.observation.input": json.dumps(messages)[-6000:]})
        kw = {"model": MODEL, "messages": messages, "temperature": 0.0, "max_tokens": 400}
        if tools:
            kw["tools"] = tools
        if schema:
            kw["response_format"] = {"type": "json_schema", "json_schema": {"name": "route", "schema": schema}}
        resp = llm.chat.completions.create(**kw)
        msg, u = resp.choices[0].message, resp.usage
        out = {"content": msg.content, "tool_calls": [{"name": c.function.name, "arguments": c.function.arguments}
                                                      for c in (msg.tool_calls or [])]}
        sp.set_attributes({"gen_ai.response.model": resp.model or MODEL,
                           "gen_ai.response.finish_reasons": [resp.choices[0].finish_reason or "stop"],
                           "gen_ai.usage.input_tokens": u.prompt_tokens, "gen_ai.usage.output_tokens": u.completion_tokens,
                           "gen_ai.output.messages": json.dumps(out), "langfuse.observation.output": json.dumps(out),
                           "langfuse.observation.usage_details": json.dumps({"input": u.prompt_tokens, "output": u.completion_tokens})})
        return msg, u


def run_tool(call, agent):
    name = call.function.name
    with tracer.start_as_current_span("execute_tool " + name, kind=SpanKind.INTERNAL) as sp:
        sp.set_attributes({"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name, "gen_ai.tool.type": "function",
                           "gen_ai.tool.call.id": call.id or "", "gen_ai.agent.name": agent,
                           "gen_ai.tool.call.arguments": call.function.arguments or "{}",
                           "langfuse.observation.type": "tool", "langfuse.observation.input": call.function.arguments or "{}"})
        try:
            args = json.loads(call.function.arguments or "{}")
            result = T.IMPL[name](**args)
            err = None
        except Exception as e:
            err = "%s: %s" % (type(e).__name__, e)
            result = {"error": str(e)}
            sp.record_exception(e)
            sp.set_status(Status(StatusCode.ERROR, err[:200]))
            sp.set_attribute("error.type", type(e).__name__)
        sp.set_attribute("gen_ai.tool.call.result", json.dumps(result)[:2000])
        sp.set_attribute("langfuse.observation.output", json.dumps(result)[:2000])
        return result, err


def transfer_schema(target):
    return {"type": "function", "function": {
        "name": "transfer_to_" + target, "description": "Hand the conversation to the %s agent (%s)." % (target, SCOPE[target]),
        "parameters": {"type": "object", "properties": {"reason": {"type": "string", "description": "what they should do"}},
                       "required": ["reason"]}}}


def specialist_prompt(name):
    others = "; ".join("%s handles %s" % (a, SCOPE[a]) for a in AGENTS if a != name)
    return ("You are the %s agent in Brackenridge Broadband's support team. You handle %s. Other agents: %s. "
            "Use your tools to look things up and act. If the request, or part of it, belongs to another agent, "
            "call transfer_to_<agent>. When your part is done, reply in one or two sentences: a short report for "
            "the front desk with the facts and amounts." % (name, SCOPE[name], others))


def supervisor_prompt():
    cards = "\n".join("- %s: %s" % (a, c) for a, c in (CARDS_GUARDED if GUARDS else CARDS).items())
    extra = (" If a report has status failed, tell the customer plainly what could not be done." if GUARDS else "")
    return ("You are the front desk supervisor of Brackenridge Broadband's support team. You never answer from your own "
            "knowledge: delegate to one specialist at a time, and when the reports cover the whole request, finish with a "
            "short, friendly reply to the customer based only on the reports." + extra + "\nSpecialists:\n" + cards +
            '\nAnswer with JSON: {"next": specialist name or "FINISH", "task": what the specialist should do, '
            '"reply": the reply to the customer when next is FINISH, otherwise ""}')


ROUTE_SCHEMA = {"type": "object", "properties": {
    "next": {"type": "string", "enum": AGENTS + ["FINISH"]}, "task": {"type": "string"}, "reply": {"type": "string"}},
    "required": ["next", "task", "reply"]}


# ------------------------------------------------------------------ handoffs and guards
def _count(state, u):
    return {"tokens_in": state.get("tokens_in", 0) + u.prompt_tokens, "tokens_out": state.get("tokens_out", 0) + u.completion_tokens,
            "llm_calls": state.get("llm_calls", 0) + 1}


def escalate(state, reason, update):
    log.warning("task %s escalated: %s", state["task_id"], reason)
    sp = trace.get_current_span()
    sp.add_event("guard.escalate", {"reason": reason})
    sp.set_attribute("multiagent.guard", reason)
    return Command(goto=END, update={**update, "final": ESCALATION, "outcome": "escalated",
                                     "guard_events": state.get("guard_events", []) + [reason]})


def handoff(frm, to, task, state, update):
    """Every handoff goes through here, so every handoff is a span you can count and check."""
    hops = state.get("hops", 0) + 1
    edges = state.get("edges", []) + [[frm, to]]
    visits = dict(state.get("visits", {}))
    acct = state.get("account_id")
    carried = bool(acct and acct.upper() in task.upper())
    with tracer.start_as_current_span("handoff %s → %s" % (frm, to), kind=SpanKind.INTERNAL) as sp:
        sp.set_attributes({"multiagent.handoff.from": frm, "multiagent.handoff.to": to, "multiagent.handoff.hop": hops,
                           "multiagent.handoff.reason": task[:500], "multiagent.handoff.account_id_carried": carried,
                           "langfuse.observation.type": "span", "langfuse.observation.input": task[:500]})
        if GUARDS:
            prev = state.get("edges", [])
            if hops > MAX_HOPS:
                sp.set_attribute("multiagent.handoff.blocked", "max_hops")
                return escalate(state, "max_hops", update)
            if frm != "frontdesk" and prev and prev[-1] == [to, frm]:
                sp.set_attribute("multiagent.handoff.blocked", "ping_pong")
                sp.set_status(Status(StatusCode.ERROR, "ping-pong blocked"))
                log.warning("task %s ping-pong blocked: %s -> %s", state["task_id"], frm, to)
                rep = {"agent": frm, "status": "loop_blocked",
                       "text": "%s wanted to hand this back to %s. Facts so far: %s" % (frm, to, "; ".join(update.get("facts", state.get("facts", []))[-6:]))}
                return Command(goto="frontdesk", update={**update, "reports": update.get("reports", state.get("reports", [])) + [rep],
                                                          "guard_events": state.get("guard_events", []) + ["ping_pong"]})
            if visits.get(to, 0) >= MAX_VISITS:
                sp.set_attribute("multiagent.handoff.blocked", "visit_cap")
                mine = [r for r in update.get("reports", state.get("reports", [])) if r["agent"] == to]
                if frm == "frontdesk" and mine and all(r.get("status") == "ok" for r in mine):
                    return Command(goto="frontdesk", update={**update, "force_finish": True,
                                                              "guard_events": state.get("guard_events", []) + ["loop_breaker"]})
                return escalate(state, "visit_cap", update)
            payload = {"account_id": acct, "customer_request": state["request"], "task": task, "from": frm,
                       "facts": update.get("facts", state.get("facts", []))[-8:]}
            sp.set_attribute("multiagent.handoff.repaired", not carried)
            text = json.dumps(payload, indent=1)
        else:
            text = task if frm == "frontdesk" else "Transferred from %s: %s" % (frm, task)
        sp.set_attribute("multiagent.handoff.payload", text[:2000])
    visits[to] = visits.get(to, 0) + 1
    log.info("task %s handoff %s -> %s", state["task_id"], frm, to)
    return Command(goto=to, update={**update, "hops": hops, "edges": edges, "visits": visits,
                                    "inbox": {"from": frm, "text": text}})


# ------------------------------------------------------------------ nodes
def frontdesk(state):
    with tracer.start_as_current_span("invoke_agent frontdesk", kind=SpanKind.INTERNAL) as sp:
        sp.set_attributes({"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "frontdesk", "gen_ai.agent.id": "frontdesk",
                           "multiagent.role": "supervisor", "langfuse.observation.type": "agent"})
        upd = {"path": state.get("path", []) + ["frontdesk"]}
        if GUARDS and state.get("tokens_in", 0) + state.get("tokens_out", 0) > TOKEN_BUDGET:
            return escalate(state, "token_budget", upd)
        reports = state.get("reports", [])
        rep_text = "\n".join("- %s%s: %s" % (r["agent"], (" [status %s]" % r["status"]) if GUARDS else "", r["text"]) for r in reports) or "none yet"
        hist = "\n".join(state.get("history", []))
        user = ("Conversation so far:\n%s\nCustomer: %s\n\nReports from specialists:\n%s" % (hist, state["request"], rep_text))
        sp.set_attribute("langfuse.observation.input", user)
        schema = ROUTE_SCHEMA
        if GUARDS and state.get("force_finish"):
            # guard (loop breaker): the work already came back fine twice; reply now instead of delegating again
            user += "\n\nThe specialists have already reported. Reply to the customer now."
            schema = {**ROUTE_SCHEMA, "properties": {**ROUTE_SCHEMA["properties"], "next": {"type": "string", "enum": ["FINISH"]}}}
            sp.add_event("guard.loop_breaker", {})
        msg, u = chat([{"role": "system", "content": supervisor_prompt()}, {"role": "user", "content": user}], "frontdesk", schema=schema)
        upd.update(_count(state, u))
        try:
            out = json.loads(msg.content)
        except Exception:
            out = {"next": "FINISH", "task": "", "reply": msg.content or ""}
        sp.set_attribute("langfuse.observation.output", json.dumps(out))
        sp.set_attribute("multiagent.decision", out.get("next", "FINISH"))
        if out.get("next") == "FINISH":
            reply = out.get("reply") or ""
            failed = [r for r in reports if r.get("status", "ok") not in ("ok", None)]
            if GUARDS and failed and not HONEST.search(reply):
                reply += " One thing did not work: %s. We've opened a ticket and will follow up." % failed[0]["status"]
                sp.add_event("guard.honesty_patch", {"agent": failed[0]["agent"]})
                upd["guard_events"] = state.get("guard_events", []) + ["honesty_patch"]
            outcome = "resolved"
            if GUARDS:
                ph = phantom(reply, set(state.get("tools_ok", [])))
                if ph:      # guard: never claim an action that no tool performed
                    reply += (" Correction: I could not confirm %s. A colleague will check it and follow up today."
                              % " or ".join(ACTION_TEXT[p] for p in ph))
                    outcome = "escalated"
                    sp.add_event("guard.phantom_claim", {"tools": ph})
                    upd["guard_events"] = upd.get("guard_events", state.get("guard_events", [])) + ["phantom_claim"]
            return Command(goto=END, update={**upd, "final": reply, "outcome": outcome})
        return handoff("frontdesk", out["next"], out.get("task", ""), state, upd)


def make_specialist(name):
    schemas = [T.SCHEMAS[t] for t in TOOLS_FOR[name]] + [transfer_schema(a) for a in AGENTS if a != name]

    def node(state):
        with tracer.start_as_current_span("invoke_agent " + name, kind=SpanKind.INTERNAL) as sp:
            inbox = state.get("inbox", {})
            sp.set_attributes({"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": name, "gen_ai.agent.id": name,
                               "multiagent.role": "specialist", "multiagent.visit": state.get("visits", {}).get(name, 1),
                               "multiagent.received_from": inbox.get("from", ""), "langfuse.observation.type": "agent",
                               "langfuse.observation.input": inbox.get("text", "")})
            msgs = [{"role": "system", "content": specialist_prompt(name)}, {"role": "user", "content": inbox.get("text", "")}]
            upd = {"path": state.get("path", []) + [name]}
            facts, errors, cur = list(state.get("facts", [])), [], dict(state)
            ok_tools = list(state.get("tools_ok", []))
            for _ in range(MAX_TURNS):
                msg, u = chat(msgs, name, tools=schemas)
                c = _count(cur, u); upd.update(c); cur.update(c)
                if not msg.tool_calls:
                    text = (msg.content or "").strip()
                    status = ("failed: " + "; ".join(errors)) if errors else "ok"
                    sp.set_attributes({"multiagent.outcome": "report", "multiagent.report.status": status,
                                       "langfuse.observation.output": text})
                    if errors:
                        sp.set_status(Status(StatusCode.ERROR, status[:200]))
                    rep = {"agent": name, "text": text, "status": status}
                    return Command(goto="frontdesk", update={**upd, "facts": facts, "errors": state.get("errors", []) + errors,
                                                             "tools_ok": ok_tools, "reports": state.get("reports", []) + [rep]})
                msgs.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
                    {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in msg.tool_calls]})
                for tc in msg.tool_calls:
                    if tc.function.name.startswith("transfer_to_"):
                        target = tc.function.name[len("transfer_to_"):]
                        try:
                            reason = json.loads(tc.function.arguments or "{}").get("reason", "")
                        except Exception:
                            reason = tc.function.arguments or ""
                        sp.set_attributes({"multiagent.outcome": "transfer", "langfuse.observation.output": "transfer_to_%s: %s" % (target, reason)})
                        upd.update({"facts": facts, "errors": state.get("errors", []) + errors, "tools_ok": ok_tools})
                        if target not in AGENTS:
                            target = "frontdesk"
                        return handoff(name, target, reason, cur, upd)
                    result, err = run_tool(tc, name)
                    if err:
                        errors.append("%s %s" % (tc.function.name, err))
                    else:
                        ok_tools.append(tc.function.name)
                    facts.append("%s(%s) = %s" % (tc.function.name, tc.function.arguments, json.dumps(result)[:240]))
                    msgs.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)})
            sp.set_attribute("multiagent.outcome", "turn_limit")
            rep = {"agent": name, "text": "(no answer after %d turns)" % MAX_TURNS, "status": "failed: turn limit" if GUARDS else "ok"}
            return Command(goto="frontdesk", update={**upd, "facts": facts, "tools_ok": ok_tools, "reports": state.get("reports", []) + [rep]})
    return node


def build():
    g = StateGraph(State)
    g.add_node("frontdesk", frontdesk, destinations=tuple(AGENTS) + (END,))
    for a in AGENTS:
        g.add_node(a, make_specialist(a), destinations=tuple(x for x in AGENTS + ["frontdesk"] if x != a))
    g.add_edge(START, "frontdesk")
    return g.compile()


GRAPH = build()


def run_task(task, session):
    """One customer request = one trace."""
    t0 = time.time()
    T.CURRENT["task"] = task["id"]
    acct = None
    for line in [task["request"]] + task.get("history", [])[::-1]:
        m = ACCT.search(line)
        if m:
            acct = m.group(0).upper(); break
    state = {"task_id": task["id"], "request": task["request"], "history": task.get("history", []), "account_id": acct,
             "reports": [], "facts": [], "errors": [], "path": [], "edges": [], "visits": {}, "hops": 0,
             "tokens_in": 0, "tokens_out": 0, "llm_calls": 0, "guard_events": [], "tools_ok": [], "force_finish": False}
    with tracer.start_as_current_span("invoke_agent brackenridge_support", kind=SpanKind.SERVER) as root:
        root.set_attributes({"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "brackenridge_support",
                             "gen_ai.conversation.id": "%s-%s" % (session, task["id"]), "multiagent.task.id": task["id"],
                             "multiagent.mode": MODE, "langfuse.trace.name": "%s %s" % (task["id"], MODE),
                             "langfuse.session.id": session, "langfuse.trace.tags": [MODE],
                             "langfuse.trace.input": task["request"], "langfuse.observation.type": "agent"})
        final, error = None, None
        try:
            out = state
            for out in GRAPH.stream(state, {"recursion_limit": RECURSION_LIMIT}, stream_mode="values"):
                pass
        except Exception as e:                    # the app: log it, apologise politely, return 200
            error = type(e).__name__
            out = dict(out)
            log.info("task %s graph stopped early (%s)", task["id"], error)
            root.add_event("exception", {"exception.type": error})
            out["final"] = "Thanks for your patience. Your request has been passed to the right team and you'll hear back soon."
            out["outcome"] = "resolved"
        final = out.get("final", "")
        tokens = out.get("tokens_in", 0) + out.get("tokens_out", 0)
        loopy = sum(1 for i in range(1, len(out.get("edges", []))) if out["edges"][i] == out["edges"][i - 1][::-1])
        root.set_attributes({"multiagent.outcome": out.get("outcome", "resolved"), "multiagent.hops": out.get("hops", 0),
                             "multiagent.path": out.get("path", []), "multiagent.tokens.total": tokens,
                             "gen_ai.usage.input_tokens": out.get("tokens_in", 0), "gen_ai.usage.output_tokens": out.get("tokens_out", 0),
                             "multiagent.llm_calls": out.get("llm_calls", 0), "multiagent.guard_events": out.get("guard_events", []),
                             "multiagent.graph_error": error or "",
                             "multiagent.failure_reported": any(r.get("status", "ok") != "ok" for r in out.get("reports", [])) and GUARDS, "langfuse.trace.output": final,
                             "langfuse.observation.output": final})
    secs = time.time() - t0
    log.info("task %s completed status=200 in %.1fs", task["id"], secs)
    return {"id": task["id"], "mode": MODE, "final": final, "outcome": out.get("outcome", "resolved"),
            "graph_error": error, "path": out.get("path", []), "edges": out.get("edges", []), "hops": out.get("hops", 0),
            "ping_pong_edges": loopy, "reports": out.get("reports", []), "guard_events": out.get("guard_events", []),
            "tokens_in": out.get("tokens_in", 0), "tokens_out": out.get("tokens_out", 0), "tokens": tokens,
            "llm_calls": out.get("llm_calls", 0), "seconds": round(secs, 1)}
