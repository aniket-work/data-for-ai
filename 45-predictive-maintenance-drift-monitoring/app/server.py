"""Tarnwick monitoring console: FastAPI + one HTML page.  Run: uvicorn app.server:app --port 8852
The page shows fleet status and charts (every number from the OSSIE metric engine) and runs the monitoring agent live (Server-Sent Events)."""
import asyncio, json, pathlib, queue, threading
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from agent.agent import MonitoringAgent, W7, W30, M30

app = FastAPI(); AG = MonitoringAgent(); ST = pathlib.Path(__file__).with_name("static"); RUNS = pathlib.Path(__file__).resolve().parent.parent / "runs"
app.mount("/static", StaticFiles(directory=ST), name="static")
LOCK = threading.Lock()

@app.get("/")
def index(): return FileResponse(ST / "index.html", headers={"Cache-Control": "no-store"})

@app.get("/api/overview")
def overview():
    O = AG.L.ossie
    q = lambda *a, **k: O.query(*a, **k)["rows"]
    mach = {r["machine_id"]: dict(r) for r in q(["failure_event_count"], ["machine_id", "machine_name", "line_name"], start="2026-01-01", end="2026-12-31")}
    mach.update({r["machine_id"]: {**mach.get(r["machine_id"], {}), **r} for r in q(["failure_event_count"], ["machine_id", "machine_name", "line_name"], start=W30[0], end=W30[1])})
    for r in q(["avg_predicted_failure_prob", "flagged_days"], ["machine_id", "machine_name", "line_name"], start=W7[0], end=W7[1]): mach.setdefault(r["machine_id"], {}).update(r)
    for r in q(["vibration_drift_score", "temp_drift_score", "pressure_drift_score"], ["machine_id"], start=W7[0], end=W7[1]): mach[r["machine_id"]].update(r)
    for r in q(["avg_vibration_mm_s"], ["machine_id"], start=W7[0], end=W7[1]): mach[r["machine_id"]].update(r)
    for r in q(["failure_event_count", "downtime_minutes"], ["machine_id"], start=W30[0], end=W30[1]): mach[r["machine_id"]].update(stops_30d=r["failure_event_count"], downtime_30d=r["downtime_minutes"])
    for m in mach.values(): m.setdefault("stops_30d", 0); m["failure_event_count"] = m["stops_30d"]
    f30 = q(["prediction_accuracy", "recall"], [], start=M30[0], end=M30[1])[0]
    return JSONResponse(dict(as_of="2026-11-30", machines=sorted(mach.values(), key=lambda m: m["machine_id"]), accuracy30=f30["prediction_accuracy"], recall30=f30["recall"],
                             rules=dict(warn=AG.rules["POL-VIB-01"]["warn"], critical=AG.rules["POL-VIB-01"]["critical"], psi=AG.rules["POL-DRF-02"]["significant"], accuracy_floor=AG.rules["POL-MDL-03"]["accuracy_floor"], recall_floor=AG.rules["POL-MDL-03"]["recall_floor"])))

@app.get("/api/series")
def series(machine: str = "M-202"):
    O = AG.L.ossie; f = {"machine_id": machine}; w = ("2026-08-01", "2026-11-30")
    q = lambda m, d: O.query(m, d, f, w[0], w[1])["rows"]
    vib = q(["avg_vibration_mm_s"], ["day"]); risk = q(["avg_predicted_failure_prob"], ["day"]); psi = q(["vibration_drift_score", "temp_drift_score"], ["day"]); acc = q(["prediction_accuracy"], ["day"]); ev = q(["downtime_minutes"], ["day", "failure_mode"])
    return JSONResponse(dict(machine=machine, days=[r["day"] for r in vib], vib=[r["avg_vibration_mm_s"] for r in vib], risk=[r["avg_predicted_failure_prob"] for r in risk], psi=[r["vibration_drift_score"] for r in psi],
                             tpsi=[r["temp_drift_score"] for r in psi], correct=[r["prediction_accuracy"] for r in acc], events=ev))

@app.get("/api/layers")
def layers():
    og = AG.L.onto
    return JSONResponse(dict(nodes=[dict(id=c, desc=v["description"], virtual=bool(v.get("virtual")), knowledge=bool(v.get("knowledge")), sub=v.get("subclass_of")) for c, v in og.concepts.items()],
                             edges=[dict(id=n, source=r["from"], target=r["to"], desc=r.get("description", "")) for n, r in og.rels.items()],
                             ossie=[dict(name=c["name"], scope=c["scope"], sql=c["sql"]) for c in AG.L.ossie.catalogue()], okf=[dict(id=k, title=v["title"], detail=v["description"]) for k, v in AG.rules.items()],
                             stats=dict(triples=len(og.g), instances=og.n_instances)))

@app.get("/api/last")
def last():
    p = RUNS / "latest.json"
    return JSONResponse(json.loads(p.read_text()) if p.exists() else [])

@app.get("/api/run")
def run():
    qq = queue.Queue()
    def work():
        if not LOCK.acquire(blocking=False): qq.put(dict(step="error", text="a run is already in progress")); qq.put(None); return
        ev = []
        try:
            AG.run(emit=lambda e: (ev.append(e), qq.put(e)))
            RUNS.mkdir(exist_ok=True); (RUNS / "latest_ui.json").write_text(json.dumps(ev, default=str))
        except Exception as e: qq.put(dict(step="error", text=str(e)))
        finally: LOCK.release(); qq.put(None)
    threading.Thread(target=work, daemon=True).start()
    async def gen():
        while True:
            e = await asyncio.to_thread(qq.get)
            if e is None: break
            yield "data: " + json.dumps(e, default=str) + "\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")
