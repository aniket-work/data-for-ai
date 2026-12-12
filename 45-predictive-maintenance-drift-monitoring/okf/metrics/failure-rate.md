---
type: Metric
title: Failure rate
description: Failure events (breakdowns and micro-stops) per 1,000 machine-days.
tags: [reliability]
semantic_model: /models/tarnwick_pdm.semantic_model.yaml
semantic_model_version: sha256:14bb2254e3f904be6ab515b7a8e40a46cf00da55e4788be6ddf7989ae5b99155
x-tarnwick-metric: failure_rate
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

Compute it with [`failure_rate`](/models/tarnwick_pdm.semantic_model.yaml#metric:failure_rate). It counts both breakdowns and micro-stops, because a micro-stop that repeats is the early form of a breakdown. Compare a machine with its line, never with another line.
