"""Runtime Agent Data Contract Gateway for Boreal Rail & Intermodal (Lesson 99).

Sits between an AI agent's tool calls and enterprise DuckDB datasets, enforcing:
1. Schema compatibility (required columns & types)
2. Freshness SLAs (with minor-lag DEGRADE_FALLBACK vs severe HARD_BLOCK)
3. Unit & semantic invariants (catching silent cents->dollars or C->F flips)
4. Null-rate bounds (catching upstream sensor/ETL null spikes)
5. Allowed enum domains (catching unmapped legacy/new codes)
6. Primary-key uniqueness (catching duplicate-row fanout)

100% local CPU using DuckDB, PyYAML, and Pydantic. Zero external APIs.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import duckdb
import yaml
from pydantic import BaseModel, Field


class UnitInvariant(BaseModel):
    column: str
    unit: str
    min_value: float | None = None
    max_value: float | None = None
    min_median: float | None = None
    max_median: float | None = None


class NullBound(BaseModel):
    column: str
    max_null_rate: float = Field(ge=0.0, le=1.0)


class EnumRule(BaseModel):
    column: str
    allowed_values: list[str]


class RuntimeDataContract(BaseModel):
    contract_id: str
    version: str
    dataset: str
    owner_team: str
    primary_key: str
    freshness_column: str = "updated_at"
    freshness_sla_minutes: int
    minor_lag_fallback_max_minutes: int
    fallback_snapshot: str
    allow_fallback_on_minor_lag: bool = True
    required_columns: dict[str, str]
    unit_invariants: list[UnitInvariant] = Field(default_factory=list)
    null_bounds: list[NullBound] = Field(default_factory=list)
    enum_rules: list[EnumRule] = Field(default_factory=list)


class ContractViolation(BaseModel):
    code: str
    severity: Literal["MINOR", "CRITICAL"]
    column: str
    invariant: str
    observed: str
    expected: str
    remediation: str


class GatewayDecision(BaseModel):
    dataset: str
    contract_id: str
    mode: Literal["unprotected", "schema_only", "hard_block_only", "full_gateway"]
    action: Literal["PASS", "DEGRADE_FALLBACK", "HARD_BLOCK"]
    served_table: str | None
    overhead_ms: float
    violations: list[ContractViolation] = Field(default_factory=list)
    diagnostics_payload: dict[str, Any] = Field(default_factory=dict)


DEFAULT_CONTRACTS: list[dict[str, Any]] = [
    {
        "contract_id": "boreal.waybills_live.v1",
        "version": "1.2.0",
        "dataset": "waybills_live",
        "owner_team": "freight-billing-eng",
        "primary_key": "waybill_id",
        "freshness_sla_minutes": 15,
        "minor_lag_fallback_max_minutes": 60,
        "fallback_snapshot": "waybills_lkg",
        "required_columns": {
            "waybill_id": "VARCHAR",
            "shipment_id": "VARCHAR",
            "freight_charge_cents": "BIGINT",
            "currency": "VARCHAR",
            "status": "VARCHAR",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {
                "column": "freight_charge_cents",
                "unit": "USD_CENTS",
                "min_value": 10000,
                "max_value": 50000000,
                "min_median": 50000,
            }
        ],
        "null_bounds": [
            {"column": "freight_charge_cents", "max_null_rate": 0.02},
            {"column": "status", "max_null_rate": 0.01},
        ],
        "enum_rules": [
            {"column": "currency", "allowed_values": ["USD", "CAD"]},
            {
                "column": "status",
                "allowed_values": ["IN_TRANSIT", "DELIVERED", "CUSTOMS_HOLD", "BILLED"],
            },
        ],
    },
    {
        "contract_id": "boreal.yard_dwell_telemetry.v1",
        "version": "1.1.0",
        "dataset": "yard_dwell_telemetry",
        "owner_team": "yard-ops-telemetry",
        "primary_key": "event_id",
        "freshness_sla_minutes": 10,
        "minor_lag_fallback_max_minutes": 45,
        "fallback_snapshot": "yard_dwell_lkg",
        "required_columns": {
            "event_id": "VARCHAR",
            "yard_id": "VARCHAR",
            "container_id": "VARCHAR",
            "dwell_minutes": "DOUBLE",
            "capacity_pct": "DOUBLE",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {"column": "dwell_minutes", "unit": "MINUTES", "min_value": 0, "max_value": 10080},
            {"column": "capacity_pct", "unit": "PERCENT", "min_value": 0, "max_value": 100},
        ],
        "null_bounds": [
            {"column": "dwell_minutes", "max_null_rate": 0.03},
            {"column": "capacity_pct", "max_null_rate": 0.03},
        ],
        "enum_rules": [],
    },
    {
        "contract_id": "boreal.corridor_tariff_rates.v1",
        "version": "1.0.0",
        "dataset": "corridor_tariff_rates",
        "owner_team": "commercial-pricing",
        "primary_key": "corridor_id",
        "freshness_sla_minutes": 60,
        "minor_lag_fallback_max_minutes": 240,
        "fallback_snapshot": "corridor_tariff_lkg",
        "required_columns": {
            "corridor_id": "VARCHAR",
            "rate_usd_per_ton": "DOUBLE",
            "fuel_surcharge_pct": "DOUBLE",
            "tier": "VARCHAR",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {
                "column": "rate_usd_per_ton",
                "unit": "USD_PER_METRIC_TON",
                "min_value": 15.0,
                "max_value": 600.0,
                "min_median": 45.0,
            },
            {"column": "fuel_surcharge_pct", "unit": "PERCENT", "min_value": 0.0, "max_value": 45.0},
        ],
        "null_bounds": [{"column": "rate_usd_per_ton", "max_null_rate": 0.01}],
        "enum_rules": [{"column": "tier", "allowed_values": ["STANDARD", "EXPEDITED", "COLD_CHAIN"]}],
    },
    {
        "contract_id": "boreal.locomotive_fuel_burns.v1",
        "version": "1.0.0",
        "dataset": "locomotive_fuel_burns",
        "owner_team": "fleet-energy",
        "primary_key": "reading_id",
        "freshness_sla_minutes": 15,
        "minor_lag_fallback_max_minutes": 60,
        "fallback_snapshot": "locomotive_fuel_lkg",
        "required_columns": {
            "reading_id": "VARCHAR",
            "loco_id": "VARCHAR",
            "liters_per_km": "DOUBLE",
            "region": "VARCHAR",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {"column": "liters_per_km", "unit": "LITERS_PER_KM", "min_value": 2.0, "max_value": 25.0, "min_median": 5.0}
        ],
        "null_bounds": [{"column": "liters_per_km", "max_null_rate": 0.02}],
        "enum_rules": [{"column": "region", "allowed_values": ["WEST", "PRAIRIE", "GREAT_LAKES", "ATLANTIC"]}],
    },
    {
        "contract_id": "boreal.reefer_temp_alerts.v1",
        "version": "1.3.0",
        "dataset": "reefer_temp_alerts",
        "owner_team": "coldchain-iot",
        "primary_key": "alert_id",
        "freshness_sla_minutes": 5,
        "minor_lag_fallback_max_minutes": 25,
        "fallback_snapshot": "reefer_temp_lkg",
        "required_columns": {
            "alert_id": "VARCHAR",
            "unit_id": "VARCHAR",
            "temp_celsius": "DOUBLE",
            "severity": "VARCHAR",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {"column": "temp_celsius", "unit": "CELSIUS", "min_value": -35.0, "max_value": 15.0, "max_median": 6.0}
        ],
        "null_bounds": [{"column": "temp_celsius", "max_null_rate": 0.01}],
        "enum_rules": [{"column": "severity", "allowed_values": ["INFO", "WARN", "CRITICAL"]}],
    },
    {
        "contract_id": "boreal.customs_clearance_queue.v1",
        "version": "1.0.0",
        "dataset": "customs_clearance_queue",
        "owner_team": "border-compliance",
        "primary_key": "manifest_id",
        "freshness_sla_minutes": 20,
        "minor_lag_fallback_max_minutes": 90,
        "fallback_snapshot": "customs_clearance_lkg",
        "required_columns": {
            "manifest_id": "VARCHAR",
            "port_code": "VARCHAR",
            "hold_reason": "VARCHAR",
            "wait_hours": "DOUBLE",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {"column": "wait_hours", "unit": "HOURS", "min_value": 0.0, "max_value": 240.0}
        ],
        "null_bounds": [{"column": "wait_hours", "max_null_rate": 0.02}],
        "enum_rules": [
            {
                "column": "hold_reason",
                "allowed_values": ["NONE", "DOC_REVIEW", "INSPECTION", "TARIFF_AUDIT"],
            }
        ],
    },
    {
        "contract_id": "boreal.intermodal_sla_targets.v1",
        "version": "1.0.0",
        "dataset": "intermodal_sla_targets",
        "owner_team": "customer-contracts",
        "primary_key": "contract_id",
        "freshness_sla_minutes": 120,
        "minor_lag_fallback_max_minutes": 360,
        "fallback_snapshot": "intermodal_sla_lkg",
        "required_columns": {
            "contract_id": "VARCHAR",
            "customer_tier": "VARCHAR",
            "max_transit_hours": "DOUBLE",
            "penalty_usd": "DOUBLE",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {"column": "max_transit_hours", "unit": "HOURS", "min_value": 4.0, "max_value": 336.0},
            {"column": "penalty_usd", "unit": "USD", "min_value": 100.0, "max_value": 100000.0},
        ],
        "null_bounds": [{"column": "penalty_usd", "max_null_rate": 0.01}],
        "enum_rules": [{"column": "customer_tier", "allowed_values": ["PLATINUM", "GOLD", "SILVER"]}],
    },
    {
        "contract_id": "boreal.railcar_maintenance_due.v1",
        "version": "1.1.0",
        "dataset": "railcar_maintenance_due",
        "owner_team": "mechanical-reliability",
        "primary_key": "car_id",
        "freshness_sla_minutes": 30,
        "minor_lag_fallback_max_minutes": 120,
        "fallback_snapshot": "railcar_maintenance_lkg",
        "required_columns": {
            "car_id": "VARCHAR",
            "mileage_km": "DOUBLE",
            "inspection_status": "VARCHAR",
            "updated_at": "TIMESTAMP",
        },
        "unit_invariants": [
            {"column": "mileage_km", "unit": "KILOMETERS", "min_value": 0.0, "max_value": 2500000.0}
        ],
        "null_bounds": [{"column": "mileage_km", "max_null_rate": 0.02}],
        "enum_rules": [
            {"column": "inspection_status", "allowed_values": ["CURRENT", "DUE_SOON", "OVERDUE", "SHOPPED"]}
        ],
    },
]


def write_default_contracts(contracts_dir: Path) -> dict[str, RuntimeDataContract]:
    contracts_dir.mkdir(parents=True, exist_ok=True)
    loaded: dict[str, RuntimeDataContract] = {}
    for raw in DEFAULT_CONTRACTS:
        contract = RuntimeDataContract(**raw)
        out = contracts_dir / f"{contract.dataset}.yaml"
        out.write_text(yaml.safe_dump(contract.model_dump(), sort_keys=False), encoding="utf-8")
        loaded[contract.dataset] = contract
    return loaded


def load_contracts(contracts_dir: Path) -> dict[str, RuntimeDataContract]:
    loaded: dict[str, RuntimeDataContract] = {}
    for fp in sorted(contracts_dir.glob("*.yaml")):
        data = yaml.safe_load(fp.read_text(encoding="utf-8"))
        c = RuntimeDataContract(**data)
        loaded[c.dataset] = c
    return loaded


def seed_boreal_warehouse(con: duckdb.DuckDBPyConnection, ref_time: datetime) -> None:
    """Create 8 clean live tables and 8 certified last-known-good (LKG) snapshot tables."""
    ts_fresh = (ref_time - timedelta(minutes=3)).replace(tzinfo=None)
    ts_lkg = (ref_time - timedelta(minutes=12)).replace(tzinfo=None)

    def make_pair(live: str, lkg: str, ddl: str, rows: list[tuple[Any, ...]]) -> None:
        con.execute(f"DROP TABLE IF EXISTS {live}")
        con.execute(f"DROP TABLE IF EXISTS {lkg}")
        con.execute(f"CREATE TABLE {live} ({ddl})")
        con.execute(f"CREATE TABLE {lkg} ({ddl})")
        placeholders = ",".join(["?"] * len(rows[0]))
        con.executemany(f"INSERT INTO {live} VALUES ({placeholders})", rows)
        lkg_rows = [(*r[:-1], ts_lkg) for r in rows]
        con.executemany(f"INSERT INTO {lkg} VALUES ({placeholders})", lkg_rows)

    # 1. waybills_live (120 rows, charges in USD_CENTS: 185,000 to 940,000 cents = $1,850-$9,400)
    statuses = ["IN_TRANSIT", "DELIVERED", "CUSTOMS_HOLD", "BILLED"]
    wb_rows = [
        (
            f"WB-{1000+i}",
            f"SHP-{5000+i}",
            185000 + (i * 6300) % 755000,
            "USD" if i % 3 else "CAD",
            statuses[i % 4],
            ts_fresh,
        )
        for i in range(120)
    ]
    make_pair(
        "waybills_live",
        "waybills_lkg",
        "waybill_id VARCHAR, shipment_id VARCHAR, freight_charge_cents BIGINT, currency VARCHAR, status VARCHAR, updated_at TIMESTAMP",
        wb_rows,
    )

    # 2. yard_dwell_telemetry (100 rows)
    yd_rows = [
        (f"YD-{2000+i}", f"YARD-{(i%6)+1}", f"CONT-{8000+i}", 45.0 + (i * 11) % 320, 48.0 + (i * 3) % 44, ts_fresh)
        for i in range(100)
    ]
    make_pair(
        "yard_dwell_telemetry",
        "yard_dwell_lkg",
        "event_id VARCHAR, yard_id VARCHAR, container_id VARCHAR, dwell_minutes DOUBLE, capacity_pct DOUBLE, updated_at TIMESTAMP",
        yd_rows,
    )

    # 3. corridor_tariff_rates (40 rows)
    tiers = ["STANDARD", "EXPEDITED", "COLD_CHAIN"]
    ct_rows = [
        (f"COR-{100+i}", 82.0 + (i * 9.5) % 190.0, 8.5 + (i % 9) * 1.1, tiers[i % 3], ts_fresh)
        for i in range(40)
    ]
    make_pair(
        "corridor_tariff_rates",
        "corridor_tariff_lkg",
        "corridor_id VARCHAR, rate_usd_per_ton DOUBLE, fuel_surcharge_pct DOUBLE, tier VARCHAR, updated_at TIMESTAMP",
        ct_rows,
    )

    # 4. locomotive_fuel_burns (80 rows)
    regions = ["WEST", "PRAIRIE", "GREAT_LAKES", "ATLANTIC"]
    lf_rows = [
        (f"FR-{3000+i}", f"LOCO-{(i%18)+101}", 7.4 + (i % 12) * 0.45, regions[i % 4], ts_fresh)
        for i in range(80)
    ]
    make_pair(
        "locomotive_fuel_burns",
        "locomotive_fuel_lkg",
        "reading_id VARCHAR, loco_id VARCHAR, liters_per_km DOUBLE, region VARCHAR, updated_at TIMESTAMP",
        lf_rows,
    )

    # 5. reefer_temp_alerts (90 rows, Celsius -18 to +4)
    sevs = ["INFO", "WARN", "CRITICAL"]
    rt_rows = [
        (f"AL-{4000+i}", f"RF-{600+i}", -18.0 + (i % 22) * 1.0, sevs[i % 3], ts_fresh)
        for i in range(90)
    ]
    make_pair(
        "reefer_temp_alerts",
        "reefer_temp_lkg",
        "alert_id VARCHAR, unit_id VARCHAR, temp_celsius DOUBLE, severity VARCHAR, updated_at TIMESTAMP",
        rt_rows,
    )

    # 6. customs_clearance_queue (70 rows)
    reasons = ["NONE", "DOC_REVIEW", "INSPECTION", "TARIFF_AUDIT"]
    cc_rows = [
        (f"MF-{5000+i}", f"PORT-{(i%5)+1}", reasons[i % 4], 1.5 + (i % 24) * 1.25, ts_fresh)
        for i in range(70)
    ]
    make_pair(
        "customs_clearance_queue",
        "customs_clearance_lkg",
        "manifest_id VARCHAR, port_code VARCHAR, hold_reason VARCHAR, wait_hours DOUBLE, updated_at TIMESTAMP",
        cc_rows,
    )

    # 7. intermodal_sla_targets (50 rows)
    ctiers = ["PLATINUM", "GOLD", "SILVER"]
    sla_rows = [
        (f"SLA-{600+i}", ctiers[i % 3], 24.0 + (i % 5) * 18.0, 1500.0 + (i % 10) * 650.0, ts_fresh)
        for i in range(50)
    ]
    make_pair(
        "intermodal_sla_targets",
        "intermodal_sla_lkg",
        "contract_id VARCHAR, customer_tier VARCHAR, max_transit_hours DOUBLE, penalty_usd DOUBLE, updated_at TIMESTAMP",
        sla_rows,
    )

    # 8. railcar_maintenance_due (80 rows)
    mstats = ["CURRENT", "DUE_SOON", "OVERDUE", "SHOPPED"]
    rm_rows = [
        (f"CAR-{7000+i}", 42000.0 + i * 3150.0, mstats[i % 4], ts_fresh)
        for i in range(80)
    ]
    make_pair(
        "railcar_maintenance_due",
        "railcar_maintenance_lkg",
        "car_id VARCHAR, mileage_km DOUBLE, inspection_status VARCHAR, updated_at TIMESTAMP",
        rm_rows,
    )


class AgentContractGateway:
    """Runtime consumer-side contract gateway for AI agent dataset queries."""

    def __init__(self, con: duckdb.DuckDBPyConnection, contracts: dict[str, RuntimeDataContract]):
        self.con = con
        self.contracts = contracts

    def _types_compatible(self, observed: str, expected: str) -> bool:
        obs = observed.upper()
        exp = expected.upper()
        if obs == exp:
            return True
        int_types = {"BIGINT", "INTEGER", "INT", "INT64", "INT32", "HUGEINT"}
        float_types = {"DOUBLE", "FLOAT", "DECIMAL", "REAL"}
        if exp in int_types and obs in int_types:
            return True
        if exp in float_types and (obs in float_types or obs in int_types):
            return True
        return False

    def evaluate(
        self,
        dataset: str,
        ref_time: datetime,
        mode: Literal["unprotected", "schema_only", "hard_block_only", "full_gateway"] = "full_gateway",
    ) -> GatewayDecision:
        t0 = time.perf_counter()
        contract = self.contracts[dataset]

        if mode == "unprotected":
            elapsed = (time.perf_counter() - t0) * 1000.0
            return GatewayDecision(
                dataset=dataset,
                contract_id=contract.contract_id,
                mode=mode,
                action="PASS",
                served_table=dataset,
                overhead_ms=round(elapsed, 4),
            )

        violations: list[ContractViolation] = []

        # 1. Schema compatibility check
        desc_rows = self.con.execute(f"DESCRIBE {dataset}").fetchall()
        actual_cols = {r[0]: str(r[1]) for r in desc_rows}
        schema_broken = False
        for col, exp_type in contract.required_columns.items():
            if col not in actual_cols:
                schema_broken = True
                violations.append(
                    ContractViolation(
                        code="SCHEMA_MISSING_COLUMN",
                        severity="CRITICAL",
                        column=col,
                        invariant="required_columns",
                        observed=f"missing (found: {', '.join(sorted(actual_cols))})",
                        expected=f"column '{col}' ({exp_type})",
                        remediation=f"Block live query; alert {contract.owner_team} and inspect fallback {contract.fallback_snapshot}.",
                    )
                )
            elif not self._types_compatible(actual_cols[col], exp_type):
                schema_broken = True
                violations.append(
                    ContractViolation(
                        code="SCHEMA_TYPE_MISMATCH",
                        severity="CRITICAL",
                        column=col,
                        invariant="column_types",
                        observed=actual_cols[col],
                        expected=exp_type,
                        remediation=f"Block live query; incompatible type on '{col}'.",
                    )
                )

        if mode == "schema_only":
            elapsed = (time.perf_counter() - t0) * 1000.0
            action = "HARD_BLOCK" if schema_broken else "PASS"
            return GatewayDecision(
                dataset=dataset,
                contract_id=contract.contract_id,
                mode=mode,
                action=action,
                served_table=None if schema_broken else dataset,
                overhead_ms=round(elapsed, 4),
                violations=violations,
                diagnostics_payload=self._build_diagnostics(contract, action, violations),
            )

        # If schema is broken, short-circuit critical block before running column-specific SQL
        if not schema_broken:
            # 2. Freshness SLA check
            max_ts = self.con.execute(f"SELECT MAX({contract.freshness_column}) FROM {dataset}").fetchone()[0]
            ref_naive = ref_time.replace(tzinfo=None)
            age_min = (ref_naive - max_ts).total_seconds() / 60.0 if max_ts is not None else 999999.0
            if age_min > contract.freshness_sla_minutes:
                is_minor = (
                    contract.allow_fallback_on_minor_lag
                    and age_min <= contract.minor_lag_fallback_max_minutes
                )
                violations.append(
                    ContractViolation(
                        code="FRESHNESS_SLA_MINOR_LAG" if is_minor else "FRESHNESS_SLA_SEVERE_OUTAGE",
                        severity="MINOR" if is_minor else "CRITICAL",
                        column=contract.freshness_column,
                        invariant=f"freshness_sla_minutes <= {contract.freshness_sla_minutes}",
                        observed=f"{age_min:.1f} min stale",
                        expected=f"<= {contract.freshness_sla_minutes} min (fallback window <= {contract.minor_lag_fallback_max_minutes} min)",
                        remediation=(
                            f"Route agent to certified snapshot '{contract.fallback_snapshot}'."
                            if is_minor
                            else f"Hard-block query; escalate severe outage to {contract.owner_team}."
                        ),
                    )
                )

            # 3. Primary-key uniqueness check
            total_rows, distinct_pk = self.con.execute(
                f"SELECT COUNT(*), COUNT(DISTINCT {contract.primary_key}) FROM {dataset}"
            ).fetchone()
            if total_rows != distinct_pk:
                dup_count = total_rows - distinct_pk
                violations.append(
                    ContractViolation(
                        code="DUPLICATE_PRIMARY_KEY",
                        severity="CRITICAL",
                        column=contract.primary_key,
                        invariant="primary_key_unique",
                        observed=f"{dup_count} duplicate keys ({total_rows} rows vs {distinct_pk} distinct)",
                        expected="0 duplicate primary keys",
                        remediation=f"Hard-block aggregation to prevent fanout inflation; page {contract.owner_team}.",
                    )
                )

            # 4. Null-rate bounds
            for nb in contract.null_bounds:
                null_rate = self.con.execute(
                    f"SELECT AVG(CASE WHEN {nb.column} IS NULL THEN 1.0 ELSE 0.0 END) FROM {dataset}"
                ).fetchone()[0]
                if null_rate is not None and null_rate > nb.max_null_rate:
                    violations.append(
                        ContractViolation(
                            code="NULL_RATE_SPIKE",
                            severity="CRITICAL",
                            column=nb.column,
                            invariant=f"null_rate <= {nb.max_null_rate:.2%}",
                            observed=f"{null_rate:.1%} nulls",
                            expected=f"<= {nb.max_null_rate:.1%} nulls",
                            remediation=f"Hard-block live query; upstream null spike on '{nb.column}'.",
                        )
                    )

            # 5. Unit & semantic invariants (min/max/median scale checks)
            for ui in contract.unit_invariants:
                mn, mx, med = self.con.execute(
                    f"SELECT MIN({ui.column}), MAX({ui.column}), MEDIAN({ui.column}) FROM {dataset} WHERE {ui.column} IS NOT NULL"
                ).fetchone()
                if mn is None:
                    continue
                breached = False
                reasons = []
                if ui.min_value is not None and mn < ui.min_value:
                    breached = True
                    reasons.append(f"min={mn:.2f} < {ui.min_value}")
                if ui.max_value is not None and mx > ui.max_value:
                    breached = True
                    reasons.append(f"max={mx:.2f} > {ui.max_value}")
                if ui.min_median is not None and med < ui.min_median:
                    breached = True
                    reasons.append(f"median={med:.2f} < {ui.min_median}")
                if ui.max_median is not None and med > ui.max_median:
                    breached = True
                    reasons.append(f"median={med:.2f} > {ui.max_median}")
                if breached:
                    violations.append(
                        ContractViolation(
                            code="UNIT_SEMANTIC_DRIFT",
                            severity="CRITICAL",
                            column=ui.column,
                            invariant=f"unit={ui.unit} bounds",
                            observed="; ".join(reasons),
                            expected=f"unit={ui.unit} (min={ui.min_value}, max={ui.max_value}, min_med={ui.min_median}, max_med={ui.max_median})",
                            remediation=f"Hard-block immediately; likely silent unit shift on '{ui.column}'.",
                        )
                    )

            # 6. Allowed enum domain check
            for er in contract.enum_rules:
                vals = [
                    r[0]
                    for r in self.con.execute(
                        f"SELECT DISTINCT {er.column} FROM {dataset} WHERE {er.column} IS NOT NULL"
                    ).fetchall()
                ]
                unexpected = sorted(set(vals) - set(er.allowed_values))
                if unexpected:
                    violations.append(
                        ContractViolation(
                            code="UNEXPECTED_ENUM_VALUE",
                            severity="CRITICAL",
                            column=er.column,
                            invariant=f"allowed_enums={er.allowed_values}",
                            observed=f"unexpected={unexpected}",
                            expected=f"subset of {er.allowed_values}",
                            remediation=f"Hard-block query; unmapped enum values {unexpected} on '{er.column}'.",
                        )
                    )

        # Severity-tiered circuit breaker routing
        has_critical = any(v.severity == "CRITICAL" for v in violations)
        has_minor = any(v.severity == "MINOR" for v in violations)

        if not violations:
            action = "PASS"
            served = dataset
        elif has_critical:
            action = "HARD_BLOCK"
            served = None
        elif has_minor:
            if mode == "hard_block_only":
                action = "HARD_BLOCK"
                served = None
            else:
                action = "DEGRADE_FALLBACK"
                served = contract.fallback_snapshot
        else:
            action = "PASS"
            served = dataset

        elapsed = (time.perf_counter() - t0) * 1000.0
        return GatewayDecision(
            dataset=dataset,
            contract_id=contract.contract_id,
            mode=mode,
            action=action,
            served_table=served,
            overhead_ms=round(elapsed, 4),
            violations=violations,
            diagnostics_payload=self._build_diagnostics(contract, action, violations),
        )

    def _build_diagnostics(
        self,
        contract: RuntimeDataContract,
        action: str,
        violations: list[ContractViolation],
    ) -> dict[str, Any]:
        return {
            "status": action,
            "contract_id": contract.contract_id,
            "dataset": contract.dataset,
            "owner_team": contract.owner_team,
            "certified_fallback_table": contract.fallback_snapshot if action == "DEGRADE_FALLBACK" else None,
            "recommended_action": (
                "PROCEED_LIVE"
                if action == "PASS"
                else (
                    f"REROUTE_TO_FALLBACK:{contract.fallback_snapshot}"
                    if action == "DEGRADE_FALLBACK"
                    else f"ESCALATE_AND_ABORT:{contract.owner_team}"
                )
            ),
            "violation_count": len(violations),
            "violations": [v.model_dump() for v in violations],
        }
