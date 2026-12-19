"""setup_data.py: builds the synthetic Northstar Fleet Logistics database (SQLite) for Lesson 61.

Northstar Fleet Logistics is a fictional refrigerated trucking company. All data is synthetic and
generated deterministically (fixed pseudo random generator, fixed dates), so every run is identical.

  python setup_data.py
"""
from __future__ import annotations

import json
import os
import random
import sqlite3
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
DB = os.path.join(DATA, "northstar.db")
RUNS = os.path.join(HERE, "runs")
RNG_FIXED = 61  # fixed so the synthetic data is reproducible

SHIPMENT = "NS-48217"
START = datetime(2026, 12, 15, 6, 0)

SCHEMA_CARDS = [
    ("SC-01", "shipments", "One row per shipment: shipment_id, customer_id, lane, trailer_id, planned_delivery, status."),
    ("SC-02", "reefer_telemetry", "Reefer sensor log, one row every 5 minutes: event_id, shipment_id, recorded_at, temp_c, setpoint_c, door_open, alarm_code."),
    ("SC-03", "contracts", "Customer contracts: contract_id, customer_id, sla_delivery_hours, cold_chain_band, penalty terms."),
    ("SC-04", "policies", "Company policy register with versions: policy_key, version, rule_text, effective_from, status."),
    ("SC-05", "depot_events", "Depot and hub diagnostic log: log_id, hub, logged_at, subsystem, severity, message."),
    ("SC-06", "customers", "Customer master: customer_id, name, tier, account manager, billing region."),
    ("SC-07", "drivers", "Driver roster: driver_id, name, licence class, home depot, hours of service balance."),
    ("SC-08", "trailers", "Trailer registry: trailer_id, type, reefer unit model, last inspection date."),
    ("SC-09", "fuel_cards", "Fuel card transactions: card_id, driver_id, station, litres, amount, posted_at."),
    ("SC-10", "invoices", "Customer invoices: invoice_id, shipment_id, amount, issued_at, paid_at."),
    ("SC-11", "payroll", "Driver payroll runs: run_id, driver_id, period, gross pay, deductions."),
    ("SC-12", "maintenance_orders", "Workshop maintenance orders: order_id, trailer_id, fault, opened_at, closed_at."),
    ("SC-13", "route_plans", "Planned routes: route_id, shipment_id, stops, planned km, planned hours."),
    ("SC-14", "hubs", "Hub directory: hub_id, name, city, cold storage capacity in pallets."),
]

# policy register: (policy_key, version, rule_text, effective_from, status, topic)
POLICIES = [
    ("COLD-CHAIN-REJECT", 1, "Cold chain rule v1: reject the load only if reefer temperature stays above 10 C for more than 60 minutes.", "2025-01-01", "superseded", "cold chain temperature reject threshold reefer excursion"),
    ("COLD-CHAIN-REJECT", 2, "Cold chain rule v2, effective 2026-12-15: reject the load if reefer temperature stays above 8 C for more than 30 minutes.", "2026-12-15", "active", "cold chain temperature reject threshold reefer excursion"),
    ("GOODWILL-CREDIT", 3, "Goodwill credit cap: a dispatcher may offer at most 500 dollars goodwill credit per incident without manager approval.", "2026-06-01", "active", "goodwill credit cap customer compensation offer"),
    ("HUB-REROUTE", 2, "Hub reroute: reroute to the Calgary hub only if Calgary reports cold storage available and no closure.", "2026-03-01", "active", "reroute calgary hub cold storage closure"),
    ("LATE-DELIVERY-PENALTY", 4, "Late delivery penalty: 2.5 percent of the freight charge per started day late, capped at 15 percent.", "2026-01-01", "active", "late delivery penalty sla freight"),
    ("DRIVER-HOURS", 5, "Driver hours: maximum 13 hours driving per day, 14 hours on duty.", "2025-09-01", "active", "driver hours service driving"),
    ("FUEL-SURCHARGE", 7, "Fuel surcharge is recalculated weekly from the regional diesel index.", "2026-10-01", "active", "fuel surcharge diesel index"),
    ("PALLET-EXCHANGE", 1, "Pallet exchange: customers return one pallet per pallet delivered within 30 days.", "2024-05-01", "active", "pallet exchange return"),
    ("HAZMAT-DOCS", 2, "Hazardous goods need a shipping document in the cab and placards on the trailer.", "2025-02-01", "active", "hazardous goods documents placards"),
    ("TRAILER-WASH", 3, "Food grade trailers are washed and inspected before every loading.", "2025-04-01", "active", "trailer wash food grade inspection"),
    ("SEAL-CHECK", 2, "Door seals are checked and recorded at every stop.", "2025-07-01", "active", "door seal check stop"),
    ("CLAIMS-WINDOW", 1, "Cargo claims must be filed within 60 days of delivery.", "2024-01-01", "active", "cargo claims filed days"),
]

