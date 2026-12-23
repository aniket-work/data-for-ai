"""Generate 96 curated raw markdown articles for Vespera Maritime Systems (Obsidian vault/raw/).

Creates a realistic bounded engineering corpus (96 curated articles across 6 domains)
with deliberate cross-references, multi-hop chains, and documented superseding decisions
(older raw reports vs newer engineering bulletins) to rigorously test LLM Wiki compilation
and lint contradiction detection vs classic Vector RAG.
"""
from __future__ import annotations
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW_DIR = BASE / "vault" / "raw"
DATA_DIR = BASE / "data"

VEHICLES = [
    {
        "id": "nautilus-iv",
        "name": "Nautilus-IV",
        "role": "Deep-trench bathymetry AUV",
        "hull": "Ti-6Al-4V Titanium Sphere",
        "protocol": "AbyssLink-v3",
        "battery": "LFP-Subsea-900",
        "old_depth_m": 6000,
        "new_depth_m": 5400,
        "old_depth_date": "2025-03-14",
        "new_depth_date": "2026-02-18",
        "depth_reason": "Acoustic bulkhead micro-fatigue observed during TrenchRunner-X Incident #19",
        "old_thermal_c": 58,
        "new_thermal_c": 52,
        "old_thermal_date": "2025-04-10",
        "new_thermal_date": "2026-03-05",
        "thermal_reason": "Firmware Advisory FA-2026-04 lowered continuous cell ceiling to extend cycle life by 40%",
        "compliance": "DNV-AUV-Class-B",
        "vendor": "Boreal Subsea Forge",
        "endurance_h": 72,
    },
    {
        "id": "pelagos-7",
        "name": "Pelagos-7",
        "role": "Continental shelf cable-inspection AUV",
        "hull": "Syntactic Foam SF-850 Composite",
        "protocol": "HydroPulse-2",
        "battery": "NMC-Marine-650",
        "old_depth_m": 3200,
        "new_depth_m": 2800,
        "old_depth_date": "2025-02-20",
        "new_depth_date": "2026-01-29",
        "depth_reason": "Syntactic foam water-ingress margin tightened after North Sea winter deployment",
        "old_thermal_c": 60,
        "new_thermal_c": 54,
        "old_thermal_date": "2025-05-02",
        "new_thermal_date": "2026-02-25",
        "thermal_reason": "NMC-Marine-650 separator drift mitigation bulletin EB-2026-11",
        "compliance": "ICPC-Rec-14",
        "vendor": "Nordic Buoyancy Works",
        "endurance_h": 48,
    },
    {
        "id": "trenchrunner-x",
        "name": "TrenchRunner-X",
        "role": "Hadal-zone autonomous cable-repair AUV",
        "hull": "Ceramic Sphere CS-9 Alumina",
        "protocol": "AbyssLink-v3",
        "battery": "LFP-Subsea-900",
        "old_depth_m": 9500,
        "new_depth_m": 8800,
        "old_depth_date": "2025-01-19",
        "new_depth_date": "2026-02-18",
        "depth_reason": "Incident #19 pressure-cycling audit reduced operational safety ceiling by 700 meters",
        "old_thermal_c": 55,
        "new_thermal_c": 49,
        "old_thermal_date": "2025-06-12",
        "new_thermal_date": "2026-03-19",
        "thermal_reason": "Ceramic hull lower thermal conductivity required stricter thermal derating (FA-2026-07)",
        "compliance": "IMO-Subsea-2025",
        "vendor": "Kuroshio Precision Ceramics",
        "endurance_h": 96,
    },
    {
        "id": "siren-2",
        "name": "Siren-2",
        "role": "High-speed optical telemetry relay glider",
        "hull": "Carbon-Epoxy Filament CE-400",
        "protocol": "LumenPipe-400G",
        "battery": "SolidState-Ocean-420",
        "old_depth_m": 1800,
        "new_depth_m": 1800,
        "old_depth_date": "2025-07-01",
        "new_depth_date": "2026-01-10",
        "depth_reason": "Confirmed unchanged after 2026 hydrostatic requalification",
        "old_thermal_c": 62,
        "new_thermal_c": 56,
        "old_thermal_date": "2025-08-15",
        "new_thermal_date": "2026-03-22",
        "thermal_reason": "Optical laser transceiver drift above 56C prompted FA-2026-09",
        "compliance": "ICPC-Rec-14",
        "vendor": "Solstice Photonics Lab",
        "endurance_h": 120,
    },
]

