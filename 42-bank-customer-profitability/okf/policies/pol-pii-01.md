---
type: Policy
title: POL-PII-01 Personal data redaction
description: Agents must never show the email, phone or name of an individual (Retail or Private Banking) customer. Business customer names may be shown.
tags: [governance, privacy]
x-larkhaven-rule: { id: POL-PII-01, kind: mask, fields: [email, phone], individual_name_field: display_name, individual_types: [individual] }
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

Individual customers are shown by customer id only. Questions that ask for contact details are refused, even when the data exists in the [customers table](../tables/customers.md).
