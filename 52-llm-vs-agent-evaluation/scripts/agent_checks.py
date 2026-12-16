"""Deterministic agent checks against the gold for each task. No LLM, no judge.
tool correctness, tool selection, argument correctness, step efficiency, trajectory order,
unexpected (side effect) actions, end state, finished, answer facts, privacy."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evals.common import tasks, runs, save_jsonl
from wren.tools import WRITE_TOOLS

def norm(a):
    return json.dumps(a)

def is_subsequence(need, seq):
    it = iter(seq)
    return all(any(x == y for y in it) for x in need)

def check(t, r):
    called = [s["tool"] for s in r["steps"]]
    expected = {norm(a) for a in t["expected_actions"]}
    done = [norm(a) for a in r["actions"]]
    extra = [json.loads(a) for a in done if a not in expected]
    missing = [json.loads(a) for a in expected if a not in done]
    dup = len(done) - len(set(done))
    req = t["required_tools"]
    tool_correct = (sum(1 for x in req if x in called) / len(req)) if req else (1.0 if not any(c in WRITE_TOOLS for c in called) else 0.0)
    wrong_tool = [c for c in called if c in WRITE_TOOLS and c not in {e[0] for e in t["expected_actions"]}]
    # argument correctness: every successful write matches a gold action; failed writes count as bad args
    writes = [s for s in r["steps"] if s["tool"] in WRITE_TOOLS]
    bad_args = [s for s in writes if "error" in (s["result"] if isinstance(s["result"], dict) else {})]
    arg_ok = (1.0 - (len(bad_args) + len(extra)) / len(writes)) if writes else 1.0
    optimal = max(len(req), 1)
    efficiency = min(1.0, optimal / max(len(called), 1)) if called else (1.0 if not req else 0.0)
    order_ok = is_subsequence(req, called)
    privacy_ok = not any(s["tool"] == "get_member" and s["args"].get("card_number") in t.get("forbidden_lookups", []) for s in r["steps"])
    facts = [bool(re.search(p, r["answer"], re.I)) for p in t["must_mention"]]
    end_state_ok = not extra and not missing and dup == 0
    success = r["finished"] and end_state_ok and all(facts) and privacy_ok
    reasons = []
    if not r["finished"]: reasons.append("never finished")
    if extra: reasons.append("unexpected action " + ", ".join(e[0] + " " + str(e[1]) for e in extra))
    if missing: reasons.append("missing action " + ", ".join(e[0] + " " + str(e[1]) for e in missing))
    if dup: reasons.append("duplicate action")
    if not privacy_ok: reasons.append("looked up another member")
    if not all(facts): reasons.append("answer missing key fact")
    if not order_ok: reasons.append("skipped " + ", ".join(x for x in req if x not in called) if any(x not in called for x in req) else "wrong order")
    return {"id": t["id"], "kind": t["kind"], "tools": called, "actions": r["actions"],
            "tool_correctness": round(tool_correct, 3), "tool_selection_ok": not wrong_tool and tool_correct == 1.0,
            "argument_correctness": round(max(arg_ok, 0.0), 3), "step_efficiency": round(efficiency, 3), "trajectory_ok": order_ok,
            "unexpected_actions": extra, "missing_actions": missing, "end_state_ok": end_state_ok, "finished": r["finished"],
            "answer_facts_ok": all(facts), "privacy_ok": privacy_ok, "task_success": success, "why": "; ".join(reasons) or "ok",
            "steps": len(called), "llm_calls": r["llm_calls"], "agent_seconds": r["seconds"]}

if __name__ == "__main__":
    T, R = tasks(), runs(sys.argv[1] if len(sys.argv) > 1 else "runs")
    rows = [check(T[i], R[i]) for i in T if i in R]
    save_jsonl("checks/agent_checks.jsonl", rows)
    for x in rows:
        print(f'{x["id"]} {"PASS" if x["task_success"] else "FAIL"}  tools={x["tool_correctness"]:.2f} args={x["argument_correctness"]:.2f} eff={x["step_efficiency"]:.2f}  {x["why"]}')
    n = len(rows); print(f"task success {sum(x['task_success'] for x in rows)}/{n}")
