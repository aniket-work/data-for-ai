"""Tarnwick Precision Works (fictional). Builds data/tarnwick.duckdb: 8 machines, 3 production lines, hourly temperature / vibration / pressure
readings (May 1 to Nov 30 2026), a deployed failure-prediction model's daily scores, failure events and maintenance logs.
Everything is synthetic and reproducible: running this file twice gives the same database.
Scenario: from Aug 31 the spindle bearing of M-202 (CNC Lathe 2) wears and its vibration climbs steadily. The deployed model (trained on May) never reacts."""
import datetime as dt, pathlib
import numpy as np, duckdb

HERE = pathlib.Path(__file__).resolve().parent
DB = HERE / "tarnwick.duckdb"
START, END = dt.date(2026, 5, 1), dt.date(2026, 11, 30)
PRED_START = dt.date(2026, 6, 1)
DRIFT_START = dt.date(2026, 8, 31)          # first day of bearing wear on M-202
rng = np.random.default_rng(45)

LINES = [("L1", "Stamping Line"), ("L2", "CNC Machining Line"), ("L3", "Finishing and Utilities Line")]
# machine_id, name, line, type, kW, base temp C, base vib mm/s RMS, base pressure bar, ambient coupling (0..1)
MACHINES = [
    ("M-101", "Hydraulic Press A", "L1", "hydraulic_press", 90, 58.0, 1.80, 182.0, 0.2),
    ("M-102", "Hydraulic Press B", "L1", "hydraulic_press", 90, 57.0, 1.75, 178.0, 0.2),
    ("M-201", "CNC Mill 1", "L2", "cnc_mill", 45, 46.0, 1.20, 6.1, 0.3),
    ("M-202", "CNC Lathe 2", "L2", "cnc_lathe", 37, 49.0, 1.35, 6.2, 0.3),
    ("M-203", "CNC Lathe 3", "L2", "cnc_lathe", 37, 48.5, 1.30, 6.0, 0.3),
    ("M-301", "Surface Grinder 1", "L3", "grinder", 30, 52.0, 1.50, 5.5, 0.3),
    ("M-302", "Coolant Pump 1", "L3", "pump", 22, 44.0, 1.60, 4.2, 0.4),
    ("M-303", "Air Compressor 1", "L3", "compressor", 75, 72.0, 2.00, 8.0, 0.8),
]
COMPONENTS = {  # machine -> (component A, component B)
    "hydraulic_press": ("Hydraulic pump", "Main ram seal"), "cnc_mill": ("Spindle bearing (drive end)", "Spindle motor"),
    "cnc_lathe": ("Spindle bearing (drive end)", "Spindle motor"), "grinder": ("Wheel spindle bearing", "Wheel motor"),
    "pump": ("Pump impeller", "Pump motor bearing"), "compressor": ("Compressor valve plate", "Drive motor")}
UNITS = {"temperature": "degC", "vibration": "mm/s RMS", "pressure": "bar"}

def day_range(a, b):
    n = (b - a).days + 1
    return [a + dt.timedelta(days=i) for i in range(n)]

DAYS = day_range(START, END)
N_H = len(DAYS) * 24
ts = np.array([dt.datetime.combine(START, dt.time()) + dt.timedelta(hours=i) for i in range(N_H)])
hour = np.array([t.hour for t in ts]); dow = np.array([t.weekday() for t in ts]); didx = np.arange(N_H) / 24.0
load = 1.0 + 0.07 * np.sin(2 * np.pi * (hour - 8) / 24) - np.where(dow >= 5, 0.10, 0.0)   # shift and weekend load
t_drift = np.clip((didx - (DRIFT_START - START).days) / 91.0, 0, None)                      # 0 before Aug 31, 1.0 on Nov 30

