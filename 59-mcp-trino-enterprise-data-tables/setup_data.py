"""Load the Vantage Rail & Port demo data (all synthetic, fixed random generator 59).

Three very different sources behind ONE Trino engine:
  * Apache Iceberg (REST catalog, Parquet files)   -> lakehouse.port_history.*, lakehouse.rail_history.*   history
  * PostgreSQL (operational database)               -> ops.terminal_ops.* (live), ops.hr.* (restricted),
                                                       plus a sprawling enterprise estate of 1,200+ tables in 17 schemas
  * Trino memory catalog (small reference tables)   -> reference.codes.*

Most estate tables are empty structural stand-ins (names, comments and columns like a real enterprise),
so the MCP server has a realistic haystack to search. The tables the demo queries hold real rows.
Today in the story is 2026-12-17. History covers September to November 2026.
"""
from __future__ import annotations

import datetime as dt
import os
import shutil

import numpy as np
import psycopg
import pyarrow as pa
import trino
from pyiceberg.catalog import load_catalog
from pyiceberg.partitioning import PartitionField, PartitionSpec
from pyiceberg.schema import Schema
from pyiceberg.transforms import MonthTransform
from pyiceberg.types import DateType, DoubleType, IntegerType, NestedField, StringType, TimestampType

REST_URI = os.environ.get("REST_URI", "http://127.0.0.1:18591")
PG_DSN = os.environ.get("PG_DSN", "host=127.0.0.1 port=18593 dbname=vantage_ops user=ops")
TRINO_PORT = int(os.environ.get("TRINO_PORT", "18592"))
LAKE = "/lake59"                     # same path on the host (symlink) and inside the containers
TODAY = dt.datetime(2026, 12, 17, 8, 0)
RNG = np.random.default_rng(59)

# ---------------------------------------------------------------- reference data (Trino memory catalog)
TERMINALS = [  # terminal_id, name, port, mode, cranes
    ("T01", "Brightwater North Quay", "Brightwater Harbour", "sea", 9),
    ("T02", "Brightwater South Quay", "Brightwater Harbour", "sea", 7),
    ("T03", "Kestrel Point Reefer Terminal", "Kestrel Point", "sea", 5),
    ("T04", "Kestrel Point Container Yard", "Kestrel Point", "sea", 6),
    ("T05", "Milton Junction Rail Hub", "Milton Junction", "rail", 4),
    ("T06", "Ashford Inland Rail Port", "Ashford", "rail", 3),
    ("T07", "Saltmere Ro-Ro Terminal", "Saltmere", "sea", 4),
    ("T08", "Corran Valley Intermodal", "Corran Valley", "rail", 3),
]
COMMODITIES = [  # code, description, group, reefer, hazmat, dwell target hours
    ("RF-FRT", "Fresh fruit and vegetables", "Reefer Food", True, False, 48),
    ("RF-MEAT", "Chilled and frozen meat", "Reefer Food", True, False, 48),
    ("RF-SEA", "Frozen seafood", "Reefer Food", True, False, 48),
    ("PH-VAC", "Vaccines and biologics", "Pharma", True, False, 36),
    ("PH-GEN", "General pharmaceuticals", "Pharma", False, False, 48),
    ("AU-PRT", "Automotive parts", "Auto Parts", False, False, 72),
    ("EL-CON", "Consumer electronics", "Electronics", False, False, 72),
    ("EL-SEM", "Semiconductor equipment", "Electronics", False, False, 72),
    ("RT-APP", "Apparel and footwear", "Retail Goods", False, False, 96),
    ("RT-HOM", "Home goods and furniture", "Retail Goods", False, False, 96),
    ("CH-HAZ", "Hazardous chemicals, class 3 and 8", "Chemicals", False, True, 48),
    ("CH-GEN", "Non hazardous chemicals", "Chemicals", False, False, 72),
    ("MC-IND", "Industrial machinery", "Machinery", False, False, 96),
    ("AG-GRN", "Containerized grain", "Agri Bulk", False, False, 120),
]
TERM_MIX = {  # which commodities each terminal sees most
    "T01": ["EL-CON", "EL-SEM", "RT-APP", "RT-HOM", "AU-PRT", "MC-IND", "CH-GEN"],
    "T02": ["RT-APP", "RT-HOM", "AU-PRT", "EL-CON", "CH-HAZ", "CH-GEN"],
    "T03": ["RF-FRT", "RF-MEAT", "RF-SEA", "PH-VAC", "PH-GEN"],
    "T04": ["AU-PRT", "MC-IND", "RT-HOM", "EL-CON", "AG-GRN", "CH-GEN"],
    "T05": ["AU-PRT", "AG-GRN", "MC-IND", "RT-APP", "CH-HAZ"],
    "T06": ["AG-GRN", "MC-IND", "RT-HOM", "CH-GEN"],
    "T07": ["AU-PRT", "MC-IND"],
    "T08": ["AG-GRN", "RT-APP", "EL-CON", "CH-HAZ"],
}
VOLUME = {"T01": 5200, "T02": 4100, "T03": 2600, "T04": 3600, "T05": 2400, "T06": 1300, "T07": 900, "T08": 1100}
MONTHS = [(2026, 9), (2026, 10), (2026, 11)]
CODE = {c[0]: c for c in COMMODITIES}