PROTOCOLS = [
    {
        "id": "abysslink-v3",
        "name": "AbyssLink-v3",
        "medium": "Low-frequency acoustic modem (8-14 kHz)",
        "old_rate": "4.8 kbps",
        "new_rate": "3.6 kbps",
        "old_date": "2025-03-01",
        "new_date": "2026-02-10",
        "reason": "Forward error correction overhead raised from 15% to 35% to eliminate multipath packet drops",
        "range_km": 12.5,
        "vehicles": ["Nautilus-IV", "TrenchRunner-X"],
        "encryption": "ChaCha20-Poly1305 acoustic frame auth",
    },
    {
        "id": "hydropulse-2",
        "name": "HydroPulse-2",
        "medium": "Mid-frequency chirp acoustic telemetry (24-36 kHz)",
        "old_rate": "18.0 kbps",
        "new_rate": "14.4 kbps",
        "old_date": "2025-04-18",
        "new_date": "2026-03-02",
        "reason": "Shipping-lane ambient noise floor increased guard interval in Firmware 2.4",
        "range_km": 4.2,
        "vehicles": ["Pelagos-7"],
        "encryption": "AES-256-GCM",
    },
    {
        "id": "lumenpipe-400g",
        "name": "LumenPipe-400G",
        "medium": "Blue-green 450nm free-space subsea optical link",
        "old_rate": "400 Mbps",
        "new_rate": "280 Mbps",
        "old_date": "2025-06-05",
        "new_date": "2026-03-15",
        "reason": "Turbidity adaptive modulation capped nominal throughput at 280 Mbps in coastal waters",
        "range_km": 0.12,
        "vehicles": ["Siren-2"],
        "encryption": "TLS 1.3 over optical MAC",
    },
]

STANDARDS = [
    {
        "id": "dnv-auv-class-b",
        "name": "DNV-AUV-Class-B",
        "scope": "Deep-ocean unmanned submersible hull integrity and pressure cycling",
        "vehicles": ["Nautilus-IV"],
        "audit_interval_days": 180,
        "key_rule": "Mandatory ultrasonic bulkhead weld scan every 25 dives beyond 4,000 meters",
    },
    {
        "id": "icpc-rec-14",
        "name": "ICPC-Rec-14",
        "scope": "Subsea telecom cable proximity and magnetic disturbance limits",
        "vehicles": ["Pelagos-7", "Siren-2"],
        "audit_interval_days": 90,
        "key_rule": "Minimum 2.5 meter horizontal standoff from energized repeaters during autonomous inspection",
    },
    {
        "id": "imo-subsea-2025",
        "name": "IMO-Subsea-2025",
        "scope": "Hadal-zone autonomous salvage and emergency ballast release certification",
        "vehicles": ["TrenchRunner-X"],
        "audit_interval_days": 120,
        "key_rule": "Dual independent burn-wire drop weights triggered automatically on 180-second watchdog timeout",
    },
]

VENDORS = [
    {"id": "boreal-subsea-forge", "name": "Boreal Subsea Forge", "part": "Ti-6Al-4V Titanium Sphere", "lead_days": 45, "vehicle": "Nautilus-IV", "sla_defect_ppm": 120},
    {"id": "nordic-buoyancy-works", "name": "Nordic Buoyancy Works", "part": "Syntactic Foam SF-850 Composite", "lead_days": 28, "vehicle": "Pelagos-7", "sla_defect_ppm": 250},
    {"id": "kuroshio-precision-ceramics", "name": "Kuroshio Precision Ceramics", "part": "Ceramic Sphere CS-9 Alumina", "lead_days": 62, "vehicle": "TrenchRunner-X", "sla_defect_ppm": 85},
    {"id": "solstice-photonics-lab", "name": "Solstice Photonics Lab", "part": "450nm Blue-Green Optical Transceiver", "lead_days": 34, "vehicle": "Siren-2", "sla_defect_ppm": 140},
]


