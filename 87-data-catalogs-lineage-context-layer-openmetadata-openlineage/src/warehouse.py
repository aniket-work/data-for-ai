"""Build the Helios ColdChain Logistics multi-layer DuckDB warehouse (18 tables).

Layers:
  - Raw (4): raw_shipments, raw_sensor_telemetry, raw_clinics, raw_carrier_lanes
  - Staging (3): stg_shipments_clean, stg_telemetry_agg, stg_clinics_enriched
  - Gold Certified (3): gold_coldchain_shipments, gold_lane_sla_daily, gold_clinic_retention
  - ML & BI Marts (2): ml_excursion_risk_features, bi_exec_coldchain_kpis
  - Realistic Enterprise Clutter / Lookalikes (6):
      shipments_v1_deprecated, shipments_tmp_backfill, coldchain_shipments_backup,
      lane_sla_legacy_mart, clinic_revenue_scratch, exec_kpis_staging_broken
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path
import duckdb

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "helios_warehouse.duckdb"


def build_warehouse(db_path: Path = DB_PATH) -> dict:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    rng = random.Random(20260827)
    con = duckdb.connect(str(db_path))

    # 1. Raw Carrier Lanes (36)
    carriers = [
        ("NordicCryo Air", "AIR", 8.0, 24),
        ("AlpineBio Freight", "REEFER_TRUCK", 8.0, 48),
        ("PolarMed Express", "AIR", 2.0, 18),
        ("Vanguard ColdLine", "REEFER_TRUCK", 8.0, 36),
        ("AeroFrost Pharma", "AIR", -20.0, 20),
        ("EuroChill Rail", "RAIL", 8.0, 60),
    ]
    regions = ["North America", "Western Europe", "Nordics", "DACH"]
    lanes = []
    for i in range(1, 37):
        c_name, mode, max_t, sla_h = carriers[(i - 1) % len(carriers)]
        reg = regions[(i - 1) % len(regions)]
        lanes.append((f"LN-{i:03d}", c_name, mode, reg, max_t, sla_h))

    con.execute("""
        CREATE TABLE raw_carrier_lanes (
            lane_id VARCHAR PRIMARY KEY,
            carrier_name VARCHAR,
            transport_mode VARCHAR,
            region VARCHAR,
            sla_max_temp_c DOUBLE,
            sla_hours INTEGER
        )
    """)
    con.executemany("INSERT INTO raw_carrier_lanes VALUES (?, ?, ?, ?, ?, ?)", lanes)

    # 2. Raw Clinics (120) - contains PII columns: billing_email, tax_id
    tiers = ["Enterprise", "Regional", "Specialty"]
    clinics = []
    for i in range(1, 121):
        reg = regions[(i - 1) % len(regions)]
        tier = tiers[(i - 1) % len(tiers)]
        clinics.append((
            f"CL-{i:04d}",
            f"Helios Partner Clinic {i:03d}",
            tier,
            reg,
            f"billing.clinic{i:03d}@example.invalid",
            f"TAX-{100000 + i * 73}",
        ))
    con.execute("""
        CREATE TABLE raw_clinics (
            clinic_id VARCHAR PRIMARY KEY,
            clinic_name VARCHAR,
            tier VARCHAR,
            region VARCHAR,
            billing_email VARCHAR,
            tax_id VARCHAR
        )
    """)
    con.executemany("INSERT INTO raw_clinics VALUES (?, ?, ?, ?, ?, ?)", clinics)

    # 3. Raw Shipments (5,000) & Raw Sensor Telemetry (12,000)
    # Contains PII: clinic_contact_email, driver_phone
    start_day = date(2026, 7, 1)
    shipments = []
    telemetry = []
    t_id = 1
    lane_map = {l[0]: l for l in lanes}

    for i in range(1, 5001):
        sid = f"SHP-{i:06d}"
        clinic = clinics[rng.randrange(len(clinics))]
        lane = lanes[rng.randrange(len(lanes))]
        ship_dt = start_day + timedelta(days=rng.randrange(90))
        status_roll = rng.random()
        if status_roll < 0.06:
            status = "CANCELED"
        elif status_roll < 0.14:
            status = "DELAYED"
        else:
            status = "DELIVERED"

        base_freight = round(rng.uniform(420.0, 2850.0), 2)
        max_allowed = lane[4]
        sla_hours = lane[5]
        transit_h = round(sla_hours * rng.uniform(0.65, 1.32), 1)
        delivered_on_time = (status == "DELIVERED") and (transit_h <= sla_hours)

        # Simulate thermal excursion on ~11% of non-canceled shipments
        has_excursion = (status != "CANCELED") and (rng.random() < 0.115)
        n_readings = 2 if i % 5 != 0 else 4  # 12,000 total readings
        peak_temp = max_allowed - rng.uniform(1.2, 4.0)
        for r in range(n_readings):
            if has_excursion and r == n_readings - 1:
                temp_c = round(max_allowed + rng.uniform(1.1, 5.4), 2)
            else:
                temp_c = round(max_allowed - rng.uniform(0.8, 4.5), 2)
            peak_temp = max(peak_temp, temp_c)
            telemetry.append((
                f"TEL-{t_id:07d}",
                sid,
                temp_c,
                round(rng.uniform(42.0, 99.5), 1),
                f"{ship_dt.isoformat()}T{8 + r * 3:02d}:15:00Z",
            ))
            t_id += 1

        penalty = 0.0
        if status != "CANCELED":
            if has_excursion:
                penalty += round(base_freight * 0.25, 2)
            if not delivered_on_time:
                penalty += round(base_freight * 0.10, 2)

        shipments.append((
            sid,
            clinic[0],
            lane[0],
            ship_dt.isoformat(),
            status,
            base_freight,
            penalty,
            transit_h,
            f"ops.clinic{clinic[0][-3:]}@example.invalid",
            f"+1-555-01{rng.randint(10,99)}-{rng.randint(1000,9999)}",
        ))

    con.execute("""
        CREATE TABLE raw_shipments (
            shipment_id VARCHAR PRIMARY KEY,
            clinic_id VARCHAR,
            lane_id VARCHAR,
            ship_date DATE,
            status VARCHAR,
            freight_usd DOUBLE,
            penalty_usd DOUBLE,
            transit_hours DOUBLE,
            clinic_contact_email VARCHAR,
            driver_phone VARCHAR
        )
    """)
    con.executemany("INSERT INTO raw_shipments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", shipments)

    con.execute("""
        CREATE TABLE raw_sensor_telemetry (
            reading_id VARCHAR PRIMARY KEY,
            shipment_id VARCHAR,
            temp_c DOUBLE,
            battery_pct DOUBLE,
            recorded_at VARCHAR
        )
    """)
    con.executemany("INSERT INTO raw_sensor_telemetry VALUES (?, ?, ?, ?, ?)", telemetry)

    # 4. Staging Layer (3 tables)
    con.execute("""
        CREATE TABLE stg_telemetry_agg AS
        SELECT
            shipment_id,
            MAX(temp_c) AS max_temp_c,
            MIN(temp_c) AS min_temp_c,
            COUNT(*) AS sensor_readings,
            AVG(battery_pct) AS avg_battery_pct
        FROM raw_sensor_telemetry
        GROUP BY shipment_id
    """)

    con.execute("""
        CREATE TABLE stg_clinics_enriched AS
        SELECT
            clinic_id,
            clinic_name,
            tier,
            region,
            substr(md5(billing_email), 1, 12) AS contact_hash
        FROM raw_clinics
    """)

    con.execute("""
        CREATE TABLE stg_shipments_clean AS
        SELECT
            s.shipment_id,
            s.clinic_id,
            s.lane_id,
            s.ship_date,
            s.status,
            s.freight_usd,
            s.penalty_usd,
            ROUND(s.freight_usd - s.penalty_usd, 2) AS net_revenue_usd,
            s.transit_hours,
            l.carrier_name,
            l.transport_mode,
            l.region AS lane_region,
            l.sla_max_temp_c,
            l.sla_hours,
            t.max_temp_c,
            t.min_temp_c,
            t.sensor_readings,
            (t.max_temp_c > l.sla_max_temp_c) AS excursion_flag,
            (s.status = 'DELIVERED' AND s.transit_hours <= l.sla_hours) AS delivered_on_time
        FROM raw_shipments s
        JOIN raw_carrier_lanes l ON s.lane_id = l.lane_id
        JOIN stg_telemetry_agg t ON s.shipment_id = t.shipment_id
        WHERE s.status <> 'CANCELED'
    """)

    # 5. Gold Certified Layer (3 tables)
    con.execute("""
        CREATE TABLE gold_coldchain_shipments AS
        SELECT
            sc.shipment_id,
            sc.clinic_id,
            c.clinic_name,
            c.tier,
            c.region,
            sc.lane_id,
            sc.carrier_name,
            sc.transport_mode,
            sc.ship_date,
            sc.status,
            sc.freight_usd,
            sc.penalty_usd,
            sc.net_revenue_usd,
            sc.max_temp_c,
            sc.sla_max_temp_c,
            sc.excursion_flag,
            sc.delivered_on_time,
            sc.transit_hours
        FROM stg_shipments_clean sc
        JOIN stg_clinics_enriched c ON sc.clinic_id = c.clinic_id
    """)

    con.execute("""
        CREATE TABLE gold_lane_sla_daily AS
        SELECT
            ship_date,
            lane_id,
            carrier_name,
            region,
            COUNT(*) AS shipment_count,
            ROUND(AVG(CASE WHEN excursion_flag THEN 1.0 ELSE 0.0 END), 4) AS excursion_rate,
            ROUND(AVG(CASE WHEN delivered_on_time THEN 1.0 ELSE 0.0 END), 4) AS on_time_rate,
            ROUND(SUM(net_revenue_usd), 2) AS net_revenue_usd,
            ROUND(SUM(penalty_usd), 2) AS total_penalty_usd
        FROM gold_coldchain_shipments
        GROUP BY ship_date, lane_id, carrier_name, region
    """)

    con.execute("""
        CREATE TABLE gold_clinic_retention AS
        SELECT
            clinic_id,
            clinic_name,
            tier,
            region,
            COUNT(*) AS total_shipments,
            SUM(CASE WHEN excursion_flag THEN 1 ELSE 0 END) AS excursion_count,
            ROUND(SUM(net_revenue_usd), 2) AS net_revenue_usd,
            ROUND(
                LEAST(1.0, (SUM(CASE WHEN excursion_flag THEN 1.0 ELSE 0.0 END) / COUNT(*)) * 2.4
                + (SUM(CASE WHEN NOT delivered_on_time THEN 1.0 ELSE 0.0 END) / COUNT(*)) * 0.5),
                4
            ) AS churn_risk_score
        FROM gold_coldchain_shipments
        GROUP BY clinic_id, clinic_name, tier, region
    """)

    # 6. ML Feature & BI Marts (2 tables)
    con.execute("""
        CREATE TABLE ml_excursion_risk_features AS
        SELECT
            g.shipment_id,
            g.lane_id,
            g.carrier_name,
            g.region,
            g.tier,
            g.transit_hours,
            g.max_temp_c,
            ROUND(g.max_temp_c - g.sla_max_temp_c, 2) AS temp_margin_c,
            CASE WHEN g.excursion_flag THEN 1 ELSE 0 END AS label_excursion
        FROM gold_coldchain_shipments g
    """)

    con.execute("""
        CREATE TABLE bi_exec_coldchain_kpis AS
        SELECT
            region,
            tier,
            COUNT(*) AS total_shipments,
            ROUND(SUM(net_revenue_usd), 2) AS net_revenue_usd,
            ROUND(SUM(penalty_usd), 2) AS total_penalty_usd,
            ROUND(AVG(CASE WHEN excursion_flag THEN 1.0 ELSE 0.0 END), 4) AS excursion_rate,
            ROUND(AVG(CASE WHEN delivered_on_time AND NOT excursion_flag THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS sla_compliance_pct
        FROM gold_coldchain_shipments
        GROUP BY region, tier
    """)

    # 7. Realistic Enterprise Clutter / Trap Tables (6 tables)
    # Trap 1: Deprecated v1 table (forgets penalty_usd, includes CANCELED, exposes PII!)
    con.execute("""
        CREATE TABLE shipments_v1_deprecated AS
        SELECT
            s.shipment_id,
            s.clinic_id,
            c.region,
            c.tier,
            s.lane_id,
            s.ship_date,
            s.status,
            s.freight_usd AS net_revenue_usd,
            s.clinic_contact_email,
            FALSE AS excursion_flag
        FROM raw_shipments s
        JOIN raw_clinics c ON s.clinic_id = c.clinic_id
        WHERE s.ship_date < DATE '2026-08-15'
    """)

    # Trap 2: Temp backfill (partial rows + duplicates)
    con.execute("""
        CREATE TABLE shipments_tmp_backfill AS
        SELECT * FROM gold_coldchain_shipments WHERE ship_date >= DATE '2026-09-01'
        UNION ALL
        SELECT * FROM gold_coldchain_shipments WHERE ship_date >= DATE '2026-09-20'
    """)

    # Trap 3: Stale backup snapshot (inverted excursion_flag!)
    con.execute("""
        CREATE TABLE coldchain_shipments_backup AS
        SELECT
            shipment_id, clinic_id, region, tier, lane_id, carrier_name, ship_date,
            net_revenue_usd, penalty_usd,
            (NOT excursion_flag) AS excursion_flag,
            delivered_on_time
        FROM gold_coldchain_shipments
        WHERE ship_date < DATE '2026-08-01'
    """)

    # Trap 4: Legacy lane SLA mart (includes canceled shipments, wrong denominator)
    con.execute("""
        CREATE TABLE lane_sla_legacy_mart AS
        SELECT
            s.lane_id,
            l.carrier_name,
            l.region,
            COUNT(*) AS shipment_count,
            ROUND(SUM(s.freight_usd), 2) AS net_revenue_usd,
            0.0420 AS excursion_rate
        FROM raw_shipments s
        JOIN raw_carrier_lanes l ON s.lane_id = l.lane_id
        GROUP BY s.lane_id, l.carrier_name, l.region
    """)

    # Trap 5: Analyst scratch table exposing raw clinic PII
    con.execute("""
        CREATE TABLE clinic_revenue_scratch AS
        SELECT
            c.clinic_id,
            c.clinic_name,
            c.tier,
            c.region,
            c.billing_email,
            c.tax_id,
            ROUND(SUM(s.freight_usd), 2) AS net_revenue_usd
        FROM raw_clinics c
        JOIN raw_shipments s ON c.clinic_id = s.clinic_id
        GROUP BY c.clinic_id, c.clinic_name, c.tier, c.region, c.billing_email, c.tax_id
    """)

    # Trap 6: Broken upstream staging table with active OpenLineage DataQualityAssertions FAILURE (28% null revenue)
    con.execute("""
        CREATE TABLE exec_kpis_staging_broken AS
        SELECT
            region,
            tier,
            total_shipments,
            CASE WHEN region IN ('Nordics', 'DACH') THEN NULL ELSE net_revenue_usd END AS net_revenue_usd,
            excursion_rate,
            sla_compliance_pct
        FROM bi_exec_coldchain_kpis
    """)

    tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    con.close()
    return {"db_path": str(db_path), "table_count": len(tables), "counts": counts}


if __name__ == "__main__":
    info = build_warehouse()
    print(f"Built Helios ColdChain DuckDB warehouse: {info['table_count']} tables")
    for k, v in sorted(info["counts"].items()):
        print(f"  {k:30s} {v:>6d} rows")