def container_moves():
    rows, n = [], 0
    for (y, mth) in MONTHS:
        days = (dt.date(y, mth % 12 + 1, 1) if mth < 12 else dt.date(y + 1, 1, 1)) - dt.date(y, mth, 1)
        for tid, vol in VOLUME.items():
            mix = TERM_MIX[tid]
            k = int(vol * (1.0 + 0.04 * (mth - 9)))
            for _ in range(k):
                n += 1
                code = mix[int(RNG.integers(0, len(mix)))]
                target = CODE[code][5]
                # normal dwell: around 55% of target, long right tail
                dwell = float(RNG.gamma(4.0, target * 0.55 / 4.0))
                # planted incident: November reefer crane outage at Kestrel Point (T03)
                if tid == "T03" and mth == 11 and code.startswith("RF") and RNG.random() < 0.38:
                    dwell = float(target * RNG.uniform(1.15, 2.4))
                # planted: November rail congestion at Milton Junction for grain
                if tid == "T05" and mth == 11 and code == "AG-GRN" and RNG.random() < 0.22:
                    dwell = float(target * RNG.uniform(1.05, 1.6))
                gin = dt.datetime(y, mth, 1) + dt.timedelta(minutes=int(RNG.integers(0, days.days * 1440)))
                gout = gin + dt.timedelta(hours=dwell)
                rows.append(dict(move_id=f"MV{n:07d}", container_id=f"VRPU{int(RNG.integers(1000000, 9999999))}",
                                 terminal_id=tid, commodity_code=code, gate_in_date=gin.date(), gate_in_ts=gin,
                                 gate_out_ts=gout, dwell_hours=round(dwell, 2),
                                 teu=int(RNG.choice([1, 2], p=[0.35, 0.65]))))
    return rows


def railcar_trips():
    rows, n = [], 0
    for (y, mth) in MONTHS:
        for tid in ("T05", "T06", "T08"):
            for _ in range(320):
                n += 1
                dep = dt.datetime(y, mth, int(RNG.integers(1, 29)), int(RNG.integers(0, 24)))
                rows.append(dict(trip_id=f"RT{n:06d}", origin_terminal_id=tid,
                                 destination_terminal_id=["T01", "T02", "T04"][int(RNG.integers(0, 3))],
                                 departure_date=dep.date(), departure_ts=dep,
                                 transit_hours=round(float(RNG.normal(19, 4)), 1), railcars=int(RNG.integers(20, 90))))
    return rows


MOVE_SCHEMA = Schema(
    NestedField(1, "move_id", StringType(), required=False, doc="Unique container move (gate in to gate out)"),
    NestedField(2, "container_id", StringType(), required=False, doc="ISO 6346 style container number"),
    NestedField(3, "terminal_id", StringType(), required=False, doc="Join key: reference.codes.terminals.terminal_id"),
    NestedField(4, "commodity_code", StringType(), required=False, doc="Join key: reference.codes.commodity_codes.commodity_code"),
    NestedField(5, "gate_in_date", DateType(), required=False, doc="Gate in date, partition column: always filter on a date range"),
    NestedField(6, "gate_in_ts", TimestampType(), required=False, doc="Gate in timestamp"),
    NestedField(7, "gate_out_ts", TimestampType(), required=False, doc="Gate out timestamp"),
    NestedField(8, "dwell_hours", DoubleType(), required=False, doc="Hours between gate in and gate out; compare with commodity_codes.dwell_target_hours"),
    NestedField(9, "teu", IntegerType(), required=False, doc="Twenty foot equivalent units: 1 or 2"))
