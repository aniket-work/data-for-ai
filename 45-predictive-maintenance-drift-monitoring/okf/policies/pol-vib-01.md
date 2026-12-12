---
type: Policy
title: POL-VIB-01 Vibration severity thresholds
description: Plant vibration limits in mm/s RMS. Warning at 2.8 (zone B to C), critical at 4.5 (zone C to D). Based on the zone boundaries in ISO 10816-3 and ISO 20816-3 for medium machines (15 to 300 kW) on rigid mountings.
tags: [threshold, vibration]
x-tarnwick-rule: { id: POL-VIB-01, kind: vibration_threshold, unit: mm/s RMS, warn: 2.8, critical: 4.5, standard: "ISO 20816-3 group 2 rigid" }
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Daily average vibration at or above 2.8 mm/s RMS is a warning. At or above 4.5 it is critical: the bearing or its mounting is in the zone where damage can start. The boundaries come from the vibration severity zones of the ISO machine vibration standards; check the current edition before using them for acceptance testing. See [POL-ALT-04](pol-alt-04.md) for the response.
