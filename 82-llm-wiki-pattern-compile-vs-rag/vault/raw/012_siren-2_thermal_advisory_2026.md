---
id: raw-012
title: "Siren-2 2026 Thermal Ceiling Advisory"
date: 2026-03-22
domain: advisories
status: current
tags: [siren-2, advisory, thermal, superseding]
entity: siren-2
metric_thermal_c: 56
supersedes: siren-2_baseline_spec_2025
---

# Siren-2 2026 Thermal Ceiling Advisory

**FIRMWARE THERMAL ADVISORY (2026)** — This advisory supersedes the 2025 thermal ceiling for **Siren-2** (SolidState-Ocean-420).

- **Revised continuous battery thermal ceiling:** **56 C** (previously 62 C).
- **Effective date:** 2026-03-22.
- **Engineering rationale:** Optical laser transceiver drift above 56C prompted FA-2026-09.
- **Telemetry alert:** Over-temperature warning packets are transmitted over **LumenPipe-400G** when cell packs exceed 53 C.
