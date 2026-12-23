---
title: Vespera Maritime Systems — LLM Wiki Master Index
last_compiled: 2026-04-05
compiled_pages: 21
raw_sources_indexed: 95
---

# Vespera Maritime Systems — Wiki Index

> **Query Entry Point:** Read this index first (zero vector database required), pick 1–3 relevant `[[pages]]`, and follow their `[[wikilinks]]`.

## Synthesis
- [[fleet-overview|Vespera Fleet Overview & Cross-Reference Matrix]] — Master cross-reference of all 4 AUVs, shared batteries (LFP-Subsea-900), shared protocols (AbyssLink-v3), compliance, and endurance rankings.
- [[superseding-advisories|2026 Superseding Engineering Advisories Ledger]] — Complete ledger of all 10 reconciled 2026 depth, thermal, and protocol throughput changes superseding 2025 raw baselines.

## Vehicle
- [[vehicle-nautilus-iv|Nautilus-IV — Compiled Platform Page]] — Deep-trench bathymetry AUV; current depth 5400m (was 6000m), thermal 52C (was 58C), uses AbyssLink-v3, LFP-Subsea-900, DNV-AUV-Class-B, Boreal Subsea Forge.
- [[vehicle-pelagos-7|Pelagos-7 — Compiled Platform Page]] — Continental shelf cable-inspection AUV; current depth 2800m (was 3200m), thermal 54C (was 60C), uses HydroPulse-2, NMC-Marine-650, ICPC-Rec-14, Nordic Buoyancy Works.
- [[vehicle-trenchrunner-x|TrenchRunner-X — Compiled Platform Page]] — Hadal-zone autonomous cable-repair AUV; current depth 8800m (was 9500m), thermal 49C (was 55C), uses AbyssLink-v3, LFP-Subsea-900, IMO-Subsea-2025, Kuroshio Precision Ceramics.
- [[vehicle-siren-2|Siren-2 — Compiled Platform Page]] — High-speed optical telemetry relay glider; current depth 1800m (was 1800m), thermal 56C (was 62C), uses LumenPipe-400G, SolidState-Ocean-420, ICPC-Rec-14, Solstice Photonics Lab.

## Protocol
- [[protocol-abysslink-v3|AbyssLink-v3 — Telemetry Protocol]] — Low-frequency acoustic modem (8-14 kHz); revised 2026 throughput 3.6 kbps (was 4.8 kbps), range 12.5 km, used by Nautilus-IV, TrenchRunner-X.
- [[protocol-hydropulse-2|HydroPulse-2 — Telemetry Protocol]] — Mid-frequency chirp acoustic telemetry (24-36 kHz); revised 2026 throughput 14.4 kbps (was 18.0 kbps), range 4.2 km, used by Pelagos-7.
- [[protocol-lumenpipe-400g|LumenPipe-400G — Telemetry Protocol]] — Blue-green 450nm free-space subsea optical link; revised 2026 throughput 280 Mbps (was 400 Mbps), range 0.12 km, used by Siren-2.

## Incident
- [[incident-inc_19_trenchrunner|Incident #19: TrenchRunner-X Bulkhead Micro-Fatigue]] — Field incident on trenchrunner-x; linked to superseding 2026 advisories and vendor root-cause.
- [[incident-inc_20_pelagos_foam|Incident #20: Pelagos-7 Syntactic Foam Moisture Drift]] — Field incident on pelagos-7; linked to superseding 2026 advisories and vendor root-cause.
- [[incident-inc_21_siren_laser|Incident #21: Siren-2 Optical Laser Wavelength Drift]] — Field incident on siren-2; linked to superseding 2026 advisories and vendor root-cause.
- [[incident-inc_22_nautilus_fec|Incident #22: Nautilus-IV Multipath Acoustic Dropouts]] — Field incident on nautilus-iv; linked to superseding 2026 advisories and vendor root-cause.

## Compliance
- [[compliance-dnv-auv-class-b|DNV-AUV-Class-B — Compliance Standard]] — Audit every 180 days; covers Nautilus-IV; rule: Mandatory ultrasonic bulkhead weld scan every 25 dives beyond 4,000 meters.
- [[compliance-icpc-rec-14|ICPC-Rec-14 — Compliance Standard]] — Audit every 90 days; covers Pelagos-7, Siren-2; rule: Minimum 2.5 meter horizontal standoff from energized repeaters during autonomous inspection.
- [[compliance-imo-subsea-2025|IMO-Subsea-2025 — Compliance Standard]] — Audit every 120 days; covers TrenchRunner-X; rule: Dual independent burn-wire drop weights triggered automatically on 180-second watchdog timeout.

## Vendor
- [[vendor-boreal-subsea-forge|Boreal Subsea Forge — Tier-1 Supplier]] — Supplies Ti-6Al-4V Titanium Sphere for Nautilus-IV; lead time 45 days, SLA 120 PPM.
- [[vendor-nordic-buoyancy-works|Nordic Buoyancy Works — Tier-1 Supplier]] — Supplies Syntactic Foam SF-850 Composite for Pelagos-7; lead time 28 days, SLA 250 PPM.
- [[vendor-kuroshio-precision-ceramics|Kuroshio Precision Ceramics — Tier-1 Supplier]] — Supplies Ceramic Sphere CS-9 Alumina for TrenchRunner-X; lead time 62 days, SLA 85 PPM.
- [[vendor-solstice-photonics-lab|Solstice Photonics Lab — Tier-1 Supplier]] — Supplies 450nm Blue-Green Optical Transceiver for Siren-2; lead time 34 days, SLA 140 PPM.

## Governance
- [[knowledge-governance|Engineering Knowledge Ops & Lint Policy]] — Defines the immutable raw/, compiled wiki/, and weekly lint governance policy.
