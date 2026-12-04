---
type: Metric
title: Sales bookings
description: Sales' view of revenue - the value of non-cancelled orders on their booking date, including freight. Used for quota, not for financial reporting.
tags: [sales, bookings]
x-quillfield-owner: team:sales-operations
x-quillfield-semantic-definition: ossie://quillfield_finance/sales_bookings
generated: { by: "human:sales-ops-analyst", at: "2026-08-20T13:00:00Z" }
verified: { by: "human:sales-ops-lead", at: "2026-08-21T09:00:00Z" }
status: stable
---

Sales calls this number "revenue" in pipeline reviews. It is counted when an order is booked, includes freight, and includes orders that have not shipped yet. Finance does not report it.

Built from [orders](../datasets/oms-orders.md). Compare with [net revenue](net-revenue.md).
