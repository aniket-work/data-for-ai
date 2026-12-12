---
type: Table
title: Revenue lines
description: One row per account, month and revenue stream (interest_income, fee_income).
resource: sqlite://larkhaven/main/revenue_lines
x-larkhaven-owner: team:finance-data
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

Feeds the Apache Ossie dataset revenue_lines. Joins to accounts on account_id.
