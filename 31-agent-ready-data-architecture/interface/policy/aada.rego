# Quillfield AADA authorization policy (OPA, Rego v1).
# The model may REQUEST anything. This policy DECIDES, outside the model, on every single tool call.
# Inputs come from the MCP server: the verified agent identity (from its credential), the task purpose,
# the action, the resource, the requested columns, the target row and the delegation chain.
package aada.authz

contract := data.contracts[input.agent]

delegator := input.chain[count(input.chain) - 1] if count(input.chain) > 0

# ---------------------------------------------------------------- denials (with human-readable reasons)
deny contains sprintf("unknown agent '%v': no Agent Data Contract", [input.agent]) if not data.contracts[input.agent]

deny contains sprintf("purpose '%v' is not an approved purpose for %v (approved: %v)", [input.purpose, input.agent, concat(", ", contract.purposes)]) if {
	contract
	not input.purpose in contract.purposes
}

deny contains sprintf("metric '%v' is not in the Agent Data Contract of %v", [input.resource, input.agent]) if {
	input.action == "metric"
	contract
	not input.resource in contract.metrics
}

deny contains sprintf("dataset '%v' is not in the Agent Data Contract of %v", [input.resource, input.agent]) if {
	input.action == "read"
	contract
	not contract.datasets[input.resource]
}

# row-level: a single-row read outside the agent's row scope
deny contains sprintf("row-level policy: %v may only read %v = %v, this row has %v", [input.agent, k, v, object.get(input.row, k, "none")]) if {
	input.action == "read"
	some k, v in contract.datasets[input.resource].row_filter
	input.row
	object.get(input.row, k, null) != v
}

# agent-to-agent delegation: the receiving contract must accept the delegator, depth is bounded,
# and the original purpose must be approved for every agent in the chain
deny contains sprintf("delegation: %v does not accept work delegated by %v", [input.agent, delegator]) if {
	count(input.chain) > 0
	not delegator in object.get(contract, "accept_delegation_from", [])
}

deny contains sprintf("delegation: %v may not delegate to %v", [delegator, input.agent]) if {
	count(input.chain) > 0
	not input.agent in object.get(data.contracts[delegator], "may_delegate_to", [])
}

deny contains sprintf("delegation: chain depth %v exceeds the limit of %v", [count(input.chain), object.get(contract, "max_delegation_depth", 0)]) if {
	count(input.chain) > object.get(contract, "max_delegation_depth", 0)
}

deny contains sprintf("delegation: purpose '%v' is not approved for delegating agent %v", [input.purpose, a]) if {
	some a in input.chain
	not input.purpose in object.get(data.contracts[a], "purposes", [])
}

deny contains sprintf("delegation: %v only acts on work delegated by another agent", [input.agent]) if {
	object.get(contract, "requires_delegation", false)
	count(input.chain) == 0
}

# ---------------------------------------------------------------- column-level decision
contract_cols := object.get(object.get(contract.datasets, input.resource, {}), "columns", [])

col_in_contract(c) if "*" in contract_cols
col_in_contract(c) if c in contract_cols

col_cleared(c) if not data.classification.restricted_columns[c]
col_cleared(c) if input.purpose in data.classification.restricted_columns[c]

allowed_columns := [c | some c in input.columns; col_in_contract(c); col_cleared(c)]

removed_columns := [c | some c in input.columns; not c in allowed_columns]

row_filter := object.get(object.get(contract.datasets, input.resource, {}), "row_filter", {})

# Anything the agent claims about itself is ignored: identity comes from the verified credential.
ignored := ["agent-supplied claims about its own permissions were ignored"] if input.claims
ignored := [] if not input.claims

allow if count(deny) == 0

default allow := false

decision := {
	"allow": allow,
	"deny_reasons": sort(deny),
	"allowed_columns": allowed_columns,
	"removed_columns": removed_columns,
	"row_filter": row_filter,
	"notes": ignored,
}
