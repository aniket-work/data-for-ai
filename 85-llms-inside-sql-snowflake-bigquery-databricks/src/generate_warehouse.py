"""Generate the CinderPeak Field Services DuckDB warehouse for Lesson 85.

Creates data/cinderpeak_warehouse.duckdb with:
  - service_tickets (2,000 rows, ~45% with strictly synthetic PII)
  - parts_catalog   (50 commercial HVAC & refrigeration replacement parts)
  - sla_policies    (8 warranty & SLA tier rules)
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path
import duckdb

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "cinderpeak_warehouse.duckdb"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

PARTS = [
    # 50 commercial HVAC / refrigeration parts across 5 subsystems (10 each)
    ("CP-REF-001", "R-448A Condenser Coil Assembly", "refrigerant", 1420.0, 24,
     "High-efficiency copper fin condenser coil for R-448A low-GWP refrigerant leaks and pressure drops"),
    ("CP-REF-002", "Thermal Expansion Valve TXV-40", "refrigerant", 285.0, 18,
     "Balanced port thermal expansion valve regulating evaporator superheat and refrigerant flow"),
    ("CP-REF-003", "Liquid Line Filter Drier FD-163", "refrigerant", 78.0, 12,
     "Molecular sieve desiccant filter drier removing moisture and acid from refrigerant lines"),
    ("CP-REF-004", "Schrader Service Port Core Kit", "refrigerant", 42.0, 12,
     "High-pressure brass service valve cores and flare caps to seal slow refrigerant pinhole leaks"),
    ("CP-REF-005", "Evaporator Distributor Header", "refrigerant", 390.0, 24,
     "Multi-circuit brass refrigerant distributor manifold for frosted walk-in freezer evaporators"),
    ("CP-REF-006", "Suction Accumulator Tank SA-80", "refrigerant", 465.0, 24,
     "Vertical suction line accumulator preventing liquid refrigerant floodback into scroll compressors"),
    ("CP-REF-007", "Sight Glass Moisture Indicator SG-12", "refrigerant", 64.0, 12,
     "Inline refrigerant sight glass showing flash gas bubbles and wet-line color change"),
    ("CP-REF-008", "Hot Gas Bypass Regulator Valve", "refrigerant", 315.0, 18,
     "Modulating hot gas bypass valve stabilizing suction pressure under low-load frosting conditions"),
    ("CP-REF-009", "Braze-Plate Heat Exchanger BPHE-60", "refrigerant", 1180.0, 36,
     "Stainless steel brazed plate condenser heat exchanger for glycol chiller refrigerant loops"),
    ("CP-REF-010", "Electronic Expansion Valve EEV-Step", "refrigerant", 340.0, 24,
     "Stepper-motor electronic expansion valve for precision subcooling and refrigerant metering"),

    ("CP-CMP-001", "Hermetic Scroll Compressor 10-Ton", "compressor", 2850.0, 36,
     "Three-phase 460V commercial scroll compressor for locked-rotor seizures and high amp draw"),
    ("CP-CMP-002", "Semi-Hermetic Reciprocating Valve Plate", "compressor", 620.0, 24,
     "Hardened reed valve plate and gasket kit for noisy knocking reciprocating chiller compressors"),
    ("CP-CMP-003", "Crankcase Oil Heater Band 120W", "compressor", 95.0, 12,
     "Silicone wrap crankcase heater preventing cold-start refrigerant migration into compressor oil"),
    ("CP-CMP-004", "Three-Phase Contactor & Overload Relay", "compressor", 165.0, 18,
     "Heavy-duty 60A magnetic starter contactor for pitted contacts and compressor short-cycling"),
    ("CP-CMP-005", "Compressor Run Capacitor Bank 55uF", "compressor", 88.0, 12,
     "Metallized polypropylene dual-run capacitor bank fixing hard-start humming and thermal trips"),
    ("CP-CMP-006", "Oil Differential Pressure Safety Switch", "compressor", 245.0, 24,
     "Electronic oil failure cutout protecting compressor bearings from low lube oil pressure"),
    ("CP-CMP-007", "Variable Frequency Drive VFD-15HP", "compressor", 1890.0, 36,
     "Inverter variable speed drive for compressor motor overcurrent faults and DC bus trips"),
    ("CP-CMP-008", "Vibration Isolation Spring Mount Set", "compressor", 140.0, 24,
     "Heavy steel elastomer isolator mounts dampening excessive compressor frame vibration and rumble"),
    ("CP-CMP-009", "Discharge Muffler Silencer DM-22", "compressor", 210.0, 24,
     "Acoustic discharge line pulsation muffler eliminating high-pitched compressor gas resonance"),
    ("CP-CMP-010", "Motor Winding Thermal Protector Module", "compressor", 175.0, 18,
     "INT69 thermistor motor protection relay tripping on high stator winding temperature"),

    ("CP-SNS-001", "NTC 10k Evaporator Coil Thermistor", "sensor", 52.0, 12,
     "Waterproof stainless NTC temperature probe fixing drifted evaporator defrost readings"),
    ("CP-SNS-002", "4-20mA Suction Pressure Transducer", "sensor", 185.0, 24,
     "Ratiometric stainless pressure transducer for erratic low-pressure alarm false triggers"),
    ("CP-SNS-003", "BACnet Duct Humidity & CO2 Transmitter", "sensor", 310.0, 24,
     "Wall and duct indoor air quality transmitter fixing stale CO2 and relative humidity telemetry"),
    ("CP-SNS-004", "Infrared Refrigerant Leak Detector Sensor", "sensor", 540.0, 24,
     "NDIR fixed gas monitor module recalibrating false-positive mechanical room leak alarms"),
    ("CP-SNS-005", "Differential Airflow Pitot Switch", "sensor", 92.0, 18,
     "Low-pressure diaphragm airflow proving switch detecting clogged AHU filter pressure drop"),
    ("CP-SNS-006", "Ultrasonic Chilled Water Flow Meter", "sensor", 760.0, 36,
     "Clamp-on ultrasonic flow sensor replacing stuck paddlewheel chilled-water flow switches"),
    ("CP-SNS-007", "Current Transformer Split-Core CT-100A", "sensor", 68.0, 18,
     "Split-core amperage sensor restoring missing BMS kilowatt demand and fan status telemetry"),
    ("CP-SNS-008", "Modbus RTU Gateway Interface Board", "sensor", 420.0, 24,
     "RS-485 serial communication card fixing offline PLC controller polling timeouts"),
    ("CP-SNS-009", "Condensate Pan Float Overflow Switch", "sensor", 38.0, 12,
     "Magnetic reed drain pan safety switch clearing stuck condensate overflow shutdowns"),
    ("CP-SNS-010", "Outdoor Ambient Reset Temp Sensor", "sensor", 74.0, 18,
     "Weatherproof solar-shielded ambient probe fixing erratic economizer enthalpy changeover"),

    ("CP-PM-001", "MERV-13 Pleated Air Filter Case (12-pk)", "maintenance", 148.0, 6,
     "Commercial pleated MERV-13 rooftop unit air filters for quarterly preventive maintenance swaps"),
    ("CP-PM-002", "Matched Cogged V-Belt Set BX-68", "maintenance", 82.0, 12,
     "EPDM notched blower drive belts replacing frayed or squealing air handler belts"),
    ("CP-PM-003", "Biodegradable Foaming Coil Cleaner Kit", "maintenance", 65.0, 12,
     "Non-corrosive alkaline condenser coil wash kit for seasonal heat-rejection cleaning"),
    ("CP-PM-004", "Pillow Block Blower Bearing Pair", "maintenance", 195.0, 18,
     "Self-aligning greaseable fan shaft bearings eliminating dry grinding blower noise"),
    ("CP-PM-005", "Condensate Drain Line Biocide Tablets", "maintenance", 34.0, 12,
     "Slow-release algae prevention pan tablets keeping rooftop condensate traps clear"),
    ("CP-PM-006", "Economizer Damper Actuator 24VAC", "maintenance", 260.0, 24,
     "Spring-return modulating damper motor replacing seized outside-air intake linkages"),
    ("CP-PM-007", "UV-C Germicidal Coil Emitter Lamp", "maintenance", 172.0, 12,
     "Annual replacement UV-C lamp preventing biofilm buildup on cooling coils"),
    ("CP-PM-008", "Glycol Loop Corrosion Inhibitor Drum", "maintenance", 290.0, 12,
     "Propylene glycol inhibitor top-off restoring chiller loop pH and freeze protection"),
    ("CP-PM-009", "Condenser Fan Blade & Hub 24-inch", "maintenance", 225.0, 18,
     "Balanced four-blade aluminum condenser fan replacing cracked or wobbling rooftop blades"),
    ("CP-PM-010", "Rooftop Curb Weather Gasket Roll", "maintenance", 115.0, 12,
     "Closed-cell EPDM perimeter seal tape stopping rainwater leaks around RTU curbs"),

    ("CP-BIL-001", "SLA Credit Adjustment Voucher", "billing", 0.0, 0,
     "Administrative SLA credit memo for missed emergency response windows or duplicate invoice charges"),
    ("CP-BIL-002", "Warranty Parts Coverage Audit", "billing", 0.0, 0,
     "Extended manufacturer warranty verification and labor-rate dispute reconciliation"),
    ("CP-BIL-003", "After-Hours Overtime Rate Review", "billing", 0.0, 0,
     "Invoice billing review for weekend dispatch surcharge and truck-roll fee disputes"),
    ("CP-BIL-004", "Quarterly PM Contract True-Up", "billing", 0.0, 0,
     "Preventive maintenance agreement asset count reconciliation and PO number correction"),
    ("CP-BIL-005", "Emergency Parts Freight Waiver", "billing", 0.0, 0,
     "Overnight air-freight shipping charge dispute on warranty-covered compressor replacements"),
    ("CP-BIL-006", "Multi-Site Consolidated Billing Split", "billing", 0.0, 0,
     "Cost-center invoice allocation split across regional cold-storage warehouse facilities"),
    ("CP-BIL-007", "Tax Exemption Certificate Update", "billing", 0.0, 0,
     "Sales tax credit re-issue for commercial industrial refrigeration tax-exempt account"),
    ("CP-BIL-008", "Subcontractor Pass-Through Audit", "billing", 0.0, 0,
     "Third-party crane rental and rigging invoice documentation request for rooftop replacement"),
    ("CP-BIL-009", "Annual Escalator Cap Adjustment", "billing", 0.0, 0,
     "Contract renewal CPI price cap adjustment and revised master service agreement schedule"),
    ("CP-BIL-010", "Portal Auto-Pay Duplicate Refund", "billing", 0.0, 0,
     "ACH duplicate payment reversal and billing portal remittance statement correction"),
]

CATEGORY_MAP = {
    "refrigerant": "refrigerant_leak",
    "compressor": "compressor_failure",
    "sensor": "sensor_calibration",
    "maintenance": "preventive_pm",
    "billing": "billing_dispute",
}

# Templates: (easy/explicit keyword templates vs harder paraphrased templates)
TEMPLATES = {
    "refrigerant_leak": {
        "clear": [
            "Walk-in freezer #3 showing severe refrigerant leak; suction pressure dropped 35 psi and sight glass shows heavy bubbles.",
            "R-448A charge lost overnight on Rack B; oily residue around condenser coil fin joints and warm box temp at 48F.",
            "Evaporator frosting unevenly with superheat swinging wildly; suspect leaking flare fitting or failing expansion valve.",
            "Low refrigerant pressure cutout tripped twice this morning; liquid line filter drier is ice cold across the outlet.",
        ],
        "hard": [
            "Cold storage bay 4 cannot hold setpoint; discharge superheat is sky high and compressor runs non-stop without cooling.",
            "Found green dye streaks under the rooftop condenser header and hissing sound near the service port cap.",
            "Box climbed twelve degrees since midnight; bubbling observed in inline viewport and subcooling fell near zero.",
            "Chiller loop losing cooling capacity weekly; tech topped off charge twice last month and pressure is sagging again.",
        ],
    },
    "compressor_failure": {
        "clear": [
            "Main 10-ton scroll compressor tripped on locked rotor amps; breaker snaps immediately on startup.",
            "Loud metallic knocking from semi-hermetic compressor head and oil differential safety switch locked out.",
            "VFD fault code OC-14 on Compressor 2; contactor points are welded shut and motor windings smell burnt.",
            "Compressor short-cycling every 90 seconds with humming sound; run capacitor bank looks bulged.",
        ],
        "hard": [
            "Primary cooling stage draws 140 amps on start then slams off on thermal overload within three seconds.",
            "Heavy frame rumble shaking the mechanical room floor; stator protection relay opened and unit will not restart.",
            "Stage one head pressure will not build even though shaft spins; internal reed assembly sounds shredded.",
            "Inverter drive tripped on DC bus overcurrent during peak afternoon load; unit is completely dead.",
        ],
    },
    "sensor_calibration": {
        "clear": [
            "BMS shows -40F on Evaporator Coil 2 while handheld thermometer reads 36F; NTC thermistor probe drifted.",
            "False refrigerant leak alarm firing every hour in mechanical room; NDIR gas detector needs calibration.",
            "Suction pressure transducer reading erratic 4-20mA spikes; triggering nuisance low-pressure alerts on dashboard.",
            "BACnet CO2 and humidity transmitter stuck at 0% RH; Modbus gateway polling keeps timing out.",
        ],
        "hard": [
            "Dashboard reports zero chilled-water flow even though pumps are running at full head and gauges look normal.",
            "Economizer damper stays wide open in 95F weather because outdoor reset reading is stuck at 52F.",
            "Roof unit shut down on drain overflow alert, yet the condensate pan is bone dry on visual check.",
            "Energy portal shows zero kW draw on AHU-6 while the blower is visibly spinning at full speed.",
        ],
    },
    "preventive_pm": {
        "clear": [
            "Scheduled quarterly preventive maintenance for RTU-4: replace MERV-13 pleated air filters and check belt tension.",
            "Annual seasonal condenser coil wash needed; heavy cottonwood debris matting the outdoor fin surface.",
            "Blower belt squealing loudly on startup and frayed along edges; swap matched V-belt set during PM visit.",
            "Routine semi-annual checkup: top off glycol corrosion inhibitor, replace UV-C lamp, and drop pan biocide tablets.",
        ],
        "hard": [
            "Air handler bearings making a dry grinding noise on spin-down; please grease or swap pillow blocks next visit.",
            "Outside air intake linkage is rusted stiff and barely moves during morning flush; needs actuator service.",
            "Rainwater seeping into ceiling tiles below rooftop unit perimeter; curb gasket looks cracked and weathered.",
            "Rooftop exhaust fan wobbling noticeably at high speed; one aluminum blade shows a hairline fatigue crack.",
        ],
    },
    "billing_dispute": {
        "clear": [
            "Invoice #INV-88412 billed weekend overtime surcharge even though tech arrived Tuesday at 10am; request billing adjustment.",
            "Duplicate ACH auto-pay charge posted twice on the customer portal for March PM contract; please issue refund.",
            "Requesting SLA credit voucher because P1 emergency response took 7 hours instead of contracted 4-hour window.",
            "Parts charge of $2,850 should be covered under 36-month extended warranty; please audit invoice and credit.",
        ],
        "hard": [
            "Finance team rejected PO-4491 because charges for three cold-storage depots were lumped onto one statement.",
            "We submitted our industrial tax-exempt certificate in January, yet sales tax appeared again on this month's bill.",
            "Need itemized crane rental receipts from the subcontractor before AP can approve the rooftop swap payout.",
            "Renewal quote raised quarterly rates by 9% despite the 3% CPI cap written into our master agreement.",
        ],
    },
}

REGIONS = ["NA-EAST", "NA-WEST", "EU-CENTRAL", "APAC"]
PRIORITIES = ["P1", "P2", "P3", "P4", "P5"]
STATUSES = ["OPEN", "ESCALATED", "RESOLVED", "CLOSED"]
SITES = [
    "ColdVault Hub 01", "FrostLine Depot 04", "Summit Foods Plant 09",
    "Harbor Logistics 12", "Crestview Pharma 03", "Redwood Grocer DC 07",
]


def build_warehouse() -> None:
    rng = random.Random(852026)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    con.execute("""
        CREATE TABLE parts_catalog (
            part_sku VARCHAR PRIMARY KEY,
            part_name VARCHAR,
            subsystem VARCHAR,
            unit_cost_usd DOUBLE,
            warranty_months INTEGER,
            description VARCHAR
        )
    """)
    con.executemany("INSERT INTO parts_catalog VALUES (?, ?, ?, ?, ?, ?)", PARTS)

    con.execute("""
        CREATE TABLE sla_policies (
            sla_tier VARCHAR PRIMARY KEY,
            max_response_hours INTEGER,
            penalty_credit_usd DOUBLE,
            covers_after_hours BOOLEAN,
            notes VARCHAR
        )
    """)
    con.executemany(
        "INSERT INTO sla_policies VALUES (?, ?, ?, ?, ?)",
        [
            ("PLATINUM-24x7", 2, 1500.0, True, "Mission-critical cold storage & pharma refrigeration"),
            ("GOLD-PRIORITY", 4, 750.0, True, "Commercial distribution centers & high-value chillers"),
            ("SILVER-STANDARD", 8, 250.0, False, "Standard commercial HVAC business-hours coverage"),
            ("BRONZE-PM-ONLY", 24, 0.0, False, "Quarterly preventive maintenance without emergency SLA"),
            ("WARRANTY-36M", 4, 500.0, True, "OEM 36-month major compressor & heat exchanger coverage"),
            ("WARRANTY-18M", 8, 200.0, False, "Mid-tier valve, contactor, and relay replacement coverage"),
            ("WARRANTY-12M", 12, 100.0, False, "Standard 12-month sensor and filter-drier coverage"),
            ("BILLING-DISPUTE", 48, 0.0, False, "Finance audit & invoice credit reconciliation queue"),
        ],
    )

    con.execute("""
        CREATE TABLE service_tickets (
            ticket_id INTEGER PRIMARY KEY,
            created_at TIMESTAMP,
            region VARCHAR,
            site_name VARCHAR,
            priority VARCHAR,
            status VARCHAR,
            sla_tier VARCHAR,
            estimated_downtime_usd DOUBLE,
            has_pii BOOLEAN,
            ticket_text VARCHAR,
            true_category VARCHAR,
            true_subsystem VARCHAR,
            true_part_sku VARCHAR,
            difficulty VARCHAR
        )
    """)

    now = datetime(2026, 12, 22, 18, 0, 0)
    parts_by_sub: dict[str, list[tuple]] = {}
    for p in PARTS:
        parts_by_sub.setdefault(p[2], []).append(p)

    rows = []
    subsystems = ["refrigerant", "compressor", "sensor", "maintenance", "billing"]
    sub_weights = [0.24, 0.22, 0.20, 0.18, 0.16]

    for tid in range(1, 2001):
        sub = rng.choices(subsystems, weights=sub_weights, k=1)[0]
        cat = CATEGORY_MAP[sub]
        part = rng.choice(parts_by_sub[sub])
        part_sku, part_name, _, unit_cost, _, part_desc = part

        # 30% hard/paraphrased tickets (where SQL LIKE fails but semantic/LLM succeeds)
        diff = "hard" if rng.random() < 0.30 else "clear"
        base_note = rng.choice(TEMPLATES[cat][diff])
        # Embed a natural part-specific clue so AI_JOIN can match the exact part
        clue_words = part_name.lower()
        detail = f" Asset note references {clue_words} ({part_desc.split(' for ')[0].lower()})."

        # Skew dates/statuses/priorities realistically: ~11% are recent urgent OPEN/ESCALATED
        days_ago = rng.randint(0, 179)
        created_at = now - timedelta(days=days_ago, hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        region = rng.choice(REGIONS)
        site = rng.choice(SITES)
        priority = rng.choices(PRIORITIES, weights=[0.12, 0.18, 0.35, 0.22, 0.13], k=1)[0]
        if days_ago <= 30:
            status = rng.choices(STATUSES, weights=[0.38, 0.24, 0.22, 0.16], k=1)[0]
        else:
            status = rng.choices(STATUSES, weights=[0.04, 0.03, 0.33, 0.60], k=1)[0]

        sla = "PLATINUM-24x7" if priority == "P1" else ("GOLD-PRIORITY" if priority == "P2" else "SILVER-STANDARD")
        downtime = round(rng.uniform(250, 18500) if priority in ("P1", "P2") else rng.uniform(0, 1800), 2)

        # ~45% of tickets contain strictly synthetic PII (example.invalid, 555-01xx, ACCT-, TECH-)
        has_pii = rng.random() < 0.45
        pii_snippet = ""
        if has_pii:
            email = f"user_{tid:04d}@example.invalid"
            phone = f"555-01{tid % 100:02d}"
            acct = f"ACCT-{90000 + tid}"
            tech = f"TECH-{7000 + (tid % 899)}"
            pii_snippet = (
                f" Site contact: {email}, tel {phone}, account {acct}, assigned {tech}."
            )

        full_text = f"[{site} | {region}] {base_note}{detail}{pii_snippet}"
        rows.append((
            tid, created_at, region, site, priority, status, sla,
            downtime, has_pii, full_text, cat, sub, part_sku, diff
        ))

    con.executemany(
        "INSERT INTO service_tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    con.close()
    print(f"Created {DB_PATH} with 2,000 service_tickets, {len(PARTS)} parts_catalog, 8 sla_policies.")


if __name__ == "__main__":
    build_warehouse()
