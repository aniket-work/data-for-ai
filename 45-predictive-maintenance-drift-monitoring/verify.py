"""Independent gold check. Recomputes every number the lesson shows from the RAW tables with plain Python + numpy
(no semantic model, no ontology, no agent) and compares it with (1) the OSSIE metric engine and (2) the saved agent run (runs/latest.json).
Run: python verify.py        -> prints every check and ends with ALL CHECKS PASS (exit code 0) or the failures."""
import datetime as dt, hashlib, json, pathlib, subprocess, sys
import duckdb, numpy as np
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
con = duckdb.connect(str(HERE / "data" / "tarnwick.duckdb"), read_only=True)
D = dt.date.fromisoformat
fails, n_ok = [], 0
def check(name, gold, got, tol=1e-6):
    global n_ok
    ok = (gold == got) if isinstance(gold, (str, bool, type(None), list, tuple, dict)) or isinstance(got, (str, bool, type(None), list, tuple, dict)) else abs(gold - got) <= tol * max(1, abs(gold))
    n_ok += ok
    print(f"{'ok  ' if ok else 'FAIL'} {name:<62} gold={gold if not isinstance(gold, float) else round(gold, 4)}  got={got if not isinstance(got, float) else round(got, 4)}")
    if not ok: fails.append(name)

# ---------------- gold from raw tables
rd = con.execute("SELECT machine_id, sensor_type, ts, value FROM sensor_readings ORDER BY machine_id, sensor_type, ts").fetchall()
series = {}
for m, s, ts, v in rd: series.setdefault((m, s), []).append((ts, v))
days = sorted({ts.date() for ts, _ in series[("M-202", "vibration")]})
def daily_vals(m, s):
    out = {}
    for ts, v in series[(m, s)]: out.setdefault(ts.date(), []).append(v)
    return out
def psi_series(m, s):
    """PSI of a rolling 14-day window versus the May deciles (independent numpy implementation)."""
    dv = daily_vals(m, s)
    base = np.array([v for d, vs in dv.items() if d.month == 5 for v in vs])
    cuts = np.quantile(base, [i / 10 for i in range(1, 10)])
    cnt = {d: np.bincount(np.searchsorted(cuts, np.array(vs), side="left"), minlength=10) for d, vs in dv.items()}
    out, win_mean = {}, {}
    for d in days:
        if d < D("2026-06-01"): continue
        ds = [d - dt.timedelta(days=i) for i in range(14)]
        c = sum(cnt[x] for x in ds); a = np.maximum(c / c.sum(), 0.0001)
        out[d] = float(np.sum((a - 0.1) * np.log(a / 0.1)))
        vals = [v for x in ds for v in dv[x]]; win_mean[d] = float(np.mean(vals))
    return out, win_mean, float(base.mean()), float(base.max())
machines = [r[0] for r in con.execute("SELECT machine_id FROM machines ORDER BY 1").fetchall()]
W7 = [D("2026-11-24") + dt.timedelta(days=i) for i in range(7)]
gold = {}
for m in machines:
    g = {}
    for s in ("vibration", "temperature", "pressure"):
        p, wm, bmean, bmax = psi_series(m, s); g[s + "_psi7"] = float(np.mean([p[d] for d in W7]))
        if s == "vibration":
            g["shift7"] = float(np.mean([100 * (wm[d] / bmean - 1) for d in W7])); g["train_mean"] = bmean; g["train_max"] = bmax
            dv = daily_vals(m, s); g["vib7"] = float(np.mean([v for d in W7 for v in dv[d]])); g["psi_series"] = p
            g["daily_avg"] = {d: float(np.mean(dv[d])) for d in dv}
    gold[m] = g
preds = con.execute("SELECT machine_id, predicted_at, predicted_failure_prob, predicted_failure_flag FROM predictions").fetchall()
fev = con.execute("SELECT failure_id, machine_id, CAST(failure_ts AS DATE), downtime_min FROM failure_events").fetchall()
def outcome(m, d): return int(any(fm == m and d < fd <= d + dt.timedelta(days=7) for _, fm, fd, _ in fev))
rows = [(m, d, p, f, outcome(m, d)) for m, d, p, f in preds if d <= D("2026-11-23")]
def pr(sel):
    tp = sum(1 for m, d, p, f, a in sel if f and a); fp = sum(1 for m, d, p, f, a in sel if f and not a); fn = sum(1 for m, d, p, f, a in sel if not f and a); tn = len(sel) - tp - fp - fn
    return dict(acc=(tp + tn) / len(sel), rec=(tp / (tp + fn)) if tp + fn else None, tp=tp, fn=fn, n=len(sel))
THR_W, THR_C, PSI_S = 2.8, 4.5, 0.25
# ---------------- 1. data sanity
check("machines", 8, len(machines)); check("production lines", 3, con.execute("SELECT COUNT(*) FROM production_lines").fetchone()[0])
check("hourly readings (8 machines x 3 sensors x 214 days x 24 h)", 8 * 3 * 214 * 24, con.execute("SELECT COUNT(*) FROM sensor_readings").fetchone()[0])
check("daily predictions (8 machines x 183 days)", 8 * 183, len(preds))
check("failure events", 12, len(fev))

