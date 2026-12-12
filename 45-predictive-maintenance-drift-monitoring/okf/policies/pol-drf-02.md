---
type: Policy
title: POL-DRF-02 Drift thresholds
description: PSI under 0.10 is stable, 0.10 to 0.25 is moderate (watch), over 0.25 is significant (investigate).
tags: [threshold, drift]
x-tarnwick-rule: { id: POL-DRF-02, kind: psi_threshold, watch: 0.10, significant: 0.25 }
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

A significant score on a sensor means the model is now seeing data unlike its training data. It does not say the machine is unhealthy. It says the model's output cannot be trusted for that machine until the cause is understood. Open an investigation within 5 working days of the first significant day.
