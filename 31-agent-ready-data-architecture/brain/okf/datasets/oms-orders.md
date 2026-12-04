---
type: API Endpoint
title: Order management - orders
description: Live sales orders served by the order management system's REST API. Sales Operations owns it.
resource: http://127.0.0.1:5062/orders
tags: [sales, orders, bookings, live]
x-quillfield-owner: team:sales-operations
x-quillfield-source-system: order-management
x-quillfield-refresh: live (event-driven, under 5 minutes)
generated: { by: "human:sales-ops-analyst", at: "2026-08-20T13:00:00Z" }
verified:
  - { by: "human:sales-ops-lead", at: "2026-08-21T09:00:00Z" }
status: stable
---

The operational system where orders are booked, shipped and delivered. The data stays here: agents read it through the API, it is never copied into the ledger.

# Schema

| Field | Type | Description |
|---|---|---|
| `order_id` | string | Sales order. |
| `customer_id` | string | Customer. |
| `order_date` | date | Booking date. Sales counts bookings on this date. |
| `status` | string | `booked`, `shipped`, `delivered` or `cancelled`. |
| `order_total` | number | Goods plus freight, excluding tax. |
| `region` | string | `East` or `West`. |
