---
type: Skill
title: Answer a profitability question
description: Guidance for AI agents - how to combine the Apache Ossie semantic model, the Ossie ontology and this bundle.
tags: [skill, agent]
generated: { by: "human:finance-data-steward", at: "2026-10-01T14:00:00Z" }
verified:
  - { by: "human:head-of-customer-analytics", at: "2026-10-03T09:00:00Z" }
status: stable
stale_after: "2027-03-31T00:00:00Z"
---

1. Map the question to ontology concepts (Customer, CustomerSegment, BankingProduct, RevenueStream, CostComponent).
2. Pick only approved metrics from [POL-FRM-05](../policies/pol-frm-05.md) and group by fields from the semantic model.
3. Check every policy before running the query, and again on the result rows.
4. To explain why a customer is profitable, break net profit down by product, revenue stream and cost component.
5. Quote only numbers returned by the semantic query, and add the caveat from [POL-COF-04](../policies/pol-cof-04.md).