con = duckdb.connect(str(DB)) if not DB.exists() else (DB.unlink() or duckdb.connect(str(DB)))
con.execute("""
CREATE TABLE factories(factory_id VARCHAR PRIMARY KEY, factory_name VARCHAR, city VARCHAR);
CREATE TABLE production_lines(line_id VARCHAR PRIMARY KEY, factory_id VARCHAR, line_name VARCHAR);
CREATE TABLE machines(machine_id VARCHAR PRIMARY KEY, machine_name VARCHAR, line_id VARCHAR, machine_type VARCHAR, rated_kw INTEGER, commissioned DATE, vibration_group VARCHAR);
CREATE TABLE components(component_id VARCHAR PRIMARY KEY, machine_id VARCHAR, component_name VARCHAR, role VARCHAR);
CREATE TABLE sensors(sensor_id VARCHAR PRIMARY KEY, machine_id VARCHAR, component_id VARCHAR, sensor_type VARCHAR, unit VARCHAR);
CREATE TABLE sensor_readings(sensor_id VARCHAR, machine_id VARCHAR, sensor_type VARCHAR, ts TIMESTAMP, value DOUBLE);
CREATE TABLE model_versions(model_version VARCHAR PRIMARY KEY, algorithm VARCHAR, trained_on_start DATE, trained_on_end DATE, deployed_on DATE, horizon_days INTEGER, decision_threshold DOUBLE, retrain_policy VARCHAR);
CREATE TABLE predictions(prediction_id INTEGER PRIMARY KEY, machine_id VARCHAR, predicted_at DATE, model_version VARCHAR, predicted_failure_prob DOUBLE, predicted_failure_flag INTEGER);
CREATE TABLE failure_events(failure_id VARCHAR PRIMARY KEY, machine_id VARCHAR, component_id VARCHAR, failure_ts TIMESTAMP, severity VARCHAR, failure_mode VARCHAR, downtime_min INTEGER);
CREATE TABLE maintenance_events(maintenance_id VARCHAR PRIMARY KEY, machine_id VARCHAR, component_id VARCHAR, performed_on DATE, maintenance_type VARCHAR, triggered_by_failure_id VARCHAR, notes VARCHAR, labor_hours DOUBLE);
""")
con.execute("INSERT INTO factories VALUES ('F-01','Tarnwick Precision Works','Ashbourne (fictional)')")
con.executemany("INSERT INTO production_lines VALUES (?,?,?)", [(i, "F-01", n) for i, n in LINES])
comp_of, sensor_rows = {}, []
for mid, name, line, mtype, kw, bt, bv, bp, amb in MACHINES:
    con.execute("INSERT INTO machines VALUES (?,?,?,?,?,?,?)", [mid, name, line, mtype, kw, dt.date(2019 + int(mid[-1]) % 4, 3, 1), "ISO 20816-3 group 2, rigid mounting" if kw <= 300 else "group 1"])
    a, b = COMPONENTS[mtype]; ca, cb = f"C-{mid[2:]}-A", f"C-{mid[2:]}-B"; comp_of[mid] = (ca, cb)
    con.executemany("INSERT INTO components VALUES (?,?,?,?)", [(ca, mid, a, "primary wear part"), (cb, mid, b, "drive")])
    for st, comp in (("vibration", ca), ("temperature", cb), ("pressure", ca)):
        sid = f"S-{mid[2:]}-{st[:4].upper()}"; sensor_rows.append((sid, mid, comp, st, UNITS[st]))
con.executemany("INSERT INTO sensors VALUES (?,?,?,?,?)", sensor_rows)

# ---- sensor readings
rows_sensor = {}
for mid, name, line, mtype, kw, bt, bv, bp, amb in MACHINES:
    tgt = mid == "M-202"
    vib = bv * load * rng.lognormal(0, 0.065, N_H)
    if tgt: vib = vib + (3.9 * t_drift ** 1.7) * load * rng.lognormal(0, 0.05, N_H)       # progressive bearing wear
    temp = bt + 2.4 * np.sin(2 * np.pi * (hour - 10) / 24) * 0.9 - amb * 2.0 * (didx / len(DAYS)) + rng.normal(0, 0.75, N_H)
    if tgt: temp = temp + 4.5 * t_drift ** 1.5                                          # friction heat, mild
    pres = bp * (1 + 0.01 * np.sin(2 * np.pi * didx / 9.0)) * (1 + rng.normal(0, 0.011, N_H)) * np.where(dow >= 5, 0.995, 1.0)
    for st, arr in (("vibration", vib), ("temperature", temp), ("pressure", pres)):
        rows_sensor[(mid, st)] = np.round(arr, 3)
