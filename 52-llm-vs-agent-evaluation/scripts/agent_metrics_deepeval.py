"""DeepEval agentic metrics on Wren's trajectories, judged by the local model.
TaskCompletion (LLM judge), ToolCorrectness (deterministic vs expected tools), ArgumentCorrectness (LLM judge)."""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evals.common import tasks, runs, save_jsonl, METER
from evals.deepeval_judge import LocalJudge
from deepeval.test_case import LLMTestCase, ToolCall
from deepeval.metrics import TaskCompletionMetric, ToolCorrectnessMetric, ArgumentCorrectnessMetric

T, R = tasks(), runs()
judge = LocalJudge()
only = set(sys.argv[1:])
ids = [i for i in T if i in R and (not only or i in only)]


def one(i):
    t, r = T[i], R[i]
    called = [ToolCall(name=s["tool"], input_parameters=s["args"], output=s["result"]) for s in r["steps"]]
    expected = [ToolCall(name=n) for n in t["required_tools"]]
    tc = LLMTestCase(input=t["request"], actual_output=r["answer"] or "(no answer)", tools_called=called, expected_tools=expected)
    row = {"id": i}
    for name, m in [("task_completion", TaskCompletionMetric(model=judge, async_mode=False)),
                    ("tool_correctness", ToolCorrectnessMetric(model=judge, async_mode=False, include_reason=False)),
                    ("argument_correctness", ArgumentCorrectnessMetric(model=judge, async_mode=False, include_reason=False))]:
        t0 = time.time()
        try:
            if name == "argument_correctness" and not called:
                row[name], row[name + "_reason"] = None, "no tool calls"
            else:
                m.measure(tc, _show_indicator=False); row[name] = m.score; row[name + "_reason"] = (m.reason or "")[:300]
        except Exception as e:
            row[name] = None; row[name + "_reason"] = f"error: {type(e).__name__}: {str(e)[:200]}"
        row[name + "_s"] = round(time.time() - t0, 2)
    print(i, {k: row[k] for k in ("task_completion", "tool_correctness", "argument_correctness")}, flush=True)
    return row

t0 = time.time(); b = METER.snap()
with ThreadPoolExecutor(6) as ex:
    rows = list(ex.map(one, ids))
a = METER.snap()
save_jsonl("checks/agent_deepeval.jsonl", rows)
(Path(__file__).resolve().parent.parent / "checks/agent_deepeval_cost.json").write_text(json.dumps(
    {"framework": "deepeval-agentic", "tasks": len(rows), "seconds": round(time.time() - t0, 1), **{k: a[k] - b[k] for k in a}}, indent=1))
print("AGENT_DE_DONE")
