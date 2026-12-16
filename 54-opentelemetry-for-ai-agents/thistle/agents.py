"""Thistlegate quote desk: three agents, three processes, one trace.

  Concierge  (18854)  plans the job, asks the Estimator and the Scheduler, writes the customer reply
  Estimator  (18855)  picks materials and quantities, prices labour
  Scheduler  (18856)  checks the permit and crew availability, picks a crew and a start week

THISTLE_VARIANT=before  is the first version we shipped.
THISTLE_VARIANT=after   is the version after reading the traces (see README: the fixes).
Run one agent per process:  python thistle/agents.py concierge|estimator|scheduler
"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote_plus
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from thistle import telemetry
from thistle.telemetry import http_call, run_in_context, VARIANT
from thistle import genai

BACKEND = os.getenv("BACKEND_URL", "http://127.0.0.1:18857")
ESTIMATOR = os.getenv("ESTIMATOR_URL", "http://127.0.0.1:18855")
SCHEDULER = os.getenv("SCHEDULER_URL", "http://127.0.0.1:18856")
AFTER = VARIANT == "after"


def tool(name, path, args=None):
    """Every tool is a call to a back-office system, wrapped in an execute_tool span (one retry on 5xx)."""
    with genai.tool_span(name, arguments=args):
        for attempt in (1, 2):
            r = http_call("GET", BACKEND + path)
            if r.status_code < 500:
                return r.json()
        return {"error": f"HTTP {r.status_code}"}


# ---------------- Estimator ----------------
def estimate(job):
    with genai.agent_span("Estimator", "Picks materials and prices a renovation job"):
        if AFTER:
            # fix 2: retrieve only the items that match the job instead of pasting the whole catalog
            words = " ".join([job.get("job_type", "")] + list(job.get("keywords", [])))
            items = tool("search_materials", f"/materials/search?q={quote_plus(words)}&k=12", {"q": words})["items"]
        else:
            items = tool("get_catalog", "/materials/catalog")["items"]
        listing = "\n".join(f'{i["sku"]} | {i["name"]} | {i["price"]} per {i["unit"]}' for i in items)
        out = genai.chat_json([
            {"role": "system", "content": "You are the Estimator at Thistlegate Renovations. Choose the materials for the job "
             "from the catalog below and estimate quantities (area-based items in sq ft, others as counts). Use only SKUs that appear "
             'in the catalog. Use 3 to 8 lines. Reply with compact JSON only: {"lines": [{"sku": "...", "qty": number}]}\n\nCATALOG\n' + listing},
            {"role": "user", "content": json.dumps({k: job.get(k) for k in ("job_type", "area_sqft", "keywords")})}], max_tokens=400)
        lab = tool("get_labour_estimate", f"/labour?job={job.get('job_type')}&area={job.get('area_sqft', 100)}")
        prices = {i["sku"]: i["price"] for i in items}
        lines, invalid = [], []
        for ln in out.get("lines", []):
            sku = str(ln.get("sku", "")).strip()
            try:
                qty = float(ln.get("qty", 0))
            except (TypeError, ValueError):
                qty = 0
            (lines if sku in prices else invalid).append({"sku": sku, "qty": qty, "cost": round(prices.get(sku, 0) * qty, 2)})
        materials = round(sum(x["cost"] for x in lines), 2)
        labour = round(lab["hours"] * lab["rate"], 2)
        return {"lines": lines, "invalid_skus": [x["sku"] for x in invalid], "materials": materials,
                "labour_hours": lab["hours"], "labour": labour, "total": round(materials + labour, 2)}


# ---------------- Scheduler ----------------
def schedule(job):
    with genai.agent_span("Scheduler", "Checks permits and crews and proposes a start week"):
        week = job.get("start_week") or "2027-03-01"
        if AFTER:
            # fix 1a: the labour hours come from the labour table, not from a second full Estimator run
            hours = tool("get_labour_estimate", f"/labour?job={job.get('job_type')}&area={job.get('area_sqft', 100)}")["hours"]
        else:
            # cross-agent call: ask the Estimator how many labour hours the job needs
            hours = http_call("POST", ESTIMATOR + "/invoke", job).json()["labour_hours"]
        all_crews = tool("list_crews", "/crews")["crews"]
        skills = {c["id"]: c["skills"] for c in all_crews}
        permit_path = f"/permits?city={quote_plus(job.get('city', ''))}&job={job.get('job_type')}"
        if AFTER:
            # fix 1b: only crews with the right skill, looked up in parallel with the permit check
            crews = [c for c in all_crews if job.get("job_type") in c["skills"]] or all_crews
            with ThreadPoolExecutor(8) as ex:
                pf = ex.submit(run_in_context(tool, "check_permit", permit_path))
                fs = [ex.submit(run_in_context(tool, "crew_availability", f"/crews/{c['id']}/availability?week={week}")) for c in crews]
                permit = pf.result(); avail = [f.result() for f in fs]
        else:
            permit = tool("check_permit", permit_path)
            avail = [tool("crew_availability", f"/crews/{c['id']}/availability?week={week}") for c in all_crews]
        rows = "\n".join(f'{a["crew_id"]} skills={",".join(skills[a["crew_id"]])} available_week_of_{week}={a["available"]} next_open_week={a["next_open_week"]}' for a in avail)
        out = genai.chat_json([
            {"role": "system", "content": "You are the Scheduler at Thistlegate Renovations. Pick ONE crew that has the job type in its skills. "
             "Prefer a crew available in the requested week, otherwise the earliest next_open_week. If a permit is required, the work cannot start "
             'before processing_weeks after the requested week. Reply with compact JSON only: {"crew_id": "...", "start_week": "YYYY-MM-DD", "reason": "under 15 words"}'},
            {"role": "user", "content": f"job={job.get('job_type')} requested_week={week} labour_hours={hours}\npermit={json.dumps(permit)}\nCREWS\n{rows}"}], max_tokens=200)
        out.update({"permit": permit, "labour_hours": hours, "availability": avail})
        return out


# ---------------- Concierge ----------------
def concierge(req):
    with genai.agent_span("Concierge", "Front desk agent: plans a quote and answers the customer", conversation_id=req["id"]):
        cust = tool("get_customer", f"/customers/{req['customer_id']}")
        plan = genai.chat_json([
            {"role": "system", "content": "You are the Concierge at Thistlegate Renovations. Today is 2027-01-11. Turn the customer's request into a job plan. "
             "job_type is one of kitchen, bathroom, basement, deck, flooring, painting. start_week is the Monday (YYYY-MM-DD, year 2027) of the week they want. "
             'keywords are 3 to 6 short material words. Reply with JSON only: {"job_type": "...", "area_sqft": number, "city": "...", "start_week": "...", "keywords": ["..."]}'},
            {"role": "user", "content": req["text"]}], max_tokens=120)
        if AFTER:
            # fix 1c: the Estimator and the Scheduler do not depend on each other, so ask both at once
            with ThreadPoolExecutor(2) as ex:
                fe = ex.submit(run_in_context(lambda: http_call("POST", ESTIMATOR + "/invoke", plan).json()))
                fs = ex.submit(run_in_context(lambda: http_call("POST", SCHEDULER + "/invoke", plan).json()))
                est, sch = fe.result(), fs.result()
        else:
            est = http_call("POST", ESTIMATOR + "/invoke", plan).json()
            sch = http_call("POST", SCHEDULER + "/invoke", plan).json()
        permit = sch.get("permit", {})
        reply = genai.chat([
            {"role": "system", "content": "You are the Concierge at Thistlegate Renovations. Write a short, friendly quote reply (under 90 words) "
             "with the total, the crew and start week, and the permit note. Plain text, no markdown."},
            {"role": "user", "content": f"Customer: {cust.get('name')} ({cust.get('email')}, {cust.get('phone')})\nRequest: {req['text']}\n"
             f"Estimate: materials USD {est.get('materials')}, labour USD {est.get('labour')}, total USD {est.get('total')}\n"
             f"Schedule: crew {sch.get('crew_id')} starting week of {sch.get('start_week')}\nPermit: {json.dumps(permit)}"}],
            max_tokens=160, json_mode=False)
        return {"plan": plan, "estimate": est, "schedule": {k: v for k, v in sch.items() if k != "availability"},
                "availability": sch.get("availability", []), "reply": reply}


if __name__ == "__main__":
    role = sys.argv[1]
    telemetry.setup(f"thistle-{role}")
    if role == "concierge":
        telemetry.serve(18854, {("POST", "/quote"): lambda h, p, q, b: (200, concierge(b))})
    elif role == "estimator":
        telemetry.serve(18855, {("POST", "/invoke"): lambda h, p, q, b: (200, estimate(b))})
    elif role == "scheduler":
        telemetry.serve(18856, {("POST", "/invoke"): lambda h, p, q, b: (200, schedule(b))})
