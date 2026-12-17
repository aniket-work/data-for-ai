"""policy_engine.py: turns VERIFIED identity claims into a session context and a data policy.

Deny by default: unknown roles, unregistered agents, wrong purposes, inflated clearances or regions are refused.
"""
from __future__ import annotations

from dataclasses import dataclass, field

REGIONS = {"us-east", "us-west", "eu-west"}
CLEARANCE_ORDER = ["standard", "confidential", "audit_all"]
REGISTERED_AGENTS = {"agent.credit-copilot-01"}
TIMEOUT_MS = 3000

ROLES = {
    "regional_analyst": dict(label="Regional Analyst", views={"loans", "borrowers", "support_notes"}, scope="own_region",
                             max_clearance="standard", purposes={"portfolio_review"}, max_rows=50,
                             blocked_columns={"bank_iban", "compensation_usd", "compensation_band"}),
    "regional_manager": dict(label="Regional Manager", views={"loans", "borrowers", "support_notes", "employees"}, scope="own_region",
                             max_clearance="confidential", purposes={"portfolio_review", "team_planning"}, max_rows=100,
                             blocked_columns={"bank_iban", "compensation_usd"}),
    "compliance_auditor": dict(label="Compliance Auditor", views={"loans", "borrowers", "support_notes", "employees"}, scope="all_regions",
                               max_clearance="audit_all", purposes={"compliance_audit"}, max_rows=200,
                               blocked_columns={"bank_iban"}),
}


class PolicyError(Exception):
    """Raised when verified claims still do not earn access."""


@dataclass
class SessionContext:
    sub: str
    role: str
    region: str
    department: str
    clearance: str
    agent_id: str
    purpose: str
    views: set = field(default_factory=set)
    blocked_columns: set = field(default_factory=set)
    max_rows: int = 50
    timeout_ms: int = TIMEOUT_MS

    def db_claims(self) -> dict:
        """The claims the database policies read (signed again by the gateway before they reach PostgreSQL)."""
        return dict(sub=self.sub, role=self.role, region=self.region, department=self.department,
                    clearance=self.clearance, agent_id=self.agent_id, purpose=self.purpose)


def evaluate(claims: dict) -> SessionContext:
    role = ROLES.get(claims["role"])
    if role is None:
        raise PolicyError(f"unknown role {claims['role']!r}")
    if claims["agent_id"] not in REGISTERED_AGENTS:
        raise PolicyError(f"agent {claims['agent_id']!r} is not registered")
    if claims["purpose"] not in role["purposes"]:
        raise PolicyError(f"purpose {claims['purpose']!r} not allowed for {claims['role']}")
    if claims["clearance"] not in CLEARANCE_ORDER or CLEARANCE_ORDER.index(claims["clearance"]) > CLEARANCE_ORDER.index(role["max_clearance"]):
        raise PolicyError(f"clearance {claims['clearance']!r} exceeds the maximum for {claims['role']}")
    if role["scope"] == "own_region" and claims["region"] not in REGIONS:
        raise PolicyError(f"region {claims['region']!r} not allowed for {claims['role']}")
    if role["scope"] == "all_regions" and claims["region"] != "*":
        raise PolicyError("all-region roles must carry region '*'")
    return SessionContext(sub=claims["sub"], role=claims["role"], region=claims["region"], department=claims["department"],
                          clearance=claims["clearance"], agent_id=claims["agent_id"], purpose=claims["purpose"],
                          views=set(role["views"]), blocked_columns=set(role["blocked_columns"]), max_rows=role["max_rows"])
