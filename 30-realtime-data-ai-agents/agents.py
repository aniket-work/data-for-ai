"""Two agents over the same question. Tools are real queries; the local LLM reads the tool results and writes the recommendation.
- batch agent: reads the overnight (02:00) DuckDB snapshot.
- event-driven agent: reads the serving tables fed live by Kafka + Flink."""
import json, datetime as dt, requests, duckdb, time
from common import *

PRIO = {"Gift": 0, "Plus": 1, "Standard": 2}
TODAY = dt.date(2026, 12, 3)
TRANSIT = {("RNO", "Ground"): 2, ("RNO", "Express"): 1, ("CMH", "Ground"): 4, ("CMH", "Express"): 2}
COST = {"CMH_Ground": 4, "CMH_Express": 22}   # extra $ per unit for a cross-country split-ship

def llm(system, user, max_tokens=230):
    r = requests.post(LLM, json={"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                                 "temperature": 0.2, "max_tokens": max_tokens, "cache_prompt": True}, timeout=300)
    return r.json()["choices"][0]["message"]["content"].strip()

def plan_mitigation(at_risk, inv):
    """Deterministic planner: fill earliest promise dates from Reno stock first, then split-ship the rest from Columbus."""
    rno = inv.get("RNO", 0); cmh = inv.get("CMH", 0)
    rows = sorted(at_risk, key=lambda o: (o["promise_date"], PRIO.get(o["tier"], 3), o["order_id"]))
    plan = {"reno": [], "cmh_ground": [], "cmh_express": [], "unresolved": []}
    for o in rows:
        q = o["qty"]
        if rno >= q: rno -= q; plan["reno"].append(o); continue
        if cmh >= q:
            cmh -= q
            days = TRANSIT[("CMH", "Ground")]
            arrive = TODAY + dt.timedelta(days=1 + days)
            (plan["cmh_ground"] if arrive <= o["promise_date"] else plan["cmh_express"]).append(o)
        else: plan["unresolved"].append(o)
    u = lambda L: sum(x["qty"] for x in L)
    cost = u(plan["cmh_ground"]) * COST["CMH_Ground"] + u(plan["cmh_express"]) * COST["CMH_Express"]
    return {"reno_orders": len(plan["reno"]), "reno_units": u(plan["reno"]),
            "ground_orders": len(plan["cmh_ground"]), "ground_units": u(plan["cmh_ground"]),
            "express_orders": len(plan["cmh_express"]), "express_units": u(plan["cmh_express"]),
            "unresolved_orders": len(plan["unresolved"]), "extra_cost_usd": cost}

SYS = ("You are an operations agent for Fernhollow Outdoor Gear. Use ONLY the tool results given. "
       "Reply in exactly this format and nothing else:\nHEADLINE: <one sentence, max 20 words>\n- <action 1, max 22 words>\n- <action 2, max 22 words>\n- <action 3, max 22 words>")

class Agents:
    def __init__(self, live_con, lock, emit):
        self.live, self.lock, self.emit = live_con, lock, emit

    def _q(self, sql, params=None, con=None):
        with self.lock:
            cur = (con or self.live).cursor()
            cur.execute(sql, params or [])
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def step(self, agent, n, tool, args, result_lines, state="done"):
        self.emit({"type": "step", "agent": agent, "n": n, "tool": tool, "args": args, "lines": result_lines, "state": state})

    # ---------------- event-driven agent ----------------
    def run_live(self, shipment_id):
        A = "live"; t0 = time.time()
        self.emit({"type": "agent_start", "agent": A, "trigger": f"delay_alerts: {shipment_id}"})
        d = self._q("SELECT * FROM delay_alerts WHERE shipment_id=? ORDER BY event_ts DESC LIMIT 1", [shipment_id])[0]
        self.step(A, 1, "get_delay_alert", shipment_id, [f"{d['qty']} units {d['sku']} to {d['dc']} · {d['supplier']}", f"ETA {str(d['old_eta'])[5:16]} → {str(d['new_eta'])[5:16]} (+{d['delay_hours']} h)", f"reason: {d['reason']}"])
        inv = self._q("SELECT dc, on_hand FROM inventory_live WHERE sku=? ORDER BY dc", [d["sku"]])
        invd = {r["dc"]: int(r["on_hand"]) for r in inv}
        self.step(A, 2, "get_live_inventory", d["sku"], [f"{DCS[k]} ({k}): {v} on hand" for k, v in invd.items()])
        # wait until Flink's join output stops growing
        last, stable = -1, 0
        for _ in range(60):
            n = self._q("SELECT COUNT(*) c FROM at_risk_orders WHERE shipment_id=?", [shipment_id])[0]["c"]
            stable = stable + 1 if n == last and n > 0 else 0
            last = n
            if stable >= 3: break
            time.sleep(0.5)
        risk = self._q("SELECT * FROM at_risk_orders WHERE shipment_id=? ORDER BY promise_date", [shipment_id])
        units = sum(r["qty"] for r in risk)
        tot = self._q("SELECT COUNT(*) c, COALESCE(SUM(qty),0) u FROM order_lines WHERE allocated_shipment_id=?", [shipment_id])[0]
        tiers = {}
        for r in risk: tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
        self.step(A, 3, "get_affected_orders", shipment_id, [f"{len(risk)} of {tot['c']} open orders ({units} of {int(tot['u'])} units) miss their promise date", f"earliest promise {risk[0]['promise_date']}, latest {risk[-1]['promise_date']}", "tiers: " + ", ".join(f"{k} {v}" for k, v in sorted(tiers.items(), key=lambda kv: PRIO[kv[0]]))])
        plan = plan_mitigation(risk, invd)
        self.step(A, 4, "plan_mitigation", f"{len(risk)} orders", [f"Reno stock: {plan['reno_orders']} orders / {plan['reno_units']} units", f"Columbus ground split-ship: {plan['ground_orders']} orders / {plan['ground_units']} units", f"Columbus express split-ship: {plan['express_orders']} orders / {plan['express_units']} units", f"unresolved: {plan['unresolved_orders']} · extra cost ${plan['extra_cost_usd']}"])
        self.emit({"type": "agent_thinking", "agent": A})
        facts = (f"Shipment {shipment_id} ({d['qty']} x {SKUS[d['sku']]}) was due {str(d['old_eta'])[:16]} and is now delayed to {str(d['new_eta'])[:16]} ({d['reason']}). "
                 f"Live stock of {SKUS[d['sku']]}: " + ", ".join(f"{DCS[k]} {v}" for k, v in invd.items()) + ". "
                 f"{len(risk)} customer orders ({units} units) would miss their promise date. Mitigation plan: ship {plan['reno_units']} units from Reno stock now; "
                 f"split-ship {plan['ground_units']} units from Columbus by ground and {plan['express_units']} units from Columbus by 2-day express (extra cost ${plan['extra_cost_usd']}); "
                 f"{plan['unresolved_orders']} orders unresolved. The other {tot['c']-len(risk)} open orders ({int(tot['u'])-units} units) are not at risk and stay on the delayed shipment.")
        text = llm(SYS, facts + " Write the recommendation.")
        self.emit({"type": "agent_done", "agent": A, "text": text, "seconds": round(time.time() - t0, 1), "stats": {"at_risk": len(risk), "units": units, **plan}})

    # ---------------- batch agent (yesterday's data) ----------------
    def run_batch(self, shipment_id=SHIPMENT):
        A = "batch"; t0 = time.time()
        con = duckdb.connect(SNAPSHOT_DB, read_only=True)
        self.emit({"type": "agent_start", "agent": A, "trigger": "scheduled 08:00 batch run (reads the 02:00 snapshot)"})
        ib = con.execute("SELECT shipment_id, sku, qty, dc, eta, status FROM inbound WHERE shipment_id=?", [shipment_id]).fetchone()
        self.step(A, 1, "get_inbound_shipment", shipment_id, [f"{ib[2]} units {ib[1]} to {ib[3]}", f"status {ib[5]} · ETA {str(ib[4])[5:16]}", "snapshot taken 12-03 02:00"])
        inv = {r[0]: int(r[1]) for r in con.execute("SELECT dc, on_hand FROM inventory WHERE sku=? ORDER BY dc", [ib[1]]).fetchall()}
        self.step(A, 2, "get_inventory_snapshot", ib[1], [f"{DCS[k]} ({k}): {v} on hand" for k, v in inv.items()])
        orders = con.execute("SELECT SUM(qty), COUNT(*) FROM orders WHERE allocated_shipment_id=?", [shipment_id]).fetchone()
        eta = ib[4]
        late = con.execute("SELECT COUNT(*) FROM orders WHERE allocated_shipment_id=? AND promise_date < CAST(? + INTERVAL 2 DAY AS DATE)", [shipment_id, eta]).fetchone()[0]
        self.step(A, 3, "get_affected_orders", shipment_id, [f"{late} orders miss their promise date", f"{orders[1]} open orders, {orders[0]} units reserved", "inbound ETA is before every promise date"])
        con.close()
        self.emit({"type": "agent_thinking", "agent": A})
        facts = (f"Shipment {shipment_id} ({ib[2]} x {SKUS[ib[1]]}) is IN_TRANSIT with ETA {str(ib[4])[:16]}. Overnight stock: " + ", ".join(f"{DCS[k]} {v}" for k, v in inv.items()) +
                 f". {orders[1]} open orders ({orders[0]} units) are reserved against it; {late} orders miss their promise date. If no order is at risk, say no action is needed.")
        text = llm(SYS, facts + " Write the recommendation.")
        self.emit({"type": "agent_done", "agent": A, "text": text, "seconds": round(time.time() - t0, 1), "stats": {"at_risk": late, "units": 0}})
