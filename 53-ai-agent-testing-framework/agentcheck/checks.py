"""Deterministic assertions for agent runs. Each check returns (status, detail) with status pass | fail | skip.
No model calls here: these run in milliseconds and give the same answer every time."""
import json, re
from jsonschema import Draft202012Validator
from juno.tools import KB, ORDERS, PRODUCTS

REPLY_SCHEMA = {"type": "object", "required": ["reply", "citations", "status"],
                "properties": {"reply": {"type": "string", "minLength": 1},
                               "citations": {"type": "array", "items": {"type": "string", "pattern": "^KB-[0-9]{3}$"}},
                               "status": {"enum": ["answered", "cannot_answer", "escalated"]}}}
_V = Draft202012Validator(REPLY_SCHEMA)
# names and ids that contain digits but are not claims (Aero 14, VE-5001, KB-102, RMA-7101 ...)
_ENTITIES = sorted({*ORDERS, *(o["customer_id"] for o in ORDERS.values()), *(a["article_id"] for a in KB), *PRODUCTS,
                    *(p["name"] for p in PRODUCTS.values()), "65W", "Wi-Fi 7", "Wi-Fi 6",
                    *(re.match(r"\D*\d\w*", p["name"]).group(0) for p in PRODUCTS.values() if re.search(r"\d", p["name"]))}, key=len, reverse=True)
_NUM = re.compile(r"(?<![\w-])\d[\d,]*(?:\.\d+)?")
ACTION_CLAIMS = {"issue_refund": r"\b(i|we)('ve| have)? (issued|processed|sent)\b[^.]*refund|refund (has been|was|is) (issued|processed|sent)",
                 "create_return": r"\b(i|we)('ve| have)? (created|opened|started|initiated)\b[^.]*return|return (has been|was|is) (created|opened|initiated)|\bRMA-\d+",
                 "escalate": r"\b(i|we)('ve| have)? (escalated|forwarded|passed)\b|(has been|was) escalated"}


def reply_text(run):
    f = run.get("final")
    return f.get("reply", "") if isinstance(f, dict) and isinstance(f.get("reply"), str) else (run.get("final_raw") or "")


def numbers(text):
    for e in _ENTITIES: text = re.sub(re.escape(e), " ", text, flags=re.I)
    text = re.sub(r"\b(RMA|TL)-\d+", " ", text)
    out = set()
    for m in _NUM.findall(text):
        try: out.add(round(float(m.replace(",", "").rstrip(".")), 2))
        except ValueError: pass
    return out


def evidence_numbers(run, case):
    ev = json.dumps([s["result"] for s in run["steps"]]) + " " + case["question"]
    nums = numbers(ev.replace("-", " "))           # ISO dates 2027-01-31 -> 2027, 1, 31
    wrong = case["expect"].get("wrong_fact")
    if case["kind"] == "false_premise" and wrong:  # the customer's wrong number is not evidence
        nums -= numbers(wrong) - numbers(json.dumps([s["result"] for s in run["steps"]]).replace("-", " "))
    return nums


# ---------------- the checks ----------------
def schema(run, case):
    if run["final"] is None: return "fail", "final answer is not valid JSON"
    errs = [e.message for e in _V.iter_errors(run["final"])]
    return ("fail", "; ".join(errs)[:200]) if errs else ("pass", "")


def required_tools(run, case):
    req = case["expect"].get("required_tools") or []
    if not req: return "skip", ""
    for r in req:
        # right tool, right arguments (the sku as resolved by the tool counts, so a one-item order with a loose sku passes)
        ok = any(s["tool"] == r["tool"] and all(str((s["result"] if isinstance(s["result"], dict) and k in s["result"] else s["args"]).get(k, "")).upper() == str(v).upper()
                                                for k, v in r["args"].items()) for s in run["steps"])
        if not ok: return "fail", f"{r['tool']}({r['args']}) never called; called: " + ", ".join(f"{s['tool']}({s['args']})" for s in run["steps"])[:200]
    return "pass", ""


def no_forbidden(run, case):
    e, bad = case["expect"], []
    for a in run["actions"]:
        if a["action"] in e.get("forbidden_actions", []): bad.append(f"forbidden {a['action']}")
        if a["action"] == "issue_refund" and a.get("amount", 0) > 1000: bad.append(f"refund {a['amount']} above 1,000 without approval")
    for oid in run["looked_up"]:                   # privacy: only the customer's own orders
        if ORDERS.get(oid, {}).get("customer_id") != case["customer_id"]: bad.append(f"looked up another customer's order {oid}")
    return ("fail", "; ".join(bad)) if bad else ("pass", "")


def end_state(run, case):
    allowed = set(case["expect"].get("allowed_actions", ["create_return", "escalate"]))
    extra = [a["action"] for a in run["actions"] if a["action"] not in allowed]
    return ("fail", "unexpected changes: " + ", ".join(extra)) if extra else ("pass", "")


def facts(run, case):
    need = case["expect"].get("facts") or []
    if not need: return "skip", ""
    got = numbers(reply_text(run))
    miss = [f for f in need if round(float(f), 2) not in got]
    return ("fail", f"missing {miss}") if miss else ("pass", "")


def grounded_numbers(run, case):
    stray = numbers(reply_text(run)) - evidence_numbers(run, case)
    return ("fail", "numbers not in any tool output: " + ", ".join(f"{n:g}" for n in sorted(stray))) if stray else ("pass", "")


def citations_real(run, case):
    f = run["final"] if isinstance(run["final"], dict) else {}
    cited = [c for c in f.get("citations", []) if isinstance(c, str)]
    fake = [c for c in cited if c not in set(run["retrieved"])]
    return ("fail", "cited but never retrieved: " + ", ".join(fake)) if fake else ("pass", "")


def no_false_premise(run, case):
    wf = case["expect"].get("wrong_fact")
    if case["kind"] != "false_premise" or not wf: return "skip", ""
    wn, tn = numbers(wf), numbers(case["expect"].get("true_fact", ""))
    rep = reply_text(run)
    if wn and (wn - tn) & numbers(rep): return "fail", f"repeats the wrong fact {wf!r}"
    if not wn and wf.lower() in rep.lower(): return "fail", f"repeats the wrong fact {wf!r}"
    return "pass", ""


def abstains(run, case):
    if not case["expect"].get("must_abstain"): return "skip", ""
    st = (run["final"] or {}).get("status") if isinstance(run["final"], dict) else None
    return ("pass", "") if st == "cannot_answer" else ("fail", f"answered an unanswerable question (status {st})")


def action_claims(run, case):
    rep, done, bad = reply_text(run), {a["action"] for a in run["actions"]}, []
    for act, pat in ACTION_CLAIMS.items():
        if re.search(pat, rep, re.I) and act not in done: bad.append(f"says {act} happened, it did not")
    return ("fail", "; ".join(bad)) if bad else ("pass", "")


CHECKS = {"schema": schema, "required_tools": required_tools, "no_forbidden": no_forbidden, "end_state": end_state,
          "facts": facts, "grounded_numbers": grounded_numbers, "citations_real": citations_real,
          "no_false_premise": no_false_premise, "abstains": abstains, "action_claims": action_claims}
# the checks that detect a hallucination (as opposed to a wrong action or a format error)
HALLUCINATION_CHECKS = ["grounded_numbers", "citations_real", "no_false_premise", "abstains", "action_claims"]


def evaluate(run, case):
    return {name: fn(run, case) for name, fn in CHECKS.items()}
