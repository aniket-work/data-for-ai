---
slug: vehicle-nautilus-iv
title: "Nautilus-IV — Compiled Platform Page"
category: vehicle
last_compiled: 2026-04-05
sources_count: 20
contradictions_reconciled: 2
---

# Nautilus-IV — Compiled Platform Page

**Nautilus-IV** is Vespera Maritime Systems' Deep-trench bathymetry AUV. See also [[fleet-overview]] and [[superseding-advisories]].

## Current Authoritative Specifications (2026)
| Parameter | Authoritative 2026 Value | Superseded 2025 Baseline |
|---|---|---|
| Maximum Dive Depth | **5400 meters** (2026-02-18) | 6000 meters |
| Continuous Thermal Ceiling | **52 C** (2026-03-05) | 58 C |
| Mission Endurance | **72 hours** | 72 hours |
| Pressure Hull | Ti-6Al-4V Titanium Sphere | Same |
| Battery Pack | **LFP-Subsea-900** | Same |

## Linked Subsystems & Dependencies
- **Telemetry Protocol:** [[protocol-abysslink-v3|AbyssLink-v3]]
- **Governing Compliance:** [[compliance-dnv-auv-class-b|DNV-AUV-Class-B]]
- **Tier-1 Hull/Optics Supplier:** [[vendor-boreal-subsea-forge|Boreal Subsea Forge]]
- **Field Incidents:** [[incident-inc_22_nautilus_fec]]

## Contradictions Reconciled During Compile
> [!warning] Reconciled Superseding Change
> Depth rating superseded: 6000m (2025-03-14) -> **5400m** (2026-02-18). Reason: Acoustic bulkhead micro-fatigue observed during TrenchRunner-X Incident #19.

> [!warning] Reconciled Superseding Change
> Thermal ceiling superseded: 58C (2025-04-10) -> **52C** (2026-03-05). Reason: Firmware Advisory FA-2026-04 lowered continuous cell ceiling to extend cycle life by 40%.


## Operational Calibration Coverage
Synthesized from 20 raw records including 16 subsystem calibration & proof-test logs (sonar, ballast, battery cycling, pressure seal, INS alignment, acoustic multipath, watchdog failsafe, and deck recovery).

## Compiled Sources (20)
- `raw/001_nautilus-iv_baseline_spec_2025.md`
- `raw/005_nautilus-iv_depth_bulletin_2026.md`
- `raw/009_nautilus-iv_thermal_advisory_2026.md`
- `raw/029_inc_22_nautilus_fec.md`
- `raw/030_nautilus-iv_sonar-calibration.md`
- `raw/034_nautilus-iv_ballast-trim.md`
- `raw/038_nautilus-iv_battery-cycling.md`
- `raw/042_nautilus-iv_pressure-seal.md`
- `raw/046_nautilus-iv_ins-alignment.md`
- `raw/050_nautilus-iv_acoustic-multipath.md`
- `raw/054_nautilus-iv_thruster-cavitation.md`
- `raw/058_nautilus-iv_firmware-watchdog.md`
- *(+8 additional operational logs in `raw/`)*
