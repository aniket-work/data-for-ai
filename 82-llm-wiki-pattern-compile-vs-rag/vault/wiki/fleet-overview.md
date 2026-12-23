---
slug: fleet-overview
title: "Vespera Fleet Overview & Cross-Reference Matrix"
category: synthesis
last_compiled: 2026-04-05
sources_count: 1
contradictions_reconciled: 0
---

# Vespera Fleet Overview & Cross-Reference Matrix

**Vespera Maritime Systems** operates four autonomous subsea vehicles compiled from 96 raw engineering sources.

## Authoritative 2026 Fleet Comparison
| Vehicle | Role | 2026 Depth | 2026 Thermal | Endurance | Protocol | Battery | Compliance | Vendor |
|---|---|---|---|---|---|---|---|---|
| [[vehicle-nautilus-iv|Nautilus-IV]] | Deep-trench bathymetry | **5,400 m** | **52 C** | 72 h | [[protocol-abysslink-v3|AbyssLink-v3]] | LFP-Subsea-900 | [[compliance-dnv-auv-class-b|DNV-AUV-Class-B]] | [[vendor-boreal-subsea-forge|Boreal Subsea Forge]] |
| [[vehicle-pelagos-7|Pelagos-7]] | Shelf cable inspection | **2,800 m** | **54 C** | 48 h | [[protocol-hydropulse-2|HydroPulse-2]] | NMC-Marine-650 | [[compliance-icpc-rec-14|ICPC-Rec-14]] | [[vendor-nordic-buoyancy-works|Nordic Buoyancy Works]] |
| [[vehicle-trenchrunner-x|TrenchRunner-X]] | Hadal cable repair | **8,800 m** | **49 C** | 96 h | [[protocol-abysslink-v3|AbyssLink-v3]] | LFP-Subsea-900 | [[compliance-imo-subsea-2025|IMO-Subsea-2025]] | [[vendor-kuroshio-precision-ceramics|Kuroshio Precision Ceramics]] |
| [[vehicle-siren-2|Siren-2]] | Optical relay glider | **1,800 m** | **56 C** | 120 h | [[protocol-lumenpipe-400g|LumenPipe-400G]] | SolidState-Ocean-420 | [[compliance-icpc-rec-14|ICPC-Rec-14]] | [[vendor-solstice-photonics-lab|Solstice Photonics Lab]] |

## Shared Component Cross-References
- **LFP-Subsea-900 Battery Pack:** shared by [[vehicle-nautilus-iv|Nautilus-IV]] and [[vehicle-trenchrunner-x|TrenchRunner-X]].
- **[[protocol-abysslink-v3|AbyssLink-v3]] Protocol (3.6 kbps):** shared by [[vehicle-nautilus-iv|Nautilus-IV]] and [[vehicle-trenchrunner-x|TrenchRunner-X]].
- **[[compliance-icpc-rec-14|ICPC-Rec-14]] Compliance:** shared by [[vehicle-pelagos-7|Pelagos-7]] and [[vehicle-siren-2|Siren-2]].
- **Endurance Ranking:** [[vehicle-siren-2|Siren-2]] (120h) > [[vehicle-trenchrunner-x|TrenchRunner-X]] (96h) > [[vehicle-nautilus-iv|Nautilus-IV]] (72h) > [[vehicle-pelagos-7|Pelagos-7]] (48h).

## Compiled Sources (1)
- `raw/094_fleet_cross_reference_matrix.md`
