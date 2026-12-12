---
type: Table
title: Customers
description: Customer master with segment, region, personal data and the is_pep / is_restricted governance flags.
resource: sqlite://larkhaven/main/customers
x-larkhaven-owner: team:customer-data
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

Personal data rules: [POL-PII-01](../policies/pol-pii-01.md). Flags: [POL-RST-02](../policies/pol-rst-02.md).
