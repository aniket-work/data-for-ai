---
type: Policy
title: POL-MDL-03 Model health rules
description: Accuracy floor 0.95 and recall floor 0.70 over 30 days. A machine is model-blind when a sensor drift score is significant while the model's average predicted risk stays under 0.20.
tags: [model, rule]
x-tarnwick-rule: { id: POL-MDL-03, kind: model_health, accuracy_floor: 0.95, recall_floor: 0.70, window_days: 30, blind_prob_max: 0.20 }
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

When a machine is model-blind, trust the sensors and the thresholds over the model. Raise the alert priority by one level (see [POL-ALT-04](pol-alt-04.md)) and start [retraining](pol-rtr-06.md). Do not wait for the model to react: a model trained on May data cannot extrapolate beyond the vibration range it saw.
