---
type: DuckDB Table
title: Finance ledger - invoices
description: One row per customer invoice in the finance ledger. The legacy column named revenue is the gross invoice total, not recognized revenue.
resource: duckdb://finance/ledger.invoices
tags: [finance, invoices, revenue, ledger]
x-quillfield-owner: team:finance-controllership
x-quillfield-source-system: finance-ledger
x-quillfield-refresh: daily batch load at 02:10 UTC
x-quillfield-semantic-model: ossie://quillfield_finance/invoices
generated: { by: "human:finance-data-steward", at: "2026-09-02T15:00:00Z" }
verified:
  - { by: "human:finance-controller", at: "2026-09-03T10:00:00Z" }
  - { by: "process:ledger-nightly-load", at: "2026-10-06T02:10:00Z" }
status: stable
stale_after: "2026-10-07T04:10:00Z"
sources:
  - id: rev-policy
    resource: /documents/revenue-recognition-policy.md
    title: Revenue recognition policy REV-01
    author: "team:finance-controllership"
    last_modified: "2026-01-15T00:00:00Z"
---

The system of record for billed amounts. Owned by Finance Controllership and loaded nightly from the ERP.

**Warning for agents:** `revenue` is `product_amount + freight_amount + tax_amount`. It includes sales tax and freight, void invoices and the intercompany account. Do not sum it to answer revenue questions. Use the certified [net revenue](../metrics/net-revenue.md) metric instead.[^rev-policy]

# Schema

| Column | Type | Description |
|---|---|---|
| `invoice_id` | VARCHAR | Invoice identifier. |
| `order_id` | VARCHAR | Sales order in the [order management system](oms-orders.md). |
| `customer_id` | VARCHAR | Customer in the [customer master](oms-customers.md). |
| `invoice_date` | DATE | Date the invoice was issued (at shipment). |
| `delivered_date` | DATE | Delivery confirmation date. Revenue is recognized on this date. |
| `product_amount` | DECIMAL | Goods value, excluding tax and freight. |
| `freight_amount` | DECIMAL | Freight billed to the customer. |
| `tax_amount` | DECIMAL | Sales tax collected on behalf of tax authorities. |
| `revenue` | DECIMAL | Legacy gross total. Not recognized revenue. |
| `status` | VARCHAR | `posted` or `void`. |
| `is_intercompany` | BOOLEAN | True for shipments to Quillfield's own logistics unit. |

# Joins

Credits come from [credit memos](finance-credit-memos.md) on `invoice_id`.

[^rev-policy]: Revenue recognition policy REV-01
