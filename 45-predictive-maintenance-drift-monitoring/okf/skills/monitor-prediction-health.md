---
type: Skill
title: Monitor prediction health
description: Guidance for AI agents - how to combine the NVIDIA Auto Ontology-style ontology, the Apache Ossie semantic model and this OKF bundle to monitor a failure-prediction model.
tags: [skill, agent]
generated: { by: "human:reliability-engineering-lead", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:maintenance-manager", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-06-30T00:00:00Z"
---

1. Read the policies first: [vibration](../policies/pol-vib-01.md), [drift](../policies/pol-drf-02.md), [model health](../policies/pol-mdl-03.md), [alerts](../policies/pol-alt-04.md).
2. Fleet scan: query predicted risk, accuracy and recall through the Ossie metrics. Never compute them from raw tables.
3. Sensor scan: query the three drift scores and the average vibration per machine. Compare with the thresholds.
4. Investigate the worst machine: ask the ontology for its components, sensors, failures and maintenance, and for the failure modes that match the sensor pattern.
5. Quote only numbers returned by the semantic model or the ontology. Add the cost of the stops with the values in the business context.
6. Write the maintenance alert and the retraining recommendation using the playbooks.
