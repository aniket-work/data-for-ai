---
type: Policy
title: POL-TMP-05 Temperature and the seasons
description: A temperature drift on its own is advisory. Do not open a work order for temperature drift unless vibration or pressure also drift on the same machine, or the machine runs hotter than the fleet trend.
tags: [rule, temperature]
x-tarnwick-rule: { id: POL-TMP-05, kind: advisory_when_alone, sensor: temperature }
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Workshop air cools through autumn, and machines that breathe workshop air (the air compressor most of all) read cooler. That moves the temperature PSI without any fault. A temperature drift that comes with a vibration drift on the same component is different: friction heat follows bearing wear.
