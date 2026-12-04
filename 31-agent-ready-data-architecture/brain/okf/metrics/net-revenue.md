---
type: Metric
title: Net revenue (certified)
description: Finance's recognized revenue - goods value of posted, delivered, external invoices, net of credit memos. Excludes tax, freight and intercompany.
tags: [finance, revenue, certified]
x-quillfield-owner: team:finance-controllership
x-quillfield-semantic-definition: ossie://quillfield_finance/net_revenue
generated: { by: "human:finance-data-steward", at: "2026-09-02T15:00:00Z" }
verified: { by: "human:finance-controller", at: "2026-09-03T10:00:00Z" }
status: stable
sources:
  - id: rev-policy
    resource: /documents/revenue-recognition-policy.md
    title: Revenue recognition policy REV-01
    author: "team:finance-controllership"
---

The number the CFO reports. When anyone asks for "revenue" without saying otherwise, this is the one to use.

This card gives the context: who owns it, why it exists, and where it comes from. The formal calculation (measures, filters, time dimension) lives in the Apache Ossie semantic model `quillfield_finance`, metric `net_revenue`. Agents should compute it through that definition, never by summing a column called `revenue`.[^rev-policy]

Not the same as [sales bookings](sales-bookings.md), which counts orders when they are booked.

Built from [invoices](../datasets/finance-invoices.md) and [credit memos](../datasets/finance-credit-memos.md).

[^rev-policy]: Revenue recognition policy REV-01