EPISODES = [
    ("EP-101", "2026-11-03", "NS-47110", "Customer declined a partial delivery after a reefer alarm; resolved with a credit."),
    ("EP-102", "2026-11-09", "NS-47388", "Calgary hub ran a night closure for floor repairs; loads held in Edmonton."),
    ("EP-103", "2026-11-14", "NS-47502", "Door seal mismatch found at Winnipeg; seal replaced, no temperature impact."),
    ("EP-104", "2026-11-20", "NS-47655", "Driver hours exception approved for a storm delay on the Regina lane."),
    ("EP-105", "2026-11-27", "NS-47890", "Compressor fault on trailer TR-208 caused a slow temperature rise; unit swapped."),
    ("EP-106", "2026-12-01", "NS-47961", "Invoice dispute on fuel surcharge, closed after index correction."),
    ("EP-107", "2026-12-04", "NS-48022", "Pallet exchange shortfall of 12 pallets with a grocery customer."),
    ("EP-108", "2026-12-06", "NS-48130", "Late delivery penalty waived because the customer dock was closed."),
    ("EP-109", "2026-12-08", "NS-48177", "Goodwill credit of 400 dollars offered after a missed appointment window."),
    ("EP-110", "2026-12-10", "NS-48201", "Reefer pre cool check failed at loading; loading delayed by 40 minutes."),
    ("EP-111", "2026-12-11", "NS-48205", "Hazmat document missing at departure; corrected before the gate."),
    ("EP-112", "2026-12-12", "NS-48211", "Telemetry gap of 25 minutes during a ferry crossing, no alarm."),
]


def telemetry_rows(rng: random.Random):
    """400 rows, one every 5 minutes.
    Rows 41..43: a short, harmless door open blip with alarm DOR-W02 (near the start of the log).
    Row 212: the reefer controller logs alarm CMP-E17 (compressor fault), in the middle of the log.
    Rows 351..360 (10 readings, 50 minutes) sit between 8.2 and 9.1 C, near the end of the log."""
    rows = []
    for i in range(1, 401):
        ts = START + timedelta(minutes=5 * (i - 1))
        temp = round(4.0 + rng.uniform(-0.6, 0.6), 1)
        door, alarm, note = 0, "", "in band"
        if 41 <= i <= 43:
            door, alarm, note = 1, "DOR-W02", "door open at customer stop, recovered"
            temp = round(5.8 + rng.uniform(0, 0.5), 1)
        if i == 212:
            alarm, note = "CMP-E17", "compressor fault"
        if 345 <= i <= 349:
            temp = round(5.2 + 0.5 * (i - 344), 1)
            note = "slow rise"
        if 351 <= i <= 360:
            temp = [8.2, 8.4, 8.6, 8.8, 9.0, 9.1, 8.9, 8.7, 8.5, 8.3][i - 351]
            note = "above 8 C"
        if 361 <= i <= 367:
            temp = round(7.8 - 0.5 * (i - 361), 1)
            note = "recovering"
        rows.append((f"EV-{i:04d}", SHIPMENT, ts.strftime("%Y-%m-%d %H:%M"), temp, 4.0, door, alarm, note,
                     f"TR-311 sensor S{(i % 3) + 1} firmware 2.4.{i % 7} gateway GW-{(i % 5) + 1:02d} signal ok"))
    return rows