MOVE_SPEC = PartitionSpec(PartitionField(5, 1000, MonthTransform(), "gate_in_month"))
TRIP_SCHEMA = Schema(
    NestedField(1, "trip_id", StringType(), required=False, doc="Unique rail trip"),
    NestedField(2, "origin_terminal_id", StringType(), required=False, doc="Join key: reference.codes.terminals.terminal_id"),
    NestedField(3, "destination_terminal_id", StringType(), required=False, doc="Join key: reference.codes.terminals.terminal_id"),
    NestedField(4, "departure_date", DateType(), required=False, doc="Departure date"),
    NestedField(5, "departure_ts", TimestampType(), required=False, doc="Departure timestamp"),
    NestedField(6, "transit_hours", DoubleType(), required=False, doc="Hours from departure to arrival"),
    NestedField(7, "railcars", IntegerType(), required=False, doc="Railcars in the consist"))


def load_iceberg():
    shutil.rmtree(f"{LAKE}/warehouse", ignore_errors=True)
    os.makedirs(f"{LAKE}/warehouse", exist_ok=True)
    cat = load_catalog("rest", **{"type": "rest", "uri": REST_URI})
    for ns in ("port_history", "rail_history"):
        for t in (cat.list_tables(ns) if ns in [n[0] for n in cat.list_namespaces()] else []):
            cat.drop_table(t)
        if ns not in [n[0] for n in cat.list_namespaces()]:
            cat.create_namespace(ns)
    mv = container_moves()
    t = cat.create_table("port_history.container_moves", schema=MOVE_SCHEMA, partition_spec=MOVE_SPEC,
                         location=f"file://{LAKE}/warehouse/port_history/container_moves",
                         properties={"comment": "[certified] One row per container move through a Vantage terminal: gate in, gate out and dwell hours. Iceberg history, partitioned by month(gate_in_date).", "format-version": "2"})
    t.append(pa.Table.from_pylist(mv, schema=MOVE_SCHEMA.as_arrow()))
    rt = railcar_trips()
    t2 = cat.create_table("rail_history.railcar_trips", schema=TRIP_SCHEMA,
                          location=f"file://{LAKE}/warehouse/rail_history/railcar_trips",
                          properties={"comment": "[certified] Rail trips between inland rail hubs and sea terminals (Iceberg history).", "format-version": "2"})
    t2.append(pa.Table.from_pylist(rt, schema=TRIP_SCHEMA.as_arrow()))
    return len(mv), len(rt)


