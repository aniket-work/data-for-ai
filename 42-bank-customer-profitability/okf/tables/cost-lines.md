---
type: Table
title: Cost lines
description: One row per account, month and cost component (funding_cost, servicing_cost, credit_provision).
resource: sqlite://larkhaven/main/cost_lines
x-larkhaven-owner: team:finance-data
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

Feeds the Apache Ossie dataset cost_lines. Funding cost follows [POL-COF-04](../policies/pol-cof-04.md).
