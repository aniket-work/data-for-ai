---
okf_version: "0.3"
title: Tarnwick Precision Works - predictive maintenance knowledge
description: Business context, metric definitions, operational rules, thresholds and interpretation guidelines for monitoring failure predictions and sensor drift at Tarnwick Precision Works (fictional). Read this before judging any machine or model.
license: Apache-2.0
---

# Business context

* [How Tarnwick makes money and what a stopped machine costs](business/tarnwick-context.md) - Lines, products, cost of a lost minute.
* [M-202 CNC Lathe 2](machines/m-202-cnc-lathe-2.md) - A bottleneck machine on the CNC line.

# Metrics (linked to the Apache Ossie semantic model)

* [Prediction accuracy](metrics/prediction-accuracy.md) - Why accuracy alone hides missed failures.
* [Recall and false negative rate](metrics/recall.md) - The metric that tells you whether the model still sees failures.
* [Failure rate](metrics/failure-rate.md) - Failures per 1,000 machine-days.
* [Sensor averages](metrics/sensor-averages.md) - Vibration, temperature and pressure levels.
* [Drift scores](metrics/drift-scores.md) - Population stability index per sensor type.

# Operational rules and thresholds

* [POL-VIB-01 Vibration severity thresholds](policies/pol-vib-01.md) - Warning 2.8 mm/s, critical 4.5 mm/s RMS.
* [POL-DRF-02 Drift thresholds](policies/pol-drf-02.md) - PSI 0.10 and 0.25.
* [POL-MDL-03 Model health rules](policies/pol-mdl-03.md) - Accuracy and recall floors, and the model-blind rule.
* [POL-ALT-04 Alert priority and response time](policies/pol-alt-04.md) - P1, P2, P3.
* [POL-TMP-05 Temperature and the seasons](policies/pol-tmp-05.md) - When temperature drift is not a work order.
* [POL-RTR-06 Retraining rule](policies/pol-rtr-06.md) - When and how the model is retrained.

# Playbooks

* [Investigate rising vibration](playbooks/rca-rising-vibration.md) - Root-cause steps and the inspection list.
* [Retrain a drifted failure model](playbooks/model-retraining.md) - Window, re-labeling, validation gates.

# Skills

* [Monitor prediction health](skills/monitor-prediction-health.md) - Step-by-step guidance for AI agents.
