#!/usr/bin/env python3
"""Deterministic DuckDB warehouse seeder for VeloGrid Mobility (Lesson 74)."""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path
import duckdb

DB_PATH = Path(__file__).resolve().parent / "velogrid.duckdb"
CITIES = [
    ("MTL", "Montreal", 1.00),
    ("ATX", "Austin", 1.15),
    ("ZRH", "Zurich", 1.35),
    ("OSA", "Osaka", 0.95),
]
PLANS = ["commuter", "pro_pass", "pay_as_you_go"]
PROMO_TYPES = ["referral_credit", "city_ev_subsidy", "offpeak_rebate", "loyalty_bonus"]


def seed_database(db_path: Path = DB_PATH) -> dict:
    rng = random.Random(7402026)
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
    con.execute("CREATE SCHEMA IF NOT EXISTS prod;")
    con.execute("CREATE SCHEMA IF NOT EXISTS dev_agent_pr;")

    # 1. raw_riders (250 riders)
    con.execute("""
        CREATE TABLE raw.raw_riders (
            rider_id VARCHAR PRIMARY KEY,
            plan_tier VARCHAR NOT NULL,
            signup_city VARCHAR NOT NULL,
            is_active BOOLEAN NOT NULL,
            signup_date DATE NOT NULL
        );
    """)
    base_date = datetime(2026, 11, 1, 6, 0, 0)
    riders = []
    for i in range(1, 251):
        city = CITIES[(i - 1) % len(CITIES)][0]
        plan = rng.choices(PLANS, weights=[0.45, 0.30, 0.25], k=1)[0]
        active = rng.random() > 0.08
        sdate = (base_date - timedelta(days=rng.randint(10, 320))).date()
        riders.append((f"RDR-{i:04d}", plan, city, active, sdate))
    con.executemany("INSERT INTO raw.raw_riders VALUES (?, ?, ?, ?, ?)", riders)

    # 2. raw_trips (1,200 trips)
    con.execute("""
        CREATE TABLE raw.raw_trips (
            trip_id VARCHAR PRIMARY KEY,
            rider_id VARCHAR NOT NULL,
            city_code VARCHAR NOT NULL,
            vehicle_id VARCHAR NOT NULL,
            started_at TIMESTAMP NOT NULL,
            ended_at TIMESTAMP NOT NULL,
            fare_cents INTEGER NOT NULL,
            battery_swap_id VARCHAR
        );
    """)
    trips = []
    swap_events = []
    swap_counter = 1
    for i in range(1, 1201):
        rider = riders[rng.randrange(len(riders))]
        rider_id = rider[0]
        city_code = rider[2]
        city_mult = dict((c[0], c[2]) for c in CITIES)[city_code]
        vehicle_id = f"EBK-{city_code}-{rng.randint(100, 189)}"
        start_dt = base_date + timedelta(
            days=rng.randint(0, 29),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
        )
        dur_min = rng.randint(6, 48)
        end_dt = start_dt + timedelta(minutes=dur_min)
        fare_cents = int(round((220 + dur_min * 28) * city_mult))
        has_swap = rng.random() < 0.75
        swap_id = None
        if has_swap:
            swap_id = f"SWP-{swap_counter:05d}"
            swap_counter += 1
            swapped_at = end_dt + timedelta(minutes=rng.randint(1, 5))
            # ~7% of swaps come from offline cabinets 36-72h late
            is_late = (swap_counter % 14 == 0)
            delay_hours = rng.randint(36, 72) if is_late else rng.randint(0, 1)
            ingested_at = swapped_at + timedelta(hours=delay_hours, minutes=rng.randint(1, 15))
            is_refunded = (swap_counter % 50 == 0)
            swap_fee_cents = 150
            swap_events.append((
                swap_id,
                f"CAB-{city_code}-{rng.randint(1, 18):02d}",
                vehicle_id,
                city_code,
                swapped_at,
                ingested_at,
                rng.randint(82, 100),
                swap_fee_cents,
                is_refunded,
            ))
        trips.append((f"TRP-{i:05d}", rider_id, city_code, vehicle_id, start_dt, end_dt, fare_cents, swap_id))

    con.executemany("INSERT INTO raw.raw_trips VALUES (?, ?, ?, ?, ?, ?, ?, ?)", trips)

    # 3. raw_promo_credits (1:N child table! Many trips have 2-3 stacked promo rows)
    con.execute("""
        CREATE TABLE raw.raw_promo_credits (
            promo_credit_id VARCHAR PRIMARY KEY,
            trip_id VARCHAR NOT NULL,
            promo_type VARCHAR NOT NULL,
            credit_cents INTEGER NOT NULL
        );
    """)
    promos = []
    p_idx = 1
    for t in trips:
        trip_id, fare_cents = t[0], t[6]
        roll = rng.random()
        if roll < 0.14:
            # 3 stacked promo credits on this trip
            n_credits = 3
        elif roll < 0.34:
            # 2 stacked promo credits on this trip
            n_credits = 2
        elif roll < 0.46:
            # 1 promo credit
            n_credits = 1
        else:
            n_credits = 0
        chosen_types = rng.sample(PROMO_TYPES, k=n_credits)
        for pt in chosen_types:
            credit = min(int(fare_cents * 0.12), rng.randint(45, 165))
            promos.append((f"PRM-{p_idx:05d}", trip_id, pt, credit))
            p_idx += 1
    con.executemany("INSERT INTO raw.raw_promo_credits VALUES (?, ?, ?, ?)", promos)

    # 4. raw_swap_events
    con.execute("""
        CREATE TABLE raw.raw_swap_events (
            swap_id VARCHAR PRIMARY KEY,
            cabinet_id VARCHAR NOT NULL,
            vehicle_id VARCHAR NOT NULL,
            city_code VARCHAR NOT NULL,
            swapped_at TIMESTAMP NOT NULL,
            ingested_at TIMESTAMP NOT NULL,
            battery_soc_pct INTEGER NOT NULL,
            swap_fee_cents INTEGER NOT NULL,
            is_refunded BOOLEAN NOT NULL
        );
    """)
    con.executemany("INSERT INTO raw.raw_swap_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", swap_events)

    stats = {
        "riders": con.execute("SELECT COUNT(*) FROM raw.raw_riders").fetchone()[0],
        "trips": con.execute("SELECT COUNT(*) FROM raw.raw_trips").fetchone()[0],
        "promo_credits": con.execute("SELECT COUNT(*) FROM raw.raw_promo_credits").fetchone()[0],
        "multi_promo_trips": con.execute("""
            SELECT COUNT(*) FROM (
                SELECT trip_id FROM raw.raw_promo_credits GROUP BY trip_id HAVING COUNT(*) > 1
            )
        """).fetchone()[0],
        "swap_events": con.execute("SELECT COUNT(*) FROM raw.raw_swap_events").fetchone()[0],
        "late_swap_events": con.execute("""
            SELECT COUNT(*) FROM raw.raw_swap_events
            WHERE DATE_DIFF('hour', swapped_at, ingested_at) >= 24
        """).fetchone()[0],
        "refunded_swaps": con.execute("""
            SELECT COUNT(*) FROM raw.raw_swap_events WHERE is_refunded
        """).fetchone()[0],
        "true_gross_revenue_usd": round(
            con.execute("SELECT SUM(fare_cents) / 100.0 FROM raw.raw_trips").fetchone()[0], 2
        ),
        "true_promo_total_usd": round(
            con.execute("SELECT SUM(credit_cents) / 100.0 FROM raw.raw_promo_credits").fetchone()[0], 2
        ),
    }
    con.close()
    return stats


if __name__ == "__main__":
    s = seed_database()
    print("SEED_OK", s)
