---
okf_version: "0.3"
title: Quillfield Medical Supply knowledge bundle
description: Context for AI agents about Quillfield's finance ledger, order management system, revenue metrics and customer contracts. Read this before touching any data.
license: Apache-2.0
---

# Datasets

* [Finance ledger: invoices](datasets/finance-invoices.md) - One row per invoice. The `revenue` column is gross, not recognized revenue.
* [Finance ledger: credit memos](datasets/finance-credit-memos.md) - Credits issued against posted invoices.
* [Finance ledger: customer terms](datasets/finance-customer-terms.md) - Credit limits and contract margins. Confidential.
* [Order management: orders](datasets/oms-orders.md) - Live sales orders from the order management API.
* [Order management: customers](datasets/oms-customers.md) - Customer master with region and contacts. Contains personal data.

# Metrics

* [Net revenue (certified)](metrics/net-revenue.md) - Finance's recognized revenue. Formal definition lives in the Apache Ossie model.
* [Sales bookings](metrics/sales-bookings.md) - Sales' view of revenue: value of orders booked. Not recognized revenue.

# Documents

* [Revenue recognition policy REV-01](documents/revenue-recognition-policy.md) - How Finance recognizes revenue.
* [St. Aurelia Health master supply agreement](documents/st-aurelia-msa-2026.md) - Signed contract, including the volume rebate.
* [St. Aurelia Health amendment (draft)](documents/st-aurelia-amendment-draft.md) - Unsigned proposal. Not in force.
