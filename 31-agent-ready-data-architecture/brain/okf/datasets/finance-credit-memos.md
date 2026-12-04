---
type: DuckDB Table
title: Finance ledger - credit memos
description: Credits issued against posted invoices for damage, returns and pricing corrections.
resource: duckdb://finance/ledger.credit_memos
tags: [finance, credits, revenue]
x-quillfield-owner: team:finance-controllership
x-quillfield-source-system: finance-ledger
x-quillfield-refresh: daily batch load at 02:10 UTC
generated: { by: "human:finance-data-steward", at: "2026-09-02T15:00:00Z" }
verified:
  - { by: "human:finance-controller", at: "2026-09-03T10:00:00Z" }
  - { by: "process:ledger-nightly-load", at: "2026-10-06T02:10:00Z" }
status: stable
stale_after: "2026-10-07T04:10:00Z"
---

Each credit memo reduces recognized revenue of the invoice it references. Joined to [invoices](finance-invoices.md) on `invoice_id`.

# Schema

| Column | Type | Description |
|---|---|---|
| `memo_id` | VARCHAR | Credit memo identifier. |
| `invoice_id` | VARCHAR | Invoice being credited. |
| `customer_id` | VARCHAR | Customer. |
| `memo_date` | DATE | Date the credit was issued. |
| `amount` | DECIMAL | Credit amount, excluding tax. |
| `reason` | VARCHAR | Damage, return or pricing correction. |
