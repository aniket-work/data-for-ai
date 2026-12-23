---
slug: superseding-advisories
title: "2026 Superseding Engineering Advisories Ledger"
category: synthesis
last_compiled: 2026-04-05
sources_count: 11
contradictions_reconciled: 0
---

# 2026 Superseding Engineering Advisories Ledger

This compiled ledger reconciles all **10 superseding 2026 engineering bulletins** that override older 2025 raw baseline specifications.

| Entity | Metric | Superseded 2025 | Authoritative 2026 | Effective | Engineering Rationale |
|---|---|---|---|---|---|
| [[vehicle-nautilus-iv|Nautilus-IV]] | Dive Depth | 6000m | **5400m** | 2026-02-18 | Acoustic bulkhead micro-fatigue observed during TrenchRunner-X Incident #19 |
| [[vehicle-nautilus-iv|Nautilus-IV]] | Thermal Ceiling | 58C | **52C** | 2026-03-05 | Firmware Advisory FA-2026-04 lowered continuous cell ceiling to extend cycle life by 40% |
| [[vehicle-pelagos-7|Pelagos-7]] | Dive Depth | 3200m | **2800m** | 2026-01-29 | Syntactic foam water-ingress margin tightened after North Sea winter deployment |
| [[vehicle-pelagos-7|Pelagos-7]] | Thermal Ceiling | 60C | **54C** | 2026-02-25 | NMC-Marine-650 separator drift mitigation bulletin EB-2026-11 |
| [[vehicle-trenchrunner-x|TrenchRunner-X]] | Dive Depth | 9500m | **8800m** | 2026-02-18 | Incident #19 pressure-cycling audit reduced operational safety ceiling by 700 meters |
| [[vehicle-trenchrunner-x|TrenchRunner-X]] | Thermal Ceiling | 55C | **49C** | 2026-03-19 | Ceramic hull lower thermal conductivity required stricter thermal derating (FA-2026-07) |
| [[vehicle-siren-2|Siren-2]] | Thermal Ceiling | 62C | **56C** | 2026-03-22 | Optical laser transceiver drift above 56C prompted FA-2026-09 |
| [[protocol-abysslink-v3|AbyssLink-v3]] | Throughput | 4.8 kbps | **3.6 kbps** | 2026-02-10 | Forward error correction overhead raised from 15% to 35% to eliminate multipath packet drops |
| [[protocol-hydropulse-2|HydroPulse-2]] | Throughput | 18.0 kbps | **14.4 kbps** | 2026-03-02 | Shipping-lane ambient noise floor increased guard interval in Firmware 2.4 |
| [[protocol-lumenpipe-400g|LumenPipe-400G]] | Throughput | 400 Mbps | **280 Mbps** | 2026-03-15 | Turbidity adaptive modulation capped nominal throughput at 280 Mbps in coastal waters |

Related: [[fleet-overview]], [[incident-inc_19_trenchrunner]], [[incident-inc_20_pelagos_foam]], [[incident-inc_21_siren_laser]], [[incident-inc_22_nautilus_fec]].

## Compiled Sources (11)
- `raw/005_nautilus-iv_depth_bulletin_2026.md`
- `raw/006_pelagos-7_depth_bulletin_2026.md`
- `raw/007_trenchrunner-x_depth_bulletin_2026.md`
- `raw/008_siren-2_depth_bulletin_2026.md`
- `raw/009_nautilus-iv_thermal_advisory_2026.md`
- `raw/010_pelagos-7_thermal_advisory_2026.md`
- `raw/011_trenchrunner-x_thermal_advisory_2026.md`
- `raw/012_siren-2_thermal_advisory_2026.md`
- `raw/014_abysslink-v3_revision_2026.md`
- `raw/016_hydropulse-2_revision_2026.md`
- `raw/018_lumenpipe-400g_revision_2026.md`
