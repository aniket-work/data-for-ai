"""Generate Vespera Geothermal Power multi-document Markdown corpus and 36-query RAG chunking evaluation set."""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CORPUS_DIR = BASE / "data" / "corpus"
CORPUS_DIR.mkdir(parents=True, exist_ok=True)

DOCS = {
    "01_turbine_startup_sop.md": """# Vespera Geothermal Power — Turbine Cold-Start Standard Operating Procedure

Document ID: SOP-TRB-001 | Effective Date: January 15, 2026 | Applies To: Caldera North (CN-1), Rift Valley South (RVS-2), Basalt Ridge (BR-3)

## 1. Pre-Start Mechanical Inspection

Before energizing the main lube-oil pump, shift engineers must verify that the main steam inlet strainer differential pressure reads below 0.18 bar and that the gland seal condenser vacuum pump is primed. All bearing housing drain valves must be confirmed closed by visual tag verification.

Any bearing RTD showing an ambient offset greater than 2.5 degrees Celsius relative to the turbine hall reference thermometer requires immediate instrument recalibration prior to rolling the shaft. Do not bypass the thermal offset check even during peak winter dispatch windows.

## 2. Brine Separator and Interlock Verification

The primary flash separator (BRINE-SEP-2B) must stabilize at 11.4 bar gauge before opening the steam admission bypass valve. Level transmitters LT-201A and LT-201B must agree within 3.0 percent across the full span.

If separator liquid level exceeds 78 percent of vessel height, safety interlock VGP-INT-104 automatically slams shut the main trip-and-throttle valve within 380 milliseconds to prevent water carryover into the first-stage nozzles. Operators must log any VGP-INT-104 actuation in the shift ledger and inspect the demister pad before resetting the latch.

## 3. Turning Gear and Warm-Up Ramp

Engage the hydraulic turning gear at 4.5 RPM for a minimum soak duration of 45 minutes while admitting warming steam at 145 degrees Celsius. Monitor casing top-to-bottom differential temperature continuously; if the delta exceeds 28 degrees Celsius, hold speed and reduce warming steam flow by 15 percent until thermal symmetry returns.

Once casing metal temperature reaches 175 degrees Celsius, ramp rotor speed smoothly to 1,200 RPM at 120 RPM per minute and hold for 10 minutes to verify shaft vibration remains under 42 micrometers peak-to-peak across bearings 1 through 4.

## 4. Synchronization and Load Pickup

Accelerate from 1,200 RPM through the first critical speed band (1,850 to 2,150 RPM) at an elevated ramp rate of 250 RPM per minute to minimize resonance dwell time. Stabilize at synchronous speed of 3,000 RPM and verify governor droop mode is active before closing the generator breaker.

After breaker closure, apply minimum stabilizing load of 6.5 MW within 90 seconds to prevent reverse-power relay tripping. Ramp toward base load at no faster than 1.8 MW per minute while monitoring exhaust hood spray temperature below 62 degrees Celsius.
""",

    "02_brine_chemistry_silica_manual.md": """# Vespera Geothermal Power — Brine Chemistry and Silica Scaling Manual

Document ID: CHEM-MAN-014 | Effective Date: February 1, 2026 | Applies To: All Production and Reinjection Loops

## 1. Amorphous Silica Saturation Limits

High-enthalpy geothermal brine extracted from deep volcanic reservoirs carries dissolved monomeric silica between 540 and 780 mg/L. As steam flashes off in the separator, the residual liquid cools and concentrates, pushing the Silica Saturation Index (SSI) above 1.0 and triggering rapid amorphous silica polymerization on heat-exchanger plates.

To keep plate heat exchangers clean across a 12-month maintenance cycle, plant chemists must maintain the reinjection header temperature strictly above 118 degrees Celsius whenever reservoir silica exceeds 620 mg/L. Dropping reinjection temperature to 105 degrees Celsius doubles deposition rates inside the downhole casing.

## 2. Acid Dosing and pH Modification Protocol

When the Silica Saturation Index reaches 1.25 at the secondary heat-exchanger outlet, initiate automated sulfuric acid (93% H2SO4) injection upstream of the mixing tee to lower brine pH from 7.4 down to a target band of 5.1 to 5.4. Lowering pH slows silica polymerization kinetics by more than 80 percent, giving the brine enough transit time to reach the reinjection formation without fouling surface piping.

Never allow treated brine pH to fall below 4.8 at the carbon-steel reinjection manifold, because corrosion rates spike above 0.45 mm per year and compromise weld integrity around expansion loops.

## 3. Scale Inhibitor Dosage Table

| Reservoir Enthalpy (kJ/kg) | Dissolved Silica (mg/L) | Target pH Band | Polymer Inhibitor (mg/L) | Max Reinjection Temp Drop (C) |
|---|---|---|---|---|
| 950 - 1,100 | 480 - 560 | 5.6 - 5.9 | 4.0 | 18 |
| 1,101 - 1,300 | 561 - 650 | 5.2 - 5.5 | 6.5 | 14 |
| 1,301 - 1,500 | 651 - 760 | 5.1 - 5.4 | 9.5 | 11 |
| Above 1,500 | Above 760 | 4.9 - 5.1 | 12.0 | 8 |

Operators switching between dosage tiers must flush the chemical injection quill (QUILL-CH-07) with condensate for 5 minutes to prevent polymer gelling inside the check valve.

## 4. Non-Condensable Gas (NCG) Venting

Non-condensable gases—primarily CO2 (91.4 percent) and H2S (4.8 percent)—accumulate in the main condenser shell and degrade vacuum if not continuously extracted. Two-stage steam jet ejectors discharge NCG streams into the Stretford sulfur abatement scrubber, where dissolved vanadium catalyst converts H2S into elemental sulfur cake at 99.2 percent removal efficiency.
""",

    "03_wellhead_safety_h2s_protocol.md": """# Vespera Geothermal Power — Wellhead Safety and H2S Emergency Protocol

Document ID: SAFE-H2S-009 | Effective Date: January 10, 2026 | Applies To: Wellfield Operations and Maintenance Crews

## 1. Hydrogen Sulfide Alarm Thresholds

Fixed electrochemical detectors positioned around every production wellpad and cooling tower basin monitor ambient H2S continuously. Detector array H2S-SNS-14 covers the Caldera North steam-gathering manifold and transmits 1-second telemetry to the central control room.

Stage 1 Amber Alarm triggers at 10 ppm ambient H2S, activating rotating amber beacons and requiring all personnel in the downwind sector to don escape hoods and report to the windward perimeter. Stage 2 Red Evacuation triggers at 20 ppm, sounding the 112-decibel klaxon and automatically locking out non-essential vehicle gates.

## 2. Supplied-Air and SCBA Entry Rules

Any maintenance entry into a confined valve cellar or condenser hotwell where portable four-gas monitors register above 10 ppm H2S—or where oxygen drops below 19.5 percent—requires positive-pressure Self-Contained Breathing Apparatus (SCBA) with a minimum 45-minute cylinder rated at 300 bar.

A dedicated standby safety attendant equipped with a backup SCBA unit and a twin-line rescue tripod must remain outside the hatch with unbroken line-of-sight communication throughout the entire entry. Solo cellar entries are strictly prohibited under all circumstances.

## 3. Emergency Blowdown and Isolation Valves

In the event of a wellhead flange rupture or uncontrolled steam release, the shift supervisor executes Remote Emergency Isolation from the SCADA safety console. Pneumatic actuator ESD-V09 closes the master wellhead wing valve in 4.2 seconds using a dedicated nitrogen accumulator bottle rated for three full stroke cycles without station air.

Following ESD-V09 closure, crews must wait a minimum of 15 minutes and confirm two consecutive zero-ppm readings on calibrated handheld sensors before approaching the wellpad from upwind to inspect flange bolts.

## 4. Muster Zones and Medical Response

Primary Muster Zone Alpha is located 240 meters due west of the Caldera North switchyard, equipped with an illuminated windsock, eyewash shower, and trauma oxygen kit. If prevailing winds blow from the east above 15 knots, personnel divert to Secondary Muster Zone Bravo near the southern access gate.
""",

    "04_q1_2026_generation_financials.md": """# Vespera Geothermal Power — Q1 2026 Generation and Financial Review

Document ID: FIN-2026-Q1 | Reporting Period: January 1 - March 31, 2026 | Prepared By: Fleet Finance and Operations

## 1. Fleet Executive Summary

During Q1 2026, Vespera Geothermal Power delivered 312,400 MWh of net baseload electricity across its three operating stations, generating $28.74 million in total power purchase revenue at a blended realized tariff of $92.00 per MWh. Fleet-wide availability stood at 93.1 percent despite winter ice storms along the northern transmission corridor.

## 2. Plant-Level Performance Table (Q1 2026)

| Station | Net Generation (MWh) | Capacity Factor (%) | O&M Spend ($M) | Unplanned Outage Hours |
|---|---|---|---|---|
| Caldera North (CN-1) | 124,800 | 71.2% | 4.62 | 48 |
| Rift Valley South (RVS-2) | 109,200 | 84.5% | 3.18 | 12 |
| Basalt Ridge (BR-3) | 78,400 | 88.9% | 2.41 | 6 |

## 3. Caldera North Overhaul and Reserve Notes

During the March scheduled turbine overhaul at Caldera North, it operated at 71.2 percent capacity factor for the quarter after a 14-day rotor balancing extension delayed synchronization. The overhaul uncovered minor erosion on stage-three diaphragm seals that required custom tungsten-carbide coating.

Under the revised Q1 accounting policy, its quarterly maintenance reserve increased by $1.84 million to cover spare diaphragm assemblies and high-temperature bolting kits. Management expects this reserve build to normalize once the upgraded seals complete 6,000 operating hours.

## 4. Rift Valley South and Basalt Ridge Highlights

Rift Valley South maintained steady winter output with minimal scaling pressure drop across the binary heat exchangers. Its O&M spend came in $0.27 million below budget because chemical inhibitor consumption stayed at the mid-enthalpy tier throughout February.

Basalt Ridge achieved the highest fleet availability in Q1 at 88.9 percent capacity factor, capturing $1.15 million in peak winter capacity bonuses from the regional grid operator.
""",

    "05_q2_2026_generation_financials.md": """# Vespera Geothermal Power — Q2 2026 Generation and Financial Review

Document ID: FIN-2026-Q2 | Reporting Period: April 1 - June 30, 2026 | Prepared By: Fleet Finance and Operations

## 1. Fleet Executive Summary

During Q2 2026, Vespera Geothermal Power delivered 328,900 MWh of net baseload electricity across its three operating stations, generating $29.93 million in total power purchase revenue at a blended realized tariff of $91.00 per MWh. Spring hydro surplus in the region lowered wholesale spot prices, though 88 percent of Vespera output remained shielded under fixed-price PPAs.

## 2. Plant-Level Performance Table (Q2 2026)

| Station | Net Generation (MWh) | Capacity Factor (%) | O&M Spend ($M) | Unplanned Outage Hours |
|---|---|---|---|---|
| Caldera North (CN-1) | 139,600 | 82.4% | 3.85 | 31 |
| Rift Valley South (RVS-2) | 104,100 | 79.8% | 4.09 | 29 |
| Basalt Ridge (BR-3) | 85,200 | 91.6% | 2.33 | 4 |

## 3. Rift Valley South Scaling and Reserve Notes

At Rift Valley South, spring reservoir pressure fluctuations elevated dissolved silica to 695 mg/L, forcing two short heat-exchanger chemical washes in May. It finished the quarter at 79.8 percent capacity factor, down 4.7 percentage points from Q1.

To fund an additional acid-dosing skid and titanium plate spares, its quarterly maintenance reserve increased by $2.35 million in Q2. Engineering approved the titanium upgrade to eliminate recurring May fouling losses in future years.

## 4. Caldera North and Basalt Ridge Highlights

Caldera North rebounded strongly after its March overhaul, delivering 82.4 percent capacity factor despite an unexpected 31-hour relay trip on April 14. Its O&M spend declined by $0.77 million compared to Q1 as contractor mobilization concluded.

Basalt Ridge set a new station record of 91.6 percent capacity factor in Q2, aided by cool ambient night temperatures that improved air-cooled condenser efficiency by 3.4 percent.
""",

    "06_q3_2026_generation_financials.md": """# Vespera Geothermal Power — Q3 2026 Generation and Financial Review

Document ID: FIN-2026-Q3 | Reporting Period: July 1 - September 30, 2026 | Prepared By: Fleet Finance and Operations

## 1. Fleet Executive Summary

During Q3 2026, Vespera Geothermal Power delivered 301,500 MWh of net baseload electricity across its three operating stations, generating $28.64 million in total power purchase revenue at a blended realized tariff of $95.00 per MWh. Summer heatwaves boosted regional peak tariffs by 4.4 percent, partially offsetting unplanned outage losses.

## 2. Plant-Level Performance Table (Q3 2026)

| Station | Net Generation (MWh) | Capacity Factor (%) | O&M Spend ($M) | Unplanned Outage Hours |
|---|---|---|---|---|
| Caldera North (CN-1) | 112,400 | 64.8% | 5.14 | 94 |
| Rift Valley South (RVS-2) | 107,800 | 81.9% | 3.52 | 38 |
| Basalt Ridge (BR-3) | 81,300 | 87.4% | 2.49 | 11 |

## 3. Caldera North Condenser Tube Leak and Reserve Notes

At Caldera North, a cooling-water condenser tube leak discovered on August 9 forced an unscheduled 94-hour derate and partial tube-plugging campaign. It dropped to 64.8 percent capacity factor for the quarter, marking the lowest quarterly utilization at the station since 2023.

Following ultrasonic eddy-current inspection of the remaining tube bundle, its quarterly maintenance reserve increased by $3.12 million to pre-purchase a full duplex stainless-steel condenser retube kit scheduled for Q1 2027.

## 4. District Heating and Capital Expenditure

District heating thermal deliveries to Fjordhaven Municipal Utility totaled 148,200 MWth in Q3, generating an additional $4.15 million in thermal revenue. Total fleet capital expenditure reached $6.80 million, led by reinjection pump VFD retrofits at Rift Valley South ($3.40 million) and substation breaker modernization at Basalt Ridge ($1.95 million).
""",

    "07_incident_2026_04_caldera_trip.md": """# Incident Postmortem — Caldera North Turbine Trip (INC-2026-0414)

Document ID: INC-2026-0414 | Date: April 14, 2026 | Station: Caldera North (CN-1) | Duration: 31 Hours | Severity: SEV-1

## 1. Incident Timeline and Impact

At 14:22 UTC on April 14, 2026, Caldera North Unit 1 experienced an uncommanded generator breaker trip while carrying 58.4 MW of steady baseload output. The sudden load rejection triggered the overspeed governor successfully, peaking rotor speed at 3,210 RPM without exceeding the 3,300 RPM mechanical bolt trip limit.

Because the regional grid experienced a 58 MW instantaneous deficit, Vespera incurred $41,500 in imbalance settlement charges and lost 1,810 MWh of planned generation across the 31-hour diagnostic and restart window.

## 2. Root Cause Analysis

Initial control-room alarms pointed to a spurious stator ground-fault signal on Protection Relay PR-03. However, forensic waveform extraction from the digital fault recorder revealed that no actual insulation fault occurred inside the generator stator windings.

Instead, a firmware memory-leak defect in protection relay version R-4.18.2 caused the 64G ground-fault ADC buffer to wrap after 412 days of continuous uptime, injecting a phantom 18-volt zero-sequence spike into the trip logic. Because redundant relay PR-04 ran the identical R-4.18.2 firmware build and had been rebooted on the same maintenance date, both relays tripped within 4 milliseconds of each other in a common-mode failure.

## 3. Corrective Actions and Verification

Controls engineers rolled out patched relay firmware version R-4.19.5 across PR-03 and PR-04, which eliminates the 32-bit sample counter overflow and adds an internal watchdog self-check. Secondary injection testing confirmed zero spurious zero-sequence offsets over a simulated 1,000-day clock rollover.

To eliminate future common-mode software trips, Vespera updated its protection standard so that primary and backup generator relays at all three stations must run staggered firmware patch schedules separated by at least 45 days, and redundant relays must never share the same reboot epoch.
""",

    "08_incident_2026_07_brine_reinjection.md": """# Incident Postmortem — Rift Valley South Reinjection Pressure Surge (INC-2026-0722)

Document ID: INC-2026-0722 | Date: July 22, 2026 | Station: Rift Valley South (RVS-2) | Duration: 38 Hours | Severity: SEV-2

## 1. Event Summary

At 06:11 UTC on July 22, 2026, reinjection header pressure at Rift Valley South spiked from its nominal 24.5 bar to 39.8 bar during a routine pump swap from Pump P-301A to standby Pump P-301B. The high-pressure rupture disk on the surge tank relieved cleanly into the retention pond, preventing pipe-flange failure and avoiding any surface brine release outside containment.

## 2. Root Cause Investigation

Acoustic emission sensors mounted on the discharge manifold captured severe metallic hammering 1.4 seconds prior to the pressure peak. Disassembly of swing check valve CHK-RVS-08 on Pump P-301A revealed a seized hinge-pin bushing coated in hardened iron-silicate scale.

Because CHK-RVS-08 stuck 35 degrees open when P-301A coasted down, reverse flow from the pressurized reinjection header slammed the disk shut violently once P-301B reached full head. That hydraulic water-hammer shockwave propagated 420 meters down the 16-inch carbon-steel line, triggering the surge tank rupture disk and forcing a 38-hour plant curtailment while ultrasonic weld inspections were completed.

## 3. Remediation and Engineering Upgrades

Maintenance replaced the legacy swing check valve with a spring-assisted nozzle check valve rated for non-slam closure in under 45 milliseconds, fabricated with Stellite-6 hardfaced seats resistant to iron-silicate buildup.

Additionally, the VFD control sequence for pumps P-301A and P-301B was reprogrammed to execute a 25-second overlapping soft-ramp transfer rather than a step switchover, reducing transient header pressure spikes to less than 1.2 bar during subsequent live tests.
""",

    "09_district_heating_sla_contract.md": """# District Heating Supply Agreement — Fjordhaven Municipal Utility

Document ID: SLA-DH-2026 | Counterparty: Fjordhaven Municipal Utility (FMU) | Term: 2026 - 2035

## 1. Thermal Delivery Obligations

Vespera Geothermal Power agrees to supply pressurized hot water at a minimum supply temperature of 86 degrees Celsius and maximum return temperature of 48 degrees Celsius to the Fjordhaven main heat-transfer station. During the Peak Winter Window (November 1 through March 31), Vespera guarantees continuous firm thermal capacity of 115 MWth.

During the Shoulder and Summer Window (April 1 through October 31), firm guaranteed thermal capacity steps down to 55 MWth to accommodate scheduled turbine and wellfield maintenance without triggering availability penalties.

## 2. Availability Thresholds and Liquidated Damages

Annual thermal delivery availability must remain at or above 98.5 percent during the Peak Winter Window. If unexcused winter thermal supply falls below 98.5 percent, Vespera pays liquidated damages of $4,200 per shortfall MWth-hour for the first 500 MWth-hours, escalating to $7,800 per shortfall MWth-hour above 500 MWth-hours.

Cumulative annual liquidated damages under this agreement are strictly capped at 12 percent of the prior 12-month invoiced thermal revenue, approximately $2.40 million based on baseline 2026 forecasts.

## 3. Force Majeure and Notice Windows

Either party invoking a Force Majeure event—explicitly including magnitude 5.5 or greater seismic activity, volcanic ashfall exceeding 15 mm, or regional grid blackouts—must deliver written preliminary notice within 24 hours of occurrence and a detailed engineering impact dossier within 7 calendar days.

Failure to deliver written preliminary notice within the 24-hour window waives retroactive excusal for the period prior to actual receipt of notice.

## 4. Metering and Billing Dispute Arbitration

Revenue-grade ultrasonic thermal meters calibrated annually to ISO 4064 Class 1 standards govern monthly invoicing. Any billing dispute exceeding $25,000 that remains unresolved after 30 days of executive negotiation is referred to binding single-arbitrator arbitration under the Nordic Chamber of Commerce rules in Reykjavik.
""",

    "10_grid_interconnection_telemetry_spec.md": """# Vespera Geothermal Power — Grid Interconnection and SCADA Telemetry Specification

Document ID: SPEC-GRID-022 | Version: 3.4 | Applies To: Substation Interconnects (CN-1, RVS-2, BR-3)

## 1. Frequency Droop and Primary Response

All Vespera synchronous generators must participate in primary frequency regulation with an active governor deadband of plus or minus 0.015 Hz around nominal 50.00 Hz. Caldera North (CN-1) and Rift Valley South (RVS-2) operate at a 4.0 percent permanent droop setting, whereas Basalt Ridge (BR-3) operates at a 5.0 percent droop setting due to reservoir wellhead pressure sensitivity.

When grid frequency drops below 49.85 Hz, each unit must deliver at least 90 percent of its contracted primary reserve response within 12 seconds and sustain output for a minimum of 15 minutes.

## 2. Reactive Power and Voltage Regulation

Generators must maintain continuous reactive power capability across a power factor range of 0.90 lagging (over-excited) to 0.95 leading (under-excited) at rated megawatt output. Automatic Voltage Regulators (AVR) operate in closed-loop terminal voltage control with a 0.5 percent voltage-regulation band.

## 3. Substation Protection and Breaker Identifiers

The 132 kV transmission tie line at Basalt Ridge connects through SF6 gas-insulated circuit breaker SUB-BR3-52A, equipped with dual fiber-optic line differential relays (87L) operating at 2.4-millisecond fault-clearing pickup.

Annual breaker timing tests must confirm main contact opening time under 32 milliseconds and SF6 gas density pressure above 6.1 bar gauge at 20 degrees Celsius.

## 4. IEC-61850 Telemetry and Failover Polling

Real-time analog measurements (MW, MVAr, kV, Hz) stream to the regional Transmission System Operator via redundant IEC-61850 MMS links at a 2-second scan rate, while digital breaker status changes push via spontaneous GOOSE reporting within 20 milliseconds.

If the primary fiber telemetry ring loses heartbeat for more than 6 seconds, the substation gateway automatically fails over to the encrypted microwave backhaul link at a reduced 4-second polling interval and raises SCADA alarm TEL-FAIL-02.
"""
}