csv_lines = []
for (sid, mid, comp, st, unit) in sensor_rows:
    arr = rows_sensor[(mid, st)]
    csv_lines.extend(f"{sid},{mid},{st},{t:%Y-%m-%d %H:%M:%S},{v}" for t, v in zip(ts, arr))
tmp_csv = HERE / "_readings.csv"; tmp_csv.write_text("\n".join(csv_lines)); con.execute(f"COPY sensor_readings FROM '{tmp_csv}' (FORMAT CSV)"); tmp_csv.unlink()

# ---- failure events (inputs of the scenario: what actually happened on the shop floor)
D = lambda s, h: dt.datetime.fromisoformat(f"{s}T{h:02d}:00:00")
FAIL = [  # id, machine, component idx(0/1), ts, severity, mode, downtime min
    ("F-0001", "M-101", 0, D("2026-06-18", 10), "breakdown", "hydraulic_pump_seal_leak", 190),
    ("F-0002", "M-303", 0, D("2026-07-09", 14), "breakdown", "valve_plate_fracture", 240),
    ("F-0003", "M-201", 1, D("2026-07-22", 9), "micro_stop", "spindle_overload_trip", 22),
    ("F-0004", "M-302", 0, D("2026-08-12", 16), "breakdown", "impeller_erosion", 150),
    ("F-0005", "M-102", 0, D("2026-09-20", 11), "breakdown", "hydraulic_hose_burst", 175),
    ("F-0006", "M-203", 1, D("2026-10-13", 13), "micro_stop", "spindle_overload_trip", 18),
    ("F-0007", "M-202", 0, D("2026-10-09", 9), "micro_stop", "spindle_bearing_wear", 14),
    ("F-0008", "M-202", 0, D("2026-10-24", 15), "micro_stop", "spindle_bearing_wear", 19),
    ("F-0009", "M-202", 0, D("2026-11-04", 10), "micro_stop", "spindle_bearing_wear", 26),
    ("F-0010", "M-202", 0, D("2026-11-12", 8), "micro_stop", "spindle_bearing_wear", 34),
    ("F-0011", "M-202", 0, D("2026-11-19", 13), "micro_stop", "spindle_bearing_wear", 47),
    ("F-0012", "M-202", 0, D("2026-11-26", 11), "micro_stop", "spindle_bearing_wear", 63),
]
con.executemany("INSERT INTO failure_events VALUES (?,?,?,?,?,?,?)", [(f, m, comp_of[m][c], t, s, mode, dmin) for f, m, c, t, s, mode, dmin in FAIL])

# ---- maintenance logs
mrows, n = [], 0
for mid, *_ in MACHINES:
    for mo in range(5, 12):
        d = dt.date(2026, mo, int(rng.integers(3, 27))); n += 1
        mrows.append((f"W-{n:04d}", mid, comp_of[mid][int(rng.integers(0, 2))], d, "preventive", None, rng.choice(["lubrication and filter check", "torque check and cleaning", "scheduled inspection, no findings"]), float(rng.choice([1.5, 2.0, 2.5]))))
for f, m, c, t, s, mode, dmin in FAIL:
    n += 1; d = t.date() + dt.timedelta(days=0 if s == "micro_stop" else 1)
    note = {"spindle_bearing_wear": "operator reset after trip; visual check, no fault found", "spindle_overload_trip": "tool holder clamp cleaned and spindle reset"}.get(mode, f"repair after {mode.replace('_', ' ')}")
    mrows.append((f"W-{n:04d}", m, comp_of[m][c], d, "corrective", f, note, round(dmin / 60 + 1.0, 1)))
con.executemany("INSERT INTO maintenance_events VALUES (?,?,?,?,?,?,?,?)", mrows)

