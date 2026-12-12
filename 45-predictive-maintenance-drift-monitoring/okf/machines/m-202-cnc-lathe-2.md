---
type: Asset
title: M-202 CNC Lathe 2
description: CNC lathe on the machining line L2. Only one other lathe (M-203) can take its drive-shaft work, and M-203 has little spare capacity.
tags: [machine, cnc, critical]
x-tarnwick-rule: { id: ASSET-M202, kind: asset_context, machine_id: M-202, line: L2, criticality: high, spindle_bearing_component: C-202-A }
resource: duckdb://tarnwick/main/machines
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

M-202 turns drive-shaft blanks. Its drive-end spindle bearing (component C-202-A) is monitored by a vibration sensor and its spindle motor (C-202-B) by a temperature sensor.

If M-202 stops, work moves to M-203, which has little spare capacity. Treat M-202 as high criticality. Use [POL-ALT-04](../policies/pol-alt-04.md) for priorities.
