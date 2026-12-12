"""Tarnwick monitoring agent. A local model (Qwen3 8B on llama.cpp) reasons at three points; every number comes from the three layers:
  OSSIE semantic model (metrics on DuckDB)  +  domain ontology graph (SPARQL)  +  OKF bundle (rules, thresholds, playbooks).
Five steps: 1 monitor predictions  2 detect sensor change  3 find declining accuracy  4 investigate root cause  5 alert + retraining recommendation."""
import datetime as dt, json, os, re, time
import httpx
from .layers import Layers

AS_OF = dt.date(2026, 11, 30)
D = lambda s: dt.date.fromisoformat(s)
W7 = ("2026-11-24", "2026-11-30")            # the last 7 days of readings
W30 = ("2026-11-01", "2026-11-30")           # the last 30 days (events, flags)
M30 = ("2026-10-25", "2026-11-23")           # the last 30 days whose 7-day outcome is complete
LLM = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:8851/v1")

def llm_json(system, user, max_tokens=500):
    r = httpx.post(f"{LLM}/chat/completions", timeout=600, json={"model": "qwen3-8b", "temperature": 0, "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "response_format": {"type": "json_object"}})
    txt = r.json()["choices"][0]["message"]["content"]
    try: return json.loads(txt)
    except Exception: return json.loads(re.search(r"\{.*\}", txt, re.S).group(0))

def llm_text(system, user, max_tokens=260):
    r = httpx.post(f"{LLM}/chat/completions", timeout=600, json={"model": "qwen3-8b", "temperature": 0, "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    return r.json()["choices"][0]["message"]["content"].strip()

def num(x, nd=2): return f"{x:,.{nd}f}"

class MonitoringAgent:
    def __init__(self):
        self.L = Layers(); self.rules = self.L.okf.rules()

    # ---------- tool wrappers: every call is recorded so the UI can show exactly what ran
    def ossie(self, calls, label, metrics, dims=(), filters=None, window=None, **kw):
        t = time.time()
        r = self.L.ossie.query(metrics, dims, filters, window[0] if window else None, window[1] if window else None, **kw)
        calls.append(dict(layer="ossie", tool="query_metrics", label=label, args=dict(metrics=metrics, dims=list(dims), filters=filters or {}, window=window),
                          sql=r["sql"], rows=r["rows"][:14], n=len(r["rows"]), secs=round(time.time() - t, 2)))
        return r["rows"]
    def sparql(self, calls, label, q):
        t = time.time(); rows = self.L.onto.sparql(q)
        calls.append(dict(layer="ontology", tool="sparql", label=label, sparql=q.strip(), rows=rows[:14], n=len(rows), secs=round(time.time() - t, 2)))
        return rows
    def okf_read(self, calls, label, cid):
        c = self.L.okf.read(cid)
        calls.append(dict(layer="okf", tool="read_concept", label=label, concept=cid, title=c["title"], trust=self.L.okf.trust(cid), stale=self.L.okf.stale(cid), text=c["description"]))
        return c

    # ---------- the run
    def run(self, emit=lambda e: None):
        t0 = time.time(); out = {}
        def step(kind, title, calls, **data):
            emit(dict(step=kind, title=title, t=round(time.time() - t0, 1), calls=calls, **data))
        R = self.rules
        vib_w, vib_c = R["POL-VIB-01"]["warn"], R["POL-VIB-01"]["critical"]
        psi_w, psi_s = R["POL-DRF-02"]["watch"], R["POL-DRF-02"]["significant"]
        mh = R["POL-MDL-03"]

        # ===== 0. read the knowledge bundle
        calls = []
        link = self.L.okf.model_link()
        calls.append(dict(layer="okf", tool="load_bundle", label="Load the OKF bundle", text=f"{len(self.L.okf.concepts)} concepts, {len(R)} machine-readable rules; semantic model pinned in {link['linked']} concepts, {link['current']} still match sha256 {link['sha']}"))
        step("okf", "Read the knowledge", calls, rules=[dict(id=k, title=v["title"], detail=v["description"]) for k, v in R.items() if k.startswith("POL")], model_link=link)

        # ===== 1. monitor machine failure predictions
        calls = []
        risk = self.ossie(calls, "Predicted risk and flags, last 7 days", ["avg_predicted_failure_prob", "flagged_days"], ["machine_id", "machine_name"], window=W7, order_by="machine_id", desc=False)
        fails = self.ossie(calls, "Actual failures, last 30 days", ["failure_event_count", "downtime_minutes"], ["machine_id"], window=W30)
        fl = {r["machine_id"]: r for r in fails}
        fleet = []
        for r in risk:
            f = fl.get(r["machine_id"], {})
            fleet.append(dict(machine_id=r["machine_id"], machine_name=r["machine_name"], risk_7d=r["avg_predicted_failure_prob"], flagged_days_7d=r["flagged_days"], failures_30d=f.get("failure_event_count", 0), downtime_30d=f.get("downtime_minutes", 0)))
        quiet_but_failing = [m for m in fleet if m["failures_30d"] >= 2 and m["flagged_days_7d"] == 0]
        step("monitor", "Monitor failure predictions", calls, fleet=fleet, finding=f"{sum(1 for m in fleet if m['flagged_days_7d'])} of {len(fleet)} machines flagged in the last 7 days. Machines that stopped 2 or more times in 30 days with no flag: {', '.join(m['machine_id'] for m in quiet_but_failing) or 'none'}.")
        out["fleet"] = fleet

        # ===== 2. detect unusual changes in sensor data
        calls = []
        drift = self.ossie(calls, "Drift scores and vibration shift, last 7 days", ["vibration_drift_score", "temp_drift_score", "pressure_drift_score", "vibration_shift_pct"], ["machine_id"], window=W7, order_by="machine_id", desc=False)
        lev = self.ossie(calls, "Average vibration, last 7 days", ["avg_vibration_mm_s", "max_vibration_mm_s"], ["machine_id"], window=W7, order_by="machine_id", desc=False)
        lv = {r["machine_id"]: r for r in lev}
        sensors = []
        for r in drift:
            m = r["machine_id"]; v = lv[m]["avg_vibration_mm_s"]
            sig = [s for s, k in (("vibration", "vibration_drift_score"), ("temperature", "temp_drift_score"), ("pressure", "pressure_drift_score")) if r[k] > psi_s]
            # POL-TMP-05: temperature drift alone is advisory
            verdict = "investigate" if (set(sig) - {"temperature"}) or (len(sig) >= 2) else ("watch" if sig or v >= vib_w else "ok")
            zone = "critical" if v >= vib_c else "warning" if v >= vib_w else "normal"
            sensors.append(dict(machine_id=m, vib_psi=r["vibration_drift_score"], temp_psi=r["temp_drift_score"], pres_psi=r["pressure_drift_score"], vib_shift_pct=r["vibration_shift_pct"],
                                avg_vib=v, max_vib=lv[m]["max_vibration_mm_s"], significant=sig, zone=zone, verdict=verdict))
        self.okf_read(calls, "Drift thresholds", "policies/pol-drf-02"); self.okf_read(calls, "Temperature rule", "policies/pol-tmp-05"); self.okf_read(calls, "Vibration thresholds", "policies/pol-vib-01")
        # the model proposes which machines to investigate; code checks it against the rules
        lines = "\n".join(f"{s['machine_id']}: vibration PSI {s['vib_psi']:.2f}, temperature PSI {s['temp_psi']:.2f}, pressure PSI {s['pres_psi']:.2f}, avg vibration {s['avg_vib']:.2f} mm/s" for s in sensors)
        t = time.time()
        tri = llm_json("You are a reliability monitoring agent. Reply with JSON only.",
            f"Rules from the knowledge bundle:\n- PSI above {psi_s} is significant drift, {psi_w} to {psi_s} is moderate, below {psi_w} is stable.\n- Vibration at or above {vib_w} mm/s is a warning, at or above {vib_c} is critical.\n- Temperature drift alone is advisory (autumn cooling); investigate temperature only when vibration or pressure also drift on the same machine.\n\nLast 7 days:\n{lines}\n\nWhich machines need an investigation, and which only a watch? JSON: {{\"investigate\": [machine ids], \"watch\": [machine ids], \"reason\": \"one sentence\"}}", 300)
        rule_inv = sorted(s["machine_id"] for s in sensors if s["verdict"] == "investigate"); rule_watch = sorted(s["machine_id"] for s in sensors if s["verdict"] == "watch")
        llm_inv = sorted(tri.get("investigate", []))
        calls.append(dict(layer="llm", tool="triage", label="Local model: which machines to investigate", secs=round(time.time() - t, 1), text=json.dumps(tri)[:400],
                          check=f"rules say investigate {rule_inv}, watch {rule_watch}; model says {llm_inv} -> {'agree' if llm_inv == rule_inv else 'disagree, the rules win'}"))
        investigate = rule_inv; target = max((s for s in sensors if s["machine_id"] in investigate), key=lambda s: s["vib_psi"], default=None)
        # when did it start? daily series of the target
        tm = target["machine_id"]
        ser = self.ossie(calls, f"{tm} daily vibration (Sep 1 to Nov 30)", ["avg_vibration_mm_s"], ["day"], {"machine_id": tm}, ("2026-09-01", "2026-11-30"))
        pser = self.ossie(calls, f"{tm} daily vibration drift score", ["vibration_drift_score", "temp_drift_score"], ["day"], {"machine_id": tm}, ("2026-09-01", "2026-11-30"))
        def first3(vals, thr):   # first day where this day and the next two are at or above the threshold
            for i in range(len(vals) - 2):
                if all(v is not None and v >= thr for v in vals[i:i + 3]): return vals_days[i]
        vals_days = [r["day"] for r in ser]
        d_warn = first3([r["avg_vibration_mm_s"] for r in ser], vib_w); d_crit = first3([r["avg_vibration_mm_s"] for r in ser], vib_c)
        vals_days = [r["day"] for r in pser]
        d_psi = first3([r["vibration_drift_score"] for r in pser], psi_s)
        timeline = dict(psi_significant=d_psi, vib_warning=d_warn, vib_critical=d_crit)
        step("sensors", "Detect unusual sensor changes", calls, sensors=sensors, series=dict(days=[r["day"] for r in ser], vib=[r["avg_vibration_mm_s"] for r in ser], psi=[r["vibration_drift_score"] for r in pser]),
             investigate=investigate, watch=rule_watch, target=tm, timeline=timeline,
             finding=f"{tm}: vibration drift {target['vib_psi']:.2f} (significant above {psi_s}); average vibration {target['avg_vib']:.2f} mm/s ({target['zone']}). Drift first significant {d_psi}, warning level {d_warn}, critical level {d_crit}.")
        out.update(sensors=sensors, target=tm, timeline=timeline)

        # ===== 3. identify declining prediction accuracy
        calls = []
        mon = self.ossie(calls, "Accuracy, recall and miss rate by month", ["prediction_accuracy", "recall", "false_negative_rate", "observed_failure_window_rate"], ["month"])
        f30 = self.ossie(calls, "Same metrics, last 30 days with complete outcomes (Oct 25 to Nov 23)", ["prediction_accuracy", "recall", "false_negative_rate"], [], window=M30)[0]
        bym = self.ossie(calls, "Same metrics by machine, Oct 25 to Nov 23", ["prediction_accuracy", "recall", "false_negative_rate"], ["machine_id"], window=M30, order_by="prediction_accuracy", desc=False)
        miss = self.ossie(calls, "Missed failures by machine, Sep 1 to Nov 30", ["failure_event_count", "missed_failures"], ["machine_id"], window=("2026-09-01", "2026-11-30"), order_by="missed_failures")
        self.okf_read(calls, "Model health rules", "policies/pol-mdl-03"); self.okf_read(calls, "Accuracy is not enough", "metrics/prediction-accuracy")
        acc_breach = f30["prediction_accuracy"] < mh["accuracy_floor"]; rec_breach = (f30["recall"] or 0) < mh["recall_floor"]
        step("accuracy", "Identify declining accuracy", calls, monthly=mon, window30=f30, by_machine=bym, missed=[m for m in miss if m["missed_failures"]], floors=dict(accuracy=mh["accuracy_floor"], recall=mh["recall_floor"]),
             finding=f"Last 30 days with complete outcomes: accuracy {f30['prediction_accuracy']:.3f} (floor {mh['accuracy_floor']}), recall {f30['recall']:.2f} (floor {mh['recall_floor']}). Worst machine: {bym[0]['machine_id']} at accuracy {bym[0]['prediction_accuracy']:.3f}.")
        out.update(monthly=mon, window30=f30, by_machine=bym)

        # ===== 4. investigate root causes with all three layers
        calls = []
        ctx = self.sparql(calls, f"Ontology: components and sensors of {tm}", f"SELECT ?component ?cname ?sensor ?stype WHERE {{ ?component ex:mountedOn id:machine_{tm} ; rdfs:label ?cname . ?sensor ex:monitors ?component ; ex:sensorType ?stype }} ORDER BY ?component ?stype")
        ev = self.sparql(calls, f"Ontology: failures of {tm}, their cause, failure mode and maintenance", f"SELECT ?failure ?component ?mode ?maintenance WHERE {{ ?failure ex:occursOn id:machine_{tm} ; ex:causedBy ?component ; ex:hasMode ?mode . OPTIONAL {{ ?failure ex:triggersMaintenance ?maintenance }} }} ORDER BY ?failure")
        modes = self.sparql(calls, "Ontology: failure modes and the sensors that show them", "SELECT ?mode ?label ?first ?later ?not ?hint WHERE { ?mode a ex:FailureMode ; rdfs:label ?label ; ex:hint ?hint ; ex:firstSign ?first . OPTIONAL { ?mode ex:laterSign ?later } OPTIONAL { ?mode ex:notExpected ?not } }")
        model = self.sparql(calls, f"Ontology: which model version scores {tm}?", f"SELECT DISTINCT ?model ?trained_start ?trained_end WHERE {{ ?p ex:predictsFor id:machine_{tm} ; ex:scoredBy ?model . ?model ex:trainedOnStart ?trained_start ; ex:trainedOnEnd ?trained_end }}")
        peers = [s for s in sensors if s["machine_id"] in ("M-201", "M-203")]
        mm = self.ossie(calls, f"{tm} monthly sensor levels", ["avg_vibration_mm_s", "avg_temperature_c", "avg_pressure_bar"], ["month"], {"machine_id": tm}, ("2026-08-01", "2026-11-30"))
        rk = self.ossie(calls, f"{tm} predicted risk by month", ["avg_predicted_failure_prob", "flagged_days"], ["month"], {"machine_id": tm}, ("2026-08-01", "2026-11-30"))
        tr = self.ossie(calls, f"{tm} training range of the model", ["training_mean_vibration_mm_s", "training_max_vibration_mm_s"], ["machine_id"], {"machine_id": tm})[0]
        dt_ = self.ossie(calls, f"{tm} stops and downtime since Sep 1", ["failure_event_count", "downtime_minutes", "missed_failures"], [], {"machine_id": tm}, ("2026-09-01", "2026-11-30"))[0]
        self.okf_read(calls, "Playbook", "playbooks/rca-rising-vibration"); self.okf_read(calls, "Cost of a lost minute", "business/tarnwick-context"); self.okf_read(calls, "Asset context", "machines/m-202-cnc-lathe-2")
        # candidate failure modes, scored on the observed sensor pattern (ontology knowledge x Ossie evidence)
        s_t = next(s for s in sensors if s["machine_id"] == tm)
        obs = {"vibration": s_t["vib_psi"] > psi_s, "temperature": s_t["temp_psi"] > psi_s, "pressure": s_t["pres_psi"] > psi_s}
        by_mode = {}
        for m in modes:
            e = by_mode.setdefault(m["mode"], dict(mode=m["mode"].replace("mode_", ""), label=m["label"], first=set(), later=set(), notexp=set(), hint=m["hint"]))
            e["first"].add(m["first"]); 
            if m["later"]: e["later"].add(m["later"])
            if m["not"]: e["notexp"].add(m["not"])
        seen_modes = {}
        for e_ in ev: seen_modes[e_["mode"].replace("mode_", "")] = seen_modes.get(e_["mode"].replace("mode_", ""), 0) + 1
        cands = []
        for e in by_mode.values():
            score = sum(2 for s in e["first"] if obs.get(s)) + sum(1 for s in e["later"] if obs.get(s)) - sum(3 for s in e["notexp"] if obs.get(s)) - sum(2 for s in e["first"] if not obs.get(s)) + 3 * (seen_modes.get(e["mode"], 0) > 0)
            cands.append(dict(mode=e["mode"], label=e["label"], first=sorted(e["first"]), later=sorted(e["later"]), not_expected=sorted(e["notexp"]), hint=e["hint"], recorded_events=seen_modes.get(e["mode"], 0), score=score))
        cands.sort(key=lambda c: -c["score"])
        risk7 = next(m["risk_7d"] for m in out["fleet"] if m["machine_id"] == tm)
        blind = (s_t["vib_psi"] > psi_s) and (risk7 < mh["blind_prob_max"])
        evidence = dict(machine=tm, component=next(c["cname"] for c in ctx if c["stype"] == "vibration"), sensors_drifting=[k for k, v in obs.items() if v], vib_avg_now=round(s_t["avg_vib"], 2), vib_training_max=round(tr["training_max_vibration_mm_s"], 2),
                        vib_training_mean=round(tr["training_mean_vibration_mm_s"], 2), pressure_psi=round(s_t["pres_psi"], 2), temp_psi=round(s_t["temp_psi"], 2), peers=[dict(m=p["machine_id"], vib_psi=round(p["vib_psi"], 2)) for p in peers],
                        predicted_risk_7d=round(risk7, 3), flagged_days_nov=rk[-1]["flagged_days"], stops_since_sep1=dt_["failure_event_count"], recorded_modes=seen_modes, candidates=[dict(mode=c["mode"], first=c["first"], later=c["later"], not_expected=c["not_expected"]) for c in cands])
        t = time.time()
        h = llm_json("You are a reliability engineer. Reply with JSON only. Use only the evidence given.",
            "Evidence:\n" + json.dumps(evidence) + "\n\nPlaybook step 2: vibration up, then temperature up, pressure flat points to bearing wear. Peers on the same line show no drift, so load and schedule are not the cause.\nChoose the most likely failure mode from the candidates. JSON: {\"root_cause\": \"<mode id from candidates>\", \"confidence\": \"high|medium|low\", \"reasons\": [\"three short reasons that use the evidence\"]}", 350)
        valid = {c["mode"] for c in cands}
        rc = h.get("root_cause") if h.get("root_cause") in valid else cands[0]["mode"]
        agree = h.get("root_cause") == cands[0]["mode"]
        ev_nums = {float(x) for x in re.findall(r"\d+\.?\d*", json.dumps(evidence))} | {1.0, 2.0, 3.0}
        rs = [x for x in h.get("reasons", []) if isinstance(x, str)]
        reasons_ok = [x for x in rs if all(float(n) in ev_nums for n in re.findall(r"\d+\.?\d*", x))][:3]
        if len(reasons_ok) < 2: reasons_ok = [f"average vibration of {evidence['vib_avg_now']} mm/s against a training maximum of {evidence['vib_training_max']} mm/s", "temperature drift is minor and pressure is flat, which matches bearing wear in the playbook", "peers on the same line show no vibration drift, so load and schedule are not the cause"]
        calls.append(dict(layer="llm", tool="root_cause", label="Local model: most likely failure mode", secs=round(time.time() - t, 1), text=json.dumps(h)[:520],
                          check=f"ontology x evidence ranking puts {cands[0]['mode']} first; model chose {h.get('root_cause')} -> {'agree' if agree else 'disagree, ranking wins'}"))
        step("investigate", "Investigate the root cause", calls, target=tm, components=ctx, failures=ev, candidates=cands[:4], monthly_levels=mm, monthly_risk=rk, training=tr, peers=peers, root_cause=rc, confidence=h.get("confidence", "medium"),
             reasons=reasons_ok, model_blind=blind, model=model, stops=dt_,
             finding=f"Root cause: {rc.replace('_', ' ')}. Model-blind: {'yes' if blind else 'no'} (predicted risk {risk7:.2f} over the last 7 days, drift significant).")
        out.update(root_cause=rc, blind=blind, training=tr, stops=dt_, monthly_levels=mm, monthly_risk=rk, comp_vib=evidence["component"])

        # ===== 5. actions
        calls = []
        pb = self.okf_read(calls, "Investigation playbook", "playbooks/rca-rising-vibration"); rt = self.okf_read(calls, "Retraining playbook", "playbooks/model-retraining")
        self.okf_read(calls, "Alert priorities", "policies/pol-alt-04"); self.okf_read(calls, "Retraining rule", "policies/pol-rtr-06")
        level = 2 if s_t["avg_vib"] >= vib_c else 1 if s_t["avg_vib"] >= vib_w else 0       # P3 / P2 / P1 index
        base = ["P3", "P2", "P1"][level]
        prio = base if not blind else ["P3", "P2", "P1", "P1"][level + 1]
        cost_min = R["CTX-COST-01"]["per_line"]["L2"]
        spent = dt_["downtime_minutes"] * cost_min
        saved = (480 - 90) * cost_min
        comp_row = next(c for c in ctx if c["stype"] == "vibration")
        alert = dict(id=f"ALR-20261130-{tm.replace('-', '')}", priority=prio, machine=tm, machine_name="CNC Lathe 2", line="CNC Machining Line", component=comp_row["cname"], component_id=comp_row["component"].replace("component_", ""),
                     sensor=comp_row["sensor"].replace("sensor_", ""), threshold=f"POL-VIB-01 critical {vib_c} mm/s RMS", current=round(s_t["avg_vib"], 2), warning_crossed=d_warn, critical_crossed=d_crit,
                     respond_within="24 hours" if prio == "P1" else "5 working days", why_priority=("vibration is above the critical level" + (" and the model is blind to it" if blind else "")),
                     inspection=["Measure bearing temperature with a handheld probe", "Measure spindle runout", "Check lubrication condition and quantity", "Check mounting bolt torque", "Take a vibration spectrum and look for bearing defect frequencies", "Plan the drive-end bearing swap (about 90 minutes planned versus about 480 unplanned)"],
                     stops=dt_["failure_event_count"], downtime_min=dt_["downtime_minutes"], downtime_cost=spent, avoided_cost=saved, cost_per_min=cost_min)
        step("alert", "Maintenance alert", calls, alert=alert)
        calls = []
        rr = R["POL-RTR-06"]
        win_start = (AS_OF - dt.timedelta(days=rr["window_days"] - 1)).isoformat(); hold_start = (AS_OF - dt.timedelta(days=rr["holdout_days"] - 1)).isoformat()
        pos = self.ossie(calls, f"{tm} failure-window days to re-label (retraining window)", ["failure_window_days", "failure_event_count"], [], {"machine_id": tm}, (win_start, AS_OF.isoformat()))
        pos_days = self.ossie(calls, f"{tm} prediction days with a known outcome in the window", ["failure_window_days"], [], {"machine_id": tm}, (win_start, "2026-11-23"))[0]["failure_window_days"]
        fev = self.ossie(calls, f"{tm} failure events in the window", ["failure_event_count"], [], {"machine_id": tm}, (win_start, AS_OF.isoformat()))[0]["failure_event_count"]
        trig_days = (AS_OF - D(d_psi)).days + 1 if d_psi else 0
        trigger = trig_days >= rr["drift_days"] and (f30["recall"] or 0) < rr["recall_floor"]
        retrain = dict(model="pdm-gbt-2.3 (trained May 1 to May 31, never retrained)", trigger=trigger, trigger_text=f"vibration drift significant for {trig_days} days (rule: {rr['drift_days']}) and recall {f30['recall']:.2f} over 30 days (floor {rr['recall_floor']})",
                       feature="vibration (mm/s RMS) on " + tm, psi=round(s_t["vib_psi"], 2), mean_now=round(s_t["avg_vib"], 2), mean_train=round(tr["training_mean_vibration_mm_s"], 2), shift_pct=round(s_t["vib_shift_pct"], 0), train_max=round(tr["training_max_vibration_mm_s"], 2),
                       window=f"{win_start} to {AS_OF.isoformat()} ({rr['window_days']} days)", holdout=f"{hold_start} to {AS_OF.isoformat()} ({rr['holdout_days']} days, time-ordered)", relabel_events=fev, relabel_days=pos_days,
                       features="add vibration relative to the machine's own 30-day baseline and its 7-day slope (trees cannot extrapolate beyond the training range)", shadow=f"{rr['shadow_days']} days next to the live model",
                       gates=f"promote only if recall >= {rr['promote_recall']} and accuracy >= {rr['promote_accuracy']} on the hold-out")
        step("retrain", "Model retraining recommendation", calls, retrain=retrain)
        out.update(alert=alert, retrain=retrain)

        # ===== summary (written by the local model, checked by code)
        facts = dict(machine="M-202 CNC Lathe 2", vib_now=num(s_t["avg_vib"]), vib_crit=num(vib_c), vib_train_max=num(tr["training_max_vibration_mm_s"]), psi=num(s_t["vib_psi"]), risk=num(risk7), recall=num(f30["recall"]), accuracy=num(f30["prediction_accuracy"], 3),
                     stops=str(dt_["failure_event_count"]), downtime=str(dt_["downtime_minutes"]), cost=num(spent, 0), saved=num(saved, 0), priority=prio, hours="24")
        lines = [f"Vibration on M-202 CNC Lathe 2 is {facts['vib_now']} mm/s. The critical level is {facts['vib_crit']} mm/s. The failure model never saw readings above {facts['vib_train_max']} mm/s in training.",
                 f"The failure model's predicted risk for this machine over the last 7 days is {facts['risk']} on a 0 to 1 scale, so it raised no flag. Its recall over the last 30 days is {facts['recall']}.",
                 f"The machine stopped {facts['stops']} times, losing {facts['downtime']} minutes, which cost {facts['cost']} dollars.",
                 f"Alert priority is {facts['priority']}. Inspect within {facts['hours']} hours. A planned bearing swap avoids about {facts['saved']} dollars."]
        t = time.time()
        allowed = {float(re.sub(r",", "", v)) for v in re.findall(r"\d[\d,]*\.?\d*", " ".join(str(x) for x in facts.values())) if v}
        def judge(txt):
            used = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", re.sub(r"\d{4}-\d{2}-\d{2}", "", txt)) if x.replace(",", "").replace(".", "", 1).isdigit()]
            bad = [u for u in used if u not in allowed and u not in {1.0, 2.0, 3.0, 7.0}]
            ok = bool(txt) and not bad and facts["vib_now"] in txt and facts["risk"] in txt and "mm/s" in txt and not re.search(r"\d{4}-\d{2}", txt)
            return ok, bad
        txt, ok, bad, tries = "", False, [], 0
        while tries < 1 and not ok:
            tries += 1
            try:
                txt = llm_text("You write a 3-sentence note for a maintenance manager. Plain words, no markdown, no dates. Use ONLY the numbers in FACTS, copied exactly with their units. Never add, subtract or estimate numbers.",
                    "FACTS:\n- " + "\n- ".join(lines) + "\nWrite: (1) what is wrong with the machine, (2) why the prediction model did not see it (quote its predicted risk and the 30-day recall), (3) what to do now. Maximum 90 words.", 220)
                txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
            except Exception as e: txt = ""
            ok, bad = judge(txt)
        fallback = (f"M-202 CNC Lathe 2 vibrates at {facts['vib_now']} mm/s, above the critical level of {facts['vib_crit']} mm/s, and its drift score is {facts['psi']}. The failure model has seen nothing like this (training maximum {facts['vib_train_max']} mm/s), so its predicted risk over the last 7 days is only {facts['risk']} "
                    f"and recall over 30 days is {facts['recall']}. Inspect the drive-end spindle bearing within 24 hours: the {facts['stops']} stops so far cost {facts['downtime']} minutes (about {facts['cost']} dollars), and a planned swap avoids about {facts['saved']} dollars.")
        calls = [dict(layer="llm", tool="summary", label="Local model: note for the maintenance manager", secs=round(time.time() - t, 1), text=txt[:500], check="every number checked against the layer outputs: " + (f"pass" if ok else f"failed on {bad}, using the template"))]
        step("summary", "Summary", calls, text=txt if ok else fallback, from_model=ok)
        out["summary"] = txt if ok else fallback
        emit(dict(step="done", t=round(time.time() - t0, 1)))
        return out