# ---- the deployed model (trained on May 2026, never retrained): its daily scores
con.execute("INSERT INTO model_versions VALUES ('pdm-gbt-2.3','gradient-boosted trees (tabular)','2026-05-01','2026-05-31','2026-06-01',7,0.5,'retrain when drift score is high for 2 weeks (not automated)')")
fail_by_m = {}
for f, m, c, t, s, mode, dmin in FAIL: fail_by_m.setdefault(m, []).append(t.date())
MISSED_BY_MODEL = {"F-0003"}                      # a hard-to-predict micro-stop, so the model is good but not perfect
detect = {f: (m != "M-202" and f not in MISSED_BY_MODEL) for f, m, c, t, s, mode, dmin in FAIL}   # it catches the normal failures and none of M-202's
prows, pid = [], 0
fdate = {(m, t.date()): f for f, m, c, t, s, mode, dmin in FAIL}
for mid, *_ in MACHINES:
    for d in day_range(PRED_START, END):
        pid += 1
        p = float(np.clip(rng.normal(0.06, 0.02), 0.01, 0.2))
        if mid == "M-202": p += 0.07 * float(np.clip((d - DRIFT_START).days / 91, 0, 1)) + float(rng.normal(0, 0.01))   # tiny, ignorable creep
        for fd in fail_by_m.get(mid, []):
            k = (fd - d).days
            if 1 <= k <= 7 and detect[fdate[(mid, fd)]]:
                p = max(p, 0.52 + 0.28 * (1 - (k - 1) / 7) * float(rng.uniform(0.6, 1.0)) + float(rng.normal(0, 0.03)))
        if mid != "M-202" and rng.random() < 0.006: p = float(rng.uniform(0.5, 0.64))          # rare false alarms
        p = round(float(np.clip(p, 0.005, 0.97)), 4)
        prows.append((pid, mid, d, "pdm-gbt-2.3", p, int(p >= 0.5)))
con.executemany("INSERT INTO predictions VALUES (?,?,?,?,?,?)", prows)

