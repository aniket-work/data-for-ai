"""Fernhollow Operations Console: Kafka consumer -> DuckDB serving tables, agents, SSE-less polling API."""
import json, threading, time, random, datetime as dt, duckdb, requests, os
from flask import Flask, jsonify, request, send_from_directory
from confluent_kafka import Consumer, Producer
from common import *
from agents import Agents

app = Flask(__name__, static_folder="static")
lock = threading.RLock()
live = duckdb.connect(":memory:")
for ddl in [
    "CREATE TABLE inventory_live(sku VARCHAR, dc VARCHAR, on_hand BIGINT, last_event_ts TIMESTAMP, PRIMARY KEY(sku, dc))",
    "CREATE TABLE delay_alerts(event_id VARCHAR, shipment_id VARCHAR, sku VARCHAR, qty INT, dc VARCHAR, supplier VARCHAR, old_eta TIMESTAMP, new_eta TIMESTAMP, delay_hours BIGINT, reason VARCHAR, event_ts TIMESTAMP)",
    "CREATE TABLE order_lines(order_id VARCHAR PRIMARY KEY, customer VARCHAR, tier VARCHAR, sku VARCHAR, qty INT, dc VARCHAR, ship_method VARCHAR, promise_date DATE, allocated_shipment_id VARCHAR, placed_ts TIMESTAMP)",
    "CREATE TABLE at_risk_orders(order_id VARCHAR PRIMARY KEY, customer VARCHAR, tier VARCHAR, sku VARCHAR, qty INT, dc VARCHAR, ship_method VARCHAR, promise_date DATE, shipment_id VARCHAR, new_eta TIMESTAMP)",
]: live.execute(ddl)
EVENTS, SEQ = [], [0]
STATE = {"ready": False, "agent_running": {"live": False, "batch": False}, "flink_jobs": []}
def emit(e):
    with lock:
        SEQ[0] += 1; e["seq"] = SEQ[0]; e["t"] = time.strftime("%H:%M:%S"); EVENTS.append(e)
agents = Agents(live, lock, emit)
prod = Producer({"bootstrap.servers": BOOT})
SIM = lambda: dt.datetime(2026, 12, 3, 10, 12, 0) + dt.timedelta(seconds=int(time.time() - T_START))
T_START = time.time()
FMT = "%Y-%m-%d %H:%M:%S"

def summarize(topic, v):
    if topic == "inventory_events": return f"{v['sku']} {v['dc']} {v['delta']:+d} {v['reason']}"
    if topic == "shipment_events": return f"{v['shipment_id']} {v['status']} ETA {str(v['new_eta'])[5:16]}"
    if topic == "order_lines": return f"{v['order_id']} {v['sku']} x{v['qty']} promise {v['promise_date']}"
    if topic == "inventory_live": return f"{v['sku']} {v['dc']} on_hand={v['on_hand']}"
    if topic == "delay_alerts": return f"{v['shipment_id']} +{v['delay_hours']}h new ETA {str(v['new_eta'])[5:16]}"
    if topic == "at_risk_orders": return f"{v['order_id']} {v['tier']} x{v['qty']} promise {v['promise_date']}"
    return ""

def consume():
    c = Consumer({"bootstrap.servers": BOOT, "group.id": f"console-{int(time.time())}", "auto.offset.reset": "earliest", "enable.auto.commit": False})
    c.subscribe(["inventory_live", "delay_alerts", "at_risk_orders", "inventory_events", "shipment_events", "order_lines"])
    quiet = time.time(); seen = False; start = time.time()
    while True:
        m = c.poll(0.3)
        if m is None or m.error():
            if m is None and not STATE["ready"] and ((seen and time.time() - quiet > 2.5) or time.time() - start > 40): STATE["ready"] = True
            continue
        quiet = time.time(); seen = True
        t = m.topic(); v = json.loads(m.value()) if m.value() else None
        if v is None: continue
        with lock:
            if t == "inventory_live": live.execute("INSERT OR REPLACE INTO inventory_live VALUES (?,?,?,?)", [v["sku"], v["dc"], v["on_hand"], v["last_event_ts"]])
            elif t == "delay_alerts":
                live.execute("INSERT INTO delay_alerts VALUES (?,?,?,?,?,?,?,?,?,?,?)", [v[k] for k in ["event_id","shipment_id","sku","qty","dc","supplier","old_eta","new_eta","delay_hours","reason","event_ts"]])
            elif t == "order_lines":
                live.execute("INSERT OR REPLACE INTO order_lines VALUES (?,?,?,?,?,?,?,?,?,?)", [v[k] for k in ["order_id","customer","tier","sku","qty","dc","ship_method","promise_date","allocated_shipment_id","placed_ts"]])
            elif t == "at_risk_orders":
                live.execute("INSERT OR REPLACE INTO at_risk_orders VALUES (?,?,?,?,?,?,?,?,?,?)", [v[k] for k in ["order_id","customer","tier","sku","qty","dc","ship_method","promise_date","shipment_id","new_eta"]])
        if STATE["ready"]:
            emit({"type": "kafka", "topic": t, "text": summarize(t, v)})
            if t == "delay_alerts" and not STATE["agent_running"]["live"]:
                threading.Thread(target=run_agent, args=("live", v["shipment_id"]), daemon=True).start()

