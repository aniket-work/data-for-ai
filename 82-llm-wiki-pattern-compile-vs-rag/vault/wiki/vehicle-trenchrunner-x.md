---
slug: vehicle-trenchrunner-x
title: "TrenchRunner-X — Compiled Platform Page"
category: vehicle
last_compiled: 2026-04-05
sources_count: 20
contradictions_reconciled: 2
---

# TrenchRunner-X — Compiled Platform Page

**TrenchRunner-X** is Vespera Maritime Systems' Hadal-zone autonomous cable-repair AUV. See also [[fleet-overview]] and [[superseding-advisories]].

## Current Authoritative Specifications (2026)
| Parameter | Authoritative 2026 Value | Superseded 2025 Baseline |
|---|---|---|
| Maximum Dive Depth | **8800 meters** (2026-02-18) | 9500 meters |
| Continuous Thermal Ceiling | **49 C** (2026-03-19) | 55 C |
| Mission Endurance | **96 hours** | 96 hours |
| Pressure Hull | Ceramic Sphere CS-9 Alumina | Same |
| Battery Pack | **LFP-Subsea-900** | Same |

## Linked Subsystems & Dependencies
- **Telemetry Protocol:** [[protocol-abysslink-v3|AbyssLink-v3]]
- **Governing Compliance:** [[compliance-imo-subsea-2025|IMO-Subsea-2025]]
- **Tier-1 Hull/Optics Supplier:** [[vendor-kuroshio-precision-ceramics|Kuroshio Precision Ceramics]]
- **Field Incidents:** [[incident-inc_19_trenchrunner]]

## Contradictions Reconciled During Compile
> [!warning] Reconciled Superseding Change
> Depth rating superseded: 9500m (2025-01-19) -> **8800m** (2026-02-18). Reason: Incident #19 pressure-cycling audit reduced operational safety ceiling by 700 meters.

> [!warning] Reconciled Superseding Change
> Thermal ceiling superseded: 55C (2025-06-12) -> **49C** (2026-03-19). Reason: Ceramic hull lower thermal conductivity required stricter thermal derating (FA-2026-07).


## Operational Calibration Coverage
Synthesized from 20 raw records including 16 subsystem calibration & proof-test logs (sonar, ballast, battery cycling, pressure seal, INS alignment, acoustic multipath, watchdog failsafe, and deck recovery).

## Compiled Sources (20)
- `raw/003_trenchrunner-x_baseline_spec_2025.md`
- `raw/007_trenchrunner-x_depth_bulletin_2026.md`
- `raw/011_trenchrunner-x_thermal_advisory_2026.md`
- `raw/026_inc_19_trenchrunner.md`
- `raw/032_trenchrunner-x_sonar-calibration.md`
- `raw/036_trenchrunner-x_ballast-trim.md`
- `raw/040_trenchrunner-x_battery-cycling.md`
- `raw/044_trenchrunner-x_pressure-seal.md`
- `raw/048_trenchrunner-x_ins-alignment.md`
- `raw/052_trenchrunner-x_acoustic-multipath.md`
- `raw/056_trenchrunner-x_thruster-cavitation.md`
- `raw/060_trenchrunner-x_firmware-watchdog.md`
- *(+8 additional operational logs in `raw/`)*
