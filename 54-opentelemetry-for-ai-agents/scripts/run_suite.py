"""Send the 12 quote requests through the Thistlegate quote desk, one at a time.
The 'web' service starts the root span; every agent, tool and LLM call below it joins the same trace.
Usage: python scripts/run_suite.py [--only Q01 Q02]      (THISTLE_VARIANT labels the run; the agents decide the behaviour)
"""
import argparse, json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from opentelemetry import trace
from opentelemetry.trace import SpanKind
from thistle import telemetry
from thistle.telemetry import http_call, VARIANT
from thistle.backend import CREWS

CONCIERGE = os.getenv("CONCIERGE_URL", "http://127.0.0.1:18854")
SKILLS = {c["id"]: c["skills"] for c in CREWS}


def check(req, out):
    """Did the faster version still give a correct quote? Same checks for before and after."""
    est, sch, plan = out.get("estimate", {}), out.get("schedule", {}), out.get("plan", {})
    avail = {a["crew_id"]: a for a in out.get("availability", [])}
    crew = sch.get("crew_id")
    return {
        "skus_real": len(est.get("lines", [])) >= 2 and not est.get("invalid_skus"),
        "total_positive": (est.get("total") or 0) > 0,
        "crew_has_skill": crew in SKILLS and plan.get("job_type") in SKILLS[crew],
        "crew_checked": crew in avail,
        "permit_known": "permit_required" in sch.get("permit", {}),
    }


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", nargs="*"); ap.add_argument("--out")
    a = ap.parse_args()
    tracer = telemetry.setup("thistle-web")
    reqs = json.loads((ROOT / "data/requests.json").read_text())
    if a.only:
        reqs = [r for r in reqs if r["id"] in a.only]
    out_path = Path(a.out or ROOT / "runs" / f"{VARIANT}.jsonl"); out_path.parent.mkdir(exist_ok=True)
    with out_path.open("a") as f:
        for r in reqs:
            t0 = time.time()
            with tracer.start_as_current_span("quote_request", kind=SpanKind.INTERNAL, attributes={
                    "thistle.request_id": r["id"], "thistle.variant": VARIANT}) as span:
                resp = http_call("POST", CONCIERGE + "/quote", r)
                tid = format(span.get_span_context().trace_id, "032x")
            out = resp.json() if resp.status_code == 200 else {"error": resp.text}
            sec = round(time.time() - t0, 2)
            c = check(r, out)
            f.write(json.dumps({"id": r["id"], "variant": VARIANT, "trace_id": tid, "seconds": sec, "status": resp.status_code,
                                "checks": c, "ok": all(c.values()), **out}) + "\n"); f.flush()
            bad = [k for k, v in c.items() if not v]
            print(f'{r["id"]} {VARIANT:6s} {sec:6.1f}s  trace {tid[:12]}  total {out.get("estimate", {}).get("total")}  '
                  f'crew {out.get("schedule", {}).get("crew_id")}  ok={not bad} {bad if bad else ""}', flush=True)
    trace.get_tracer_provider().shutdown()


if __name__ == "__main__":
    main()
