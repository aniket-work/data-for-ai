---
type: Metric
title: Recall and false negative rate
description: Recall is the share of days that ended in a failure within 7 days that the model flagged. False negative rate is 1 minus recall.
tags: [model, quality]
semantic_model: /models/tarnwick_pdm.semantic_model.yaml
semantic_model_version: sha256:14bb2254e3f904be6ab515b7a8e40a46cf00da55e4788be6ddf7989ae5b99155
x-tarnwick-metric: recall
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Compute them with [`recall`](/models/tarnwick_pdm.semantic_model.yaml#metric:recall) and [`false_negative_rate`](/models/tarnwick_pdm.semantic_model.yaml#metric:false_negative_rate). Recall is what the plant cares about: a missed failure is a surprise stop. The floor in [POL-MDL-03](../policies/pol-mdl-03.md) is 0.70 over a 30-day window. [`missed_failures`](/models/tarnwick_pdm.semantic_model.yaml#metric:missed_failures) counts failure events that the model had not flagged in the 7 days before.
