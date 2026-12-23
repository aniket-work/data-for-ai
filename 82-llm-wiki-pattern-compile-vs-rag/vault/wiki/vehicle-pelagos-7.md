---
slug: vehicle-pelagos-7
title: "Pelagos-7 — Compiled Platform Page"
category: vehicle
last_compiled: 2026-04-05
sources_count: 20
contradictions_reconciled: 2
---

# Pelagos-7 — Compiled Platform Page

**Pelagos-7** is Vespera Maritime Systems' Continental shelf cable-inspection AUV. See also [[fleet-overview]] and [[superseding-advisories]].

## Current Authoritative Specifications (2026)
| Parameter | Authoritative 2026 Value | Superseded 2025 Baseline |
|---|---|---|
| Maximum Dive Depth | **2800 meters** (2026-01-29) | 3200 meters |
| Continuous Thermal Ceiling | **54 C** (2026-02-25) | 60 C |
| Mission Endurance | **48 hours** | 48 hours |
| Pressure Hull | Syntactic Foam SF-850 Composite | Same |
| Battery Pack | **NMC-Marine-650** | Same |

## Linked Subsystems & Dependencies
- **Telemetry Protocol:** [[protocol-hydropulse-2|HydroPulse-2]]
- **Governing Compliance:** [[compliance-icpc-rec-14|ICPC-Rec-14]]
- **Tier-1 Hull/Optics Supplier:** [[vendor-nordic-buoyancy-works|Nordic Buoyancy Works]]
- **Field Incidents:** [[incident-inc_20_pelagos_foam]]

## Contradictions Reconciled During Compile
> [!warning] Reconciled Superseding Change
> Depth rating superseded: 3200m (2025-02-20) -> **2800m** (2026-01-29). Reason: Syntactic foam water-ingress margin tightened after North Sea winter deployment.

> [!warning] Reconciled Superseding Change
> Thermal ceiling superseded: 60C (2025-05-02) -> **54C** (2026-02-25). Reason: NMC-Marine-650 separator drift mitigation bulletin EB-2026-11.


## Operational Calibration Coverage
Synthesized from 20 raw records including 16 subsystem calibration & proof-test logs (sonar, ballast, battery cycling, pressure seal, INS alignment, acoustic multipath, watchdog failsafe, and deck recovery).

## Compiled Sources (20)
- `raw/002_pelagos-7_baseline_spec_2025.md`
- `raw/006_pelagos-7_depth_bulletin_2026.md`
- `raw/010_pelagos-7_thermal_advisory_2026.md`
- `raw/027_inc_20_pelagos_foam.md`
- `raw/031_pelagos-7_sonar-calibration.md`
- `raw/035_pelagos-7_ballast-trim.md`
- `raw/039_pelagos-7_battery-cycling.md`
- `raw/043_pelagos-7_pressure-seal.md`
- `raw/047_pelagos-7_ins-alignment.md`
- `raw/051_pelagos-7_acoustic-multipath.md`
- `raw/055_pelagos-7_thruster-cavitation.md`
- `raw/059_pelagos-7_firmware-watchdog.md`
- *(+8 additional operational logs in `raw/`)*