for fname, text in DOCS.items():
    (CORPUS_DIR / fname).write_text(text.strip() + "\n", encoding="utf-8")

# 36 labeled evaluation queries: 12 direct_procedure, 12 cross_paragraph, 12 context_stripped
# Each query has doc_id, category, query, and required_phrases (all must appear in the retrieved chunk for a strict hit,
# or at least one exact evidence anchor when evaluating chunk recall).
QUERIES = [
    # --- Category A: direct_procedure (12) ---
    {
        "id": "Q01", "category": "direct_procedure", "doc": "01_turbine_startup_sop.md",
        "query": "What separator liquid level triggers safety interlock VGP-INT-104 and how fast does it close?",
        "evidence": ["VGP-INT-104", "78 percent", "380 milliseconds"]
    },
    {
        "id": "Q02", "category": "direct_procedure", "doc": "01_turbine_startup_sop.md",
        "query": "What pressure must primary flash separator BRINE-SEP-2B stabilize at before opening the bypass valve?",
        "evidence": ["BRINE-SEP-2B", "11.4 bar"]
    },
    {
        "id": "Q03", "category": "direct_procedure", "doc": "01_turbine_startup_sop.md",
        "query": "What is the minimum stabilizing load after generator breaker closure to avoid reverse-power tripping?",
        "evidence": ["6.5 MW", "90 seconds"]
    },
    {
        "id": "Q04", "category": "direct_procedure", "doc": "02_brine_chemistry_silica_manual.md",
        "query": "What is the minimum allowed brine pH at the carbon-steel reinjection manifold before corrosion spikes?",
        "evidence": ["4.8", "0.45 mm"]
    },
    {
        "id": "Q05", "category": "direct_procedure", "doc": "02_brine_chemistry_silica_manual.md",
        "query": "How long must operators flush chemical injection quill QUILL-CH-07 with condensate when changing dosage tiers?",
        "evidence": ["QUILL-CH-07", "5 minutes"]
    },
    {
        "id": "Q06", "category": "direct_procedure", "doc": "03_wellhead_safety_h2s_protocol.md",
        "query": "What ambient H2S concentration triggers Stage 2 Red Evacuation and what detector covers Caldera North?",
        "evidence": ["20 ppm", "H2S-SNS-14"]
    },
    {
        "id": "Q07", "category": "direct_procedure", "doc": "03_wellhead_safety_h2s_protocol.md",
        "query": "How fast does pneumatic actuator ESD-V09 close the master wellhead wing valve?",
        "evidence": ["ESD-V09", "4.2 seconds"]
    },
    {
        "id": "Q08", "category": "direct_procedure", "doc": "09_district_heating_sla_contract.md",
        "query": "What are the two liquidated damages tiers for winter district heating shortfall?",
        "evidence": ["$4,200", "$7,800"]
    },
    {
        "id": "Q09", "category": "direct_procedure", "doc": "09_district_heating_sla_contract.md",
        "query": "Within how many hours must preliminary Force Majeure notice be delivered under the Fjordhaven contract?",
        "evidence": ["24 hours", "7 calendar days"]
    },
    {
        "id": "Q10", "category": "direct_procedure", "doc": "10_grid_interconnection_telemetry_spec.md",
        "query": "What circuit breaker connects the 132 kV transmission tie line at Basalt Ridge and what is its max opening time?",
        "evidence": ["SUB-BR3-52A", "32 milliseconds"]
    },
    {
        "id": "Q11", "category": "direct_procedure", "doc": "10_grid_interconnection_telemetry_spec.md",
        "query": "What SCADA alarm fires when the primary fiber telemetry ring fails over to microwave backhaul?",
        "evidence": ["TEL-FAIL-02", "4-second"]
    },
    {
        "id": "Q12", "category": "direct_procedure", "doc": "02_brine_chemistry_silica_manual.md",
        "query": "What polymer inhibitor dosage in mg/L is required when reservoir enthalpy is 1,301 to 1,500 kJ/kg?",
        "evidence": ["1,301 - 1,500", "9.5"]
    },

    # --- Category B: cross_paragraph (12) ---
    {
        "id": "Q13", "category": "cross_paragraph", "doc": "07_incident_2026_04_caldera_trip.md",
        "query": "Why did both redundant relays PR-03 and PR-04 trip together on April 14 and what firmware bug caused it?",
        "evidence": ["PR-03", "R-4.18.2", "common-mode"]
    },
    {
        "id": "Q14", "category": "cross_paragraph", "doc": "07_incident_2026_04_caldera_trip.md",
        "query": "Which firmware version fixed the Caldera North relay bug and what new staggering policy prevents future common-mode trips?",
        "evidence": ["R-4.19.5", "45 days"]
    },
    {
        "id": "Q15", "category": "cross_paragraph", "doc": "08_incident_2026_07_brine_reinjection.md",
        "query": "What failed inside check valve CHK-RVS-08 during the July 22 pump swap and how did it trigger the rupture disk?",
        "evidence": ["CHK-RVS-08", "35 degrees open", "water-hammer"]
    },
    {
        "id": "Q16", "category": "cross_paragraph", "doc": "08_incident_2026_07_brine_reinjection.md",
        "query": "What replacement valve and VFD transfer sequence fixed the Rift Valley South reinjection pressure surge?",
        "evidence": ["45 milliseconds", "25-second"]
    },
    {
        "id": "Q17", "category": "cross_paragraph", "doc": "01_turbine_startup_sop.md",
        "query": "During turbine warm-up, what casing temperature delta requires holding speed and what is the max vibration at 1,200 RPM?",
        "evidence": ["28 degrees Celsius", "42 micrometers"]
    },
    {
        "id": "Q18", "category": "cross_paragraph", "doc": "01_turbine_startup_sop.md",
        "query": "Why must operators ramp through 1,850 to 2,150 RPM quickly and what exhaust hood spray temperature limit applies during load pickup?",
        "evidence": ["250 RPM per minute", "62 degrees Celsius"]
    },
    {
        "id": "Q19", "category": "cross_paragraph", "doc": "02_brine_chemistry_silica_manual.md",
        "query": "How does lowering brine pH with sulfuric acid prevent silica scaling and what happens if pH drops below 4.8?",
        "evidence": ["80 percent", "0.45 mm"]
    },
    {
        "id": "Q20", "category": "cross_paragraph", "doc": "03_wellhead_safety_h2s_protocol.md",
        "query": "What SCBA rating is required for confined valve cellar entry and what must the standby attendant have outside the hatch?",
        "evidence": ["300 bar", "rescue tripod"]
    },
    {
        "id": "Q21", "category": "cross_paragraph", "doc": "03_wellhead_safety_h2s_protocol.md",
        "query": "After remote ESD-V09 isolation, how long must crews wait and what sensor checks are needed before approaching the wellpad?",
        "evidence": ["ESD-V09", "15 minutes", "zero-ppm"]
    },
    {
        "id": "Q22", "category": "cross_paragraph", "doc": "09_district_heating_sla_contract.md",
        "query": "What are the firm winter vs summer MWth delivery commitments to Fjordhaven Municipal Utility?",
        "evidence": ["115 MWth", "55 MWth"]
    },
    {
        "id": "Q23", "category": "cross_paragraph", "doc": "10_grid_interconnection_telemetry_spec.md",
        "query": "How do the governor droop settings differ between Caldera North and Basalt Ridge and how fast must primary reserve respond below 49.85 Hz?",
        "evidence": ["4.0 percent", "5.0 percent", "12 seconds"]
    },
    {
        "id": "Q24", "category": "cross_paragraph", "doc": "07_incident_2026_04_caldera_trip.md",
        "query": "What peak rotor speed occurred during the April 14 load rejection and how much imbalance charge did Vespera incur?",
        "evidence": ["3,210 RPM", "$41,500"]
    },

    # --- Category C: context_stripped (12) ---
    # Queries targeting pronoun-heavy / mirror-structured quarterly financial & operational sections where
    # losing the document/quarter/section header causes Q1/Q2/Q3 collisions!
    {
        "id": "Q25", "category": "context_stripped", "doc": "04_q1_2026_generation_financials.md",
        "query": "In Q1 2026, by how much did Caldera North's quarterly maintenance reserve increase and why?",
        "evidence": ["$1.84 million", "diaphragm"]
    },
    {
        "id": "Q26", "category": "context_stripped", "doc": "05_q2_2026_generation_financials.md",
        "query": "In Q2 2026, by how much did Rift Valley South's quarterly maintenance reserve increase and what did it fund?",
        "evidence": ["$2.35 million", "titanium"]
    },
    {
        "id": "Q27", "category": "context_stripped", "doc": "06_q3_2026_generation_financials.md",
        "query": "In Q3 2026, by how much did Caldera North's quarterly maintenance reserve increase and for what equipment?",
        "evidence": ["$3.12 million", "retube kit"]
    },
    {
        "id": "Q28", "category": "context_stripped", "doc": "04_q1_2026_generation_financials.md",
        "query": "What was Caldera North's capacity factor in Q1 2026 during the March turbine overhaul?",
        "evidence": ["71.2", "rotor balancing"]
    },
    {
        "id": "Q29", "category": "context_stripped", "doc": "05_q2_2026_generation_financials.md",
        "query": "What was Rift Valley South's capacity factor in Q2 2026 after the May heat-exchanger chemical washes?",
        "evidence": ["79.8", "695 mg/L"]
    },
    {
        "id": "Q30", "category": "context_stripped", "doc": "06_q3_2026_generation_financials.md",
        "query": "What capacity factor did Caldera North drop to in Q3 2026 after the August condenser tube leak?",
        "evidence": ["64.8", "94-hour"]
    },
    {
        "id": "Q31", "category": "context_stripped", "doc": "04_q1_2026_generation_financials.md",
        "query": "What was Basalt Ridge's net generation and O&M spend in Q1 2026?",
        "evidence": ["78,400", "2.41"]
    },
    {
        "id": "Q32", "category": "context_stripped", "doc": "05_q2_2026_generation_financials.md",
        "query": "What was Basalt Ridge's capacity factor record in Q2 2026 and what improved condenser efficiency?",
        "evidence": ["91.6", "3.4 percent"]
    },
    {
        "id": "Q33", "category": "context_stripped", "doc": "06_q3_2026_generation_financials.md",
        "query": "How much thermal energy and revenue did district heating deliver to Fjordhaven in Q3 2026?",
        "evidence": ["148,200 MWth", "$4.15 million"]
    },
    {
        "id": "Q34", "category": "context_stripped", "doc": "04_q1_2026_generation_financials.md",
        "query": "What was Vespera's fleet net generation and blended realized tariff in Q1 2026?",
        "evidence": ["312,400 MWh", "$92.00"]
    },
    {
        "id": "Q35", "category": "context_stripped", "doc": "05_q2_2026_generation_financials.md",
        "query": "What was Vespera's fleet net generation and blended realized tariff in Q2 2026?",
        "evidence": ["328,900 MWh", "$91.00"]
    },
    {
        "id": "Q36", "category": "context_stripped", "doc": "06_q3_2026_generation_financials.md",
        "query": "What was Vespera's fleet net generation and blended realized tariff in Q3 2026?",
        "evidence": ["301,500 MWh", "$95.00"]
    },
]

# Verify every query's evidence phrases actually appear in its target document!
for q in QUERIES:
    doc_text = (CORPUS_DIR / q["doc"]).read_text(encoding="utf-8")
    for phrase in q["evidence"]:
        assert phrase.lower() in doc_text.lower(), f"Missing phrase {phrase!r} in {q['doc']} for {q['id']}"

(BASE / "data" / "eval_queries.json").write_text(json.dumps(QUERIES, indent=2), encoding="utf-8")
total_chars = sum(len((CORPUS_DIR / f).read_text(encoding="utf-8")) for f in DOCS)
print(f"Generated {len(DOCS)} corpus documents ({total_chars:,} chars) and {len(QUERIES)} verified evaluation queries.")
