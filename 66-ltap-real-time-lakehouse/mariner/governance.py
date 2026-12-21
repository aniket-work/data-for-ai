"""Single-point governance layer (Unity Catalog style) for transactional and analytical access."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AccessPolicy:
    role: str
    allowed_regions: tuple[str, ...]
    mask_operator_email: bool
    can_reserve_battery: bool


POLICIES: dict[str, AccessPolicy] = {
    "grid_operator": AccessPolicy(
        role="grid_operator",
        allowed_regions=("NORTH-COVE", "HARBOR-BAY", "SOUTH-REEF", "WEST-INLET"),
        mask_operator_email=False,
        can_reserve_battery=True,
    ),
    "dispatch_agent": AccessPolicy(
        role="dispatch_agent",
        allowed_regions=("NORTH-COVE", "HARBOR-BAY", "SOUTH-REEF", "WEST-INLET"),
        mask_operator_email=True,
        can_reserve_battery=True,
    ),
    "compliance_auditor": AccessPolicy(
        role="compliance_auditor",
        allowed_regions=("NORTH-COVE", "HARBOR-BAY", "SOUTH-REEF", "WEST-INLET"),
        mask_operator_email=True,
        can_reserve_battery=False,
    ),
}


def mask_email(email: str) -> str:
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:10]
    return f"masked-{digest}@redacted.invalid"


@dataclass
class GovernanceEngine:
    audit_events: list[dict[str, Any]] = field(default_factory=list)

    def apply_row_and_column_policy(
        self, role: str, rows: list[dict[str, Any]], workload: str
    ) -> list[dict[str, Any]]:
        policy = POLICIES[role]
        secured: list[dict[str, Any]] = []
        for row in rows:
            if row.get("region") not in policy.allowed_regions:
                continue
            item = dict(row)
            if policy.mask_operator_email and "operator_email" in item:
                item["operator_email"] = mask_email(str(item["operator_email"]))
            secured.append(item)
        self.audit_events.append(
            {
                "role": role,
                "workload": workload,
                "rows_returned": len(secured),
                "pii_masked": policy.mask_operator_email,
            }
        )
        return secured

    def check_write_permission(self, role: str) -> bool:
        return POLICIES[role].can_reserve_battery
