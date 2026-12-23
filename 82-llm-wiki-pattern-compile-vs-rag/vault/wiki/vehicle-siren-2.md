---
slug: vehicle-siren-2
title: "Siren-2 — Compiled Platform Page"
category: vehicle
last_compiled: 2026-04-05
sources_count: 20
contradictions_reconciled: 1
---

# Siren-2 — Compiled Platform Page

**Siren-2** is Vespera Maritime Systems' High-speed optical telemetry relay glider. See also [[fleet-overview]] and [[superseding-advisories]].

## Current Authoritative Specifications (2026)
| Parameter | Authoritative 2026 Value | Superseded 2025 Baseline |
|---|---|---|
| Maximum Dive Depth | **1800 meters** (2026-01-10) | 1800 meters |
| Continuous Thermal Ceiling | **56 C** (2026-03-22) | 62 C |
| Mission Endurance | **120 hours** | 120 hours |
| Pressure Hull | Carbon-Epoxy Filament CE-400 | Same |
| Battery Pack | **SolidState-Ocean-420** | Same |

## Linked Subsystems & Dependencies
- **Telemetry Protocol:** [[protocol-lumenpipe-400g|LumenPipe-400G]]
- **Governing Compliance:** [[compliance-icpc-rec-14|ICPC-Rec-14]]
- **Tier-1 Hull/Optics Supplier:** [[vendor-solstice-photonics-lab|Solstice Photonics Lab]]
- **Field Incidents:** [[incident-inc_21_siren_laser]]

## Contradictions Reconciled During Compile
> [!warning] Reconciled Superseding Change
> Thermal ceiling superseded: 62C (2025-08-15) -> **56C** (2026-03-22). Reason: Optical laser transceiver drift above 56C prompted FA-2026-09.


## Operational Calibration Coverage
Synthesized from 20 raw records including 16 subsystem calibration & proof-test logs (sonar, ballast, battery cycling, pressure seal, INS alignment, acoustic multipath, watchdog failsafe, and deck recovery).

## Compiled Sources (20)
- `raw/004_siren-2_baseline_spec_2025.md`
- `raw/008_siren-2_depth_bulletin_2026.md`
- `raw/012_siren-2_thermal_advisory_2026.md`
- `raw/028_inc_21_siren_laser.md`
- `raw/033_siren-2_sonar-calibration.md`
- `raw/037_siren-2_ballast-trim.md`
- `raw/041_siren-2_battery-cycling.md`
- `raw/045_siren-2_pressure-seal.md`
- `raw/049_siren-2_ins-alignment.md`
- `raw/053_siren-2_acoustic-multipath.md`
- `raw/057_siren-2_thruster-cavitation.md`
- `raw/061_siren-2_firmware-watchdog.md`
- *(+8 additional operational logs in `raw/`)*
