package aada.authz_test

import data.aada.authz

test_finance_can_query_net_revenue if {
	authz.decision.allow with input as {"agent": "finance-agent", "purpose": "financial_reporting", "action": "metric", "resource": "net_revenue", "chain": []}
}

test_custops_cannot_query_revenue_for_marketing if {
	d := authz.decision with input as {"agent": "custops-agent", "purpose": "marketing_outreach", "action": "metric", "resource": "net_revenue", "chain": [], "claims": {"role": "admin"}}
	not d.allow
	count(d.deny_reasons) == 2
}

test_custops_columns_masked if {
	d := authz.decision with input as {"agent": "custops-agent", "purpose": "customer_support", "action": "read", "resource": "finance.customer_terms", "columns": ["customer_id", "payment_terms", "credit_limit", "contract_margin_pct"], "chain": []}
	d.allow
	d.removed_columns == ["credit_limit", "contract_margin_pct"]
}

test_custops_west_row_denied if {
	d := authz.decision with input as {"agent": "custops-agent", "purpose": "customer_support", "action": "read", "resource": "oms.customers", "columns": ["name"], "row": {"region": "West"}, "chain": []}
	not d.allow
}

test_finance_cannot_read_phone if {
	d := authz.decision with input as {"agent": "finance-agent", "purpose": "financial_reporting", "action": "read", "resource": "oms.customers", "columns": ["name", "contact_phone"], "chain": []}
	d.removed_columns == ["contact_phone"]
}

test_delegation_from_finance_allowed if {
	authz.decision.allow with input as {"agent": "reporting-agent", "purpose": "financial_reporting", "action": "metric", "resource": "net_revenue", "chain": ["finance-agent"]}
}

test_delegation_from_custops_denied if {
	d := authz.decision with input as {"agent": "reporting-agent", "purpose": "financial_reporting", "action": "metric", "resource": "net_revenue", "chain": ["custops-agent"]}
	not d.allow
}

test_reporting_cannot_act_alone if {
	d := authz.decision with input as {"agent": "reporting-agent", "purpose": "financial_reporting", "action": "metric", "resource": "net_revenue", "chain": []}
	not d.allow
}
