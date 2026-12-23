"""ODCS v3.0.2 Data Contract Parser, CI Gate Validator, and Pipeline Codegen Engine."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any
import duckdb
import yaml
from pydantic import BaseModel, Field


class CustomProp(BaseModel):
    property: str
    value: Any


class ColumnProperty(BaseModel):
    name: str
    logicalType: str
    physicalType: str
    primaryKey: bool = False
    required: bool = False
    unique: bool = False
    classification: str = "public"
    criticalDataElement: bool = False
    description: str = ""
    customProperties: list[CustomProp] = Field(default_factory=list)

    def get_custom(self, key: str, default: Any = None) -> Any:
        for cp in self.customProperties:
            if cp.property == key:
                return cp.value
        return default


class SchemaTable(BaseModel):
    name: str
    physicalName: str
    businessName: str = ""
    description: str = ""
    properties: list[ColumnProperty]


class QualityRule(BaseModel):
    id: str
    type: str
    description: str
    query: str
    mustBe: int | float = 0


class SLAProperty(BaseModel):
    property: str
    value: float | int
    unit: str
    element: str | None = None


class RolePolicy(BaseModel):
    role: str
    access: str
    pii_allowed: bool = False


class TeamMember(BaseModel):
    username: str
    role: str


class ODCSContract(BaseModel):
    apiVersion: str
    kind: str
    id: str
    version: str
    status: str
    domain: str
    dataProduct: str
    name: str
    description: dict[str, str]
    team: list[TeamMember] = Field(default_factory=list)
    roles: list[RolePolicy] = Field(default_factory=list)
    slaProperties: list[SLAProperty] = Field(default_factory=list)
    schema_: list[SchemaTable] = Field(alias="schema")
    quality: list[QualityRule] = Field(default_factory=list)

    @property
    def table(self) -> SchemaTable:
        return self.schema_[0]

    @property
    def owner(self) -> str:
        for m in self.team:
            if m.role == "owner":
                return m.username
        return "data-platform"

    def pii_columns(self) -> list[str]:
        return [p.name for p in self.table.properties if p.classification == "restricted_pii"]


def load_contracts(contracts_dir: Path) -> dict[str, ODCSContract]:
    contracts: dict[str, ODCSContract] = {}
    for fp in sorted(contracts_dir.glob("*.odcs.yaml")):
        raw = yaml.safe_load(fp.read_text(encoding="utf-8"))
        c = ODCSContract.model_validate(raw)
        contracts[c.table.physicalName] = c
    return contracts


def validate_contract_against_duckdb(
    con: duckdb.DuckDBPyConnection,
    contract: ODCSContract,
    anchor_utc: datetime,
    table_override: str | None = None,
) -> dict[str, Any]:
    """Run full ODCS v3 schema, quality, SLA freshness, and PII validation against a DuckDB table."""
    t0 = time.perf_counter()
    tbl = table_override or contract.table.physicalName
    checks: list[dict[str, Any]] = []

    actual_cols = {
        row[0]: row[1].upper()
        for row in con.execute(f"DESCRIBE {tbl}").fetchall()
    }
    expected_props = contract.table.properties
    missing_cols = [p.name for p in expected_props if p.name not in actual_cols]
    extra_cols = [c for c in actual_cols if c not in {p.name for p in expected_props}]
    type_mismatches = [
        f"{p.name} (expected {p.physicalType}, got {actual_cols[p.name]})"
        for p in expected_props
        if p.name in actual_cols and p.physicalType.upper() != actual_cols[p.name]
    ]

    checks.append({
        "check_id": f"{contract.id}:schema_columns",
        "category": "schema",
        "passed": len(missing_cols) == 0 and len(type_mismatches) == 0,
        "severity": "BLOCKING",
        "detail": (
            "All expected columns and physical types match ODCS contract"
            if not missing_cols and not type_mismatches
            else f"Missing: {missing_cols}; Extra: {extra_cols}; Type mismatches: {type_mismatches}"
        ),
        "remediation": (
            "None"
            if not missing_cols and not type_mismatches
            else f"Restore renamed/dropped column(s) {missing_cols} or bump contract major version with consumer sign-off."
        ),
    })

    for rule in contract.quality:
        q = rule.query.replace(contract.table.physicalName, tbl)
        try:
            val = con.execute(q).fetchone()[0]
            passed = (val == rule.mustBe)
            checks.append({
                "check_id": rule.id,
                "category": "pii" if "pii" in rule.id or "tax" in rule.id else "quality",
                "passed": passed,
                "severity": "BLOCKING",
                "observed": val,
                "expected": rule.mustBe,
                "detail": rule.description if passed else f"FAILED: {rule.description} (observed={val}, expected={rule.mustBe})",
                "remediation": "None" if passed else f"Block batch merge; notify owner @{contract.owner} to fix {rule.id}.",
            })
        except Exception as exc:
            checks.append({
                "check_id": rule.id,
                "category": "quality",
                "passed": False,
                "severity": "BLOCKING",
                "observed": "SQL_ERROR",
                "expected": rule.mustBe,
                "detail": f"Rule error due to upstream schema break: {str(exc).splitlines()[0]}",
                "remediation": f"Fix upstream schema drift before running {rule.id}.",
            })

    for sla in contract.slaProperties:
        if sla.property == "freshness" and sla.element and sla.element in actual_cols:
            max_ts = con.execute(f"SELECT MAX({sla.element}) FROM {tbl}").fetchone()[0]
            if max_ts is not None:
                if max_ts.tzinfo is None:
                    max_ts = max_ts.replace(tzinfo=timezone.utc)
                age_min = (anchor_utc - max_ts).total_seconds() / 60.0
                passed = age_min <= float(sla.value)
                checks.append({
                    "check_id": f"{contract.id}:sla_freshness",
                    "category": "sla",
                    "passed": passed,
                    "severity": "BLOCKING",
                    "observed": round(age_min, 1),
                    "expected": f"<= {sla.value} {sla.unit}",
                    "detail": (
                        f"Freshness {age_min:.1f} min <= {sla.value} min SLA"
                        if passed
                        else f"SLA BREACH: data is {age_min:.1f} min stale (limit {sla.value} min)"
                    ),
                    "remediation": "None" if passed else f"Page @{contract.owner}; halt stale downstream AI refresh.",
                })
        elif sla.property == "rowVolumeMin":
            cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            passed = cnt >= int(sla.value)
            checks.append({
                "check_id": f"{contract.id}:sla_row_volume",
                "category": "sla",
                "passed": passed,
                "severity": "BLOCKING",
                "observed": cnt,
                "expected": f">= {sla.value} rows",
                "detail": f"Row volume {cnt} >= {sla.value} minimum" if passed else f"Row volume drop: {cnt} < {sla.value}",
                "remediation": "None" if passed else f"Inspect upstream ingestion pipeline owned by @{contract.owner}.",
            })

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    failed = [c for c in checks if not c["passed"]]
    return {
        "contract_id": contract.id,
        "table": tbl,
        "version": contract.version,
        "owner": contract.owner,
        "passed": len(failed) == 0,
        "total_checks": len(checks),
        "failed_checks": len(failed),
        "elapsed_ms": elapsed_ms,
        "checks": checks,
    }


def generate_semantic_view_sql(contract: ODCSContract, role: str = "analytics_ai_agent") -> str:
    """Auto-generate a clean, unit-normalized, enum-decoded, PII-safe SQL view directly from ODCS YAML."""
    pii_allowed = False
    for r in contract.roles:
        if r.role == role:
            pii_allowed = r.pii_allowed
            break

    tbl = contract.table
    view_name = f"v_{tbl.name}"
    select_exprs: list[str] = []

    for prop in tbl.properties:
        if prop.classification == "restricted_pii" and not pii_allowed:
            select_exprs.append(f"    '***REDACTED_PII***' AS {prop.name}_masked")
            continue

        scale = prop.get_custom("scaleToCanonical")
        canon_unit = prop.get_custom("canonicalUnit")
        enum_map = prop.get_custom("enumMap")

        if scale is not None and canon_unit and float(scale) != 1.0:
            alias = {
                "e_wh": "energy_kwh",
                "amt_c": "revenue_usd",
                "dur_s": "duration_min",
                "tmp_dc": "temp_celsius",
            }.get(prop.name, f"{prop.name}_{canon_unit.lower()}")
            select_exprs.append(f"    ROUND({prop.name} * {scale}, 4) AS {alias}")
        elif isinstance(enum_map, dict):
            when_clauses = []
            for k, v in enum_map.items():
                k_lit = k if prop.logicalType == "integer" else f"'{k}'"
                when_clauses.append(f"WHEN {k_lit} THEN '{v}'")
            case_sql = f"CASE {prop.name} " + " ".join(when_clauses) + " ELSE 'unknown' END"
            label_alias = {
                "st_cd": "session_status",
                "st_flg": "hub_status",
                "tier_cd": "fleet_tier",
                "sev_lv": "severity_label",
            }.get(prop.name, f"{prop.name}_label")
            select_exprs.append(f"    {prop.name}")
            select_exprs.append(f"    {case_sql} AS {label_alias}")
        else:
            select_exprs.append(f"    {prop.name}")

    body = ",\n".join(select_exprs)
    return (
        f"-- Auto-generated from ODCS v{contract.apiVersion} contract: {contract.id} (v{contract.version})\n"
        f"-- Target role: {role} (pii_allowed={pii_allowed})\n"
        f"CREATE OR REPLACE VIEW {view_name} AS\n"
        f"SELECT\n{body}\n"
        f"FROM {tbl.physicalName};\n"
    )
