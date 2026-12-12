---
type: Context
title: How Tarnwick makes money and what a stopped machine costs
description: Tarnwick Precision Works machines hydraulic valve bodies and drive-shaft blanks for agricultural equipment makers. Three lines, eight monitored machines, and a cost per lost minute for each line.
tags: [business, downtime]
x-tarnwick-rule: { id: CTX-COST-01, kind: downtime_cost_usd_per_min, per_line: { L1: 120, L2: 85, L3: 40 } }
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Tarnwick runs three lines: Stamping (L1), CNC Machining (L2) and Finishing and Utilities (L3). Customers pay penalties for late shipments, so a lost minute is expensive.

Cost of one lost production minute (fictional planning values): L1 120 USD, L2 85 USD, L3 40 USD.

A planned bearing replacement takes about 90 minutes of machine time. An unplanned spindle seizure takes about 480 minutes (teardown, new spindle cartridge, re-alignment). Use these two numbers when you explain why an early inspection pays for itself.
