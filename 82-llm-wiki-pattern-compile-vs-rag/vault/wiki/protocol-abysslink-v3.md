---
slug: protocol-abysslink-v3
title: "AbyssLink-v3 — Telemetry Protocol"
category: protocol
last_compiled: 2026-04-05
sources_count: 2
contradictions_reconciled: 1
---

# AbyssLink-v3 — Telemetry Protocol

**AbyssLink-v3** is a subsea telemetry protocol operating over Low-frequency acoustic modem (8-14 kHz).

## Authoritative 2026 Parameters
- **Current operational throughput:** **3.6 kbps** (effective 2026-02-10; supersedes 2025 baseline of 4.8 kbps).
- **Operational range:** **12.5 km**.
- **Security:** ChaCha20-Poly1305 acoustic frame auth.
- **Fleet vehicles using AbyssLink-v3:** [[vehicle-nautilus-iv|Nautilus-IV]], [[vehicle-trenchrunner-x|TrenchRunner-X]].

> [!warning] Reconciled Superseding Change
> Throughput superseded: 4.8 kbps (2025-03-01) -> **3.6 kbps** (2026-02-10). Reason: Forward error correction overhead raised from 15% to 35% to eliminate multipath packet drops.

Cross-references: [[fleet-overview]], [[superseding-advisories]].

## Compiled Sources (2)
- `raw/013_abysslink-v3_spec_2025.md`
- `raw/014_abysslink-v3_revision_2026.md`
