---
id: raw-010
title: "Pelagos-7 2026 Thermal Ceiling Advisory"
date: 2026-02-25
domain: advisories
status: current
tags: [pelagos-7, advisory, thermal, superseding]
entity: pelagos-7
metric_thermal_c: 54
supersedes: pelagos-7_baseline_spec_2025
---

# Pelagos-7 2026 Thermal Ceiling Advisory

**FIRMWARE THERMAL ADVISORY (2026)** — This advisory supersedes the 2025 thermal ceiling for **Pelagos-7** (NMC-Marine-650).

- **Revised continuous battery thermal ceiling:** **54 C** (previously 60 C).
- **Effective date:** 2026-02-25.
- **Engineering rationale:** NMC-Marine-650 separator drift mitigation bulletin EB-2026-11.
- **Telemetry alert:** Over-temperature warning packets are transmitted over **HydroPulse-2** when cell packs exceed 51 C.
