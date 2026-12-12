---
type: Policy
title: POL-RST-02 Restricted and PEP customers
description: No customer-level figures may be reported for customers flagged restricted or politically exposed (PEP). They stay inside aggregate totals only.
tags: [governance, compliance]
x-larkhaven-rule: { id: POL-RST-02, kind: withhold_rows, flags: [is_restricted, is_pep] }
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

If a ranked list would include such a customer, the row is removed and the answer says that one or more customers were withheld under this policy. Do not hint at who they are.