def run_agent(which, sid):
    STATE["agent_running"][which] = True
    try:
        (agents.run_live if which == "live" else agents.run_batch)(sid)
    except Exception as ex:
        emit({"type": "agent_done", "agent": which, "text": f"ERROR: {ex}", "seconds": 0, "stats": {}})
    finally: STATE["agent_running"][which] = False

def trickle():
    while True:
        time.sleep(random.uniform(2.5, 4.0))
        if not STATE["ready"] or os.environ.get("NO_TRICKLE"): continue
        sku, dc = random.choice([("STV-1", "RNO"), ("LMP-3", "RNO"), ("LMP-3", "CMH"), ("STV-1", "CMH")])
        prod.produce("inventory_events", json.dumps({"sku": sku, "dc": dc, "delta": -random.choice([1, 1, 2]), "reason": "SALE", "event_ts": SIM().strftime(FMT)}).encode()); prod.poll(0)

def flink_poll():
    while True:
        try:
            js = requests.get(FLINK + "/jobs/overview", timeout=3).json()["jobs"]
            STATE["flink_jobs"] = [{"name": j["name"], "state": j["state"]} for j in js if j["state"] == "RUNNING"]
        except Exception: pass
        time.sleep(3)

@app.route("/")
def index(): return send_from_directory("static", "index.html")
@app.route("/api/events")
def events():
    since = int(request.args.get("since", 0))
    with lock:
        ev = [e for e in EVENTS if e["seq"] > since][:200]
        inv = live.execute("SELECT sku, dc, on_hand FROM inventory_live WHERE sku='TRL-45' ORDER BY dc").fetchall()
        snap = duckdb.connect(SNAPSHOT_DB, read_only=True); sinv = snap.execute("SELECT dc, on_hand FROM inventory WHERE sku='TRL-45' ORDER BY dc").fetchall(); snap.close()
        nrisk = live.execute("SELECT COUNT(*), COALESCE(SUM(qty),0) FROM at_risk_orders").fetchone()
    return jsonify({"events": ev, "last": EVENTS[-1]["seq"] if EVENTS else 0, "ready": STATE["ready"], "sim": SIM().strftime("%a %b %d · %H:%M"),
                    "live_inv": {r[1]: int(r[2]) for r in inv}, "snap_inv": {r[0]: int(r[1]) for r in sinv}, "at_risk": {"orders": nrisk[0], "units": int(nrisk[1])},
                    "jobs": STATE["flink_jobs"], "running": STATE["agent_running"]})
@app.route("/api/fire", methods=["POST"])
def fire():
    now = SIM().strftime(FMT)
    ev = {"event_id": f"EVT-{int(time.time())%100000}", "shipment_id": SHIPMENT, "status": "DELAYED", "sku": "TRL-45", "qty": 500, "dc": "RNO", "supplier": "Pinecrest Mills",
          "eta": OLD_ETA, "new_eta": NEW_ETA, "reason": "Rail yard congestion", "event_ts": now}
    prod.produce("shipment_events", json.dumps(ev).encode()); prod.flush()
    return jsonify(ok=True)
@app.route("/api/batch", methods=["POST"])
def batch():
    if not STATE["agent_running"]["batch"]: threading.Thread(target=run_agent, args=("batch", SHIPMENT), daemon=True).start()
    return jsonify(ok=True)
@app.route("/api/reset", methods=["POST"])
def reset():
    with lock:
        live.execute("DELETE FROM delay_alerts"); live.execute("DELETE FROM at_risk_orders"); EVENTS.clear(); SEQ[0] = 0
    return jsonify(ok=True)

if __name__ == "__main__":
    for f in (consume, trickle, flink_poll): threading.Thread(target=f, daemon=True).start()
    app.run("127.0.0.1", 5055, threaded=True)
