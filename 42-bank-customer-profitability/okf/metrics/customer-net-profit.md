---
type: Metric
title: Customer net profit
description: The approved customer profitability number for Larkhaven Bank - total revenue minus total cost for a customer, over a period.
tags: [finance, profitability, certified]
x-larkhaven-owner: team:customer-analytics
x-larkhaven-semantic-definition: ossie://larkhaven_profitability/net_profit
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
sources:
  - id: frm
    resource: /policies/pol-frm-05.md
    title: POL-FRM-05 Approved profitability formula
---

When anyone asks which customers are "most profitable", "best" or "most valuable", use this metric.

Revenue is [interest income and fee income](../tables/revenue-lines.md). Cost is [funding cost, servicing cost and credit provision](../tables/cost-lines.md). The calculation lives in the Apache Ossie model larkhaven_profitability, metric net_profit. Never compute profit from a balance, from the number of accounts, or from revenue alone.[^frm]

Always state the funding basis, see [POL-COF-04](../policies/pol-cof-04.md).

[^frm]: POL-FRM-05 Approved profitability formula
