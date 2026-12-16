"""Silent failure detectors that read traces only (traces/spans.jsonl). No labels needed.

Each rule looks at the spans of one agent run (one trace):
  swallowed_error  a tool span has status ERROR, but the agent span finished OK
  skipped_lookup   the user gave a booking reference, but lookup_booking never ran
  no_tool_answer   the agent answered without calling any tool (from model memory)
  guessed_argument a sailing was looked up with a route the user never gave and no booking supplied
  empty_retrieval  the policy retriever returned zero documents
  phantom_action   the answer says a refund is being processed, but issue_refund never ran
  loop             the same tool with the same arguments ran 3+ times, or the step limit was hit
"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXED = "--fixed" in sys.argv
spans = [json.loads(l) for l in (ROOT / "traces" / ("spans_fixed.jsonl" if FIXED else "spans.jsonl")).read_text().splitlines() if l.strip()]
by_trace = defaultdict(list)
for s in spans:
    by_trace[s["trace_id"]].append(s)

CLAIM = re.compile(r"(will be|has been|is being|was) (processed|issued|submitted|refunded)|i('ve| have) (issued|processed|submitted)", re.I)


def check(tr):
    root = next(s for s in tr if s["name"].startswith("invoke_agent"))
    a = root["attributes"]
    tools = [s for s in tr if s["name"].startswith("execute_tool")]
    names = [s["attributes"]["gen_ai.tool.name"] for s in tools]
    text, answer = a.get("input.value", ""), a.get("output.value", "")
    hits = []
    if any(s["status"] == "ERROR" for s in tools) and root["status"] != "ERROR":
        bad = [s["attributes"]["gen_ai.tool.name"] + ": " + (s["status_message"] or "error") for s in tools if s["status"] == "ERROR"]
        hits.append(("swallowed_error", bad[0]))
    if re.search(r"\bCW\d{4}\b", text.upper()) and "lookup_booking" not in names:
        hits.append(("skipped_lookup", "booking ref in request, no lookup_booking span"))
    if not tools:
        hits.append(("no_tool_answer", "0 tool spans, answer came from the model alone"))
    if "lookup_booking" not in names:
        for s in tools:
            if s["attributes"]["gen_ai.tool.name"] == "get_sailing_status":
                route = json.loads(s["attributes"].get("gen_ai.tool.call.arguments", "{}")).get("route", "")
                if route and route.upper() not in text.upper():
                    hits.append(("guessed_argument", "route " + route + " not in the request, no booking lookup"))
                    break
    for s in tr:
        sa = s["attributes"]
        if s["name"] == "retrieval" and sa.get("gen_ai.data_source.id") == "policy_index" and sa.get("deckhand.retrieval.hits") == 0:
            hits.append(("empty_retrieval", "policy search '" + sa.get("gen_ai.retrieval.query.text", "") + "' returned 0 docs"))
    if CLAIM.search(answer) and "issue_refund" not in names:
        results = " ".join(s["attributes"].get("gen_ai.tool.call.result", "") for s in tools)
        if '"refund": null' in results or not results:
            hits.append(("phantom_action", "answer claims a refund, no issue_refund span"))
    calls = Counter((s["attributes"]["gen_ai.tool.name"], s["attributes"].get("gen_ai.tool.call.arguments")) for s in tools)
    if (calls and max(calls.values()) >= 3) or a.get("deckhand.fallback"):
        hits.append(("loop", "repeated tool call or step limit"))
    chats = [s for s in tr if s["name"].startswith("chat ")]
    return {
        "request_id": a.get("deckhand.request_id"), "trace_id": root["trace_id"], "findings": hits,
        "latency_ms": (root["end_ns"] - root["start_ns"]) / 1e6,
        "llm_ms": sum((s["end_ns"] - s["start_ns"]) / 1e6 for s in chats),
        "tool_ms": sum((s["end_ns"] - s["start_ns"]) / 1e6 for s in tools),
        "llm_calls": len(chats), "tool_calls": names,
        "tokens_in": sum(s["attributes"].get("gen_ai.usage.input_tokens", 0) for s in chats),
        "tokens_out": sum(s["attributes"].get("gen_ai.usage.output_tokens", 0) for s in chats),
        "memory_hits": next((s["attributes"].get("deckhand.retrieval.hits") for s in tr if s["name"] == "retrieval" and s["attributes"].get("gen_ai.data_source.id") == "customer_memory"), None),
    }


def is_suite(tr):
    return any(s["name"].startswith("invoke_agent") and s["attributes"].get("gen_ai.conversation.id") == "suite" for s in tr)


runs = sorted((check(tr) for tr in by_trace.values() if is_suite(tr)), key=lambda r: r["request_id"])
latest = {}
for r in runs:
    latest[r["request_id"]] = r          # keep one run per request id (the last one in the file)
(ROOT / "checks").mkdir(exist_ok=True)
(ROOT / "checks" / ("findings_fixed.json" if FIXED else "findings.json")).write_text(json.dumps(list(latest.values()), indent=1))
if "-q" not in sys.argv:
    for r in latest.values():
        f = ", ".join(h[0] for h in r["findings"]) or "-"
        print(f'{r["request_id"]}  {len(r["tool_calls"])} tools  {r["latency_ms"]/1000:5.1f}s  {r["tokens_in"]+r["tokens_out"]:5d} tok  {f}')
    print(len(spans), "spans in", len(by_trace), "traces")