# ---------------- 2. OSSIE engine against gold
from agent.ossie_engine import OssieEngine
E = OssieEngine()
w7 = ("2026-11-24", "2026-11-30")
r = {x["machine_id"]: x for x in E.query(["vibration_drift_score", "temp_drift_score", "pressure_drift_score", "vibration_shift_pct"], ["machine_id"], None, w7[0], w7[1])["rows"]}
v7 = {x["machine_id"]: x for x in E.query(["avg_vibration_mm_s"], ["machine_id"], None, w7[0], w7[1])["rows"]}
for m in machines:
    g = gold[m]
    check(f"{m} vibration drift score (7-day mean PSI)", g["vibration_psi7"], r[m]["vibration_drift_score"], 1e-6)
    check(f"{m} temperature drift score", g["temperature_psi7"], r[m]["temp_drift_score"], 1e-6)
    check(f"{m} pressure drift score", g["pressure_psi7"], r[m]["pressure_drift_score"], 1e-6)
    check(f"{m} average vibration, last 7 days (mm/s)", g["vib7"], v7[m]["avg_vibration_mm_s"], 1e-9)
check("M-202 vibration shift vs training mean (%)", gold["M-202"]["shift7"], r["M-202"]["vibration_shift_pct"], 1e-6)
check("M-202 training max vibration (mm/s)", gold["M-202"]["train_max"], E.query(["training_max_vibration_mm_s"], ["machine_id"], {"machine_id": "M-202"})["rows"][0]["training_max_vibration_mm_s"])
# prediction quality
for month in ("2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"):
    g = pr([x for x in rows if x[1].strftime("%Y-%m") == month]); e = [x for x in E.query(["prediction_accuracy", "recall"], ["month"])["rows"] if x["month"] == month][0]
    check(f"{month} prediction accuracy", g["acc"], e["prediction_accuracy"]); check(f"{month} recall", g["rec"], e["recall"])
g30 = pr([x for x in rows if D("2026-10-25") <= x[1] <= D("2026-11-23")]); e30 = E.query(["prediction_accuracy", "recall", "false_negative_rate"], [], None, "2026-10-25", "2026-11-23")["rows"][0]
check("last 30 days with outcomes: accuracy", g30["acc"], e30["prediction_accuracy"]); check("last 30 days with outcomes: recall", g30["rec"], e30["recall"]); check("last 30 days: false negative rate", 1 - g30["rec"], e30["false_negative_rate"])
g202 = pr([x for x in rows if x[0] == "M-202" and D("2026-10-25") <= x[1] <= D("2026-11-23")]); e202 = [x for x in E.query(["prediction_accuracy"], ["machine_id"], None, "2026-10-25", "2026-11-23")["rows"] if x["machine_id"] == "M-202"][0]
check("M-202 accuracy, last 30 days with outcomes", g202["acc"], e202["prediction_accuracy"])
# missed failures: failures with no flag in the 7 days before
flag_days = {(m, d) for m, d, p, f in preds if f}
missed = {fid: not any((m, fd - dt.timedelta(days=k)) in flag_days for k in range(1, 8)) for fid, m, fd, _ in fev}
mm = [x for x in E.query(["missed_failures", "failure_event_count"], ["machine_id"], None, "2026-09-01", "2026-11-30")["rows"] if x["missed_failures"]]
check("missed failures since Sep 1 (all machines)", sum(1 for fid, m, fd, _ in fev if fd >= D("2026-09-01") and missed[fid]), sum(x["missed_failures"] for x in mm))
check("missed failures on M-202 since Sep 1", 6, [x for x in mm if x["machine_id"] == "M-202"][0]["missed_failures"])
dt202 = sum(d for _, m, fd, d in fev if m == "M-202" and fd >= D("2026-09-01"))
check("M-202 downtime since Sep 1 (minutes)", 203, dt202); check("M-202 downtime cost at 85 USD/min (OKF line L2)", 203 * 85, dt202 * 85)
check("planned versus unplanned bearing swap saving (390 min x 85)", 33150, (480 - 90) * 85)
# timeline of the drift on M-202 (first day where this and the next two days are at or above the threshold)
def first3(seq, thr):
    items = sorted(seq.items())
    for i in range(len(items) - 2):
        if all(v >= thr for _, v in items[i:i + 3]): return items[i][0].isoformat()
