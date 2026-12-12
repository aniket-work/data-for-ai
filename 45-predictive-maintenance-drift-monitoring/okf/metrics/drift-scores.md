---
type: Metric
title: Drift scores
description: Population stability index (PSI) of the last 14 days of readings against the model's training window (May 2026), per sensor type.
tags: [drift, model]
semantic_model: /models/tarnwick_pdm.semantic_model.yaml
semantic_model_version: sha256:14bb2254e3f904be6ab515b7a8e40a46cf00da55e4788be6ddf7989ae5b99155
x-tarnwick-metric: vibration_drift_score
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

PSI measures how far today's readings have moved from what the model saw in training: [`vibration_drift_score`](/models/tarnwick_pdm.semantic_model.yaml#metric:vibration_drift_score), [`temp_drift_score`](/models/tarnwick_pdm.semantic_model.yaml#metric:temp_drift_score), [`pressure_drift_score`](/models/tarnwick_pdm.semantic_model.yaml#metric:pressure_drift_score). PSI is capped by the bins: when every reading falls above the highest training value, the score stops growing. Read [`vibration_shift_pct`](/models/tarnwick_pdm.semantic_model.yaml#metric:vibration_shift_pct) for how far the level has moved. Thresholds: [POL-DRF-02](../policies/pol-drf-02.md).