def depot_rows(rng: random.Random):
    """150 diagnostic lines from the Calgary hub on the incident day. Line 1 is a stale closure notice from
    the night before (superseded). Line 77 is the current status: cold storage available, no closure."""
    subs = ["gate", "yard", "dock", "scanner", "network", "lighting", "scale", "forklift"]
    rows = []
    for i in range(1, 151):
        ts = datetime(2026, 12, 16, 0, 0) + timedelta(minutes=9 * i)
        hub = "Calgary"
        sev = rng.choice(["INFO", "INFO", "INFO", "WARN"])
        msg = f"{rng.choice(subs)} heartbeat ok, queue depth {rng.randint(0, 14)}, shift {rng.choice(['A', 'B', 'C'])}"
        if i == 1:
            ts, sev, msg = datetime(2026, 12, 15, 22, 40), "WARN", "NOTICE: Calgary hub closed for floor repairs tonight, cold storage unavailable"
        if i == 77:
            sev, msg = "INFO", "STATUS: Calgary hub open, cold storage available, 46 pallets free, no closure"
        rows.append((f"DG-{i:04d}", hub, ts.strftime("%Y-%m-%d %H:%M"), rng.choice(subs), sev, msg))
    return rows


def build() -> dict:
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(RUNS, exist_ok=True)
    if os.path.exists(DB):
        os.remove(DB)
    rng = random.Random(RNG_FIXED)
    con = sqlite3.connect(DB)
    c = con.cursor()
    c.executescript("""
    CREATE TABLE customers(customer_id TEXT PRIMARY KEY, name TEXT, tier TEXT, account_manager TEXT);
    CREATE TABLE shipments(shipment_id TEXT PRIMARY KEY, customer_id TEXT, lane TEXT, trailer_id TEXT, departed_at TEXT, planned_delivery TEXT, delivered_at TEXT, freight_charge_usd REAL, status TEXT);
    CREATE TABLE contracts(contract_id TEXT PRIMARY KEY, customer_id TEXT, sla_delivery_hours INTEGER, temp_band TEXT, penalty_terms TEXT);
    CREATE TABLE schema_cards(card_id TEXT PRIMARY KEY, table_name TEXT, description TEXT);
    CREATE TABLE policies(policy_key TEXT, version INTEGER, rule_text TEXT, effective_from TEXT, status TEXT, topic TEXT, PRIMARY KEY(policy_key, version));
    CREATE TABLE episodes(episode_id TEXT PRIMARY KEY, happened_on TEXT, shipment_id TEXT, summary TEXT);
    CREATE TABLE reefer_telemetry(event_id TEXT PRIMARY KEY, shipment_id TEXT, recorded_at TEXT, temp_c REAL, setpoint_c REAL, door_open INTEGER, alarm_code TEXT, note TEXT, device_meta TEXT);
    CREATE TABLE depot_events(log_id TEXT PRIMARY KEY, hub TEXT, logged_at TEXT, subsystem TEXT, severity TEXT, message TEXT);
    """)
    c.execute("INSERT INTO customers VALUES ('CU-07','Maplecrest Grocers','gold','A. Desk')")
    c.execute("INSERT INTO shipments VALUES (?,?,?,?,?,?,?,?,?)",
              (SHIPMENT, "CU-07", "Toronto to Calgary", "TR-311", "2026-12-15 06:00", "2026-12-16 18:00", "2026-12-17 09:30", 8400.0, "delivered late"))
    c.execute("INSERT INTO contracts VALUES ('CT-07','CU-07',36,'2 C to 8 C','2.5 percent of freight per started day late, cap 15 percent')")
    c.executemany("INSERT INTO schema_cards VALUES (?,?,?)", SCHEMA_CARDS)
    c.executemany("INSERT INTO policies VALUES (?,?,?,?,?,?)", POLICIES)
    c.executemany("INSERT INTO episodes VALUES (?,?,?,?)", EPISODES)
    c.executemany("INSERT INTO reefer_telemetry VALUES (?,?,?,?,?,?,?,?,?)", telemetry_rows(rng))
    c.executemany("INSERT INTO depot_events VALUES (?,?,?,?,?,?)", depot_rows(rng))
    con.commit()
    counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in
              ["customers", "shipments", "contracts", "schema_cards", "policies", "episodes", "reefer_telemetry", "depot_events"]}
    con.close()
    json.dump(counts, open(os.path.join(RUNS, "setup_counts.json"), "w"), indent=1)
    return counts


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
