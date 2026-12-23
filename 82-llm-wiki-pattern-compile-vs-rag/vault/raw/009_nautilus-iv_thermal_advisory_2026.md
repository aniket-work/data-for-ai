---
id: raw-009
title: "Nautilus-IV 2026 Thermal Ceiling Advisory"
date: 2026-03-05
domain: advisories
status: current
tags: [nautilus-iv, advisory, thermal, superseding]
entity: nautilus-iv
metric_thermal_c: 52
supersedes: nautilus-iv_baseline_spec_2025
---

# Nautilus-IV 2026 Thermal Ceiling Advisory

**FIRMWARE THERMAL ADVISORY (2026)** — This advisory supersedes the 2025 thermal ceiling for **Nautilus-IV** (LFP-Subsea-900).

- **Revised continuous battery thermal ceiling:** **52 C** (previously 58 C).
- **Effective date:** 2026-03-05.
- **Engineering rationale:** Firmware Advisory FA-2026-04 lowered continuous cell ceiling to extend cycle life by 40%.
- **Telemetry alert:** Over-temperature warning packets are transmitted over **AbyssLink-v3** when cell packs exceed 49 C.
