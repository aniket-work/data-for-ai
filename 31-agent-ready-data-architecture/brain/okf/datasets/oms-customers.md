---
type: API Endpoint
title: Order management - customers
description: Customer master with region, segment, account manager and contact details. Contains personal data.
resource: http://127.0.0.1:5062/customers
tags: [customers, master-data, pii, live]
x-quillfield-owner: team:sales-operations
x-quillfield-source-system: order-management
x-quillfield-classification: { contact_name: internal, contact_phone: personal }
generated: { by: "human:sales-ops-analyst", at: "2026-08-20T13:00:00Z" }
verified: { by: "human:sales-ops-lead", at: "2026-08-21T09:00:00Z" }
status: stable
---

One row per customer. `contact_phone` is personal data: only agents with the `customer_support` purpose may read it.

# Schema

| Field | Type | Description |
|---|---|---|
| `customer_id` | string | Customer. |
| `name` | string | Legal name. |
| `region` | string | `East` or `West`. Customer Ops agents are scoped by region. |
| `segment` | string | Hospital, Clinic, Lab or Internal. |
| `account_manager` | string | Sales owner. |
| `contact_name` | string | Purchasing contact. |
| `contact_phone` | string | Personal data. |
