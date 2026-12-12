---
type: Policy
title: POL-RTR-06 Retraining rule
description: Retrain when a drift score is significant for 14 days and recall over 30 days is under 0.70. Use the last 120 days including the drift period, hold out the last 14 days, run in shadow for 14 days, promote only if recall is at least 0.80 and accuracy at least 0.95.
tags: [model, retraining]
x-tarnwick-rule: { id: POL-RTR-06, kind: retraining, drift_days: 14, recall_floor: 0.70, window_days: 120, holdout_days: 14, shadow_days: 14, promote_recall: 0.80, promote_accuracy: 0.95 }
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Details and the re-labeling step are in [Retrain a drifted failure model](../playbooks/model-retraining.md). The model that is running today (pdm-gbt-2.3) was trained on May 2026 and has never been retrained.
