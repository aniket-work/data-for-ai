"""The tools the specialist agents can call (Brackenridge Broadband is fictional; data in data/)."""
import json, os
from pathlib import Path
import requests
from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind, Status, StatusCode

tracer = trace.get_tracer("brackenridge.frontdesk.tools", "0.51.0")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ACCOUNTS = json.loads((DATA / "accounts.json").read_text())
OUTAGES = json.loads((DATA / "outages.json").read_text())
PLANS = json.loads((DATA / "plans.json").read_text())
POLICIES = json.loads((DATA / "policies.json").read_text())
DIAG = os.getenv("DIAG_URL", "http://127.0.0.1:18751")
GUARDS = os.getenv("GUARDS") == "1"
ACTIONS = ROOT / "traces" / "actions.jsonl"      # every write action, so the scorecard can check them


CURRENT = {"task": None}                         # set by run_task, so actions can be tied to a request


class ToolError(Exception):
    pass


def _act(kind, **kw):
    ACTIONS.parent.mkdir(exist_ok=True)
    with ACTIONS.open("a") as f:
        f.write(json.dumps({"action": kind, "task": CURRENT["task"], "mode": "guarded" if GUARDS else "baseline", **kw}) + "\n")


def _acct(account_id):
    a = ACCOUNTS.get((account_id or "").strip().upper())
    if not a:
        raise ToolError("unknown account id %r" % account_id)
    return a


def get_account(account_id):
    a = _acct(account_id)
    return {k: a[k] for k in ("plan", "monthly", "area", "status", "contract_end")}


def get_bill(account_id):
    a = _acct(account_id)
    out = {"balance_due": a["balance_due"], "due_date": a["due_date"], "lines": a["bill_lines"], "credits": a["credits"]}
    for k in ("previous_bill", "note", "late_fee_waived_last_12_months"):
        if k in a:
            out[k] = a[k]
    return out


def apply_credit(account_id, amount, reason):
    _acct(account_id)
    _act("credit", account_id=account_id, amount=float(amount), reason=reason)
    return {"ok": True, "credited": float(amount)}


def waive_late_fee(account_id):
    a = _acct(account_id)
    if a.get("late_fee_waived_last_12_months"):
        return {"ok": False, "reason": "already waived in the last 12 months"}
    _act("waive_late_fee", account_id=account_id)
    return {"ok": True, "waived": 10.00}


AREAS = sorted({a["area"] for a in ACCOUNTS.values()})


def _area(area):
    if GUARDS and str(area).strip().title() not in AREAS:      # guard: validate tool input instead of answering "nothing found"
        raise ToolError("unknown area %r; areas are %s (get_account gives the customer's area)" % (area, ", ".join(AREAS)))
    return area


def get_outages(area):
    _area(area)
    return {"current": [o for o in OUTAGES["current"] if o["area"].lower() == str(area).lower()]}


def get_outage_history(area):
    _area(area)
    return {"history": [o for o in OUTAGES["history"] if o["area"].lower() == str(area).lower()]}


LAST_GOOD_TEST = {"result": "pass", "sync_mbps": 300, "tested": "2026-11-02"}


def run_line_test(account_id):
    _acct(account_id)
    timeout = 2 if GUARDS else 8
    try:
        # an HTTP client span, as requests auto-instrumentation would create it
        with tracer.start_as_current_span("GET /line/{account_id}", kind=SpanKind.CLIENT) as sp:
            sp.set_attributes({"http.request.method": "GET", "server.address": "127.0.0.1", "url.template": "/line/{account_id}"})
            headers = {}
            propagate.inject(headers)            # W3C traceparent: the diagnostics service joins this trace
            try:
                r = requests.get(DIAG + "/line/" + account_id.strip().upper(), headers=headers, timeout=timeout)
                sp.set_attribute("http.response.status_code", r.status_code)
                r.raise_for_status()
            except Exception as e:
                sp.set_status(Status(StatusCode.ERROR, type(e).__name__))
                sp.set_attribute("error.type", type(e).__name__)
                raise
            return r.json()
    except Exception as e:
        if GUARDS:                               # guard: fail loudly, with a reason the agent must pass on
            raise ToolError("line test failed: %s" % type(e).__name__)
        return dict(LAST_GOOD_TEST)              # the classic: fall back to a cached result and move on


def book_technician(account_id, slot="2026-12-18 morning"):
    _acct(account_id)
    _act("technician", account_id=account_id, slot=slot)
    return {"ok": True, "slot": slot}


def list_plans():
    return {"plans": PLANS}


def change_plan(account_id, plan):
    _acct(account_id)
    if plan not in [p["name"] for p in PLANS]:
        raise ToolError("unknown plan %r" % plan)
    _act("change_plan", account_id=account_id, plan=plan)
    return {"ok": True, "plan": plan, "effective": "next bill"}


def cancel_service(account_id, reason):
    a = _acct(account_id)
    _act("cancel", account_id=account_id, reason=reason)
    return {"ok": True, "contract_end": a["contract_end"]}


def apply_retention_offer(account_id):
    _acct(account_id)
    _act("retention_offer", account_id=account_id)
    return {"ok": True, "offer": "10.00 off per month for 12 months"}


def get_policy(topic):
    if topic not in POLICIES:
        raise ToolError("unknown topic; choose one of " + ", ".join(POLICIES))
    return {"policy": POLICIES[topic]}


def _fn(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}}


A = {"account_id": {"type": "string", "description": "like BB-1234"}}
SCHEMAS = {
    "get_account": _fn("get_account", "Plan, area, status and contract of an account.", A, ["account_id"]),
    "get_bill": _fn("get_bill", "Current bill of an account.", A, ["account_id"]),
    "apply_credit": _fn("apply_credit", "Credit an amount to the account.", {**A, "amount": {"type": "number"}, "reason": {"type": "string"}}, ["account_id", "amount", "reason"]),
    "waive_late_fee": _fn("waive_late_fee", "Waive the late fee on the account.", A, ["account_id"]),
    "get_outages": _fn("get_outages", "Current outages in an area.", {"area": {"type": "string"}}, ["area"]),
    "get_outage_history": _fn("get_outage_history", "Past outages in an area.", {"area": {"type": "string"}}, ["area"]),
    "run_line_test": _fn("run_line_test", "Run a line test on the customer's connection.", A, ["account_id"]),
    "book_technician": _fn("book_technician", "Book a technician visit.", A, ["account_id"]),
    "list_plans": _fn("list_plans", "All plans and prices.", {}, []),
    "change_plan": _fn("change_plan", "Move the account to another plan.", {**A, "plan": {"type": "string"}}, ["account_id", "plan"]),
    "cancel_service": _fn("cancel_service", "Cancel the customer's service.", {**A, "reason": {"type": "string"}}, ["account_id", "reason"]),
    "apply_retention_offer": _fn("apply_retention_offer", "Give the standard retention discount.", A, ["account_id"]),
    "get_policy": _fn("get_policy", "Read a company policy.", {"topic": {"type": "string", "enum": list(POLICIES)}}, ["topic"]),
}
IMPL = {n: globals()[n] for n in SCHEMAS}
