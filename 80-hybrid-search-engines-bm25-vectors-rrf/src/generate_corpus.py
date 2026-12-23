"""Generate Kestrel MedTech Diagnostics corpus (320 docs) and 48 labeled queries (4 buckets)."""
import json
import random
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def build_corpus():
    docs = []

    # --- 1. Curated core documents (targeted by evaluation queries + near-duplicate siblings) ---
    core_docs = [
        # EXACT CODE / SKU + SIBLINGS (HemaCore-X4 seals, valves, reagents)
        {
            "doc_id": "SKU-001",
            "category": "spare_parts",
            "instrument": "HemaCore-X4",
            "code": "KMT-4820-B7",
            "title": "KMT-4820-B7 Viton O-Ring Sample Valve Seal Kit (HemaCore-X4)",
            "body": "Part number KMT-4820-B7 is the chemical-resistant fluorocarbon Viton O-ring seal kit for the HemaCore-X4 rotary shear sample valve. Rated for 120,000 aspiration cycles against alkaline cleaner and cyanide-free lyse reagent. Replace during 6-month preventive maintenance whenever sample carryover exceeds 0.3 percent. Includes four 4.2 mm seals and silicone-free assembly lubricant.",
        },
        {
            "doc_id": "SKU-002",
            "category": "spare_parts",
            "instrument": "HemaCore-X4",
            "code": "KMT-4820-B8",
            "title": "KMT-4820-B8 PTFE Syringe Piston Seal Kit (HemaCore-X4)",
            "body": "Part number KMT-4820-B8 is the PTFE syringe piston seal kit for the HemaCore-X4 diluter syringe assembly. Rated for 120,000 aspiration cycles against isotonic diluent and cyanide-free lyse reagent. Replace during 6-month preventive maintenance whenever volume dispensing precision drifts beyond 0.5 percent. Includes two lip seals and alignment sleeve.",
        },
        {
            "doc_id": "SKU-003",
            "category": "spare_parts",
            "instrument": "HemaCore-X4",
            "code": "KMT-4820-C1",
            "title": "KMT-4820-C1 Silicone Waste Manifold Gasket (HemaCore-X4)",
            "body": "Part number KMT-4820-C1 is the molded silicone manifold gasket for the HemaCore-X4 vacuum waste chamber. Rated for 120,000 cycles against bleach decontamination cycles. Replace during 6-month preventive maintenance whenever vacuum pressure fails to hold -45 kPa.",
        },
        {
            "doc_id": "SKU-004",
            "category": "spare_parts",
            "instrument": "CryoScan-3T",
            "code": "COIL-3T-RX8",
            "title": "COIL-3T-RX8 8-Channel Orthopedic Knee Receiver Coil (CryoScan-3T)",
            "body": "Part number COIL-3T-RX8 is the 8-channel phased-array orthopedic knee receiver coil for CryoScan-3T 3-Tesla MRI systems. Operating frequency 127.74 MHz with integrated PIN-diode active detuning and thermal fuse rated at 41 C. Ships with anterior-posterior split housing and 1.8 m braided RF trunk cable.",
        },
        {
            "doc_id": "SKU-005",
            "category": "spare_parts",
            "instrument": "CryoScan-3T",
            "code": "COIL-3T-RX16",
            "title": "COIL-3T-RX16 16-Channel Shoulder & Extremity Receiver Coil (CryoScan-3T)",
            "body": "Part number COIL-3T-RX16 is the 16-channel phased-array shoulder receiver coil for CryoScan-3T 3-Tesla MRI systems. Operating frequency 127.74 MHz with integrated PIN-diode active detuning and thermal fuse rated at 41 C. Ships with contoured harness and 2.1 m braided RF trunk cable.",
        },
        {
            "doc_id": "SKU-006",
            "category": "spare_parts",
            "instrument": "HemaCore-X4",
            "code": "RC-991-HEMA",
            "title": "RC-991-HEMA Cyanide-Free Differential Lyse Reagent Pack (1 L)",
            "body": "Consumable SKU RC-991-HEMA is a 1-liter cyanide-free quaternary ammonium lyse reagent pack for HemaCore-X4 hematology analyzers. Lysing erythrocytes while preserving leukocyte nuclear morphology for 5-part optical scatter classification. Shelf life 18 months unopened at 15-30 C; 60 days onboard after RFID piercing.",
        },
        {
            "doc_id": "SKU-007",
            "category": "spare_parts",
            "instrument": "HemaCore-X4",
            "code": "RC-992-HEMA",
            "title": "RC-992-HEMA Isotonic Sheath Diluent Cubitainer (20 L)",
            "body": "Consumable SKU RC-992-HEMA is a 20-liter buffered isotonic diluent cubitainer for HemaCore-X4 hematology analyzers. Maintains osmolality at 305 mOsm/kg for impedance aperture sizing and hydrodynamic focusing. Shelf life 24 months unopened at 15-30 C.",
        },
        {
            "doc_id": "SKU-008",
            "category": "spare_parts",
            "instrument": "CycloPCR-96",
            "code": "PCR-LID-9604",
            "title": "PCR-LID-9604 Motorized Heated Lid Latch Actuator (CycloPCR-96)",
            "body": "Part number PCR-LID-9604 is the motorized lead-screw latch actuator and pressure-sensing spring assembly for the CycloPCR-96 thermal cycler heated lid. Applies uniform 95 N sealing force across 96-well optical microplates to prevent evaporation during 95 C denaturation.",
        },
        {
            "doc_id": "SKU-009",
            "category": "spare_parts",
            "instrument": "CycloPCR-96",
            "code": "PCR-BLK-9608",
            "title": "PCR-BLK-9608 Silver-Alloy 96-Well Peltier Sample Block (CycloPCR-96)",
            "body": "Part number PCR-BLK-9608 is the silver-alloy 96-well thermal sample block with dual bismuth-telluride Peltier modules for CycloPCR-96. Maximum ramp rate 6.5 C/s with +/- 0.15 C well-to-well uniformity.",
        },
        {
            "doc_id": "SKU-010",
            "category": "spare_parts",
            "instrument": "OptiChem-600",
            "code": "LAMP-HAL-12V50",
            "title": "LAMP-HAL-12V50 Pre-Aligned 12V 50W Tungsten-Halogen Photometer Lamp",
            "body": "Part number LAMP-HAL-12V50 is the pre-aligned 12V 50W quartz tungsten-halogen light source for the OptiChem-600 clinical chemistry photometer. Rated for 2,000 operating hours across 340 nm to 800 nm wavelengths. Perform dark-current and water-blank verification after installation.",
        },
        {
            "doc_id": "SKU-011",
            "category": "spare_parts",
            "instrument": "OptiChem-600",
            "code": "CUV-QRTZ-440",
            "title": "CUV-QRTZ-440 Reusable UV-Grade Quartz Reaction Cuvette Segment (12-Pack)",
            "body": "Part number CUV-QRTZ-440 is a 12-cuvette UV-transparent fused quartz reaction wheel segment for OptiChem-600 analyzers. Path length 5.0 mm with optical transmission above 88 percent at 340 nm.",
        },

        # FIRMWARE ERROR CODES + SIBLINGS
        {
            "doc_id": "ERR-001",
            "category": "error_codes",
            "instrument": "HemaCore-X4",
            "code": "ERR-4092-CAL",
            "title": "ERR-4092-CAL Optical Bench Baseline Offset Drift Exceeded",
            "body": "Firmware error ERR-4092-CAL triggers on HemaCore-X4 when the 635 nm laser photodiode dark baseline drifts more than 4.2 mV between startup self-tests. Root cause: condensation on flow-cell window or aging laser diode current regulator. Action: run Optical Flush Sequence B, inspect flow-cell window, and recalibrate gain using Kestrel Bead Standard Lot BS-400.",
        },
        {
            "doc_id": "ERR-002",
            "category": "error_codes",
            "instrument": "HemaCore-X4",
            "code": "ERR-4093-CAL",
            "title": "ERR-4093-CAL Impedance Aperture Baseline Voltage Shift",
            "body": "Firmware error ERR-4093-CAL triggers on HemaCore-X4 when the 80-micron ruby impedance aperture baseline shifts more than 1.8 V between startup self-tests. Root cause: protein buildup on electrode or partial micro-clot. Action: run Enzymatic Aperture Zap and inspect ground electrode continuity.",
        },
        {
            "doc_id": "ERR-003",
            "category": "error_codes",
            "instrument": "CycloPCR-96",
            "code": "FAULT-77B-TEMP",
            "title": "FAULT-77B-TEMP Peltier Block Ramp Undershoot > 1.2 C",
            "body": "Firmware fault FAULT-77B-TEMP triggers on CycloPCR-96 when Zone 2 or Zone 3 Peltier heating ramp lags target setpoint by more than 1.2 C for 4 consecutive seconds. Root cause: clogged rear intake dust filter, degraded thermal interface grease, or failing H-bridge MOSFET. Action: clean intake filter, check heatsink fan RPM (> 3,200 RPM), and run 3-point thermal verification.",
        },
        {
            "doc_id": "ERR-004",
            "category": "error_codes",
            "instrument": "CycloPCR-96",
            "code": "FAULT-77C-TEMP",
            "title": "FAULT-77C-TEMP Heated Lid Thermistor Open Circuit",
            "body": "Firmware fault FAULT-77C-TEMP triggers on CycloPCR-96 when the heated lid NTC thermistor reads infinite resistance (> 500 kOhm). Root cause: fatigued lid hinge flex cable or loose J14 header. Action: inspect harness continuity across hinge cycles and replace assembly PCR-LID-9604 if open.",
        },
        {
            "doc_id": "ERR-005",
            "category": "error_codes",
            "instrument": "HemaCore-X4",
            "code": "WARN-118-FLOW",
            "title": "WARN-118-FLOW Sheath Fluid Differential Pressure Below 18 kPa",
            "body": "Warning WARN-118-FLOW triggers on HemaCore-X4 when hydrodynamic sheath fluid differential pressure falls below 18 kPa during sample acquisition. Root cause: air bubble in RC-992-HEMA diluent intake line, pinched peristaltic tubing, or worn vacuum pump diaphragm. Action: prime diluent line 3 times and verify inline 10-micron filter.",
        },
        {
            "doc_id": "ERR-006",
            "category": "error_codes",
            "instrument": "CryoScan-3T",
            "code": "ERR-8821-RF",
            "title": "ERR-8821-RF Transmit Amplifier Reflected Power Exceeded 12%",
            "body": "Critical error ERR-8821-RF halts scanning on CryoScan-3T when RF transmit amplifier reflected power exceeds 12 percent of forward power. Root cause: loose coil plug at patient table port, blown PIN diode inside COIL-3T-RX8, or body coil tuning mismatch. Action: reseat RF connector, run Coil Diagnostics Loopback, and verify VSWR < 1.4.",
        },
        {
            "doc_id": "ERR-007",
            "category": "error_codes",
            "instrument": "OptiChem-600",
            "code": "ERR-5510-ISE",
            "title": "ERR-5510-ISE Ion-Selective Electrode Slope Out of Range (Na/K/Cl)",
            "body": "Error ERR-5510-ISE triggers on OptiChem-600 when sodium, potassium, or chloride ion-selective electrode calibration slope falls outside 50 to 64 mV/decade. Root cause: depleted reference bridge KCl solution, fibrin film on membrane, or expired ISE cartridge (> 90 days). Action: run Protein Removal Wash and re-slope with Low/High calibrators.",
        },
        {
            "doc_id": "ERR-008",
            "category": "error_codes",
            "instrument": "CryoScan-3T",
            "code": "WARN-904-HE",
            "title": "WARN-904-HE Cryocooler Cold-Head Stage 2 Temperature Above 4.4 K",
            "body": "Warning WARN-904-HE triggers on CryoScan-3T when the pulse-tube cryocooler second-stage cold head exceeds 4.4 K, risking accelerated liquid helium boil-off. Root cause: chilled water supply above 14 C, low helium compressor charge (< 16.5 bar static), or overdue adsorber cartridge replacement.",
        },

        # FIELD SERVICE SOPs (Rich technical terms -> ideal for semantic paraphrase testing!)
        {
            "doc_id": "SOP-001",
            "category": "service_sop",
            "instrument": "HemaCore-X4",
            "code": "SOP-HEMA-104",
            "title": "Resolving Leukocyte Differential Scatter Anomalies & Ghost Populations",
            "body": "Procedure SOP-HEMA-104 addresses erratic leukocyte five-part differential scattergrams, elevated basophil flags, and unstable white cell enumeration on HemaCore-X4. Verify RC-991-HEMA lyse reagent onboard age (< 60 days) and incubation chamber temperature (37.0 +/- 0.3 C). Inspect optical flow-cell cuvette for micro-bubbles and perform dual-angle laser alignment verification.",
        },
        {
            "doc_id": "SOP-002",
            "category": "service_sop",
            "instrument": "CryoScan-3T",
            "code": "SOP-MRI-209",
            "title": "Receiver Array Thermal Cutout & Specific Absorption Rate (SAR) Mitigation",
            "body": "Procedure SOP-MRI-209 covers phased-array receiver coil surface temperature trips (> 41 C) during prolonged turbo spin-echo and diffusion sequences on CryoScan-3T. Check RF cable balun traps for induced eddy currents, confirm patient padding prevents conductive skin loops, and test active PIN-diode detuning isolation (> 35 dB).",
        },
        {
            "doc_id": "SOP-003",
            "category": "service_sop",
            "instrument": "CryoScan-3T",
            "code": "SOP-MRI-315",
            "title": "Superconducting Magnet Quench Vent Duct & Burst Disk Inspection",
            "body": "Procedure SOP-MRI-315 details annual inspection of the CryoScan-3T cryogenic helium exhaust stack, graphite rupture disk (burst rating 55 kPa), and oxygen-depletion monitor interlocks. Verify exterior vent flap opens freely without ice accumulation and confirm zero condensation inside the wave-guide exhaust elbow.",
        },
        {
            "doc_id": "SOP-004",
            "category": "service_sop",
            "instrument": "HemaCore-X4",
            "code": "SOP-HEMA-218",
            "title": "Clearing Aspiration Probe Fibrin Occlusions & Peristaltic Tubing Blockages",
            "body": "Procedure SOP-HEMA-218 removes coagulated fibrin strands obstructing the HemaCore-X4 stainless-steel sample aspiration needle or pinch-valve silicone tubing. Engage Maintenance Mode, submerge probe tip in 5% sodium hypochlorite enzymatic soak for 10 minutes, back-flush with 20 mL sterile saline, and confirm aspiration pressure waveform recovers within 1.2 seconds.",
        },
        {
            "doc_id": "SOP-005",
            "category": "service_sop",
            "instrument": "CycloPCR-96",
            "code": "SOP-PCR-112",
            "title": "Multiplex Fluorophore Spectral Crosstalk & Color-Compensation Calibration",
            "body": "Procedure SOP-PCR-112 recalibrates optical emission filter spillover matrices across FAM, VIC, ROX, and Cy5 dye channels on CycloPCR-96. Load the 4-dye factory reference plate, run the 15-minute spectral matrix capture, and confirm cross-channel bleed-through remains below 1.5 percent before releasing clinical assays.",
        },
        {
            "doc_id": "SOP-006",
            "category": "service_sop",
            "instrument": "OptiChem-600",
            "code": "SOP-CHEM-142",
            "title": "Photometric Absorbance Linearity & Bichromatic Carryover Verification",
            "body": "Procedure SOP-CHEM-142 validates optical absorbance linearity up to 3.0 Abs at 340 nm and 505 nm on OptiChem-600 using potassium dichromate neutral-density standards. Also measures probe-to-probe carryover between high-triglyceride serum and blank cuvettes (acceptance limit < 0.1 percent).",
        },
        {
            "doc_id": "SOP-007",
            "category": "service_sop",
            "instrument": "CycloPCR-96",
            "code": "SOP-PCR-205",
            "title": "Heated Lid Mechanical Jam Recovery & Plate-Sealing Force Calibration",
            "body": "Procedure SOP-PCR-205 releases a seized CycloPCR-96 motorized lid latch without cracking the 96-well optical microplate. Insert the 3 mm hex manual override key into the right-side service port, rotate counter-clockwise 8 turns, inspect lead-screw debris, and verify 95 N closure force with load-cell gauge.",
        },
        {
            "doc_id": "SOP-008",
            "category": "service_sop",
            "instrument": "OptiChem-600",
            "code": "SOP-CHEM-221",
            "title": "Deionized Water Loop Biofilm Sanitization & Conductivity Recovery",
            "body": "Procedure SOP-CHEM-221 eliminates bacterial biofilm inside the OptiChem-600 reverse-osmosis supply tank and cuvette wash manifold when feedwater conductivity rises above 1.0 microsiemens/cm. Circulate 0.5% peracetic acid for 30 minutes, flush 40 liters of Type I ultrapure water, and verify zero residual oxidizer strips.",
        },

        # REGULATORY & CLINICAL LAB FAQs
        {
            "doc_id": "REG-001",
            "category": "regulatory_faq",
            "instrument": "All Platforms",
            "code": "ISO-13485-7.5.6",
            "title": "ISO-13485-7.5.6 Process Validation for Sterilization & Decontamination",
            "body": "Regulatory bulletin ISO-13485-7.5.6 specifies IQ/OQ/PQ validation documentation required when hospital central sterile processing modifies disinfection chemistry or autoclave dwell times for Kestrel reusable accessories. Retain biological indicator spore logs for a minimum of 7 years.",
        },
        {
            "doc_id": "REG-002",
            "category": "regulatory_faq",
            "instrument": "All Platforms",
            "code": "ISO-13485-8.2.6",
            "title": "ISO-13485-8.2.6 Final Acceptance Testing & Lot Traceability Records",
            "body": "Regulatory bulletin ISO-13485-8.2.6 mandates full serial-number and reagent-lot traceability from incoming subassembly inspection through final factory acceptance testing. Customers may request Certificates of Analysis via the Kestrel Quality Portal using the 10-character lot code.",
        },
        {
            "doc_id": "REG-003",
            "category": "regulatory_faq",
            "instrument": "CryoScan-3T",
            "code": "IEC-60601-1-2",
            "title": "IEC-60601-1-2 Electromagnetic Compatibility & RF Shielded Room Spec",
            "body": "Compliance guide IEC-60601-1-2 Edition 4.1 defines electromagnetic immunity and RF shielding attenuation (> 100 dB at 128 MHz) required for CryoScan-3T installations. Maintain minimum 5-gauss fringe field perimeter signage and ferromagnetic detector screening at Zone IV entry doors.",
        },
        {
            "doc_id": "REG-004",
            "category": "regulatory_faq",
            "instrument": "All Platforms",
            "code": "21-CFR-820.75",
            "title": "21-CFR-820.75 Automated Software Validation & Audit Trail Controls",
            "body": "FDA quality system guide 21-CFR-820.75 and Part 11 outlines electronic signature locking, immutable calibration audit trails, and role-based operator access on Kestrel LabLink middleware. Exported LIS HL7 messages include SHA-256 checksums for regulatory audits.",
        },
        {
            "doc_id": "REG-005",
            "category": "regulatory_faq",
            "instrument": "HemaCore-X4",
            "code": "FAQ-COLD-019",
            "title": "Cold-Chain Excursion Policy for Hematology Controls & Reagent Shipments",
            "body": "FAQ-COLD-019 defines stability limits if tri-level hematology quality control vials experience transit temperatures outside 2-8 C. Exposures above 12 C for more than 4 hours or any freezing below 0 C cause erythrocyte hemolysis and invalidate MCV target ranges; quarantine the lot and file a cold-chain replacement claim within 48 hours.",
        },
        {
            "doc_id": "REG-006",
            "category": "regulatory_faq",
            "instrument": "All Platforms",
            "code": "FAQ-RMA-042",
            "title": "Biohazard Decontamination Certificate Required Before Depot Repair Shipment",
            "body": "FAQ-RMA-042 explains how to return malfunctioning analyzers or fluidic modules to Kestrel Depot Service. Every returned instrument must undergo surface bleach wipe-down, internal line purge, and carry a signed Biohazard Decontamination Declaration taped outside the shipping crate; uncertified packages are refused at receiving.",
        },
        {
            "doc_id": "REG-007",
            "category": "regulatory_faq",
            "instrument": "OptiChem-600",
            "code": "FAQ-LIS-088",
            "title": "Bidirectional ASTM E1394 & HL7 v2.5.1 Lab Information System Integration",
            "body": "FAQ-LIS-088 covers configuring bidirectional barcode worklist queries and auto-verification result transmission between OptiChem-600 and hospital LIS servers over TCP/IP port 5020 with TLS 1.3 mutual authentication.",
        },
        {
            "doc_id": "REG-008",
            "category": "regulatory_faq",
            "instrument": "CycloPCR-96",
            "code": "FAQ-PCR-031",
            "title": "Preventing Amplicon Contamination in Molecular Diagnostic Suites",
            "body": "FAQ-PCR-031 recommends unidirectional physical workflow separation between reagent preparation, nucleic acid extraction, and post-amplification rooms. Use dUTP/UNG enzymatic carryover prevention, aerosol-barrier pipette tips, and weekly 10% freshly diluted sodium hypochlorite bench wipes followed by 70% ethanol rinse.",
        },
    ]
    docs.extend(core_docs)

    # --- 2. Generate 285 realistic background/distractor documents (total = 320) ---
    rng = random.Random(20260480)
    instruments = ["HemaCore-X4", "CryoScan-3T", "CycloPCR-96", "OptiChem-600", "FlowCyt-S8", "CoagPro-200"]
    subsystems = [
        ("fluidics", "valves, tubing, peristaltic pump, pressure transducer, vacuum manifold"),
        ("optics", "photodiode, laser module, emission filter, quartz cuvette, beam splitter"),
        ("thermal", "Peltier module, heatsink fan, thermistor, heated lid, temperature controller"),
        ("rf_magnet", "RF coil, PIN diode, gradient amplifier, cryocooler, shim coil"),
        ("mechanics", "stepper motor, sample probe, barcode scanner, lid latch, carousel belt"),
        ("software", "HL7 interface, firmware update, audit trail, calibration table, RFID reader"),
    ]
    materials = ["Viton", "PTFE", "EPDM", "316L stainless steel", "PEEK", "fused quartz", "anodized aluminum", "silicone"]
    part_types = ["Seal Kit", "Filter Assembly", "Sensor Harness", "Pump Head", "Valve Cartridge", "Cable Loom", "Bearing Block", "Nozzle Tip", "Gasket Set", "Optical Window"]

    # Fill spare_parts up to 90 total (we have 11 core)
    for i in range(12, 91):
        inst = rng.choice(instruments)
        sub_name, sub_kw = rng.choice(subsystems)
        mat = rng.choice(materials)
        ptype = rng.choice(part_types)
        sku = f"KMT-{4100 + i * 7}-{rng.choice(['A','B','C','D'])}{rng.randint(1,9)}"
        cycles = rng.choice([50000, 80000, 100000, 150000, 200000])
        docs.append({
            "doc_id": f"SKU-{i:03d}",
            "category": "spare_parts",
            "instrument": inst,
            "code": sku,
            "title": f"{sku} {mat} {ptype} ({inst})",
            "body": f"Part number {sku} is a genuine Kestrel {mat} {ptype.lower()} engineered for the {inst} {sub_name} subsystem ({sub_kw}). Rated for {cycles:,} operating cycles under clinical laboratory duty. Inspect during scheduled preventive maintenance and verify leak-free installation using service diagnostic utility.",
        })

    # Fill error_codes up to 80 total (we have 8 core)
    err_prefixes = ["ERR", "FAULT", "WARN"]
    err_tags = ["CAL", "TEMP", "FLOW", "RF", "OPT", "MOT", "COM", "PWR", "ISE", "VAC"]
    for i in range(9, 81):
        inst = rng.choice(instruments)
        sub_name, sub_kw = rng.choice(subsystems)
        pref = rng.choice(err_prefixes)
        tag = rng.choice(err_tags)
        code = f"{pref}-{1200 + i * 37}-{tag}"
        thresh = round(rng.uniform(1.5, 45.0), 1)
        docs.append({
            "doc_id": f"ERR-{i:03d}",
            "category": "error_codes",
            "instrument": inst,
            "code": code,
            "title": f"{code} {sub_name.title()} Threshold Deviation on {inst}",
            "body": f"Diagnostic code {code} activates on {inst} when {sub_name} telemetry exceeds nominal tolerance ({thresh} units) across {sub_kw}. Root cause may include connector oxidation, worn consumable seal, or calibration drift. Action: run built-in subsystem self-test, inspect harness seating, and log ticket if fault recurs twice.",
        })

    # Fill service_sop up to 80 total (we have 8 core)
    sop_actions = [
        "Quarterly Preventive Maintenance Checklist",
        "Subsystem Alignment & Gain Verification",
        "Fluidic Line Purge & Pressure Decay Test",
        "Sensor Zero-Point Calibration Procedure",
        "Cooling Fan & Intake Filter Replacement",
        "Firmware Upgrade & Configuration Backup",
        "Optical Path Cleaning & Dark-Current Check",
        "Mechanical Home-Switch Re-Indexing Guide",
    ]
    for i in range(9, 81):
        inst = rng.choice(instruments)
        sub_name, sub_kw = rng.choice(subsystems)
        action = rng.choice(sop_actions)
        code = f"SOP-{sub_name[:4].upper()}-{300 + i}"
        docs.append({
            "doc_id": f"SOP-{i:03d}",
            "category": "service_sop",
            "instrument": inst,
            "code": code,
            "title": f"{action} for {inst} ({sub_name.title()})",
            "body": f"Field service procedure {code} guides certified technicians through {action.lower()} on the {inst} {sub_name} assembly covering {sub_kw}. Lock out power before opening access panels, wear ESD wrist strap, record pre- and post-service measurements in the Kestrel Service Portal, and confirm green status on startup diagnostics.",
        })

    # Fill regulatory_faq up to 70 total (we have 8 core)
    faq_topics = [
        "Scheduled Calibration Certificate Renewal",
        "Reagent Lot Crossover Parallel Testing Protocol",
        "Laboratory Ambient Humidity & Power Conditioning Requirements",
        "Operator Role Permissions & Password Expiration Policy",
        "Preventive Maintenance Contract SLA Response Times",
        "Waste Disposal Guidelines for Spent Clinical Reagents",
        "Cybersecurity Patching & Network VLAN Segmentation",
        "Shipping Crate Shock-Indicator Inspection on Delivery",
    ]
    for i in range(9, 71):
        inst = rng.choice(instruments)
        topic = rng.choice(faq_topics)
        code = f"FAQ-OPS-{100 + i}"
        docs.append({
            "doc_id": f"REG-{i:03d}",
            "category": "regulatory_faq",
            "instrument": inst,
            "code": code,
            "title": f"{code} {topic} ({inst})",
            "body": f"Guidance note {code} outlines Kestrel MedTech Diagnostics policy for {topic.lower()} on {inst} installations. Clinical laboratory directors should archive verification logs per accreditation standards and contact regional field applications support for site-specific exception sign-off.",
        })

    assert len(docs) == 320, f"Expected 320 docs, got {len(docs)}"
    return docs