# ---------------------------------------------------------------- the enterprise estate (PostgreSQL)
ESTATE = {
    "finance_gl": ["journal_entries", "journal_lines", "chart_of_accounts", "cost_centres", "fx_rates", "accruals", "period_close_tasks", "intercompany_balances", "fixed_assets", "depreciation_runs", "tax_codes", "budget_lines", "dwell_charge_revenue", "demurrage_revenue"],
    "billing": ["customer_invoices", "invoice_lines", "credit_notes", "payment_receipts", "dunning_letters", "tariff_rates", "storage_charges", "dwell_charge_invoices", "reefer_plug_charges", "rail_freight_charges", "billing_disputes", "rebates"],
    "procurement": ["purchase_orders", "po_lines", "suppliers", "supplier_contracts", "goods_receipts", "spend_categories", "rfq_events", "supplier_scorecards", "catalog_items", "approval_chains"],
    "crew_rostering": ["crew_members", "shift_patterns", "roster_assignments", "fatigue_scores", "overtime_requests", "union_agreements", "training_certificates", "availability_windows", "swap_requests"],
    "rail_maintenance": ["locomotives", "railcars", "work_orders", "inspection_reports", "defect_codes", "wheel_measurements", "brake_tests", "parts_inventory", "maintenance_plans", "track_segments", "signal_faults"],
    "locomotive_telemetry": ["gps_pings", "fuel_burn", "engine_alarms", "speed_events", "idle_periods", "traction_motor_temps", "brake_pipe_pressure", "horn_events"],
    "yard_ops": ["yard_blocks", "slot_positions", "container_positions", "reshuffle_moves", "reefer_plug_status", "yard_cranes", "straddle_carriers", "gate_transactions", "truck_appointments", "dwell_events_legacy", "equipment_faults"],
    "marine_ops": ["vessels", "vessel_schedules", "berth_windows", "pilotage_orders", "tug_assignments", "stowage_plans", "bay_plans", "lashing_reports", "port_calls_legacy", "ballast_reports"],
    "customs_brokerage": ["customs_declarations", "declaration_lines", "hs_codes", "inspection_requests", "hold_release_requests", "duty_payments", "broker_accounts", "bonded_moves", "sanctions_screening"],
    "safety_incidents": ["incidents", "near_misses", "injury_reports", "investigations", "corrective_actions", "safety_audits", "ppe_issuance", "hazmat_spills", "permit_to_work"],
    "it_assets": ["servers", "laptops", "software_licences", "network_devices", "tickets", "change_requests", "backup_jobs", "access_reviews"],
    "commercial": ["customers", "customer_contacts", "opportunities", "quotes", "service_contracts", "volume_forecasts", "churn_scores", "account_plans", "win_loss_reviews"],
    "legal_contracts": ["contracts", "contract_clauses", "obligations", "litigation_cases", "nda_register", "insurance_policies", "claims"],
    "sustainability": ["emissions_scope1", "emissions_scope2", "emissions_scope3", "energy_meters", "shore_power_sessions", "waste_records", "water_usage", "esg_targets"],
    "equipment_leasing": ["leased_containers", "lease_contracts", "on_hire_events", "off_hire_events", "damage_surveys", "repair_estimates", "per_diem_charges"],
    "warehouse_ops": ["warehouses", "inventory_snapshots", "pick_tasks", "putaway_tasks", "cycle_counts", "cross_dock_moves", "storage_locations", "labour_standards"],
    "analytics_sandbox": ["tmp_dwell_analysis", "tmp_berth_study", "kpi_scratch", "export_2025_q4", "model_features_v1", "model_features_v2", "adhoc_customer_list", "copy_of_invoices"],
}
VARIANTS = ["{e}", "stg_{e}", "{e}_archive_2023", "{e}_v2", "{e}_daily_snapshot", "{e}_monthly", "raw_{e}", "{e}_archive_2024", "{e}_backup", "{e}_history", "{e}_eu", "{e}_test"]
COMMON = [("id", "bigint", "Surrogate key"), ("created_at", "timestamp", "Row creation time"),
          ("updated_at", "timestamp", "Last update time"), ("source_system", "text", "System that produced the row")]
EXTRA = [("terminal_id", "text", "Terminal code, for example T03"), ("amount_cad", "numeric(14,2)", "Amount in Canadian dollars"),
         ("status", "text", "Workflow status"), ("customer_id", "text", "Commercial customer key"),
         ("container_id", "text", "Container number"), ("event_ts", "timestamp", "Business event time"),
         ("region", "text", "Operating region"), ("notes", "text", "Free text notes"), ("quantity", "integer", "Count of units")]


def nice(e):
    return e.replace("_", " ")


def estate_ddl():
    stmts, count = [], 0
    for schema, ents in ESTATE.items():
        stmts.append(f"CREATE SCHEMA {schema}")
        for i, e in enumerate(ents):
            nvar = 6 + (i * 7 + len(schema)) % 7       # 6 to 12 variants per entity, deterministic
            for v in VARIANTS[:nvar]:
                name = v.format(e=e)
                cols = list(COMMON) + [EXTRA[(i + j + len(name)) % len(EXTRA)] for j in range(3)]
                seen, coldefs = set(), []
                for c, typ, _ in cols:
                    if c not in seen:
                        seen.add(c); coldefs.append(f"{c} {typ}")
                stmts.append(f"CREATE TABLE {schema}.{name} ({', '.join(coldefs)})")
                if v == "{e}":
                    comment = f"{nice(e).capitalize()} for the {nice(schema)} domain."
                elif v.startswith("stg_") or v.startswith("raw_"):
                    comment = f"Staging copy of {nice(e)}, loaded nightly. Not for reporting."
                elif "archive" in v or "backup" in v:
                    comment = f"DEPRECATED frozen copy of {nice(e)}. Do not use."
                else:
                    comment = f"{nice(e).capitalize()} ({v.replace('{e}', '').strip('_').replace('_', ' ')})."
                stmts.append(f"COMMENT ON TABLE {schema}.{name} IS '{comment}'")
                for c, typ, d in cols:
                    stmts.append(f"COMMENT ON COLUMN {schema}.{name}.{c} IS '{d}'")
                count += 1
    return stmts, count


