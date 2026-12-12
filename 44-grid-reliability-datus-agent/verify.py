"""Independent gold numbers from the RAW tables (no views, no semantic model)."""
import duckdb, pathlib
con = duckdb.connect(str(pathlib.Path(__file__).parent / "data" / "ferncastle.duckdb"), read_only=True)
CUST = con.execute("SELECT SUM(customers_served) FROM feeders").fetchone()[0]
base = """FROM outages o JOIN feeders f USING (feeder_id) JOIN regions r USING (region_id)
WHERE date_diff('minute', start_ts, restore_ts) >= 5 AND NOT is_planned
AND CAST(start_ts AS DATE) NOT IN (SELECT event_date FROM major_event_days)"""
cmi = "SUM(customers_interrupted * date_diff('minute', start_ts, restore_ts))"
saidi, saifi = con.execute(f"SELECT {cmi}/{CUST}, SUM(customers_interrupted)/{CUST} {base}").fetchone()
print(f"customers served {CUST:,}")
print(f"GOLD SAIDI Jan-Nov 2026 = {saidi:.2f} min, SAIFI = {saifi:.3f}, CAIDI = {saidi/saifi:.1f} min")
naive = con.execute(f"SELECT {cmi}/{CUST}, AVG(date_diff('minute', start_ts, restore_ts)) FROM outages").fetchone()
print(f"TRAPS: all interruptions incl. storm/planned/momentary SAIDI = {naive[0]:.2f}; plain average outage duration = {naive[1]:.1f} min")
for m in (9, 10):
    print(f"month {m}:", con.execute(f"SELECT round({cmi}/{CUST},2) {base} AND month(start_ts)={m}").fetchone()[0])
print("Oct minus Sep by region:", con.execute(f"""SELECT region_name, round(SUM(CASE WHEN month(start_ts)=10 THEN customers_interrupted*date_diff('minute',start_ts,restore_ts) ELSE 0 END)/{CUST}
 - SUM(CASE WHEN month(start_ts)=9 THEN customers_interrupted*date_diff('minute',start_ts,restore_ts) ELSE 0 END)/{CUST},2) d {base} GROUP BY 1 ORDER BY d DESC""").fetchall())
print("Oct minus Sep by cause:", con.execute(f"""SELECT cause, round(SUM(CASE WHEN month(start_ts)=10 THEN customers_interrupted*date_diff('minute',start_ts,restore_ts) ELSE 0 END)/{CUST}
 - SUM(CASE WHEN month(start_ts)=9 THEN customers_interrupted*date_diff('minute',start_ts,restore_ts) ELSE 0 END)/{CUST},2) d {base} GROUP BY 1 ORDER BY d DESC""").fetchall())
storm = con.execute(f"SELECT {cmi}/{CUST} FROM outages o WHERE date_diff('minute', start_ts, restore_ts) >= 5 AND NOT is_planned").fetchone()[0]
print(f"SAIDI if the storm (major event days) were included = {storm:.1f} min")
