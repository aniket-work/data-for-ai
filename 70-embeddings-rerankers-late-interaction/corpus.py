"""Vespera Precision Optics engineering corpus & evaluation benchmark.

80 technical documents with high density of exact part numbers, tolerances,
wavelengths, error codes, and revision constraints, plus 24 ground-truth queries.
"""
from dataclasses import dataclass, asdict
from typing import List, Dict

@dataclass
class Doc:
    doc_id: str
    title: str
    family: str
    part_code: str
    revision: str
    body: str

    def full_text(self) -> str:
        return f"{self.title} [{self.part_code} {self.revision}]\n{self.body}"

@dataclass
class Query:
    query_id: str
    category: str
    text: str
    relevant_id: str


def build_corpus() -> List[Doc]:
    docs: List[Doc] = []

    # Family 1: VX-4420 Laser Interferometers (variants A, B, C, D, E, F, G, H, J, K)
    vx_specs = [
        ("VX-4420-A", "Rev 3.1", "532 nm", "0.45 um", "12.0 m", "ERR-OPT-401", "air-bearing", "ambient 20 C cleanroom"),
        ("VX-4420-B", "Rev 4.2", "532 nm", "0.80 um", "18.5 m", "ERR-OPT-409", "granite rail", "standard metrology bay"),
        ("VX-4420-C", "Rev 4.4", "633 nm", "0.25 um", "22.0 m", "ERR-OPT-412", "ceramic rail", "ISO-5 wafer inspection"),
        ("VX-4420-D", "Rev 4.8", "633 nm", "0.08 um", "30.0 m", "ERR-OPT-490", "invar vacuum", "ultra-low thermal drift"),
        ("VX-4420-E", "Rev 5.0", "1064 nm", "0.15 um", "40.0 m", "ERR-OPT-502", "carbon truss", "long-range aerospace bay"),
        ("VX-4420-F", "Rev 5.1", "1064 nm", "0.05 um", "15.0 m", "ERR-OPT-519", "zerodur bench", "lithography reticle stage"),
        ("VX-4420-G", "Rev 3.8", "405 nm", "0.12 um", "8.0 m", "ERR-OPT-433", "quartz block", "UV micro-lens alignment"),
        ("VX-4420-H", "Rev 4.6", "780 nm", "0.35 um", "25.0 m", "ERR-OPT-461", "steel gantry", "automated turbine metrology"),
        ("VX-4420-J", "Rev 5.2", "1550 nm", "0.60 um", "65.0 m", "ERR-OPT-540", "fiber-coupled", "outdoor telescope dome"),
        ("VX-4420-K", "Rev 5.4", "532 nm", "0.03 um", "10.0 m", "ERR-OPT-588", "active-damped", "sub-nanometer piezo loop"),
    ]
    for i, (code, rev, wl, drift, rng, err, mount, use) in enumerate(vx_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-VX-{i:02d}",
            title=f"Laser Interferometer Specification {code}",
            family="interferometer",
            part_code=code,
            revision=rev,
            body=(
                f"Vespera Precision Optics {code} ({rev}) heterodyne laser interferometer operates at {wl} "
                f"wavelength over a {rng} measurement span. Maximum thermal drift tolerance is +/-{drift} per 8-hour shift "
                f"when mounted on a {mount} base for {use}. Fault code {err} indicates phase-lock jitter above 1.4 mrad; "
                f"re-seat the polarization-maintaining coupler and run calibration script CAL-{40+i}X before resuming."
            ),
        ))

    # Family 2: PZ-8810 Piezo Nanopositioning Stages
    pz_specs = [
        ("PZ-8810-S", "Rev 2.0", "120 um", "0.5 nm", "4.2 kg", "CAL-77A", "capacitive", "180 Hz"),
        ("PZ-8810-M", "Rev 2.3", "250 um", "0.8 nm", "6.5 kg", "CAL-77B", "strain-gauge", "145 Hz"),
        ("PZ-8810-L", "Rev 2.7", "500 um", "1.5 nm", "9.0 kg", "CAL-77D", "optical-encoder", "95 Hz"),
        ("PZ-8810-XL", "Rev 3.0", "1000 um", "2.2 nm", "14.0 kg", "CAL-77F", "dual-interferometer", "60 Hz"),
        ("PZ-8810-HV", "Rev 3.2", "300 um", "0.4 nm", "5.0 kg", "CAL-78C", "vacuum-capacitive", "210 Hz"),
        ("PZ-8810-CR", "Rev 3.5", "180 um", "0.6 nm", "3.8 kg", "CAL-79K", "cryo-strain", "160 Hz"),
        ("PZ-8810-Z2", "Rev 2.9", "80 um", "0.2 nm", "2.1 kg", "CAL-80Z", "flexure-cap", "340 Hz"),
        ("PZ-8810-R4", "Rev 3.1", "420 um", "1.1 nm", "7.8 kg", "CAL-81R", "rotary-optical", "110 Hz"),
        ("PZ-8810-T1", "Rev 2.4", "150 um", "0.7 nm", "4.5 kg", "CAL-82T", "tip-tilt-cap", "260 Hz"),
        ("PZ-8810-U9", "Rev 3.8", "600 um", "0.3 nm", "8.4 kg", "CAL-83U", "uhv-capacitive", "125 Hz"),
    ]
    for i, (code, rev, travel, res, load, cal, sensor, bw) in enumerate(pz_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-PZ-{i:02d}",
            title=f"Piezo Nanopositioner Manual {code}",
            family="piezo_stage",
            part_code=code,
            revision=rev,
            body=(
                f"The {code} ({rev}) closed-loop piezo stage provides {travel} travel with {res} closed-loop resolution "
                f"using a {sensor} feedback sensor. Rated payload is {load} at {bw} unloaded resonant frequency. "
                f"Zero-point drift after power cycling requires executing procedure {cal} at 24.0 V bias rail."
            ),
        ))

    # Family 3: CR-310 Cryogenic Optical Mounts
    cr_specs = [
        ("CR-310-N", "Rev 1.4", "77 K", "liquid nitrogen", "4.5 mK", "SEAL-901", "OFHC copper"),
        ("CR-310-K", "Rev 1.9", "4.2 K", "closed-cycle helium", "0.8 mK", "SEAL-904", "beryllium-copper"),
        ("CR-310-M", "Rev 2.1", "18 K", "pulse-tube cryocooler", "1.5 mK", "SEAL-908", "invar-36"),
        ("CR-310-P", "Rev 2.2", "110 K", "thermoelectric cascade", "6.0 mK", "SEAL-912", "silicon carbide"),
        ("CR-310-Q", "Rev 2.6", "2.1 K", "superfluid helium bath", "0.3 mK", "SEAL-919", "titanium grade-5"),
        ("CR-310-R", "Rev 1.7", "40 K", "Gifford-McMahon stage", "2.4 mK", "SEAL-921", "aluminum 6061-T6"),
        ("CR-310-S", "Rev 2.8", "12 K", "two-stage helium", "1.1 mK", "SEAL-927", "molybdenum"),
        ("CR-310-T", "Rev 3.0", "65 K", "Stirling micro-cooler", "3.2 mK", "SEAL-933", "zerodur-invar"),
        ("CR-310-V", "Rev 3.1", "295 K", "water-glycol loop", "10.0 mK", "SEAL-940", "stainless 316L"),
        ("CR-310-W", "Rev 3.3", "25 K", "neon thermosyphon", "1.8 mK", "SEAL-945", "tungsten-copper"),
    ]
    for i, (code, rev, temp, cooler, stab, seal, mat) in enumerate(cr_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-CR-{i:02d}",
            title=f"Cryogenic Mirror Mount Guide {code}",
            family="cryo_mount",
            part_code=code,
            revision=rev,
            body=(
                f"Vespera {code} ({rev}) cryogenic optical mount stabilizes mirrors at {temp} via {cooler}, "
                f"maintaining +/-{stab} stability using a {mat} kinematic flexure. Replace indium gasket {seal} "
                f"whenever chamber helium leak rate exceeds 1.0e-9 mbar*L/s during cooldown verification."
            ),
        ))

    # Family 4: WF-905 Wavefront Sensors
    wf_specs = [
        ("WF-905-UV", "Rev 6.0", "193-400 nm", "64x64", "1450 Hz", "lambda/40", "ERR-WF-201"),
        ("WF-905-VIS", "Rev 6.1", "400-750 nm", "80x80", "920 Hz", "lambda/50", "ERR-WF-204"),
        ("WF-905-NIR", "Rev 6.3", "750-1100 nm", "64x64", "1100 Hz", "lambda/45", "ERR-WF-209"),
        ("WF-905-SWIR", "Rev 6.5", "900-1700 nm", "32x32", "680 Hz", "lambda/30", "ERR-WF-215"),
        ("WF-905-MWIR", "Rev 6.7", "3000-5000 nm", "24x24", "400 Hz", "lambda/25", "ERR-WF-220"),
        ("WF-905-DUV", "Rev 6.8", "157-266 nm", "48x48", "1800 Hz", "lambda/60", "ERR-WF-228"),
        ("WF-905-EUV", "Rev 7.0", "13.5 nm", "32x32", "250 Hz", "lambda/100", "ERR-WF-235"),
        ("WF-905-HS", "Rev 6.4", "500-900 nm", "40x40", "3200 Hz", "lambda/35", "ERR-WF-241"),
        ("WF-905-HR", "Rev 6.9", "450-850 nm", "128x128", "310 Hz", "lambda/80", "ERR-WF-249"),
        ("WF-905-BB", "Rev 7.1", "350-1650 nm", "64x64", "540 Hz", "lambda/40", "ERR-WF-255"),
    ]
    for i, (code, rev, band, grid, fps, acc, err) in enumerate(wf_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-WF-{i:02d}",
            title=f"Shack-Hartmann Wavefront Sensor {code}",
            family="wavefront_sensor",
            part_code=code,
            revision=rev,
            body=(
                f"Shack-Hartmann wavefront sensor {code} ({rev}) covers {band} with a {grid} microlens array "
                f"running at {fps} frame rate and {acc} RMS wavefront accuracy. Alarm {err} flags pupil clipping "
                f"above 8% edge vignetting; recenter the relay telescope iris before logging Zernike terms Z4 through Z15."
            ),
        ))

    # Family 5: OB-1200 Optical Benches & Isolation Tables
    ob_specs = [
        ("OB-1200-A", "Rev 1.2", "1.2 x 2.4 m", "1.1 Hz", "1400 kg", "ISO-4", "65 psi"),
        ("OB-1200-B", "Rev 1.5", "1.5 x 3.0 m", "0.9 Hz", "2100 kg", "ISO-5", "70 psi"),
        ("OB-1250-A", "Rev 2.0", "1.2 x 3.6 m", "0.8 Hz", "2600 kg", "ISO-4", "75 psi"),
        ("OB-1250-D", "Rev 2.4", "1.8 x 4.2 m", "0.6 Hz", "3400 kg", "ISO-3", "80 psi"),
        ("OB-1280-M", "Rev 2.7", "0.9 x 1.8 m", "1.4 Hz", "950 kg", "ISO-6", "55 psi"),
        ("OB-1280-P", "Rev 2.9", "1.5 x 3.6 m", "0.7 Hz", "2900 kg", "ISO-4", "78 psi"),
        ("OB-1290-H", "Rev 3.1", "2.0 x 4.8 m", "0.5 Hz", "4200 kg", "ISO-3", "85 psi"),
        ("OB-1290-V", "Rev 3.2", "1.2 x 2.4 m", "1.0 Hz", "1600 kg", "ISO-5", "62 psi"),
        ("OB-1300-X", "Rev 3.4", "1.5 x 2.4 m", "0.85 Hz", "1950 kg", "ISO-4", "68 psi"),
        ("OB-1300-Z", "Rev 3.6", "2.4 x 4.8 m", "0.45 Hz", "5100 kg", "ISO-2", "90 psi"),
    ]
    for i, (code, rev, size, nat, cap, iso, psi) in enumerate(ob_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-OB-{i:02d}",
            title=f"Active Isolation Optical Bench {code}",
            family="optical_bench",
            part_code=code,
            revision=rev,
            body=(
                f"Active pneumatic optical bench {code} ({rev}) measures {size} with a {nat} vertical natural frequency "
                f"and {cap} static load rating certified for {iso} cleanrooms. Maintain dry nitrogen supply pressure "
                f"at exactly {psi} to prevent self-leveling valve oscillation."
            ),
        ))

    # Family 6: Firmware & Controller Release Notes
    fw_specs = [
        ("FW-9.1.2", "VX-4420-B", "fixes 14 us DMA overrun on 10GbE telemetry burst", "PATCH-912"),
        ("FW-9.1.4", "VX-4420-D", "reduces phase-unwrap latency from 4.8 ms to 0.9 ms during rapid slews", "PATCH-914"),
        ("FW-9.2.0", "PZ-8810-M", "adds notch filter at 145 Hz to eliminate step-response ringing", "PATCH-920"),
        ("FW-9.2.3", "PZ-8810-L", "fixes sign inversion in CAL-77D thermal compensation table", "PATCH-923"),
        ("FW-9.3.1", "CR-310-K", "tightens PID derivative clamp to prevent 4.2 K heater overshoot", "PATCH-931"),
        ("FW-9.3.5", "CR-310-Q", "adds automatic quench guard when bath pressure crosses 1.15 bar", "PATCH-935"),
        ("FW-9.4.0", "WF-905-UV", "enables GPU-free Zernike Z1-Z21 fitting at 1450 Hz", "PATCH-940"),
        ("FW-9.4.2", "WF-905-HR", "resolves 128x128 centroid rollover on saturated hot pixels", "PATCH-942"),
        ("FW-9.5.0", "OB-1250-D", "adds feedforward floor-vibration cancellation from 0.4 Hz geophones", "PATCH-950"),
        ("FW-9.5.4", "OB-1300-Z", "corrects valve deadband hysteresis at 90 psi manifold pressure", "PATCH-954"),
    ]
    for i, (fw, target, fix, patch) in enumerate(fw_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-FW-{i:02d}",
            title=f"Controller Firmware Bulletin {fw} ({target})",
            family="firmware",
            part_code=fw,
            revision=patch,
            body=(
                f"Firmware release {fw} ({patch}) for Vespera controller target {target}: {fix}. "
                f"Verify SHA-256 checksum on the air-gapped cleanroom loader before flashing; rollback requires boot flag --force-prev."
            ),
        ))

    # Family 7: Cleanroom Calibration & Compliance SOPs
    sop_specs = [
        ("SOP-CLN-101", "ISO-3", "0.1 um particles <= 1000/m3", "isopropyl 99.9%", "every 14 days", "VX-4420-D"),
        ("SOP-CLN-104", "ISO-4", "0.5 um particles <= 352/m3", "acetone spectral grade", "every 30 days", "WF-905-DUV"),
        ("SOP-CLN-108", "ISO-5", "0.5 um particles <= 3520/m3", "methanol anhydrous", "every 21 days", "PZ-8810-HV"),
        ("SOP-CLN-112", "ISO-2", "0.1 um particles <= 100/m3", "CO2 snow jet", "every 7 days", "OB-1300-Z"),
        ("SOP-CLN-115", "ISO-4", "humidity 42% +/- 2% RH", "nitrogen purge", "every 10 days", "CR-310-K"),
        ("SOP-CLN-119", "ISO-5", "temperature 20.0 +/- 0.05 C", "DI water 18.2 MOhm", "every 15 days", "VX-4420-F"),
        ("SOP-CLN-123", "ISO-3", "magnetic field < 50 nT", "degauss sweep", "every 60 days", "WF-905-EUV"),
        ("SOP-CLN-127", "ISO-4", "acoustic floor < 38 dBA", "baffle check", "every 45 days", "OB-1250-D"),
        ("SOP-CLN-131", "ISO-5", "ESD wrist strap < 10 MOhm", "ionizer balance", "every 7 days", "PZ-8810-Z2"),
        ("SOP-CLN-135", "ISO-3", "outgassing TML < 0.10%", "vacuum bake 120 C", "every 90 days", "CR-310-Q"),
    ]
    for i, (sop, iso, limit, agent, cadence, asset) in enumerate(sop_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-SOP-{i:02d}",
            title=f"Cleanroom Compliance Procedure {sop}",
            family="compliance_sop",
            part_code=sop,
            revision="Rev 2026.2",
            body=(
                f"Standard Operating Procedure {sop} governs {iso} metrology bays housing {asset}. "
                f"Mandatory threshold: {limit}. Cleaning/conditioning medium is {agent}, audited {cadence} "
                f"with signed calibration certificates retained for 7 years."
            ),
        ))

    # Family 8: Field Failure Postmortems & Advisories
    adv_specs = [
        ("ADV-2026-01", "VX-4420-B", "ERR-OPT-409", "loose FC/APC ferrule torque under 0.45 N*m caused 0.80 um drift"),
        ("ADV-2026-02", "VX-4420-D", "ERR-OPT-490", "vacuum feedthrough micro-leak triggered false phase-lock alarm"),
        ("ADV-2026-03", "PZ-8810-L", "CAL-77D", "pre-FW-9.2.3 sign inversion doubled hysteresis above 400 um travel"),
        ("ADV-2026-04", "CR-310-K", "SEAL-904", "reused indium gasket caused 4.2 K stage warm-up after 11 hours"),
        ("ADV-2026-05", "WF-905-HR", "ERR-WF-249", "unmasked hot pixel corrupted Zernike Z11 spherical aberration term"),
        ("ADV-2026-06", "OB-1250-D", "80 psi", "dry nitrogen regulator droop to 68 psi degraded 0.6 Hz isolation"),
        ("ADV-2026-07", "VX-4420-F", "ERR-OPT-519", "reticle stage cable drag introduced 0.09 um periodic ripple"),
        ("ADV-2026-08", "CR-310-Q", "SEAL-919", "superfluid helium lambda-point overshoot during fast refill"),
        ("ADV-2026-09", "WF-905-DUV", "ERR-WF-228", "193 nm solarization reduced fused-silica microlens transmission 6%"),
        ("ADV-2026-10", "PZ-8810-U9", "CAL-83U", "UHV bakeout above 150 C depolarized piezo stack by 11%"),
    ]
    for i, (adv, part, code, root) in enumerate(adv_specs, 1):
        docs.append(Doc(
            doc_id=f"DOC-ADV-{i:02d}",
            title=f"Field Advisory {adv}: {part} ({code})",
            family="advisory",
            part_code=adv,
            revision="Final",
            body=(
                f"Vespera Field Advisory {adv} for {part} referencing {code}: root cause was {root}. "
                f"Immediate mitigation: inspect affected units during the next scheduled maintenance window and log serial numbers."
            ),
        ))

    return docs