sep1 = {d: v for d, v in gold["M-202"]["psi_series"].items() if d >= D("2026-09-01")}; vib1 = {d: v for d, v in gold["M-202"]["daily_avg"].items() if d >= D("2026-09-01")}
TL = dict(psi_significant=first3(sep1, PSI_S), vib_warning=first3(vib1, THR_W), vib_critical=first3(vib1, THR_C))
print("timeline", TL)
# ---------------- 3. ontology: counts straight from the tables
from agent.ontology_graph import OntologyGraph
og = OntologyGraph()
check("ontology: sensors that monitor M-202 components", 3, len(og.sparql("SELECT ?s WHERE { ?s ex:monitors ?c . ?c ex:mountedOn id:machine_M-202 }")))
check("ontology: failures caused by the M-202 spindle bearing", 6, len(og.sparql("SELECT ?f WHERE { ?f ex:causedBy id:component_C-202-A }")))
check("ontology: failures of M-202 with failure mode bearing wear", 6, len(og.sparql("SELECT ?f WHERE { ?f ex:occursOn id:machine_M-202 ; ex:hasMode id:mode_spindle_bearing_wear }")))
check("ontology: predictions scored for M-202", 183, len(og.sparql("SELECT ?p WHERE { ?p ex:predictsFor id:machine_M-202 }")))
# ---------------- 4. OKF bundle: rules present, model pinned at the current version
from agent.layers import OKFBundle
okf = OKFBundle(); rules = okf.rules()
check("OKF vibration warning threshold", 2.8, rules["POL-VIB-01"]["warn"]); check("OKF vibration critical threshold", 4.5, rules["POL-VIB-01"]["critical"])
check("OKF PSI significant threshold", 0.25, rules["POL-DRF-02"]["significant"]); check("OKF recall floor", 0.70, rules["POL-MDL-03"]["recall_floor"])
ml = okf.model_link(); check("OKF concepts pinned to the semantic model version", ml["linked"], ml["current"])
# ---------------- 5. the saved agent run
latest = HERE / "runs" / "latest.json"
if latest.exists():
    ev = {e["step"]: e for e in json.loads(latest.read_text())}
    a, rt = ev["alert"]["alert"], ev["retrain"]["retrain"]; s = ev["sensors"]
    check("agent: target machine", "M-202", s["target"])
    check("agent: investigate list", ["M-202"], s["investigate"])
    check("agent: current vibration in the alert", round(gold["M-202"]["vib7"], 2), a["current"])
    check("agent: first significant drift day", TL["psi_significant"], s["timeline"]["psi_significant"])
    check("agent: first warning day", TL["vib_warning"], s["timeline"]["vib_warning"]); check("agent: first critical day", TL["vib_critical"], s["timeline"]["vib_critical"])
    check("agent: alert priority", "P1", a["priority"]); check("agent: alert stops", 6, a["stops"]); check("agent: alert downtime minutes", 203, a["downtime_min"]); check("agent: alert downtime cost", 17255, a["downtime_cost"])
    check("agent: retraining PSI", round(gold["M-202"]["vibration_psi7"], 2), rt["psi"]); check("agent: training max vibration", round(gold["M-202"]["train_max"], 2), rt["train_max"])
    check("agent: re-label failure events in the 120-day window", 6, rt["relabel_events"])
    pos = sum(1 for x in rows if x[0] == "M-202" and x[1] >= D("2026-08-03") and x[4])
    check("agent: re-label days (prediction days followed by a failure)", pos, rt["relabel_days"])
    check("agent: days drift has been significant (rule needs 14)", (D("2026-11-30") - D(TL["psi_significant"])).days + 1, int(rt["trigger_text"].split("for ")[1].split(" days")[0]))
    check("agent: retraining trigger", True, rt["trigger"])
    acc = ev["accuracy"]; check("agent: 30-day recall shown", round(g30["rec"], 2), round(acc["window30"]["recall"], 2)); check("agent: 30-day accuracy shown", round(g30["acc"], 3), round(acc["window30"]["prediction_accuracy"], 3))
    fl = {m["machine_id"]: m for m in ev["monitor"]["fleet"]}
    for m in machines:
        gr = np.mean([p for mm_, d, p, f in preds if mm_ == m and d >= D("2026-11-24")]); check(f"agent: {m} predicted risk, last 7 days", float(gr), fl[m]["risk_7d"], 1e-9)
else: print("(no runs/latest.json yet: run  python run_agent.py --json runs/latest.json  to check the agent output too)")
# ---------------- 6. the OSSIE files pass the official validator (if a checkout is available)
import os
ossie = os.environ.get("OSSIE_REPO")
if ossie and (pathlib.Path(ossie) / "validation" / "validate.py").exists():
    p = subprocess.run([sys.executable, str(pathlib.Path(ossie) / "validation" / "validate.py"), str(HERE / "okf" / "models" / "tarnwick_pdm.semantic_model.yaml")], capture_output=True, text=True)
    check("official Apache OSSIE validator on the semantic model", True, "PASSED" in p.stdout)
print()
print(f"{n_ok} checks passed, {len(fails)} failed")
if fails: print("FAILED:", *fails, sep="\n  "); sys.exit(1)
print("ALL CHECKS PASS")