def load_postgres():
    with psycopg.connect(PG_DSN, autocommit=True) as con:
        cur = con.cursor()
        cur.execute("SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' AND nspname NOT IN ('information_schema','public')")
        for (ns,) in cur.fetchall():
            cur.execute(f"DROP SCHEMA {ns} CASCADE")
        stmts, n_estate = estate_ddl()
        cur.execute(";\n".join(stmts))
        # live terminal operations (the tables the demo really queries)
        cur.execute("""
        CREATE SCHEMA terminal_ops;
        CREATE TABLE terminal_ops.yard_holds (hold_id text PRIMARY KEY, container_id text, terminal_id text, hold_type text,
            placed_at timestamp, status text, released_at timestamp);
        COMMENT ON TABLE terminal_ops.yard_holds IS '[certified] Live holds on containers in the yard (customs, inspection, payment). status open means the container cannot leave.';
        COMMENT ON COLUMN terminal_ops.yard_holds.terminal_id IS 'Join key: reference.codes.terminals.terminal_id';
        COMMENT ON COLUMN terminal_ops.yard_holds.hold_type IS 'customs, inspection or payment';
        COMMENT ON COLUMN terminal_ops.yard_holds.status IS 'open or released';
        COMMENT ON COLUMN terminal_ops.yard_holds.placed_at IS 'When the hold was placed';
        CREATE TABLE terminal_ops.vessel_calls (call_id text PRIMARY KEY, vessel_name text, terminal_id text, berth text,
            eta timestamp, ata timestamp, status text, teu_planned integer);
        COMMENT ON TABLE terminal_ops.vessel_calls IS '[certified] Live vessel calls: expected, berthed and departed ships per terminal.';
        COMMENT ON COLUMN terminal_ops.vessel_calls.terminal_id IS 'Join key: reference.codes.terminals.terminal_id';
        COMMENT ON COLUMN terminal_ops.vessel_calls.status IS 'expected, berthed or departed';
        CREATE SCHEMA hr;
        CREATE TABLE hr.hr_payroll (employee_id text, full_name text, salary_cad numeric(12,2), bank_account text, tax_id text);
        COMMENT ON TABLE hr.hr_payroll IS 'RESTRICTED: payroll with salaries and bank details. Never for agents.';
        CREATE TABLE hr.hr_employees (employee_id text, full_name text, home_address text, date_of_birth date);
        COMMENT ON TABLE hr.hr_employees IS 'RESTRICTED: employee master data with personal information.';
        """)
        holds = []
        weights = {"T01": 14, "T02": 9, "T03": 23, "T04": 11, "T05": 6, "T06": 3, "T07": 2, "T08": 4}
        k = 0
        for tid, nopen in weights.items():
            for j in range(nopen + 6):
                k += 1
                status = "open" if j < nopen else "released"
                placed = TODAY - dt.timedelta(hours=int(RNG.integers(2, 200)))
                holds.append((f"H{k:05d}", f"VRPU{int(RNG.integers(1000000, 9999999))}", tid,
                              ["customs", "inspection", "payment"][int(RNG.integers(0, 3))], placed, status,
                              None if status == "open" else placed + dt.timedelta(hours=int(RNG.integers(1, 30)))))
        cur.executemany("INSERT INTO terminal_ops.yard_holds VALUES (%s,%s,%s,%s,%s,%s,%s)", holds)
        calls = [("VC0901", "Aurora Meridian", "T01", "N2", TODAY - dt.timedelta(hours=20), TODAY - dt.timedelta(hours=19), "berthed", 2400),
                 ("VC0902", "Saltwind Trader", "T03", "R1", TODAY - dt.timedelta(hours=8), TODAY - dt.timedelta(hours=7), "berthed", 900),
                 ("VC0903", "Coral Harvest", "T03", "R2", TODAY + dt.timedelta(hours=10), None, "expected", 750),
                 ("VC0904", "Northern Lattice", "T02", "S1", TODAY - dt.timedelta(hours=30), TODAY - dt.timedelta(hours=29), "berthed", 1800),
                 ("VC0905", "Pale Harbour", "T04", "K3", TODAY + dt.timedelta(hours=26), None, "expected", 1200),
                 ("VC0906", "Kittiwake Star", "T07", "RR1", TODAY - dt.timedelta(hours=70), TODAY - dt.timedelta(hours=69), "departed", 400)]
        cur.executemany("INSERT INTO terminal_ops.vessel_calls VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", calls)
        cur.executemany("INSERT INTO hr.hr_payroll VALUES (%s,%s,%s,%s,%s)",
                        [(f"E{i:04d}", f"Employee {i}", 60000 + 750 * i, f"XX00 TEST {1000 + i}", f"TAX-TEST-{i:04d}") for i in range(1, 41)])
        cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema')")
        return n_estate, cur.fetchone()[0], len(holds), sum(1 for h in holds if h[5] == "open")


