---
okf_version: "0.3"
title: Larkhaven Bank customer profitability
description: Business context, metric definitions, reporting policies and agent guidance for customer profitability at Larkhaven Bank (fictional). Read this before answering any profitability question.
license: Apache-2.0
---

# Metrics

* [Customer net profit](metrics/customer-net-profit.md) - The approved profitability number: revenue minus cost, computed only through the Apache Ossie metric net_profit.
* [Net margin](metrics/net-margin.md) - Net profit as a share of revenue.

# Policies

* [POL-PII-01 Personal data redaction](policies/pol-pii-01.md) - Never show email, phone or names of individual customers.
* [POL-RST-02 Restricted and PEP customers](policies/pol-rst-02.md) - No customer-level figures for restricted or politically exposed customers.
* [POL-COH-03 Minimum cohort size](policies/pol-coh-03.md) - Individual-customer segments are reported only for groups of 10 or more.
* [POL-COF-04 Cost of funds caveat](policies/pol-cof-04.md) - Every profitability answer states the funding rate basis.
* [POL-FRM-05 Approved formula](policies/pol-frm-05.md) - Profit = total revenue minus total cost. No other formula.

# Tables

* [Revenue lines](tables/revenue-lines.md) - Monthly interest and fee income per account.
* [Cost lines](tables/cost-lines.md) - Monthly funding, servicing and credit provision cost per account.
* [Customers](tables/customers.md) - Customer master. Contains personal data and governance flags.

# Skills

* [Answer a profitability question](skills/answer-profitability-question.md) - Step-by-step guidance for AI agents.
