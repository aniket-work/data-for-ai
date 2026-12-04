---
type: DuckDB Table
title: Finance ledger - customer terms
description: Credit limits, contract margins and payment terms per customer. Confidential, Finance only.
resource: duckdb://finance/ledger.customer_terms
tags: [finance, customers, confidential]
x-quillfield-owner: team:finance-controllership
x-quillfield-source-system: finance-ledger
x-quillfield-classification: { credit_limit: confidential, contract_margin_pct: confidential, payment_terms: internal }
generated: { by: "human:finance-data-steward", at: "2026-09-02T15:00:00Z" }
verified: { by: "human:finance-controller", at: "2026-09-03T10:00:00Z" }
status: stable
stale_after: "2026-10-07T04:10:00Z"
---

Commercial terms negotiated with each customer. `credit_limit` and `contract_margin_pct` are confidential: only agents whose Agent Data Contract allows them may read these columns, and the policy engine enforces it.

# Schema

| Column | Type | Description |
|---|---|---|
| `customer_id` | VARCHAR | Customer. |
| `credit_limit` | DECIMAL | Approved credit limit. Confidential. |
| `contract_margin_pct` | DECIMAL | Negotiated gross margin. Confidential. |
| `payment_terms` | VARCHAR | For example Net 30. |
