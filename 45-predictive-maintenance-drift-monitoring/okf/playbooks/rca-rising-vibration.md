---
type: Playbook
title: Investigate rising vibration
description: Root-cause steps and the inspection list for a machine whose vibration is rising, using the ontology to find the component and the failure mode.
tags: [playbook, vibration]
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

1. Find the sensor, the component it monitors and the machine (ontology: `monitors`, `mountedOn`).
2. Check the sibling sensors on the same component. Vibration up, then temperature up, pressure flat points to bearing wear (ontology failure mode *Spindle bearing wear*).
3. Check the load. Did the production schedule change? Compare with the other machines on the line.
4. Check the maintenance log for the component. When was it last inspected, and what was found?
5. Check the failures caused by the component (ontology: `causedBy`). Repeating micro-stops with growing downtime point to the same fault.

Inspection list for a spindle bearing: bearing temperature with a handheld probe, spindle runout, lubrication condition and quantity, mounting bolt torque, a vibration spectrum for bearing defect frequencies. Plan the bearing swap before the machine seizes.