# ---- training baseline of the deployed model, measured on its training window (May 2026)
con.execute("""
CREATE TABLE model_baselines AS
SELECT machine_id, sensor_type, AVG(value) AS baseline_mean, STDDEV_SAMP(value) AS baseline_std, MIN(value) AS baseline_min, MAX(value) AS baseline_max,
  """ + ", ".join(f"QUANTILE_CONT(value, {q/10}) AS q{q}0" for q in range(1, 10)) + """
FROM sensor_readings WHERE ts >= TIMESTAMP '2026-05-01' AND ts < TIMESTAMP '2026-06-01' GROUP BY machine_id, sensor_type
""")
# ---- drift job: population stability index (PSI), 14-day rolling window versus the training baseline deciles
bins = " + ".join(f"(r.value > b.q{q}0)::INT" for q in range(1, 10))
con.execute(f"""
CREATE TABLE sensor_drift_daily AS
WITH binned AS (SELECT r.machine_id, r.sensor_type, CAST(r.ts AS DATE) AS day, {bins} AS bin
  FROM sensor_readings r JOIN model_baselines b ON b.machine_id = r.machine_id AND b.sensor_type = r.sensor_type),
grid AS (SELECT d.machine_id, d.sensor_type, d.day, g.bin FROM (SELECT DISTINCT machine_id, sensor_type, day FROM binned) d CROSS JOIN (SELECT unnest(range(10)) AS bin) g),
cnt AS (SELECT machine_id, sensor_type, day, bin, COUNT(*) AS c FROM binned GROUP BY ALL),
daily AS (SELECT g.machine_id, g.sensor_type, g.day, g.bin, COALESCE(c.c, 0) AS c FROM grid g LEFT JOIN cnt c USING (machine_id, sensor_type, day, bin)),
win AS (SELECT machine_id, sensor_type, day, bin, SUM(c) OVER (PARTITION BY machine_id, sensor_type, bin ORDER BY day ROWS BETWEEN 13 PRECEDING AND CURRENT ROW) AS wc FROM daily),
share AS (SELECT *, wc * 1.0 / SUM(wc) OVER (PARTITION BY machine_id, sensor_type, day) AS a FROM win),
psi AS (SELECT machine_id, sensor_type, day, SUM((GREATEST(a, 0.0001) - 0.1) * LN(GREATEST(a, 0.0001) / 0.1)) AS psi FROM share WHERE day >= DATE '2026-06-01' GROUP BY machine_id, sensor_type, day),
dsum AS (SELECT machine_id, sensor_type, CAST(ts AS DATE) AS day, SUM(value) AS s, COUNT(*) AS n FROM sensor_readings GROUP BY ALL),
rm AS (SELECT machine_id, sensor_type, day, SUM(s) OVER w / SUM(n) OVER w AS window_mean FROM dsum WINDOW w AS (PARTITION BY machine_id, sensor_type ORDER BY day ROWS BETWEEN 13 PRECEDING AND CURRENT ROW))
SELECT p.machine_id, p.sensor_type, p.day, strftime(p.day, '%Y-%m') AS month, p.psi, rm.window_mean, b.baseline_mean,
  100.0 * (rm.window_mean / b.baseline_mean - 1) AS shift_pct
FROM psi p JOIN rm USING (machine_id, sensor_type, day) JOIN model_baselines b USING (machine_id, sensor_type)
""")
# ---- reporting views used by the semantic model
con.execute("""
CREATE VIEW v_sensor_daily AS
SELECT machine_id, sensor_type, CAST(ts AS DATE) AS day, strftime(CAST(ts AS DATE), '%Y-%m') AS month, COUNT(*) AS n_readings, SUM(value) AS sum_value, MAX(value) AS max_value
FROM sensor_readings GROUP BY machine_id, sensor_type, day, month;
CREATE VIEW v_prediction_outcomes AS
WITH o AS (
  SELECT p.prediction_id, p.machine_id, p.predicted_at AS day, strftime(p.predicted_at, '%Y-%m') AS month, p.model_version, p.predicted_failure_prob, p.predicted_failure_flag,
    -- the outcome of a prediction is known only when its full 7-day horizon has passed (data ends Nov 30), so later rows keep NULL labels
    CASE WHEN p.predicted_at > DATE '2026-11-23' THEN NULL
         WHEN EXISTS (SELECT 1 FROM failure_events f WHERE f.machine_id = p.machine_id AND CAST(f.failure_ts AS DATE) > p.predicted_at
              AND CAST(f.failure_ts AS DATE) <= p.predicted_at + INTERVAL 7 DAY) THEN 1 ELSE 0 END AS actual_failure
  FROM predictions p)
SELECT *, CASE WHEN actual_failure IS NULL THEN NULL WHEN predicted_failure_flag = actual_failure THEN 1 ELSE 0 END AS correct,
  CASE WHEN actual_failure IS NULL THEN NULL WHEN predicted_failure_flag = 1 AND actual_failure = 1 THEN 1 ELSE 0 END AS tp,
  CASE WHEN actual_failure IS NULL THEN NULL WHEN predicted_failure_flag = 1 AND actual_failure = 0 THEN 1 ELSE 0 END AS fp,
  CASE WHEN actual_failure IS NULL THEN NULL WHEN predicted_failure_flag = 0 AND actual_failure = 1 THEN 1 ELSE 0 END AS fn,
  CASE WHEN actual_failure IS NULL THEN NULL WHEN predicted_failure_flag = 0 AND actual_failure = 0 THEN 1 ELSE 0 END AS tn
FROM o;
CREATE VIEW v_failure_events AS
SELECT f.failure_id, f.machine_id, f.component_id, f.failure_ts, CAST(f.failure_ts AS DATE) AS day, strftime(CAST(f.failure_ts AS DATE), '%Y-%m') AS month, f.severity, f.failure_mode, f.downtime_min,
  -- was the failure flagged by the model in the 7 days before it?
  CASE WHEN EXISTS (SELECT 1 FROM predictions p WHERE p.machine_id = f.machine_id AND p.predicted_failure_flag = 1 AND p.predicted_at < CAST(f.failure_ts AS DATE)
       AND p.predicted_at >= CAST(f.failure_ts AS DATE) - INTERVAL 7 DAY) THEN 1 ELSE 0 END AS was_flagged
FROM failure_events f;
""")
for t in ("sensor_readings", "predictions", "failure_events", "maintenance_events", "sensor_drift_daily"):
    print(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
print("synthetic, reproducible data written to", DB.name)
con.close()
