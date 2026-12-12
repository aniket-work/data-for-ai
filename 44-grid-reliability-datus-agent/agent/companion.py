"""Lean companion agent: a local LLM only PLANS (JSON); Datus's own semantic tools
(SemanticTools.get_metric / query_metrics / attribute_dimensions, compiled and run by the
Dosi engine) do the work. normalise() fixes the small model's arguments in code."""
import json, os, re, sys, time, httpx

PROJECT = os.environ.get("DATUS_PROJECT", os.path.join(os.path.dirname(__file__), "..", "datus_project"))
LLM = os.environ.get("LLM_URL", "http://127.0.0.1:8841/v1/chat/completions")
os.chdir(PROJECT)
from datus.configuration.agent_config_loader import load_agent_config
from datus.tools.func_tool.semantic_tools import SemanticTools

TOOLS = SemanticTools(load_agent_config(datasource="ferncastle"))
METRICS = ["saidi", "saifi", "customer_minutes_interrupted", "major_event_customer_minutes"]
DIMS = {"region": "outage_events.region_name", "region_name": "outage_events.region_name", "cause": "outage_events.cause"}
RULES = open(os.path.join(PROJECT, "reliability_rules.md")).read()

PROMPT = """You plan calls to Datus semantic tools for Ferncastle Electric. Reply with JSON only:
{"calls": [{"tool": "query_metrics", "metrics": [...], "time_start": "YYYY-MM-DD", "time_end": "YYYY-MM-DD"},
           {"tool": "attribute_dimensions", "metric": "saidi", "dimension": "region" or "cause",
            "baseline_start": "...", "baseline_end": "...", "current_start": "...", "current_end": "..."}]}
Metrics: saidi, saifi, customer_minutes_interrupted, major_event_customer_minutes. Dates are the first and last day of each period.
Plan the FEWEST calls. Use attribute_dimensions only to explain a change between two periods (one call per dimension).
Ask for major_event_customer_minutes only when the question mentions the storm or major event days.
Examples:
Q: What was SAIDI in March 2026? -> {"calls": [{"tool": "query_metrics", "metrics": ["saidi"], "time_start": "2026-03-01", "time_end": "2026-03-31"}]}
Q: Why did SAIFI change from May to June 2026? -> {"calls": [{"tool": "attribute_dimensions", "metric": "saifi", "dimension": "region", "baseline_start": "2026-05-01", "baseline_end": "2026-05-31", "current_start": "2026-06-01", "current_end": "2026-06-30"}]}
Business rules:
""" + RULES

def plan(question):
    r = httpx.post(LLM, timeout=600, json={"messages": [{"role": "system", "content": PROMPT},
        {"role": "user", "content": question}], "temperature": 0, "max_tokens": 400,
        "response_format": {"type": "json_object"}})
    text = r.json()["choices"][0]["message"]["content"]
    return json.loads(re.sub(r"<think>.*?</think>", "", text, flags=re.S))

def day_after(d):
    import datetime as dt
    return (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()

def normalise(c):
    m = lambda x: {"saidi_minutes": "saidi", "SAIDI": "saidi", "SAIFI": "saifi"}.get(x, x.lower())
    if c.get("tool") == "query_metrics":
        mets = [m(x) for x in c.get("metrics", ["saidi"])]
        return {"tool": "query_metrics", "metrics": [x for x in mets if x in METRICS] or ["saidi"],
                "time_start": c.get("time_start", "2026-01-01"), "time_end": day_after(c.get("time_end", "2026-11-30"))}
    dim = DIMS.get(str(c.get("dimension", "region")).split(".")[-1], "outage_events.region_name")
    return {"tool": "attribute_dimensions", "metric": m(c.get("metric", "saidi")), "dimensions": [dim],
            "baseline_start": c["baseline_start"], "baseline_end": day_after(c["baseline_end"]),
            "current_start": c["current_start"], "current_end": day_after(c["current_end"])}

def run(c):
    args = {k: v for k, v in c.items() if k != "tool"}
    res = getattr(TOOLS, c["tool"])(**args)
    return res.result if res.success else "ERROR " + str(res.error)

def ask(question, emit=print):
    t0 = time.time()
    emit({"step": "plan", "question": question})
    p = plan(question)
    emit({"step": "plan_done", "plan": p, "secs": round(time.time() - t0, 1)})
    out = []
    calls = [c for v in p.values() if isinstance(v, list) for c in v if isinstance(c, dict) and "tool" in c]
    for raw in calls[:4]:
        c = normalise(raw)
        if c["tool"] == "attribute_dimensions" and c["baseline_start"] == c["current_start"]:
            continue  # nothing to explain: same period twice
        if c["tool"] == "query_metrics" and any(w in question.lower() for w in ("storm", "major event")):
            c["metrics"] = list(dict.fromkeys(c["metrics"] + ["saidi", "major_event_customer_minutes"]))
        emit({"step": "call", "call": c})
        r = run(c)
        emit({"step": "result", "tool": c["tool"], "result": r})
        out.append((c, r))
    emit({"step": "answer", "text": answer(out)})
    emit({"step": "done", "secs": round(time.time() - t0, 1)})
    return out

CUSTOMERS = 370300
def table(text):
    rows = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith(("result_id", "rows:", "page", "note"))]
    head = rows[0].split(","); return [dict(zip(head, r.split(","))) for r in rows[1:]]

def answer(out):
    """Plain code turns Datus tool results into the answer (the model never writes numbers)."""
    lines = []
    for c, r in out:
        if r.startswith("ERROR"):
            lines.append("Datus returned an error: " + r[6:200]); continue
        if c["tool"] == "query_metrics":
            row = table(r)[0]
            v = {k: float(x) for k, x in row.items()}
            if "saidi" in v: lines.append(f"SAIDI {v['saidi']:.2f} minutes per customer")
            if "saifi" in v: lines.append(f"SAIFI {v['saifi']:.3f} interruptions per customer")
            if "saidi" in v and "saifi" in v: lines.append(f"CAIDI {v['saidi'] / v['saifi']:.1f} minutes per interrupted customer")
            if v.get("major_event_customer_minutes"):
                med = v["major_event_customer_minutes"] / CUSTOMERS
                lines.append(f"Major event days add {med:.1f} minutes per customer (reported separately)")
                if "saidi" in v: lines.append(f"With the storm inside, SAIDI would read {v['saidi'] + med:.1f} minutes")
        else:
            for l in r.splitlines():
                parts = [x.strip() for x in l.split("|")]
                if l.startswith(("saidi by", "saifi by")) and len(parts) >= 3:
                    m, dim = parts[0].split(" by ")
                    a, b = parts[1].split("→")
                    lines.append(f"{m.upper()} by {dim.split('.')[-1].replace('_name', '')}: {float(a):.2f} to {float(b):.2f} ({parts[2].replace('change ', '')[:6]})")
                elif l.startswith("- ") and len(parts) >= 3 and len([x for x in lines if x.startswith("  ")]) < 6:
                    eff = parts[2].split(" ")
                    if eff[0].startswith("+"):
                        lines.append(f"  {parts[0][2:]} {float(eff[0]):+.2f} {eff[1] if len(eff) > 1 else ''}")
    return lines


if __name__ == "__main__":
    ask(" ".join(sys.argv[1:]) or "What was our SAIDI for January 1 to November 30, 2026?",
        emit=lambda e: print(json.dumps(e, default=str)))
