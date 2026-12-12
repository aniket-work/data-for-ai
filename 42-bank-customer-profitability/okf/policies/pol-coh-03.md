---
type: Policy
title: POL-COH-03 Minimum cohort size
description: Profitability for a group of individual customers is reported only when the group has at least 10 customers.
tags: [governance, privacy]
x-larkhaven-rule: { id: POL-COH-03, kind: min_cohort, min_customers: 10, applies_to: [individual] }
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

Small groups of people can be re-identified. Groups below 10 are suppressed and the answer suggests a wider grouping.
