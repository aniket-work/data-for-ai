# LLM Wiki Lint Report (2026-04-15)

- **Raw sources audited:** 96
- **Compiled wiki pages audited:** 21
- **Contradictions detected & reconciled:** 10
- **Unindexed orphan raw files:** 1
- **Stale wiki pages (newer raw source):** 1
- **Broken `[[wikilinks]]`:** 0

## Action Items Flagged by Lint
- **[ORPHAN RAW]** `096_orphan_field_memo_arctic_drift.md` (2026-04-14): Unlinked Field Memo: Arctic Ice-Keel Acoustic Scatter Observation -> Run ingest on raw/096_orphan_field_memo_arctic_drift.md and link from wiki/index.md
- **[STALE PAGE]** `wiki/vehicle-nautilus-iv.md` (compiled 2026-04-05) is older than `raw/090_nautilus-iv_post-dive-qa.md` (2026-04-12)

## Reconciled Contradictions (Superseded 2025 vs 2026)
- `[[protocol-abysslink-v3]]`: Throughput superseded: 4.8 kbps (2025-03-01) -> **3.6 kbps** (2026-02-10). Reason: Forward error correction overhead raised from 15% to 35% to eliminate multipath packet drops.
- `[[protocol-hydropulse-2]]`: Throughput superseded: 18.0 kbps (2025-04-18) -> **14.4 kbps** (2026-03-02). Reason: Shipping-lane ambient noise floor increased guard interval in Firmware 2.4.
- `[[protocol-lumenpipe-400g]]`: Throughput superseded: 400 Mbps (2025-06-05) -> **280 Mbps** (2026-03-15). Reason: Turbidity adaptive modulation capped nominal throughput at 280 Mbps in coastal waters.
- `[[vehicle-nautilus-iv]]`: Depth rating superseded: 6000m (2025-03-14) -> **5400m** (2026-02-18). Reason: Acoustic bulkhead micro-fatigue observed during TrenchRunner-X Incident #19.
- `[[vehicle-nautilus-iv]]`: Thermal ceiling superseded: 58C (2025-04-10) -> **52C** (2026-03-05). Reason: Firmware Advisory FA-2026-04 lowered continuous cell ceiling to extend cycle life by 40%.
- `[[vehicle-pelagos-7]]`: Depth rating superseded: 3200m (2025-02-20) -> **2800m** (2026-01-29). Reason: Syntactic foam water-ingress margin tightened after North Sea winter deployment.
- `[[vehicle-pelagos-7]]`: Thermal ceiling superseded: 60C (2025-05-02) -> **54C** (2026-02-25). Reason: NMC-Marine-650 separator drift mitigation bulletin EB-2026-11.
- `[[vehicle-siren-2]]`: Thermal ceiling superseded: 62C (2025-08-15) -> **56C** (2026-03-22). Reason: Optical laser transceiver drift above 56C prompted FA-2026-09.
- `[[vehicle-trenchrunner-x]]`: Depth rating superseded: 9500m (2025-01-19) -> **8800m** (2026-02-18). Reason: Incident #19 pressure-cycling audit reduced operational safety ceiling by 700 meters.
- `[[vehicle-trenchrunner-x]]`: Thermal ceiling superseded: 55C (2025-06-12) -> **49C** (2026-03-19). Reason: Ceramic hull lower thermal conductivity required stricter thermal derating (FA-2026-07).
