"""Braintrust, run fully locally: the Eval() experiment harness with no_send_logs=True (no account, no API key,
nothing leaves the box) and the open source autoevals scorers, judged by the local model.
The task replays Wren's recorded trajectory for each request, so every framework scores the same run."""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("BRAINTRUST_API_KEY", None)
from evals.common import tasks, runs, contexts, METER, openai_clients, JUDGE_MODEL, save_jsonl
from braintrust import Eval
from autoevals import init, Factuality
from scripts.agent_checks import check

sync, _ = openai_clients()
init(client=sync, default_model=JUDGE_MODEL)
T, R = tasks(), runs()
CHECKS = {}

def task(input, hooks=None):
    r = R[input["id"]]
    return {"answer": r["answer"], "actions": r["actions"], "tools": [s["tool"] for s in r["steps"]], "contexts": contexts(r)}

def factuality(input, output, expected, **_):          # LLM judge: is the answer consistent with the reference?
    s = Factuality(model=JUDGE_MODEL)(output=output["answer"], expected=expected["ref_answer"], input=input["request"])
    return {"name": "Factuality", "score": s.score}

def end_state(input, output, expected, **_):           # deterministic: exactly the expected side effects
    return {"name": "EndState", "score": float(CHECKS[input["id"]]["end_state_ok"])}

def tool_selection(input, output, expected, **_):      # deterministic: right tools, no unexpected write tool
    return {"name": "ToolSelection", "score": float(CHECKS[input["id"]]["tool_selection_ok"])}

def task_success(input, output, expected, **_):        # deterministic: end state + key facts + finished + privacy
    return {"name": "TaskSuccess", "score": float(CHECKS[input["id"]]["task_success"])}

data = []
for i, t in T.items():
    CHECKS[i] = check(t, R[i])
    data.append({"input": {"id": i, "request": t["request"]}, "expected": {"ref_answer": t["ref_answer"], "actions": t["expected_actions"]}})

t0 = time.time(); b = METER.snap()
res = Eval("quillmere-wren", data=data, task=task, scores=[factuality, end_state, tool_selection, task_success],
           experiment_name="local-replay", no_send_logs=True, max_concurrency=6)
a = METER.snap()
rows = [{"id": r.input["id"], **{k: v for k, v in (r.scores or {}).items()}} for r in res.results]
save_jsonl("checks/braintrust_local.jsonl", rows)
(Path(__file__).resolve().parent.parent / "checks/braintrust_cost.json").write_text(json.dumps(
    {"framework": "braintrust-local", "tasks": len(rows), "seconds": round(time.time() - t0, 1), **{k: a[k] - b[k] for k in a}}, indent=1))
print(res.summary)
print("BT_DONE")
