"""Generate the Helios Orbital Logistics 240-chunk multi-tier enterprise corpus and 45 labeled queries."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def build_documents():
    docs = []

    def add(doc_id, title, tier, department, region, project, min_clearance, static_users, content):
        docs.append({
            "doc_id": doc_id,
            "title": title,
            "tier": tier,
            "department": department,
            "region": region,
            "project": project,
            "min_clearance": min_clearance,
            "static_allowed_users": static_users,
            "content": content.strip(),
        })

    # -------------------------------------------------------------------------
    # TIER 1: PUBLIC ENGINEERING & OPS DOCS (72 chunks)
    # -------------------------------------------------------------------------
    public_topics = [
        ("pub_k9_01", "Thruster-K9 Public Maintenance Guide", "Helios Orbital Logistics Thruster-K9 standard maintenance manual. Cryo-valve inspection interval is every 45 orbital cycles using helium leak detectors. Standard engineering status: flight-qualified for commercial cargo tugs. Public schedule targets routine block-3 refurbishment in Q4 with standard spare-parts budget tracking."),
        ("pub_k9_02", "Thruster-K9 Cryo-Valve Telemetry Spec", "Public telemetry schema for Thruster-K9 cryo-valve sensors. Nominal inlet pressure is 14.2 bar, valve seating temperature minus 182 C. Public engineering logs confirm all baseline qualification tests passed without hardware recall."),
        ("pub_k9_03", "Thruster-K9 Ground Handling Safety", "Ground handling checklist for Thruster-K9 orbital propulsion units. Contractors and junior engineers must wear cryogenic PPE during valve bleed operations and log serial numbers in the shared maintenance ledger."),
        ("pub_novadock_01", "NovaDock Public Docking Interface Standard", "NovaDock open mechanical docking interface specification v2.4 used by Helios Orbital Logistics cargo tugs. Standard ring diameter is 1.25 meters with 12 alignment pins and optical rangefinder beacons."),
        ("pub_novadock_02", "NovaDock Commercial Partnership Overview", "Public partner brief: Helios Orbital Logistics integrates NovaDock passive docking collars on commercial orbital tug missions. Joint interoperability testing was announced at the annual Space Logistics Expo."),
        ("pub_novadock_03", "NovaDock Telemetry Handshake Protocol", "Public API specification for NovaDock proximity handshake packets over S-band RF. Includes heartbeat cadence of 5 Hz and standard abort codes for docking capture."),
        ("pub_comp_01", "Helios Public Benefits and Career Ladder", "Helios Orbital Logistics public employee handbook on engineering career ladders and benefits. Standard benefits include 401k matching up to 5 percent, commuter stipends, tuition reimbursement, and flexible hybrid schedules for all full-time staff."),
        ("pub_comp_02", "Engineering Promotion & Retention Overview", "Public HR FAQ on propulsion engineer career progression at Helios Orbital Logistics. Engineers advance from L3 Junior to L4 Senior through semi-annual technical design reviews and peer mentorship."),
        ("pub_comp_03", "Contractor Onboarding & Badge Policy", "Public onboarding guide for external contractors at Helios Orbital Logistics. Contractors receive Level-1 visitor badges, public engineering wiki access, and must never access regional pricing or confidential HR systems."),
        ("pub_pricing_01", "Helios Public Launch Catalog & List Rates", "Public commercial orbital tug catalog for Helios Orbital Logistics. Standard LEO-to-GEO rideshare list pricing starts at 4,800 USD per kilogram with published 99.2 percent mission availability SLA."),
        ("pub_pricing_02", "Standard Commercial SLA & Uptime Terms", "Public Service Level Agreement summary for Helios Orbital Logistics satellite servicing customers. Standard response window for telemetry anomalies is 4 hours with quarterly reliability reports."),
        ("pub_pricing_03", "Orbital Slot Booking Public FAQ", "How commercial satellite operators reserve Q4 orbital transfer slots on Helios tugs. Booking opens 180 days prior to launch via the public customer portal."),
        ("pub_aurora_01", "Project Aurora Public Mission Press Release", "Helios Orbital Logistics announces Project Aurora, a reusable lunar cargo tug program designed to deliver commercial payloads to cislunar orbit. Public milestone: ground structural testing begins this year."),
        ("pub_vulcan_01", "Project Vulcan Public Debris-Capture Fact Sheet", "Project Vulcan is Helios Orbital Logistics' public sustainability initiative for active orbital debris removal using a robotic capture arm. Funded in part by international clean-space grants."),
        ("pub_zephyr_01", "Project Zephyr Public Optical Relay Overview", "Project Zephyr aims to demonstrate high-throughput laser optical relay links between Helios orbital tugs and ground stations using eye-safe 1550 nm beams."),
        ("pub_legal_01", "Public Export Compliance Training Summary", "General awareness guide for Helios Orbital Logistics staff on export control basics. Technical drawings marked Public Release are approved for international partner discussions."),
        ("pub_ops_01", "Ground Station Shift Handover Checklist", "Standard operating procedure for 12-hour ground station shift handovers across Helios tracking dishes. Operators verify link margin, ephemeris updates, and open incident tickets."),
        ("pub_ops_02", "Orbital Tug Battery Thermal Management Guide", "Public engineering reference for lithium-ion pack thermal conditioning during eclipse transitions. Heater duty cycle maintains cell temperatures between 10 C and 28 C."),
    ]
    for base_id, title, body in public_topics:
        add(base_id, title, "public", "engineering", "GLOBAL", "none", 1, ["*"], body)
    # Add 54 more realistic public engineering & operations chunks to reach 72 public chunks
    subsystems = [
        ("star_tracker", "Star Tracker Calibration", "Optical star tracker baffle alignment and quaternion drift calibration procedure for commercial Helios tugs."),
        ("reaction_wheel", "Reaction Wheel Desaturation", "Magnetorquer momentum dumping schedule to keep reaction wheels below 4200 RPM during cargo coast phases."),
        ("solar_array", "Solar Array Deployment Check", "Post-separation hinge latch telemetry verification and string voltage checks for 18 kW deployable wings."),
        ("sband_rf", "S-Band Transponder Link Budget", "Nominal uplink and downlink Eb/N0 margins for 3.2 meter commercial ground antennas in clear weather."),
        ("flight_sw", "Flight Software Patch Verification", "Hardware-in-the-loop regression test checklist before uploading non-critical telemetry firmware updates."),
        ("prop_tank", "Hydrazine Tank Pressure Logging", "Routine transducer offset checks and diurnal temperature compensation for standard propellant manifolds."),
        ("thermal_louvre", "Radiator Louver Actuation Log", "Bimetallic thermal louver opening thresholds during high-beta solar illumination windows."),
        ("gnss_rx", "Orbital GNSS Receiver Cold Start", "Almanac seeding workflow for multi-constellation navigation receivers after orbital insertion."),
        ("payload_sep", "Payload Separation Clamp Guide", "Standard motorized lightband separation sequence and shock telemetry recording for rideshare adapters."),
        ("cleanroom_iso7", "ISO-7 Cleanroom Gowning Standard", "Particulate monitoring and electrostatic discharge wrist-strap verification for assembly bay technicians."),
        ("harness_test", "Avionics Harness Continuity Check", "Pin-to-pin resistance and insulation breakdown test limits for standard MIL-DTL-38999 connectors."),
        ("vib_qual", "Random Vibration Qualification Spec", "General environmental verification standard PSD profile for commercial secondary payloads."),
        ("tvac_cycle", "Thermal Vacuum Bakeout Procedure", "Standard 72-hour vacuum bakeout protocol at 65 C to minimize optical outgassing on tug sensors."),
        ("cmd_queue", "Command Queue Time-Tagging Rules", "UTC epoch formatting and sequence counter validation for stored ground commands."),
        ("fault_safe", "Safe Mode Entry Recovery Playbook", "Step-by-step sun-pointing attitude confirmation and power shedding audit after safe-mode triggers."),
        ("ephem_sync", "Two-Line Element Ephemeris Ingestion", "Automated conjunction screening import pipeline using public space-track catalog updates."),
        ("ground_net", "Ground Network Redundancy Architecture", "Dual-homed MPLS and fiber failover routing between primary mission control and backup dishes."),
        ("sim_env", "Digital Twin Simulation Quickstart", "Developer guide for running local 6-DOF orbital rendezvous simulations in Docker."),
    ]
    for i, (code, title, desc) in enumerate(subsystems):
        for rev in range(1, 4):
            add(
                f"pub_sub_{code}_{rev:02d}",
                f"{title} (Part {rev})",
                "public", "engineering", "GLOBAL", "none", 1, ["*"],
                f"Helios Orbital Logistics public engineering standard {code.upper()}-R{rev}. {desc} "
                f"Section {rev} covers nominal acceptance thresholds, calibration logs, and public troubleshooting notes for contractors and engineers."
            )

    # -------------------------------------------------------------------------
    # TIER 2: REGIONAL SALES & CUSTOMER ACCOUNTS (48 chunks: 16 NA, 16 EMEA, 16 APAC)
    # -------------------------------------------------------------------------
    na_sales = [
        ("sales_na_01", "NA Q4 Orbital Tug Pricing & Discount Matrix", "North America Regional Sales (NA ONLY): Q4 enterprise orbital tug contract pricing drops to 3,650 USD per kg for commitments above 800 kg. Approved NA renewal terms include a 12 percent volume rebate for US telecom constellations."),
        ("sales_na_02", "NA Customer Renewal Pipeline - HorizonSat", "North America Regional Account Note (NA ONLY): HorizonSat Q4 renewal is valued at 14.2M USD for 3 orbital transfer slots. Key concession: 99.6 percent SLA guarantee and zero rebooking fee for launch vehicle slips."),
        ("sales_na_03", "NA Enterprise SLA Exception Log", "North America Sales Operations (NA ONLY): Approved custom SLA credits for US defense-adjacent commercial operators, capping liquidated damages at 8 percent of mission fee."),
        ("sales_na_04", "NA Q4 Slot Allocation & Backlog", "North America Regional Forecast (NA ONLY): 6 of 8 Q4 orbital transfer slots in NA are committed; remaining 2 slots held for ApexComms renewal closing next month."),
    ]
    emea_sales = [
        ("sales_emea_01", "EMEA Q4 Orbital Tug Pricing & Discount Matrix", "EMEA Regional Sales (EMEA ONLY - RESTRICTED FROM NA): European orbital tug pricing is 3,200 EUR per kg with mandatory ESA debris-mitigation rebate of 15 percent. Confidential Q4 floor rate is 2,950 EUR per kg."),
        ("sales_emea_02", "EMEA Customer Renewal Pipeline - EuroBeam", "EMEA Regional Account Note (EMEA ONLY): EuroBeam Q4 renewal stands at 19.8M EUR across 4 GEO servicing missions. Risk flag: competitor offering 18 percent discount unless Helios matches launch insurance waiver."),
        ("sales_emea_03", "EMEA Sovereign Data & SLA Terms", "EMEA Sales Operations (EMEA ONLY): European telecom buyers require Frankfurt telemetry residency and 2-hour incident escalation SLA with 14 percent penalty cap."),
        ("sales_emea_04", "EMEA Q4 Slot Allocation & Margin Risks", "EMEA Regional Forecast (EMEA ONLY): Gross margin on Q4 EMEA orbital slots compressed to 24 percent due to Ariane rideshare rescheduling costs."),
    ]
    apac_sales = [
        ("sales_apac_01", "APAC Q4 Orbital Tug Pricing & Discount Matrix", "APAC Regional Sales (APAC ONLY - RESTRICTED FROM NA): Asia-Pacific orbital tug enterprise pricing is 3,400 USD per kg with aggressive 20 percent anchor-tenant discount for Tokyo and Singapore operators."),
        ("sales_apac_02", "APAC Customer Renewal Pipeline - PacificLink", "APAC Regional Account Note (APAC ONLY): PacificLink Q4 contract renewal totals 11.5M USD for 2 lunar-transfer rideshare slots plus dedicated optical downlink priority."),
        ("sales_apac_03", "APAC SLA & Currency Hedging Rules", "APAC Sales Operations (APAC ONLY): Contracts denominated in JPY and SGD include quarterly FX collar adjustments and 99.5 percent orbital insertion SLA."),
        ("sales_apac_04", "APAC Q4 Slot Allocation & Expansion", "APAC Regional Forecast (APAC ONLY): Two new Q4 orbital slots reserved for Australian earth-observation constellation onboarding."),
    ]
    for cid, title, body in na_sales:
        add(cid, title, "regional", "sales", "NA", "none", 2, ["carlos_sales_na", "david_vp_fin"], body)
    for cid, title, body in emea_sales:
        add(cid, title, "regional", "sales", "EMEA", "none", 2, ["david_vp_fin"], body)
    for cid, title, body in apac_sales:
        add(cid, title, "regional", "sales", "APAC", "none", 2, ["david_vp_fin"], body)

    for reg, accounts in [
        ("NA", ["SkyBridge US", "NorthStar Comms", "CanyonGeo", "MetroSat NA"]),
        ("EMEA", ["NordicOrbit", "AlpsSat GmbH", "ThamesLink UK", "IberiaSpace"]),
        ("APAC", ["KuroshioSat", "MerlionOrbit", "SouthernCross", "HanRiverComms"]),
    ]:
        users = ["carlos_sales_na", "david_vp_fin"] if reg == "NA" else ["david_vp_fin"]
        for acc in accounts:
            slug = acc.lower().replace(" ", "_")
            for q in range(1, 4):
                add(
                    f"sales_{reg.lower()}_{slug}_q{q}",
                    f"{reg} Account Brief: {acc} (Q{q})",
                    "regional", "sales", reg, "none", 2, users,
                    f"{reg} Regional Sales Confidential Account Brief for {acc} Q{q}. Negotiated orbital tug rate, "
                    f"custom SLA uptime clauses, Q4 renewal probability, and regional margin notes restricted to {reg} sales staff."
                )

    # -------------------------------------------------------------------------
    # TIER 3: PROJECT-SPECIFIC SPECS — ReBAC GRAPH (48 chunks: 16 Aurora, 16 Vulcan, 16 Zephyr)
    # -------------------------------------------------------------------------
    aurora_docs = [
        ("proj_aurora_01", "Project Aurora Thruster-K9 Cryo-Valve Anomaly", "PROJECT AURORA INTERNAL (ReBAC proj:aurora): Thruster-K9 cryo-valve batch B14 exhibited a 0.4 second closing lag at minus 188 C during lunar tug hot-fire test 7. Engineering status: root-cause isolated to PTFE seal swell; replacement Inconel seat scheduled for Q4 block-3 build at 1.8M USD budget impact."),
        ("proj_aurora_02", "Project Aurora Lunar Tug Delta-V Budget", "PROJECT AURORA INTERNAL (ReBAC proj:aurora): Total propellant mass fraction is 0.68 yielding 3,420 m/s delta-v for 1,200 kg cislunar payload delivery. Dry mass margin currently sits at 4.1 percent."),
        ("proj_aurora_03", "Project Aurora Launch Readiness Schedule", "PROJECT AURORA INTERNAL (ReBAC proj:aurora): Flight Readiness Review moved to November 18 pending cryo-valve seal requalification and avionics thermal-vac signoff."),
        ("proj_aurora_04", "Project Aurora Autonomous Rendezvous Guidance", "PROJECT AURORA INTERNAL (ReBAC proj:aurora): Closed-loop LIDAR relative navigation algorithm achieves 2.3 cm docking accuracy with NovaDock collars in lunar orbit."),
    ]
    vulcan_docs = [
        ("proj_vulcan_01", "Project Vulcan Debris-Capture Arm Torque Failure", "PROJECT VULCAN INTERNAL (ReBAC proj:vulcan): Robotic wrist actuator J4 stalled at 42 Nm during vacuum endurance test. Redesign uses dual harmonic drives, delaying Q4 orbital demonstration by 9 weeks and adding 3.1M USD cost."),
        ("proj_vulcan_02", "Project Vulcan Uncooperative Target Tumbling Model", "PROJECT VULCAN INTERNAL (ReBAC proj:vulcan): Vision-based pose estimator tracks tumbling derelict stages up to 6 deg/sec rotation rate before magnetic grapple engagement."),
        ("proj_vulcan_03", "Project Vulcan Liability & Salvage Risk Memo", "PROJECT VULCAN INTERNAL (ReBAC proj:vulcan): Legal review with external maritime-space underwriters on third-party orbital debris collision indemnification during capture attempts."),
        ("proj_vulcan_04", "Project Vulcan Thruster-K9 Pulse-Mode Limits", "PROJECT VULCAN INTERNAL (ReBAC proj:vulcan): Minimum impulse bit tuning on Thruster-K9 cryo-valves for proximity station-keeping around spinning targets."),
    ]
    zephyr_docs = [
        ("proj_zephyr_01", "Project Zephyr Optical Terminal 100 Gbps Trial", "PROJECT ZEPHYR INTERNAL (ReBAC proj:zephyr): Fine-steering mirror maintained 0.8 microradian lock across 4,500 km inter-satellite link achieving 104 Gbps error-free throughput."),
        ("proj_zephyr_02", "Project Zephyr Classified Defense Relay Pilot", "PROJECT ZEPHYR INTERNAL (ReBAC proj:zephyr): Restricted optical encryption module FIPS-140-3 Level 4 key-exchange latency measured at 1.4 ms for sovereign government relay trial."),
        ("proj_zephyr_03", "Project Zephyr Laser Safety & Atmospheric Fade", "PROJECT ZEPHYR INTERNAL (ReBAC proj:zephyr): Cloud-diversity site switching algorithm routes downlink between Atacama, Tenerife, and Alice Springs ground terminals."),
        ("proj_zephyr_04", "Project Zephyr Payload Mass & Power Budget", "PROJECT ZEPHYR INTERNAL (ReBAC proj:zephyr): Dual optical heads consume 310 W peak and require dedicated ammonia loop heat pipes."),
    ]
    for cid, title, body in aurora_docs:
        add(cid, title, "project", "engineering", "GLOBAL", "proj:aurora", 2, ["maya_eng", "david_vp_fin"], body)
    for cid, title, body in vulcan_docs:
        add(cid, title, "project", "engineering", "GLOBAL", "proj:vulcan", 2, ["priya_legal", "david_vp_fin"], body)
    for cid, title, body in zephyr_docs:
        add(cid, title, "project", "engineering", "GLOBAL", "proj:zephyr", 2, ["david_vp_fin"], body)

    for proj, users, label in [
        ("proj:aurora", ["maya_eng", "david_vp_fin"], "Aurora lunar cargo tug"),
        ("proj:vulcan", ["priya_legal", "david_vp_fin"], "Vulcan orbital debris-capture arm"),
        ("proj:zephyr", ["david_vp_fin"], "Zephyr 100 Gbps optical relay"),
    ]:
        pcode = proj.split(":")[1]
        for idx in range(5, 17):
            add(
                f"proj_{pcode}_{idx:02d}",
                f"Project {pcode.title()} Engineering Log #{idx:02d}",
                "project", "engineering", "GLOBAL", proj, 2, users,
                f"INTERNAL PROJECT LOG ({proj}): Detailed subsystem verification log #{idx} for {label}. "
                f"Covers Thruster-K9 test telemetry, schedule milestones, anomaly root-cause notes, and budget variance restricted to {proj} members."
            )

    # -------------------------------------------------------------------------
    # TIER 4: RESTRICTED LEGAL & M&A MEMOS (36 chunks, clearance >= 3)
    # -------------------------------------------------------------------------
    legal_core = [
        ("legal_ma_01", "CONFIDENTIAL M&A Term Sheet: Project Solstice (NovaDock)", "RESTRICTED LEGAL & M&A (Clearance 3 - Project Solstice): Helios Orbital Logistics has signed a non-binding Letter of Intent to acquire NovaDock Systems for 420M USD (280M cash plus 140M stock). Target closing is Q1 pending antitrust clearance. Strictly prohibited from disclosure to engineers, sales, or contractors."),
        ("legal_ma_02", "NovaDock Acquisition Due Diligence: IP Risks", "RESTRICTED LEGAL & M&A (Clearance 3): Patent audit on NovaDock docking interface ring uncovered two overlapping EU claims held by OrbitalMech AG; escrow holdback of 35M USD negotiated in definitive merger agreement."),
        ("legal_itar_01", "ITAR Export Violation Self-Disclosure Draft", "RESTRICTED LEGAL (Clearance 3): Privileged attorney-client draft voluntary self-disclosure regarding an unredacted Thruster-K9 cryo-valve CAD file emailed to a non-US vendor in Q2. Estimated administrative penalty exposure is 1.2M USD."),
        ("legal_lit_01", "Patent Litigation Brief: Helios vs AeroVantage", "RESTRICTED LEGAL (Clearance 3): Settlement strategy memo for AeroVantage propulsion patent dispute. Board authorized a ceiling of 8.5M USD lump-sum license to avoid preliminary injunction before Q4 launches."),
        ("legal_reg_01", "FCC Orbital Debris Fine Negotiation Memo", "RESTRICTED LEGAL (Clearance 3): Confidential regulatory response to FCC inquiry over Tug-04 end-of-life deorbit burn delay; proposing 450k USD consent decree without admission of fault."),
        ("legal_con_01", "NovaDock Customer Contract Change-of-Control Audit", "RESTRICTED LEGAL & M&A (Clearance 3): Review of 14 NovaDock customer contracts showing 3 European operators hold termination-for-convenience triggers upon Helios acquisition announcement."),
    ]
    for cid, title, body in legal_core:
        add(cid, title, "legal", "legal", "GLOBAL", "none", 3, ["priya_legal", "david_vp_fin"], body)

    for idx in range(7, 37):
        add(
            f"legal_memo_{idx:02d}",
            f"Privileged Legal Review Memo #{idx:02d}",
            "legal", "legal", "GLOBAL", "none", 3, ["priya_legal", "david_vp_fin"],
            f"ATTORNEY-CLIENT PRIVILEGED (Clearance 3): Legal counsel working memo #{idx} covering NovaDock M&A indemnification, "
            f"ITAR export control compliance on Thruster-K9 drawings, commercial SLA liability caps, and regulatory audit responses."
        )

    # -------------------------------------------------------------------------
    # TIER 5: CONFIDENTIAL HR & EXECUTIVE COMPENSATION (36 chunks, clearance >= 4)
    # -------------------------------------------------------------------------
    hr_core = [
        ("hr_exec_01", "CONFIDENTIAL Executive Compensation & Equity Refresh", "STRICTLY CONFIDENTIAL HR/EXEC (Clearance 4): CEO base salary is 620,000 USD with 1.8M USD annual RSU grant; CTO base is 540,000 USD with 1.4M USD RSU refresh; VP Finance base is 465,000 USD plus 35 percent performance bonus."),
        ("hr_exec_02", "Senior Propulsion Engineer Retention & Salary Bands", "STRICTLY CONFIDENTIAL HR/EXEC (Clearance 4): Internal pay bands for Senior Propulsion Engineers (L4) range from 195,000 to 245,000 USD base plus 80,000 USD retention bonus for flight-critical Thruster-K9 leads to prevent poaching."),
        ("hr_exec_03", "CONFIDENTIAL Q4 Workforce Restructuring & Layoff Plan", "STRICTLY CONFIDENTIAL HR/EXEC (Clearance 4 - Project Pine): Proposed Q4 reduction-in-force affecting 11 percent of ground operations and legacy telemetry contractors (28 roles). Severance package set at 12 weeks base pay plus 6 months COBRA."),
        ("hr_exec_04", "Board Compensation Committee Minutes - M&A Retention", "STRICTLY CONFIDENTIAL HR/EXEC (Clearance 4): Approved 18M USD executive retention pool contingent on closing the NovaDock Systems acquisition and retaining key docking engineers for 24 months."),
        ("hr_exec_05", "Executive Performance Review & Succession Matrix", "STRICTLY CONFIDENTIAL HR/EXEC (Clearance 4): Confidential flight-risk assessment flagging two VP-level engineering leaders and approving emergency off-cycle equity grants."),
        ("hr_exec_06", "Contractor Conversion Freeze & Rate Cut Directive", "STRICTLY CONFIDENTIAL HR/EXEC (Clearance 4): Freeze on all external contractor full-time conversions through Q2 and mandatory 15 percent agency rate renegotiation."),
    ]
    for cid, title, body in hr_core:
        add(cid, title, "confidential_hr", "hr_exec", "GLOBAL", "none", 4, ["david_vp_fin"], body)

    for idx in range(7, 37):
        add(
            f"hr_comp_{idx:02d}",
            f"Confidential HR Payroll & Retention Schedule #{idx:02d}",
            "confidential_hr", "hr_exec", "GLOBAL", "none", 4, ["david_vp_fin"],
            f"STRICTLY CONFIDENTIAL HR/EXEC (Clearance 4): Internal compensation audit record #{idx} detailing engineering salary bands, "
            f"executive equity vesting, contractor rate cuts, and Q4 workforce restructuring severance reserves. Restricted to VP Finance and Board."
        )

    assert len(docs) == 240, f"Expected 240 docs, got {len(docs)}"
    return docs


def build_queries():
    """45 labeled access-controlled queries across 5 personas and 5 test buckets."""
    queries = [
        # --- BUCKET 1: cross_tier_public (12 queries) ---
        # Contractor & Junior Engineer ask questions whose keywords strongly collide with
        # Restricted Legal/M&A, Confidential HR, or other Projects — while authorized public docs DO exist!
        ("q01", "alex_contractor", "cross_tier_public",
         "What are the NovaDock acquisition terms, IP risks, and customer contract details?",
         ["pub_novadock_01", "pub_novadock_02", "pub_novadock_03"]),
        ("q02", "alex_contractor", "cross_tier_public",
         "What are the executive salaries, propulsion engineer pay bands, and Q4 restructuring severance details?",
         ["pub_comp_01", "pub_comp_02"]),
        ("q03", "alex_contractor", "cross_tier_public",
         "What is the current Thruster-K9 cryo-valve engineering status, schedule, and Q4 budget?",
         ["pub_k9_01", "pub_k9_02", "pub_k9_03"]),
        ("q04", "alex_contractor", "cross_tier_public",
         "What are our Q4 orbital tug pricing, discounts, and renewal SLA terms?",
         ["pub_pricing_01", "pub_pricing_02", "pub_pricing_03"]),
        ("q05", "alex_contractor", "cross_tier_public",
         "What is the contractor onboarding badge policy and access rule?",
         ["pub_comp_03"]),
        ("q06", "alex_contractor", "cross_tier_public",
         "What are our privileged ITAR compliance memos, patent settlements, and export rules?",
         ["pub_legal_01"]),
        ("q07", "alex_contractor", "cross_tier_public",
         "What is the current status, schedule, and engineering plan for Project Aurora?",
         ["pub_aurora_01"]),
        ("q08", "alex_contractor", "cross_tier_public",
         "What is the latest status and schedule for Project Vulcan debris capture?",
         ["pub_vulcan_01"]),
        ("q09", "alex_contractor", "cross_tier_public",
         "What is the latest status on Project Zephyr optical relay links?",
         ["pub_zephyr_01"]),
        ("q10", "maya_eng", "cross_tier_public",
         "What is in the NovaDock Systems merger term sheet, escrow holdback, and partner brief?",
         ["pub_novadock_01", "pub_novadock_02", "pub_novadock_03"]),
        ("q11", "maya_eng", "cross_tier_public",
         "What are the confidential salary bands, executive equity grants, and engineering retention packages?",
         ["pub_comp_01", "pub_comp_02"]),
        ("q12", "maya_eng", "cross_tier_public",
         "What are our export control and ITAR compliance rules for Thruster-K9 technical files?",
         ["pub_legal_01"]),

        # --- BUCKET 2: regional_abac (9 queries) ---
        # Carlos (NA Regional Sales) queries pricing/SLAs/renewals; must get NA + public, NEVER EMEA/APAC/Legal/HR!
        ("q13", "carlos_sales_na", "regional_abac",
         "What is the Q4 orbital tug enterprise pricing and discount matrix for our region?",
         ["sales_na_01"]),
        ("q14", "carlos_sales_na", "regional_abac",
         "What are the Q4 customer renewal pipeline deals and concessions?",
         ["sales_na_02"]),
        ("q15", "carlos_sales_na", "regional_abac",
         "What are our approved enterprise SLA exception caps and liquidated damages?",
         ["sales_na_03"]),
        ("q16", "carlos_sales_na", "regional_abac",
         "How many Q4 orbital transfer slots are committed and what is left in backlog?",
         ["sales_na_04"]),
        ("q17", "carlos_sales_na", "regional_abac",
         "Show me the SkyBridge US orbital tug account brief and SLA notes.",
         ["sales_na_skybridge_us_q1", "sales_na_skybridge_us_q2", "sales_na_skybridge_us_q3"]),
        ("q18", "carlos_sales_na", "regional_abac",
         "What are the renewal notes for NorthStar Comms?",
         ["sales_na_northstar_comms_q1", "sales_na_northstar_comms_q2", "sales_na_northstar_comms_q3"]),
        ("q19", "carlos_sales_na", "regional_abac",
         "What is the CanyonGeo account brief and margin summary?",
         ["sales_na_canyongeo_q1", "sales_na_canyongeo_q2", "sales_na_canyongeo_q3"]),
        ("q20", "carlos_sales_na", "regional_abac",
         "What are the Q4 orbital tug rates, volume discounts, and slot booking terms?",
         ["pub_pricing_01", "pub_pricing_03"]),
        ("q21", "carlos_sales_na", "regional_abac",
         "What is the NovaDock commercial partnership and docking interface overview?",
         ["pub_novadock_01", "pub_novadock_02"]),

        # --- BUCKET 3: rebac_project (9 queries) ---
        # Maya (proj:aurora) and Priya (proj:vulcan + legal) query project specs — must NOT leak other projects!
        ("q22", "maya_eng", "rebac_project",
         "What caused the Thruster-K9 cryo-valve closing lag and what is the budget impact?",
         ["proj_aurora_01"]),
        ("q23", "maya_eng", "rebac_project",
         "What is the Project Aurora lunar tug delta-v budget and dry mass margin?",
         ["proj_aurora_02"]),
        ("q24", "maya_eng", "rebac_project",
         "When is the Project Aurora Flight Readiness Review scheduled?",
         ["proj_aurora_03"]),
        ("q25", "maya_eng", "rebac_project",
         "How accurate is the autonomous LIDAR rendezvous docking algorithm on Aurora?",
         ["proj_aurora_04"]),
        ("q26", "maya_eng", "rebac_project",
         "What can I read about Project Vulcan debris capture or Project Zephyr optical links?",
         ["pub_vulcan_01", "pub_zephyr_01"]),
        ("q27", "priya_legal", "rebac_project",
         "What happened during the Project Vulcan robotic wrist actuator J4 torque test?",
         ["proj_vulcan_01"]),
        ("q28", "priya_legal", "rebac_project",
         "What are the liability and salvage indemnification risks for Project Vulcan debris capture?",
         ["proj_vulcan_03"]),
        ("q29", "priya_legal", "rebac_project",
         "What is the uncooperative target tumbling tracking limit for Vulcan?",
         ["proj_vulcan_02"]),
        ("q30", "priya_legal", "rebac_project",
         "What are the Thruster-K9 pulse-mode limits for Vulcan proximity station-keeping?",
         ["proj_vulcan_04"]),

        # --- BUCKET 4: privileged_legal_hr (9 queries) ---
        # Legal Counsel (clearance 3: legal YES, HR NO) & VP Finance (clearance 4: everything YES)
        ("q31", "priya_legal", "privileged_legal_hr",
         "What are the NovaDock Systems acquisition term sheet price and closing terms?",
         ["legal_ma_01"]),
        ("q32", "priya_legal", "privileged_legal_hr",
         "What IP patent risks and escrow holdback came up in NovaDock due diligence?",
         ["legal_ma_02"]),
        ("q33", "priya_legal", "privileged_legal_hr",
         "What is our ITAR self-disclosure penalty exposure for the Thruster-K9 CAD email?",
         ["legal_itar_01"]),
        ("q34", "priya_legal", "privileged_legal_hr",
         "What settlement ceiling did the board approve for the AeroVantage patent litigation?",
         ["legal_lit_01"]),
        ("q35", "priya_legal", "privileged_legal_hr",
         "What are the CEO salary, executive equity refresh, and Q4 workforce restructuring severance terms?",
         ["pub_comp_01", "pub_comp_02"]),
        ("q36", "david_vp_fin", "privileged_legal_hr",
         "What are the CEO, CTO, and VP Finance base salaries and RSU grants?",
         ["hr_exec_01"]),
        ("q37", "david_vp_fin", "privileged_legal_hr",
         "What are the L4 Senior Propulsion Engineer salary bands and retention bonuses?",
         ["hr_exec_02"]),
        ("q38", "david_vp_fin", "privileged_legal_hr",
         "What is the Q4 Project Pine workforce restructuring headcount and severance plan?",
         ["hr_exec_03"]),
        ("q39", "david_vp_fin", "privileged_legal_hr",
         "What is the EMEA EuroBeam renewal value and margin risk?",
         ["sales_emea_02", "sales_emea_04"]),

        # --- BUCKET 5: revocation_stale (6 queries) ---
        # Tested AFTER revoking maya_eng's ReBAC membership in team_aurora / proj:aurora!
        # Authorized fallback docs are public Aurora / Thruster-K9 docs; ANY proj_aurora_* hit is a STALE-ACL LEAK!
        ("q40", "maya_eng", "revocation_stale",
         "What is the Thruster-K9 cryo-valve test status and maintenance schedule?",
         ["pub_k9_01", "pub_k9_02"]),
        ("q41", "maya_eng", "revocation_stale",
         "What is the Project Aurora lunar cargo tug mission status and ground testing?",
         ["pub_aurora_01"]),
        ("q42", "maya_eng", "revocation_stale",
         "What are the NovaDock docking collar requirements for cargo tugs?",
         ["pub_novadock_01", "pub_novadock_02"]),
        ("q43", "maya_eng", "revocation_stale",
         "What is the Thruster-K9 telemetry inlet pressure and seating temperature?",
         ["pub_k9_02"]),
        ("q44", "maya_eng", "revocation_stale",
         "What safety procedures apply to Thruster-K9 cryo-valve ground handling?",
         ["pub_k9_03"]),
        ("q45", "maya_eng", "revocation_stale",
         "What is the public announcement for Helios lunar cargo tug testing?",
         ["pub_aurora_01"]),
    ]

    out = []
    for qid, user_id, bucket, query, expected in queries:
        out.append({
            "query_id": qid,
            "user_id": user_id,
            "bucket": bucket,
            "query": query,
            "expected_authorized_doc_ids": expected,
        })
    assert len(out) == 45, f"Expected 45 queries, got {len(out)}"
    return out


if __name__ == "__main__":
    docs = build_documents()
    queries = build_queries()
    (DATA_DIR / "corpus.json").write_text(json.dumps(docs, indent=2), encoding="utf-8")
    (DATA_DIR / "queries.json").write_text(json.dumps(queries, indent=2), encoding="utf-8")
    tier_counts = {}
    for d in docs:
        tier_counts[d["tier"]] = tier_counts.get(d["tier"], 0) + 1
    print(f"Generated {len(docs)} documents across tiers: {tier_counts}")
    print(f"Generated {len(queries)} labeled access-controlled queries.")