def write_doc(idx: int, slug: str, title: str, date: str, domain: str, status: str, tags: list[str], body: str, metadata: dict) -> dict:
    fname = f"{idx:03d}_{slug}.md"
    path = RAW_DIR / fname
    fm_lines = [
        "---",
        f"id: raw-{idx:03d}",
        f'title: "{title}"',
        f"date: {date}",
        f"domain: {domain}",
        f"status: {status}",
        f"tags: [{', '.join(tags)}]",
    ]
    for k, v in metadata.items():
        fm_lines.append(f"{k}: {v}")
    fm_lines.append("---")
    content = "\n".join(fm_lines) + "\n\n" + f"# {title}\n\n" + body.strip() + "\n"
    path.write_text(content, encoding="utf-8")
    return {
        "file": fname,
        "id": f"raw-{idx:03d}",
        "title": title,
        "date": date,
        "domain": domain,
        "status": status,
        "tags": tags,
        "metadata": metadata,
        "chars": len(content),
    }


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for old in RAW_DIR.glob("*.md"):
        old.unlink()

    manifest = []
    idx = 1

    # 1. Vehicle Baseline Architecture Specs (2025 - older ratings) [4 docs]
    for v in VEHICLES:
        body = f"""
The **{v['name']}** is Vespera Maritime Systems' {v['role']}.
Its pressure vessel uses a **{v['hull']}** manufactured by **{v['vendor']}**, paired with the **{v['battery']}** power pack for a nominal mission endurance of **{v['endurance_h']} hours**.

## Baseline 2025 Operational Envelope
- **Maximum rated dive depth (2025 baseline):** {v['old_depth_m']} meters.
- **Continuous battery thermal ceiling (2025 baseline):** {v['old_thermal_c']} C.
- **Primary telemetry protocol:** {v['protocol']}.
- **Governing compliance standard:** {v['compliance']}.

Operators must log pre-dive trim checks and acoustic ping verifications prior to deck launch.
"""
        manifest.append(write_doc(
            idx, f"{v['id']}_baseline_spec_2025", f"{v['name']} 2025 Baseline Specification",
            v["old_depth_date"], "vehicles", "superseded",
            [v["id"], "spec", "baseline"], body,
            {"entity": v["id"], "metric_depth_m": v["old_depth_m"], "metric_thermal_c": v["old_thermal_c"]}
        ))
        idx += 1

    # 2. Vehicle 2026 Superseding Depth Derating Advisories [4 docs]
    for v in VEHICLES:
        body = f"""
**SUPERSEDING ENGINEERING BULLETIN (2026)** — This bulletin overrides the 2025 baseline depth specification for **{v['name']}**.

- **Revised maximum operational dive depth:** **{v['new_depth_m']} meters** (previously {v['old_depth_m']} meters).
- **Effective date:** {v['new_depth_date']}.
- **Engineering rationale:** {v['depth_reason']}.
- **Affected subsystem:** {v['hull']} supplied by {v['vendor']}.
- **Compliance impact:** Audited under **{v['compliance']}**; dive planner software enforces a hard geofence at {v['new_depth_m']} meters.
"""
        manifest.append(write_doc(
            idx, f"{v['id']}_depth_bulletin_2026", f"{v['name']} 2026 Depth Derating Bulletin",
            v["new_depth_date"], "advisories", "current",
            [v["id"], "advisory", "depth", "superseding"], body,
            {"entity": v["id"], "metric_depth_m": v["new_depth_m"], "supersedes": f"{v['id']}_baseline_spec_2025"}
        ))
        idx += 1

    # 3. Vehicle 2026 Superseding Thermal Advisories [4 docs]
    for v in VEHICLES:
        body = f"""
**FIRMWARE THERMAL ADVISORY (2026)** — This advisory supersedes the 2025 thermal ceiling for **{v['name']}** ({v['battery']}).

- **Revised continuous battery thermal ceiling:** **{v['new_thermal_c']} C** (previously {v['old_thermal_c']} C).
- **Effective date:** {v['new_thermal_date']}.
- **Engineering rationale:** {v['thermal_reason']}.
- **Telemetry alert:** Over-temperature warning packets are transmitted over **{v['protocol']}** when cell packs exceed {v['new_thermal_c'] - 3} C.
"""
        manifest.append(write_doc(
            idx, f"{v['id']}_thermal_advisory_2026", f"{v['name']} 2026 Thermal Ceiling Advisory",
            v["new_thermal_date"], "advisories", "current",
            [v["id"], "advisory", "thermal", "superseding"], body,
            {"entity": v["id"], "metric_thermal_c": v["new_thermal_c"], "supersedes": f"{v['id']}_baseline_spec_2025"}
        ))
        idx += 1

    # 4. Protocol 2025 Baseline Specs & 2026 Revised Throughput Bulletins [6 docs]
    for p in PROTOCOLS:
        body_old = f"""
**{p['name']}** provides subsea communications via {p['medium']}.
- **2025 nominal throughput:** {p['old_rate']}.
- **Maximum operational range:** {p['range_km']} km.
- **Frame security:** {p['encryption']}.
- **Supported fleet vehicles:** {', '.join(p['vehicles'])}.
"""
        manifest.append(write_doc(
            idx, f"{p['id']}_spec_2025", f"{p['name']} 2025 Protocol Baseline",
            p["old_date"], "protocols", "superseded",
            [p["id"], "protocol", "baseline"], body_old,
            {"entity": p["id"], "metric_rate": f'"{p["old_rate"]}"'}
        ))
        idx += 1

        body_new = f"""
**PROTOCOL REVISION NOTICE (2026)** — Supersedes the 2025 nominal throughput rating for **{p['name']}**.
- **Revised 2026 operational throughput:** **{p['new_rate']}** (down from {p['old_rate']}).
- **Effective date:** {p['new_date']}.
- **Reason for change:** {p['reason']}.
- **Affected vehicles:** {', '.join(p['vehicles'])}. Operators must update mission telemetry budgets accordingly.
"""
        manifest.append(write_doc(
            idx, f"{p['id']}_revision_2026", f"{p['name']} 2026 Throughput Revision",
            p["new_date"], "protocols", "current",
            [p["id"], "protocol", "superseding"], body_new,
            {"entity": p["id"], "metric_rate": f'"{p["new_rate"]}"', "supersedes": f"{p['id']}_spec_2025"}
        ))
        idx += 1

    # 5. Compliance Standards [3 docs]
    for s in STANDARDS:
        body = f"""
Compliance standard **{s['name']}** governs: {s['scope']}.
- **Applicable Vespera fleet vehicles:** {', '.join(s['vehicles'])}.
- **Audit interval:** every **{s['audit_interval_days']} days**.
- **Mandatory engineering rule:** {s['key_rule']}.
Failure to pass {s['name']} certification suspends offshore deployment permits until remediation is verified.
"""
        manifest.append(write_doc(
            idx, f"std_{s['id']}", f"Compliance Standard {s['name']}",
            "2025-11-15", "compliance", "current",
            [s["id"], "compliance"], body,
            {"entity": s["id"], "audit_days": s["audit_interval_days"]}
        ))
        idx += 1

    # 6. Vendor Procurement & SLA Profiles [4 docs]
    for vn in VENDORS:
        body = f"""
**{vn['name']}** is the qualified tier-1 supplier for **{vn['part']}** used on **{vn['vehicle']}**.
- **Standard manufacturing lead time:** {vn['lead_days']} calendar days.
- **Contractual quality SLA:** maximum {vn['sla_defect_ppm']} defects per million (PPM).
- **Incoming inspection:** hydrostatic witness testing and batch serialization are required before warehouse intake.
"""
        manifest.append(write_doc(
            idx, f"vendor_{vn['id']}", f"Vendor Profile: {vn['name']}",
            "2025-10-08", "vendors", "current",
            [vn["id"], "vendor"], body,
            {"entity": vn["id"], "lead_days": vn["lead_days"]}
        ))
        idx += 1

    # 7. Field Incident Reports [4 docs]
    incidents = [
        ("inc_19_trenchrunner", "Incident #19: TrenchRunner-X Bulkhead Micro-Fatigue", "2026-02-04", "trenchrunner-x",
         "During dive 142 in the Kuril Trench at 9,100 meters, TrenchRunner-X logged elevated strain-gauge readings on its Ceramic Sphere CS-9 acoustic bulkhead feedthrough. Emergency ballast release worked cleanly under IMO-Subsea-2025 rules. Root-cause metallurgy from Kuroshio Precision Ceramics led directly to the 2026 depth deratings for both TrenchRunner-X (8,800m) and Nautilus-IV (5,400m)."),
        ("inc_20_pelagos_foam", "Incident #20: Pelagos-7 Syntactic Foam Moisture Drift", "2026-01-17", "pelagos-7",
         "Following a 44-hour winter cable inspection in the North Sea, Pelagos-7 exhibited 1.8% buoyancy loss caused by micro-cracking in Syntactic Foam SF-850 supplied by Nordic Buoyancy Works. HydroPulse-2 telemetry flagged pitch trim saturation. Resulted in the 2,800m depth ceiling revision and ultrasonic incoming QA checks."),
        ("inc_21_siren_laser", "Incident #21: Siren-2 Optical Laser Wavelength Drift", "2026-03-11", "siren-2",
         "In warm equatorial surface layers, Siren-2's 450nm transceiver from Solstice Photonics Lab drifted 2.4nm when internal bay temperature reached 59C, dropping LumenPipe-400G link SNR by 9 dB. Prompted Firmware Advisory FA-2026-09 lowering the thermal ceiling to 56C."),
        ("inc_22_nautilus_fec", "Incident #22: Nautilus-IV Multipath Acoustic Dropouts", "2026-01-25", "nautilus-iv",
         "Strong thermocline reflections off a basalt seamount caused 28% packet loss on AbyssLink-v3 at the old 4.8 kbps rate. Raising forward error correction to 35% reduced nominal throughput to 3.6 kbps but cut unrecoverable frame loss to 0.3%."),
    ]
    for slug, title, date, ent, detail in incidents:
        manifest.append(write_doc(
            idx, slug, title, date, "incidents", "current",
            [ent, "incident", "field-report"], detail,
            {"entity": ent, "incident": slug}
        ))
        idx += 1

    # 8. Detailed Subsystem Calibration, Sea-Trial Logs & Maintenance Bulletins [64 docs -> total 93]
    subsystems = [
        ("sonar-calibration", "Multibeam Sonar Calibration Procedure"),
        ("ballast-trim", "Syntactic Ballast & Trim Verification"),
        ("battery-cycling", "Subsea Battery Pack Conditioning Log"),
        ("pressure-seal", "O-Ring & Bulkhead Hydrostatic Proof Test"),
        ("ins-alignment", "Inertial Navigation System Gyro Alignment"),
        ("acoustic-multipath", "Thermocline Acoustic Propagation Study"),
        ("thruster-cavitation", "Rim-Driven Thruster Cavitation Audit"),
        ("firmware-watchdog", "Dual-Core Watchdog & Failsafe Drill"),
        ("deck-recovery", "Sea-State 5 Autonomous Deck Recovery Protocol"),
        ("cable-tracker", "Magnetic Cable-Tracking Array Verification"),
        ("thermal-sink", "Seawater Cold-Plate Heat Dissipation Test"),
        ("corrosion-anode", "Sacrificial Zinc Anode Depletion Inspection"),
        ("optic-window", "Sapphire Optical Viewport Biofouling Study"),
        ("mission-planner", "Autonomous Geofence & Waypoint Validation"),
        ("spare-inventory", "Offshore Vessel Critical Spares Manifest"),
        ("post-dive-qa", "Post-Dive Telemetry Log Ingestion Checklist"),
    ]

    for s_idx, (sub_slug, sub_title) in enumerate(subsystems):
        for v_idx, v in enumerate(VEHICLES):
            if idx > 93:
                break
            year = 2025 if s_idx < 10 else 2026
            month = ((s_idx + v_idx) % 11) + 1 if year == 2025 else ((s_idx + v_idx) % 3) + 1
            day = ((s_idx * 3 + v_idx * 5) % 26) + 1
            date = f"{year}-{month:02d}-{day:02d}"
            # Deliberate newer source date on raw-090 so lint catches a stale compiled wiki page
            if idx == 90:
                date = "2026-04-12"
            body = f"""
## {sub_title} — {v['name']}
This operational record documents **{sub_title.lower()}** for **{v['name']}** ({v['role']}).

- **Hull & Supplier:** {v['hull']} ({v['vendor']}).
- **Telemetry Bus:** {v['protocol']} streaming diagnostic frames at 2 Hz during test bench runs.
- **Power Pack:** {v['battery']} (rated endurance {v['endurance_h']} hours).
- **Compliance Reference:** Verified against **{v['compliance']}** quality gates.
- **Key Measurement:** Run #{100 + idx} completed with zero fatal faults; calibration offset delta measured at {round(0.12 + (idx % 7) * 0.04, 2)}%.
- **Operator Note:** Tested against {year} operational envelope (rated depth {v['old_depth_m'] if year == 2025 else v['new_depth_m']}m, thermal ceiling {v['old_thermal_c'] if year == 2025 else v['new_thermal_c']}C).
"""
            manifest.append(write_doc(
                idx, f"{v['id']}_{sub_slug}", f"{v['name']}: {sub_title}",
                date, "operations", "current",
                [v["id"], sub_slug, "operations"], body,
                {"entity": v["id"], "subsystem": sub_slug}
            ))
            idx += 1

    # 9. Three special corpus-edge docs (94, 95, 96) including 1 deliberate orphan raw note for Lint demo
    extra_docs = [
        (
            "fleet_cross_reference_matrix",
            "Vespera Fleet Cross-Reference & Shared Components Summary",
            "2026-03-28",
            "architecture",
            "current",
            ["fleet", "architecture", "matrix"],
            """
Vespera Maritime Systems operates four primary autonomous subsea platforms: **Nautilus-IV**, **Pelagos-7**, **TrenchRunner-X**, and **Siren-2**.
- **Shared Power Pack (LFP-Subsea-900):** used by both **Nautilus-IV** and **TrenchRunner-X**.
- **Shared Acoustic Protocol (AbyssLink-v3):** used by both **Nautilus-IV** and **TrenchRunner-X** (revised to 3.6 kbps in Feb 2026).
- **Shared Compliance Standard (ICPC-Rec-14):** applies to both **Pelagos-7** and **Siren-2**.
- **Longest Endurance Vehicle:** **Siren-2** (120 hours), followed by **TrenchRunner-X** (96 hours), **Nautilus-IV** (72 hours), and **Pelagos-7** (48 hours).
""",
            {"entity": "fleet-overview"},
        ),
        (
            "maritime_ai_knowledge_ops",
            "Vespera Engineering Knowledge Management Policy",
            "2026-03-30",
            "governance",
            "current",
            ["governance", "knowledge-ops"],
            """
All offshore engineering bulletins, incident reports, and calibration logs are archived as immutable markdown files under vault/raw/.
Every superseding depth, thermal, or telemetry bulletin must be reconciled in the compiled vault/wiki/ pages and verified by weekly lint passes so mission planners never act on superseded 2025 specifications.
""",
            {"entity": "knowledge-ops"},
        ),
        (
            "orphan_field_memo_arctic_drift",
            "Unlinked Field Memo: Arctic Ice-Keel Acoustic Scatter Observation",
            "2026-04-14",
            "field-notes",
            "draft",
            ["orphan-note", "arctic", "acoustic"],
            """
Preliminary field memo from the Fram Strait winter mooring test: underside sea-ice keels introduced an unexpected 6.5 dB scatter floor at 11 kHz. Not yet integrated into the AbyssLink-v3 compiled wiki page — flagged intentionally so the LLM Wiki lint pass detects an unindexed orphan raw source.
""",
            {"entity": "orphan-arctic-memo"},
        ),
    ]
    for slug, title, date, dom, st, tags, body, meta in extra_docs:
        manifest.append(write_doc(idx, slug, title, date, dom, st, tags, body, meta))
        idx += 1

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "corpus_manifest.json").write_text(json.dumps({
        "company": "Vespera Maritime Systems",
        "total_raw_articles": len(manifest),
        "vehicles": VEHICLES,
        "protocols": PROTOCOLS,
        "standards": STANDARDS,
        "vendors": VENDORS,
        "articles": manifest,
    }, indent=2), encoding="utf-8")
    print(f"Generated {len(manifest)} raw markdown articles in {RAW_DIR}")


if __name__ == "__main__":
    main()
