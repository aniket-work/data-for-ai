---
type: Metric
title: Sensor averages
description: Average vibration (mm/s RMS), temperature (degC) and pressure (bar), from the hourly readings.
tags: [sensors]
semantic_model: /models/tarnwick_pdm.semantic_model.yaml
semantic_model_version: sha256:14bb2254e3f904be6ab515b7a8e40a46cf00da55e4788be6ddf7989ae5b99155
x-tarnwick-metric: avg_vibration_mm_s
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Use [`avg_vibration_mm_s`](/models/tarnwick_pdm.semantic_model.yaml#metric:avg_vibration_mm_s), [`avg_temperature_c`](/models/tarnwick_pdm.semantic_model.yaml#metric:avg_temperature_c) and [`avg_pressure_bar`](/models/tarnwick_pdm.semantic_model.yaml#metric:avg_pressure_bar). Judge vibration against [POL-VIB-01](../policies/pol-vib-01.md). Temperature and pressure have no fixed alarm level in this bundle, only drift rules.
