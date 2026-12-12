---
type: Policy
title: POL-ALT-04 Alert priority and response time
description: P1 inspect within 24 hours (vibration critical). P2 inspect within 5 working days (vibration warning). P3 add to the next planned maintenance and watch daily (significant drift below the warning level). A model-blind machine moves up one level.
tags: [alert, rule]
x-tarnwick-rule: { id: POL-ALT-04, kind: alert_matrix, p1_hours: 24, p2_days: 5, levels: [P3, P2, P1] }
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

The alert names the machine, the component, the threshold that was breached and the inspection to do. Use the cost values from [Tarnwick context](../business/tarnwick-context.md) to show what the stops cost so far. The inspection list is in [Investigate rising vibration](../playbooks/rca-rising-vibration.md).
