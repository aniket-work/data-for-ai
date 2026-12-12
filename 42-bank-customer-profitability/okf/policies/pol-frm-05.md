---
type: Policy
title: POL-FRM-05 Approved profitability formula
description: Customer profitability is total revenue minus total cost, with revenue and cost each aggregated on its own. Only the Apache Ossie metric net_profit may be used.
tags: [governance, finance, formula]
x-larkhaven-rule: { id: POL-FRM-05, kind: approved_metrics, metrics: [net_profit, net_margin_pct, total_revenue, total_cost, interest_income, fee_income, funding_cost, servicing_cost, credit_provision, customer_count] }
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

net_profit = (interest income + fee income) - (funding cost + servicing cost + credit provision).

Joining revenue lines and cost lines to accounts in one query multiplies rows and inflates both sides. Aggregate each fact on its own first.
