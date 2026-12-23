---
slug: protocol-hydropulse-2
title: "HydroPulse-2 — Telemetry Protocol"
category: protocol
last_compiled: 2026-04-05
sources_count: 2
contradictions_reconciled: 1
---

# HydroPulse-2 — Telemetry Protocol

**HydroPulse-2** is a subsea telemetry protocol operating over Mid-frequency chirp acoustic telemetry (24-36 kHz).

## Authoritative 2026 Parameters
- **Current operational throughput:** **14.4 kbps** (effective 2026-03-02; supersedes 2025 baseline of 18.0 kbps).
- **Operational range:** **4.2 km**.
- **Security:** AES-256-GCM.
- **Fleet vehicles using HydroPulse-2:** [[vehicle-pelagos-7|Pelagos-7]].

> [!warning] Reconciled Superseding Change
> Throughput superseded: 18.0 kbps (2025-04-18) -> **14.4 kbps** (2026-03-02). Reason: Shipping-lane ambient noise floor increased guard interval in Firmware 2.4.

Cross-references: [[fleet-overview]], [[superseding-advisories]].

## Compiled Sources (2)
- `raw/015_hydropulse-2_spec_2025.md`
- `raw/016_hydropulse-2_revision_2026.md`
