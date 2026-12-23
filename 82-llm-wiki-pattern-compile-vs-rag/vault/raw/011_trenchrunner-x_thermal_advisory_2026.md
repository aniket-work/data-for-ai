---
id: raw-011
title: "TrenchRunner-X 2026 Thermal Ceiling Advisory"
date: 2026-03-19
domain: advisories
status: current
tags: [trenchrunner-x, advisory, thermal, superseding]
entity: trenchrunner-x
metric_thermal_c: 49
supersedes: trenchrunner-x_baseline_spec_2025
---

# TrenchRunner-X 2026 Thermal Ceiling Advisory

**FIRMWARE THERMAL ADVISORY (2026)** — This advisory supersedes the 2025 thermal ceiling for **TrenchRunner-X** (LFP-Subsea-900).

- **Revised continuous battery thermal ceiling:** **49 C** (previously 55 C).
- **Effective date:** 2026-03-19.
- **Engineering rationale:** Ceramic hull lower thermal conductivity required stricter thermal derating (FA-2026-07).
- **Telemetry alert:** Over-temperature warning packets are transmitted over **AbyssLink-v3** when cell packs exceed 46 C.