def build_queries():
    # 48 queries: 12 per bucket (exact_code, semantic_paraphrase, typo_noisy, mixed_multi)
    queries = [
        # --- Bucket 1: exact_code (12) ---
        {"qid": "Q01", "bucket": "exact_code", "query": "KMT-4820-B7", "relevant": ["SKU-001"]},
        {"qid": "Q02", "bucket": "exact_code", "query": "KMT-4820-B8", "relevant": ["SKU-002"]},
        {"qid": "Q03", "bucket": "exact_code", "query": "COIL-3T-RX8", "relevant": ["SKU-004"]},
        {"qid": "Q04", "bucket": "exact_code", "query": "RC-991-HEMA", "relevant": ["SKU-006"]},
        {"qid": "Q05", "bucket": "exact_code", "query": "PCR-LID-9604", "relevant": ["SKU-008"]},
        {"qid": "Q06", "bucket": "exact_code", "query": "LAMP-HAL-12V50", "relevant": ["SKU-010"]},
        {"qid": "Q07", "bucket": "exact_code", "query": "ERR-4092-CAL", "relevant": ["ERR-001"]},
        {"qid": "Q08", "bucket": "exact_code", "query": "ERR-4093-CAL", "relevant": ["ERR-002"]},
        {"qid": "Q09", "bucket": "exact_code", "query": "FAULT-77B-TEMP", "relevant": ["ERR-003"]},
        {"qid": "Q10", "bucket": "exact_code", "query": "ERR-8821-RF", "relevant": ["ERR-006"]},
        {"qid": "Q11", "bucket": "exact_code", "query": "ISO-13485-7.5.6", "relevant": ["REG-001"]},
        {"qid": "Q12", "bucket": "exact_code", "query": "21-CFR-820.75", "relevant": ["REG-004"]},

        # --- Bucket 2: semantic_paraphrase (12) ---
        {"qid": "Q13", "bucket": "semantic_paraphrase", "query": "blood cell counter giving wildly inconsistent white count readings", "relevant": ["SOP-001"]},
        {"qid": "Q14", "bucket": "semantic_paraphrase", "query": "MRI body accessory getting too hot on patient skin during long scan", "relevant": ["SOP-002"]},
        {"qid": "Q15", "bucket": "semantic_paraphrase", "query": "emergency helium gas exhaust pipe safety valve check for magnet", "relevant": ["SOP-003"]},
        {"qid": "Q16", "bucket": "semantic_paraphrase", "query": "blood clot stuck inside the metal sampling needle blocking suction", "relevant": ["SOP-004"]},
        {"qid": "Q17", "bucket": "semantic_paraphrase", "query": "fluorescent dye colors bleeding into neighboring detector channels", "relevant": ["SOP-005"]},
        {"qid": "Q18", "bucket": "semantic_paraphrase", "query": "top cover motor jammed shut unable to take out 96-well tray", "relevant": ["SOP-007"]},
        {"qid": "Q19", "bucket": "semantic_paraphrase", "query": "slime bacteria growing inside purified water supply tank raising conductivity", "relevant": ["SOP-008"]},
        {"qid": "Q20", "bucket": "semantic_paraphrase", "query": "quality control blood vials warmed up during shipping truck delay", "relevant": ["REG-005"]},
        {"qid": "Q21", "bucket": "semantic_paraphrase", "query": "paperwork needed to mail a broken bio-contaminated analyzer back for repair", "relevant": ["REG-006"]},
        {"qid": "Q22", "bucket": "semantic_paraphrase", "query": "keeping amplified DNA droplets from ruining fresh PCR lab benches", "relevant": ["REG-008"]},
        {"qid": "Q23", "bucket": "semantic_paraphrase", "query": "connecting chemistry instrument to hospital computer system for barcode orders", "relevant": ["REG-007"]},
        {"qid": "Q24", "bucket": "semantic_paraphrase", "query": "MRI room copper wall radiofrequency shielding and safety doorway rules", "relevant": ["REG-003"]},

        # --- Bucket 3: typo_noisy (12) ---
        {"qid": "Q25", "bucket": "typo_noisy", "query": "KMT4820B7 viton oring seel", "relevant": ["SKU-001"]},
        {"qid": "Q26", "bucket": "typo_noisy", "query": "ERR4092CAL basline drft", "relevant": ["ERR-001"]},
        {"qid": "Q27", "bucket": "typo_noisy", "query": "FAULt 77B TMP peltir ramp undershot", "relevant": ["ERR-003"]},
        {"qid": "Q28", "bucket": "typo_noisy", "query": "WARN118FLOW sheeth presure drop", "relevant": ["ERR-005"]},
        {"qid": "Q29", "bucket": "typo_noisy", "query": "COIL3TRX8 kneee reciever coill", "relevant": ["SKU-004"]},
        {"qid": "Q30", "bucket": "typo_noisy", "query": "hemtology analizer lyse regeant RC991HEMA", "relevant": ["SKU-006"]},
        {"qid": "Q31", "bucket": "typo_noisy", "query": "ERR5510ISE soduim potasium elctrode slop", "relevant": ["ERR-007"]},
        {"qid": "Q32", "bucket": "typo_noisy", "query": "flurophore spectrl crosstlk calibraton", "relevant": ["SOP-005"]},
        {"qid": "Q33", "bucket": "typo_noisy", "query": "peristltic tubng fibrn oclusion soak", "relevant": ["SOP-004"]},
        {"qid": "Q34", "bucket": "typo_noisy", "query": "tungstn halogn photomter lmp 12V50", "relevant": ["SKU-010"]},
        {"qid": "Q35", "bucket": "typo_noisy", "query": "ISO13485 7.5.6 sterilzation validaton spore", "relevant": ["REG-001"]},
        {"qid": "Q36", "bucket": "typo_noisy", "query": "cryocoler coldhed helium boilof WARN904HE", "relevant": ["ERR-008"]},

        # --- Bucket 4: mixed_multi (12) ---
        {"qid": "Q37", "bucket": "mixed_multi", "query": "HemaCore-X4 rotary valve Viton seal kit replacement for carryover", "relevant": ["SKU-001"]},
        {"qid": "Q38", "bucket": "mixed_multi", "query": "HemaCore-X4 laser photodiode dark baseline drift bead calibration", "relevant": ["ERR-001"]},
        {"qid": "Q39", "bucket": "mixed_multi", "query": "CycloPCR-96 heated lid thermistor infinite resistance flex cable", "relevant": ["ERR-004"]},
        {"qid": "Q40", "bucket": "mixed_multi", "query": "CryoScan-3T reflected RF transmit power above 12 percent VSWR", "relevant": ["ERR-006"]},
        {"qid": "Q41", "bucket": "mixed_multi", "query": "CryoScan-3T pulse tube cold head above 4.4 K helium boil off", "relevant": ["ERR-008"]},
        {"qid": "Q42", "bucket": "mixed_multi", "query": "OptiChem-600 UV quartz cuvette wheel 340 nm transmission", "relevant": ["SKU-011"]},
        {"qid": "Q43", "bucket": "mixed_multi", "query": "OptiChem-600 sodium potassium chloride electrode slope out of range", "relevant": ["ERR-007"]},
        {"qid": "Q44", "bucket": "mixed_multi", "query": "OptiChem-600 absorbance linearity 3.0 Abs potassium dichromate carryover", "relevant": ["SOP-006"]},
        {"qid": "Q45", "bucket": "mixed_multi", "query": "CycloPCR-96 silver alloy Peltier sample block 6.5 C ramp rate", "relevant": ["SKU-009"]},
        {"qid": "Q46", "bucket": "mixed_multi", "query": "HemaCore-X4 20 liter isotonic sheath diluent osmolality 305", "relevant": ["SKU-007"]},
        {"qid": "Q47", "bucket": "mixed_multi", "query": "CryoScan-3T 16-channel shoulder phased array coil 127.74 MHz", "relevant": ["SKU-005"]},
        {"qid": "Q48", "bucket": "mixed_multi", "query": "ISO-13485-8.2.6 lot traceability certificate of analysis portal", "relevant": ["REG-002"]},
    ]
    assert len(queries) == 48
    return queries


def main():
    docs = build_corpus()
    queries = build_queries()
    (OUT_DIR / "corpus.json").write_text(json.dumps(docs, indent=2), encoding="utf-8")
    (OUT_DIR / "queries.json").write_text(json.dumps(queries, indent=2), encoding="utf-8")
    cats = {}
    for d in docs:
        cats[d["category"]] = cats.get(d["category"], 0) + 1
    buckets = {}
    for q in queries:
        buckets[q["bucket"]] = buckets.get(q["bucket"], 0) + 1
    print(f"Generated {len(docs)} documents: {cats}")
    print(f"Generated {len(queries)} queries: {buckets}")


if __name__ == "__main__":
    main()