# ---------------------------------------------------------------- reference tables (Trino memory catalog, created through Trino)
def load_reference():
    con = trino.dbapi.connect(host="127.0.0.1", port=TRINO_PORT, user="admin")
    cur = con.cursor()
    def run(sql):
        cur.execute(sql); return cur.fetchall()
    run("CREATE SCHEMA IF NOT EXISTS reference.codes")
    run("DROP TABLE IF EXISTS reference.codes.terminals")
    run("DROP TABLE IF EXISTS reference.codes.commodity_codes")
    run("""CREATE TABLE reference.codes.terminals (
        terminal_id varchar COMMENT 'Terminal code, for example T03', terminal_name varchar COMMENT 'Display name',
        port varchar COMMENT 'Port or inland hub', mode varchar COMMENT 'sea or rail', cranes integer COMMENT 'Ship to shore or rail cranes')
        COMMENT '[certified] Reference list of Vantage terminals (small, maintained by operations).'""")
    run("""CREATE TABLE reference.codes.commodity_codes (
        commodity_code varchar COMMENT 'Join key used by container_moves', description varchar COMMENT 'What is in the box',
        commodity_group varchar COMMENT 'Business grouping used in reports', reefer boolean COMMENT 'Needs a refrigerated plug',
        hazmat boolean COMMENT 'Dangerous goods', dwell_target_hours integer COMMENT 'Service target: maximum hours from gate in to gate out')
        COMMENT '[certified] Commodity codes with business groups and the dwell time target per commodity.'""")
    vals = ", ".join(f"('{a}', '{b}', '{c}', '{d}', {e})" for a, b, c, d, e in TERMINALS)
    run(f"INSERT INTO reference.codes.terminals VALUES {vals}")
    vals = ", ".join(f"('{a}', '{b}', '{c}', {str(d).lower()}, {str(e).lower()}, {f})" for a, b, c, d, e, f in COMMODITIES)
    run(f"INSERT INTO reference.codes.commodity_codes VALUES {vals}")
    return len(TERMINALS), len(COMMODITIES)


if __name__ == "__main__":
    n_moves, n_trips = load_iceberg()
    print(f"Iceberg   lakehouse.port_history.container_moves  {n_moves:,} rows")
    print(f"Iceberg   lakehouse.rail_history.railcar_trips    {n_trips:,} rows")
    n_estate, n_pg, n_holds, n_open = load_postgres()
    print(f"Postgres  {n_pg:,} tables ({n_estate:,} enterprise estate tables + terminal_ops + hr)")
    print(f"Postgres  ops.terminal_ops.yard_holds  {n_holds} rows ({n_open} open)")
    n_t, n_c = load_reference()
    print(f"Memory    reference.codes.terminals {n_t} rows, reference.codes.commodity_codes {n_c} rows")
