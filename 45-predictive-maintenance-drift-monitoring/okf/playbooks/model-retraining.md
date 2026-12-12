---
type: Playbook
title: Retrain a drifted failure model
description: How to retrain the failure model after a sensor drift - which feature drifted, which window to use, which labels to add, and the gates before promotion.
tags: [playbook, model]
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

1. Name the drifted feature and the size of the shift against the training baseline (mean, maximum, PSI).
2. Window: the last 120 days, so the drift period is in the training data. Hold out the last 14 days for testing in time order.
3. Re-label: add every failure and micro-stop of the drift period with its failure mode, so the new model sees what a wearing bearing looks like.
4. Make the features shift-robust: include vibration relative to the machine's own 30-day baseline and its 7-day slope, not only the absolute level. Tree models cannot extrapolate beyond the range they saw.
5. Run the new model in shadow for 14 days next to the old one. Promote only if the gates in [POL-RTR-06](../policies/pol-rtr-06.md) pass.
