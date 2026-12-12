---
type: Metric
title: Prediction accuracy
description: Share of daily predictions whose flag matched what happened in the next 7 days. It is computed only for predictions whose 7-day horizon is complete.
tags: [model, quality]
semantic_model: /models/tarnwick_pdm.semantic_model.yaml
semantic_model_version: sha256:14bb2254e3f904be6ab515b7a8e40a46cf00da55e4788be6ddf7989ae5b99155
x-tarnwick-metric: prediction_accuracy
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Compute it with [`prediction_accuracy`](/models/tarnwick_pdm.semantic_model.yaml#metric:prediction_accuracy). Failures are rare (a few percent of days), so a model that never raises a flag still looks about 95 percent accurate or better. Accuracy is a floor check, not a quality score. Always read it next to [recall](recall.md). The floor in [POL-MDL-03](../policies/pol-mdl-03.md) is 0.95.