def build_queries() -> List[Query]:
    return [
        # Exact part code + subtle variant distinctions
        Query("Q01", "exact_part_code", "What is the thermal drift tolerance and wavelength for VX-4420-D?", "DOC-VX-04"),
        Query("Q02", "exact_part_code", "Which fault code and rail type belong to VX-4420-B Rev 4.2?", "DOC-VX-02"),
        Query("Q03", "exact_part_code", "Maximum travel and resonant frequency of piezo stage PZ-8810-Z2", "DOC-PZ-07"),
        Query("Q04", "exact_part_code", "What calibration procedure fixes zero-point drift on PZ-8810-L?", "DOC-PZ-03"),
        Query("Q05", "exact_part_code", "Operating temperature and indium gasket code for CR-310-K mount", "DOC-CR-02"),
        Query("Q06", "exact_part_code", "Which flexure material is used in the CR-310-Q superfluid mount?", "DOC-CR-05"),
        Query("Q07", "exact_part_code", "Microlens grid size and RMS accuracy of wavefront sensor WF-905-HR", "DOC-WF-09"),
        Query("Q08", "exact_part_code", "Nitrogen supply pressure required for optical bench OB-1300-Z", "DOC-OB-10"),

        # Exact tolerance & numerical lookups
        Query("Q09", "tolerance_number", "Which interferometer has 0.03 um thermal drift tolerance and active-damped base?", "DOC-VX-10"),
        Query("Q10", "tolerance_number", "Which piezo nanopositioner supports 1000 um travel and 14.0 kg payload?", "DOC-PZ-04"),
        Query("Q11", "tolerance_number", "Cryogenic mount with 0.3 mK stability at 2.1 K", "DOC-CR-05"),
        Query("Q12", "tolerance_number", "Wavefront sensor running at 3200 Hz frame rate", "DOC-WF-08"),
        Query("Q13", "tolerance_number", "Optical bench rated for 3400 kg load at 0.6 Hz natural frequency", "DOC-OB-04"),
        Query("Q14", "tolerance_number", "Cleanroom SOP requiring magnetic field under 50 nT every 60 days", "DOC-SOP-07"),

        # Exact error codes & patch numbers
        Query("Q15", "error_code", "How do I troubleshoot fault ERR-OPT-490 on an interferometer?", "DOC-VX-04"),
        Query("Q16", "error_code", "Which firmware patch fixes sign inversion in CAL-77D table?", "DOC-FW-04"),
        Query("Q17", "error_code", "What caused alarm ERR-WF-249 to corrupt Zernike Z11 spherical aberration?", "DOC-ADV-05"),
        Query("Q18", "error_code", "Which firmware release reduces phase-unwrap latency to 0.9 ms on VX-4420-D?", "DOC-FW-02"),
        Query("Q19", "error_code", "Field advisory for SEAL-904 reused indium gasket warm-up after 11 hours", "DOC-ADV-04"),
        Query("Q20", "error_code", "What does PATCH-950 add to optical bench OB-1250-D?", "DOC-FW-09"),

        # Multi-constraint engineering questions
        Query("Q21", "multi_constraint", "Which SOP uses CO2 snow jet every 7 days in an ISO-2 bay?", "DOC-SOP-04"),
        Query("Q22", "multi_constraint", "Advisory where 193 nm solarization cut microlens transmission by 6%", "DOC-ADV-09"),
        Query("Q23", "multi_constraint", "Firmware that adds a 145 Hz notch filter for PZ-8810-M step ringing", "DOC-FW-03"),
        Query("Q24", "multi_constraint", "Which advisory explains UHV bakeout above 150 C depolarizing piezo stack?", "DOC-ADV-10"),
    ]


if __name__ == "__main__":
    docs = build_corpus()
    qs = build_queries()
    print(f"Vespera Precision Optics corpus: {len(docs)} docs, {len(qs)} queries")
