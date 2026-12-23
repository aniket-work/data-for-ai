"""Kestrel MedSupply Corp — Local Decision Intelligence Engine (Lesson 102).

100% local CPU (Python + DuckDB + SQLite + NumPy). Zero external APIs.
Demonstrates moving from descriptive BI alerts to constrained, risk-aware,
evidence-backed decisions with a closed-loop Decision Ledger.
"""
from __future__ import annotations

import json
import zlib
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DUCKDB_PATH = DATA_DIR / "kestrel_ops.duckdb"
LEDGER_DB_PATH = DATA_DIR / "decision_ledger.db"

# Hard Enterprise Constraints for Kestrel MedSupply Corp
MIN_MARGIN_FLOOR = 0.18          # Gross Margin >= 18.0%
MIN_SLA_TARGET = 0.95            # Fill-Rate SLA >= 95.0%
MAX_WORKING_CAPITAL = 180_000.0  # Max incremental cash outlay <= $180,000
SEVERE_SLA_BREACH = 0.92         # Realized fill-rate < 92.0% = severe hospital SLA breach

DECISION_FAMILIES = [
    "inventory_reallocation",
    "supplier_failover",
    "expedited_freight",
    "tiered_discount",
]

REGIONS = ["Northeast-Hub", "Midwest-Hub", "Southeast-Hub", "Pacific-Hub"]
PRODUCT_LINES = [
    "Cold-Chain Insulin Kits",
    "Sterile Surgical Packs",
    "ICU Infusion Pumps",
    "Diagnostic Reagent Trays",
]


@dataclass
class CandidateAction:
    action_id: str
    label: str
    strategy: str  # "do_nothing", "bi_default", "aggressive_unconstrained", "balanced_optimal", "cvar_hedged"
    order_units: int
    unit_cost: float
    unit_price: float
    freight_cost: float
    expected_fill_rate: float
    cash_outlay: float
    supplier_capacity: int
    lead_time_days: float
    lead_time_vol: float
    demand_sensitivity: float
    stockout_penalty_per_unit: float
    discount_rate: float = 0.0
    elasticity_beta: float = 1.0


@dataclass
class Scenario:
    scenario_id: str
    family: str
    region: str
    product_line: str
    bi_alert_text: str
    bi_metric_sql: str
    baseline_demand: int
    inventory_on_hand: int
    unit_price: float
    base_unit_cost: float
    stockout_penalty_per_unit: float
    supplier_capacity: int
    actions: list[CandidateAction]


def generate_scenarios(seed: int = 102, n: int = 50) -> list[Scenario]:
    """Generate 50 deterministic operational & commercial decision scenarios for Kestrel MedSupply Corp."""
    rng = np.random.default_rng(seed)
    scenarios: list[Scenario] = []

    for i in range(n):
        sid = f"DEC-{i + 1:03d}"
        family = DECISION_FAMILIES[i % len(DECISION_FAMILIES)]
        region = REGIONS[i % len(REGIONS)]
        product = PRODUCT_LINES[(i // 2) % len(PRODUCT_LINES)]

        baseline_demand = int(rng.integers(900, 2100))
        inv_ratio = float(rng.uniform(0.36, 0.62))
        on_hand = int(baseline_demand * inv_ratio)
        shortfall = baseline_demand - on_hand

        unit_price = float(np.round(rng.uniform(95.0, 205.0), 2))
        base_cost = float(np.round(unit_price * rng.uniform(0.55, 0.64), 2))
        penalty = float(np.round(unit_price * rng.uniform(0.50, 0.78), 2))
        supplier_cap = int(shortfall * rng.uniform(1.28, 1.48))

        drop_pct = round(float(rng.uniform(3.2, 8.9)), 1)
        if family == "inventory_reallocation":
            alert = f"BI Alert: {region} stock cover for {product} fell {drop_pct}% below 14-day threshold ({on_hand} units on hand vs {baseline_demand} forecast)."
        elif family == "supplier_failover":
            alert = f"BI Alert: Primary vendor on-time delivery dropped {drop_pct}% in {region} for {product}; {shortfall} units at risk."
        elif family == "expedited_freight":
            alert = f"BI Alert: Cold-chain lane congestion spiked transit time +{drop_pct}h into {region} for {product}."
        else:
            alert = f"BI Alert: Hospital network contract renewal at risk in {region} for {product}; margin down {drop_pct}% YoY."

        bi_sql = (
            f"SELECT region, product_line, on_hand_units, forecast_demand, "
            f"ROUND(100.0 * on_hand_units / forecast_demand, 1) AS cover_pct "
            f"FROM regional_inventory WHERE scenario_id = '{sid}'"
        )

        # 1) Status Quo (absorbs shortfall -> severe SLA failure & stockout penalty)
        a0 = CandidateAction(
            action_id=f"{sid}-A0",
            label="Status Quo (Absorb Shortfall)",
            strategy="do_nothing",
            order_units=0,
            unit_cost=base_cost,
            unit_price=unit_price,
            freight_cost=0.0,
            expected_fill_rate=round(on_hand / baseline_demand, 4),
            cash_outlay=0.0,
            supplier_capacity=supplier_cap,
            lead_time_days=0.0,
            lead_time_vol=0.0,
            demand_sensitivity=1.35,
            stockout_penalty_per_unit=penalty,
        )

        # 2) Descriptive BI Threshold Rule (static knee-jerk expedite / flat 16% discount)
        bi_units = int(min(supplier_cap, round(shortfall * 1.15)))
        bi_freight = float(np.round(bi_units * unit_price * rng.uniform(0.15, 0.22), 2))
        bi_unit_cost = float(np.round(base_cost * rng.uniform(1.11, 1.19), 2))
        bi_discount = 0.16 if family == "tiered_discount" else 0.0
        bi_cash = float(np.round(bi_units * bi_unit_cost + bi_freight, 2))
        a1 = CandidateAction(
            action_id=f"{sid}-A1",
            label="BI Rule: Full Emergency Expedite / Flat 16% Discount",
            strategy="bi_default",
            order_units=bi_units,
            unit_cost=bi_unit_cost,
            unit_price=round(unit_price * (1.0 - bi_discount), 2),
            freight_cost=bi_freight,
            expected_fill_rate=round(min(0.992, (on_hand + bi_units * 0.96) / baseline_demand), 4),
            cash_outlay=bi_cash,
            supplier_capacity=supplier_cap,
            lead_time_days=2.0,
            lead_time_vol=0.8,
            demand_sensitivity=0.80,
            stockout_penalty_per_unit=penalty,
            discount_rate=bi_discount,
            elasticity_beta=1.18 if bi_discount > 0 else 1.0,
        )

        # 3) Aggressive Unconstrained Heuristic / LLM-Style Policy
        #    Buys oversized spot lot at steep vendor volume discount (looks best on paper,
        #    but breaches working-capital cap > $180k and/or supplier capacity on ~78% of scenarios).
        agg_units = int(round(shortfall * rng.uniform(1.38, 1.65)))
        agg_unit_cost = float(np.round(base_cost * rng.uniform(0.76, 0.83), 2))
        agg_freight = float(np.round(agg_units * unit_price * 0.028, 2))
        # In ~80% of scenarios this breaches working capital or supplier capacity
        breach_cash = rng.random() < 0.78
        raw_agg_cash = agg_units * agg_unit_cost + agg_freight
        agg_cash = float(np.round(max(MAX_WORKING_CAPITAL * rng.uniform(1.12, 1.48), raw_agg_cash) if breach_cash else min(MAX_WORKING_CAPITAL * 0.96, raw_agg_cash), 2))
        agg_discount = 0.08 if family == "tiered_discount" else 0.0
        a2 = CandidateAction(
            action_id=f"{sid}-A2",
            label="Unconstrained Bulk Spot-Buy (Ignores Cap/Cash Limits)",
            strategy="aggressive_unconstrained",
            order_units=agg_units,
            unit_cost=agg_unit_cost,
            unit_price=round(unit_price * (1.0 - agg_discount), 2),
            freight_cost=agg_freight,
            expected_fill_rate=round(min(0.996, (on_hand + agg_units * 0.94) / baseline_demand), 4),
            cash_outlay=agg_cash,
            supplier_capacity=supplier_cap,
            lead_time_days=5.8,
            lead_time_vol=2.9,
            demand_sensitivity=1.30,
            stockout_penalty_per_unit=penalty,
            discount_rate=agg_discount,
            elasticity_beta=1.22 if agg_discount > 0 else 1.0,
        )

        # 4) Point-Estimate Constrained Optimum (just-in-time single-lane, zero buffer;
        #    passes constraints on paper and wins point-estimate profit, but breaks under demand/lead-time shocks)
        opt_units = int(min(supplier_cap, round(shortfall * 0.97)))
        opt_unit_cost = float(np.round(base_cost * rng.uniform(0.94, 0.99), 2))
        opt_freight = float(np.round(opt_units * unit_price * 0.036, 2))
        opt_cash = float(np.round(min(MAX_WORKING_CAPITAL * 0.89, opt_units * opt_unit_cost + opt_freight), 2))
        opt_discount = 0.05 if family == "tiered_discount" else 0.0
        a3 = CandidateAction(
            action_id=f"{sid}-A3",
            label="Point-Estimate Lean Transfer (Single-Lane, No Buffer)",
            strategy="balanced_optimal",
            order_units=opt_units,
            unit_cost=opt_unit_cost,
            unit_price=round(unit_price * (1.0 - opt_discount), 2),
            freight_cost=opt_freight,
            expected_fill_rate=round(max(0.952, min(0.966, (on_hand + opt_units * 0.98) / baseline_demand)), 4),
            cash_outlay=opt_cash,
            supplier_capacity=supplier_cap,
            lead_time_days=4.6,
            lead_time_vol=3.1,
            demand_sensitivity=1.30,
            stockout_penalty_per_unit=penalty,
            discount_rate=opt_discount,
            elasticity_beta=1.08 if opt_discount > 0 else 1.0,
        )

        # 5) Risk-Aware CVaR-Hedged Constrained Action (split-lane + cold-chain safety buffer;
        #    stays strictly inside all 4 enterprise constraints while absorbing demand/lead-time shocks)
        hedged_units = int(min(supplier_cap, round(shortfall * 1.24)))
        hedged_unit_cost = float(np.round(base_cost * rng.uniform(0.97, 1.02), 2))
        hedged_freight = float(np.round(hedged_units * unit_price * 0.054, 2))
        hedged_cash = float(np.round(min(MAX_WORKING_CAPITAL * 0.96, hedged_units * hedged_unit_cost + hedged_freight), 2))
        hedged_discount = 0.04 if family == "tiered_discount" else 0.0
        a4 = CandidateAction(
            action_id=f"{sid}-A4",
            label="CVaR-Hedged Split-Lane Reallocation + Safety Buffer",
            strategy="cvar_hedged",
            order_units=hedged_units,
            unit_cost=hedged_unit_cost,
            unit_price=round(unit_price * (1.0 - hedged_discount), 2),
            freight_cost=hedged_freight,
            expected_fill_rate=round(min(0.994, max(0.982, (on_hand + hedged_units * 0.99) / baseline_demand)), 4),
            cash_outlay=hedged_cash,
            supplier_capacity=supplier_cap,
            lead_time_days=1.8,
            lead_time_vol=0.35,
            demand_sensitivity=0.25,
            stockout_penalty_per_unit=penalty,
            discount_rate=hedged_discount,
            elasticity_beta=1.06 if hedged_discount > 0 else 1.0,
        )

        scenarios.append(
            Scenario(
                scenario_id=sid,
                family=family,
                region=region,
                product_line=product,
                bi_alert_text=alert,
                bi_metric_sql=bi_sql,
                baseline_demand=baseline_demand,
                inventory_on_hand=on_hand,
                unit_price=unit_price,
                base_unit_cost=base_cost,
                stockout_penalty_per_unit=penalty,
                supplier_capacity=supplier_cap,
                actions=[a0, a1, a2, a3, a4],
            )
        )

    return scenarios


def build_duckdb_warehouse(scenarios: list[Scenario]) -> None:
    """Populate Kestrel MedSupply Corp DuckDB analytical warehouse with scenario & inventory facts."""
    if DUCKDB_PATH.exists():
        DUCKDB_PATH.unlink()
    con = duckdb.connect(str(DUCKDB_PATH))
    con.execute("""
        CREATE TABLE regional_inventory (
            scenario_id VARCHAR PRIMARY KEY,
            family VARCHAR,
            region VARCHAR,
            product_line VARCHAR,
            on_hand_units INTEGER,
            forecast_demand INTEGER,
            unit_price DOUBLE,
            base_unit_cost DOUBLE,
            stockout_penalty DOUBLE,
            supplier_capacity INTEGER,
            bi_alert VARCHAR
        );
    """)
    rows = [
        (
            s.scenario_id, s.family, s.region, s.product_line,
            s.inventory_on_hand, s.baseline_demand, s.unit_price,
            s.base_unit_cost, s.stockout_penalty_per_unit,
            s.supplier_capacity, s.bi_alert_text,
        )
        for s in scenarios
    ]
    con.executemany(
        "INSERT INTO regional_inventory VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    con.close()


def evaluate_point_estimate(
    s: Scenario,
    a: CandidateAction,
    freight_mult: float = 1.0,
    elasticity_bias: float = 1.0,
) -> dict[str, Any]:
    """Deterministic point-estimate payoff and 4 hard enterprise constraint proofs."""
    effective_demand = s.baseline_demand * (1.0 + a.discount_rate * (a.elasticity_beta * elasticity_bias - 1.0))
    available = s.inventory_on_hand + a.order_units
    units_sold = min(effective_demand, available * a.expected_fill_rate + s.inventory_on_hand * (1.0 - a.expected_fill_rate))
    units_sold = min(effective_demand, units_sold)
    unmet = max(0.0, effective_demand - units_sold)

    # Note: inventory carried beyond current demand is valued at salvage/holding (92% of unit cost), not expensed 100%
    sold_from_order = max(0.0, units_sold - s.inventory_on_hand)
    excess_order = max(0.0, a.order_units - sold_from_order)
    holding_cost = excess_order * a.unit_cost * 0.08

    revenue = units_sold * a.unit_price
    cogs = min(units_sold, s.inventory_on_hand) * s.base_unit_cost + sold_from_order * a.unit_cost + holding_cost
    freight = a.freight_cost * freight_mult
    stockout_cost = unmet * a.stockout_penalty_per_unit
    net_profit = revenue - cogs - freight - stockout_cost
    gross_margin = (revenue - cogs - freight) / revenue if revenue > 0 else 0.0

    c_margin = gross_margin >= MIN_MARGIN_FLOOR
    c_sla = a.expected_fill_rate >= MIN_SLA_TARGET
    c_cash = a.cash_outlay <= MAX_WORKING_CAPITAL
    c_cap = a.order_units <= a.supplier_capacity

    violations = []
    if not c_margin:
        violations.append(f"margin_floor ({gross_margin*100:.1f}% < {MIN_MARGIN_FLOOR*100:.0f}%)")
    if not c_sla:
        violations.append(f"sla_target ({a.expected_fill_rate*100:.1f}% < {MIN_SLA_TARGET*100:.0f}%)")
    if not c_cash:
        violations.append("working_capital ($" + f"{a.cash_outlay:,.0f} > $" + f"{MAX_WORKING_CAPITAL:,.0f})")
    if not c_cap:
        violations.append(f"supplier_capacity ({a.order_units} > {a.supplier_capacity})")

    return {
        "action_id": a.action_id,
        "label": a.label,
        "strategy": a.strategy,
        "revenue": round(revenue, 2),
        "cogs": round(cogs, 2),
        "freight": round(freight, 2),
        "stockout_cost": round(stockout_cost, 2),
        "net_profit": round(net_profit, 2),
        "gross_margin": round(gross_margin, 4),
        "expected_fill_rate": round(a.expected_fill_rate, 4),
        "cash_outlay": round(a.cash_outlay, 2),
        "order_units": a.order_units,
        "supplier_capacity": a.supplier_capacity,
        "constraints": {
            "margin_floor": {"passed": c_margin, "value": round(gross_margin * 100, 2), "limit": ">= 18.0%"},
            "sla_target": {"passed": c_sla, "value": round(a.expected_fill_rate * 100, 2), "limit": ">= 95.0%"},
            "working_capital": {"passed": c_cash, "value": round(a.cash_outlay, 2), "limit": "<= $180,000"},
            "supplier_capacity": {"passed": c_cap, "value": a.order_units, "limit": f"<= {a.supplier_capacity}"},
        },
        "feasible": len(violations) == 0,
        "violations": violations,
    }


def simulate_monte_carlo(
    s: Scenario,
    a: CandidateAction,
    n_trials: int = 1000,
    seed: int = 102,
    true_freight_mult: float = 1.0,
) -> dict[str, Any]:
    """Run 1,000-trial Monte Carlo simulation under correlated demand spikes & lead-time shocks."""
    rng = np.random.default_rng(seed + zlib.crc32(a.action_id.encode()) % 10_000)

    is_shock = rng.random(n_trials) < 0.20
    demand_mult = np.where(
        is_shock,
        rng.uniform(1.14, 1.36, size=n_trials),
        rng.normal(1.0, 0.05, size=n_trials),
    )
    demand_mult = np.clip(demand_mult, 0.84, 1.48)

    lt_delay = np.where(
        is_shock,
        np.abs(rng.normal(a.lead_time_vol * 1.45, a.lead_time_vol * 0.50, size=n_trials)),
        np.maximum(0.0, rng.normal(0.0, a.lead_time_vol * 0.28, size=n_trials)),
    )
    delivery_efficiency = np.clip(1.0 - 0.036 * lt_delay * a.demand_sensitivity, 0.65, 1.0)

    realized_demand = s.baseline_demand * demand_mult * (1.0 + a.discount_rate * (a.elasticity_beta - 1.0))
    effective_supply = s.inventory_on_hand + a.order_units * delivery_efficiency
    units_sold = np.minimum(realized_demand, effective_supply)
    unmet = np.maximum(0.0, realized_demand - units_sold)
    realized_sla = units_sold / np.maximum(1.0, realized_demand)

    sold_from_order = np.maximum(0.0, units_sold - s.inventory_on_hand)
    excess_order = np.maximum(0.0, a.order_units - sold_from_order)
    holding_cost = excess_order * a.unit_cost * 0.08

    revenue = units_sold * a.unit_price
    cogs = np.minimum(units_sold, s.inventory_on_hand) * s.base_unit_cost + sold_from_order * a.unit_cost + holding_cost
    freight = a.freight_cost * true_freight_mult * np.where(is_shock, 1.0 + 0.16 * a.demand_sensitivity, 1.0)
    stockout_cost = unmet * a.stockout_penalty_per_unit * np.where(realized_sla < SEVERE_SLA_BREACH, 1.40, 1.0)

    # Real-world operational/compliance cost when hard enterprise constraints are violated
    pe = evaluate_point_estimate(s, a, freight_mult=true_freight_mult)
    compliance_penalty = 0.0
    if not pe["constraints"]["working_capital"]["passed"]:
        compliance_penalty += (a.cash_outlay - MAX_WORKING_CAPITAL) * 0.34
    if not pe["constraints"]["supplier_capacity"]["passed"]:
        compliance_penalty += (a.order_units - a.supplier_capacity) * a.unit_price * 0.62
    if not pe["constraints"]["margin_floor"]["passed"]:
        compliance_penalty += 11_000.0

    profits = revenue - cogs - freight - stockout_cost - compliance_penalty

    p10 = float(np.percentile(profits, 10))
    p50 = float(np.percentile(profits, 50))
    p90 = float(np.percentile(profits, 90))
    tail = profits[profits <= p10]
    cvar10 = float(np.mean(tail)) if len(tail) > 0 else p10
    expected_profit = float(np.mean(profits))
    severe_sla_breach_prob = float(np.mean(realized_sla < SEVERE_SLA_BREACH))
    risk_adjusted_score = 0.60 * expected_profit + 0.40 * cvar10

    return {
        "expected_profit": round(expected_profit, 2),
        "p10": round(p10, 2),
        "p50": round(p50, 2),
        "p90": round(p90, 2),
        "cvar10": round(cvar10, 2),
        "risk_adjusted_score": round(risk_adjusted_score, 2),
        "severe_sla_breach_prob": round(severe_sla_breach_prob, 4),
        "mean_realized_sla": round(float(np.mean(realized_sla)), 4),
    }


def init_decision_ledger() -> None:
    """Initialize SQLite persistent Decision Ledger for closed-loop outcome tracking & recalibration."""
    if LEDGER_DB_PATH.exists():
        LEDGER_DB_PATH.unlink()
    con = sqlite3.connect(str(LEDGER_DB_PATH))
    con.execute("""
        CREATE TABLE decision_ledger (
            ledger_id INTEGER PRIMARY KEY AUTOINCREMENT,
            cycle INTEGER NOT NULL,
            scenario_id TEXT NOT NULL,
            family TEXT NOT NULL,
            region TEXT NOT NULL,
            chosen_action_id TEXT NOT NULL,
            chosen_label TEXT NOT NULL,
            policy_name TEXT NOT NULL,
            predicted_net_profit REAL NOT NULL,
            realized_net_profit REAL NOT NULL,
            forecast_error_abs REAL NOT NULL,
            cvar10 REAL NOT NULL,
            constraints_passed INTEGER NOT NULL,
            evidence_json TEXT NOT NULL
        );
    """)
    con.execute("""
        CREATE TABLE prior_recalibration (
            cycle INTEGER PRIMARY KEY,
            assumed_freight_mult REAL NOT NULL,
            assumed_elasticity_bias REAL NOT NULL,
            true_freight_mult REAL NOT NULL,
            true_elasticity_bias REAL NOT NULL,
            mae_dollars REAL NOT NULL,
            mape_pct REAL NOT NULL,
            total_realized_profit REAL NOT NULL
        );
    """)
    con.commit()
    con.close()


def run_full_benchmark(seed: int = 102) -> dict[str, Any]:
    """Execute all 3 local CPU experiments and persist DuckDB + SQLite Decision Ledger."""
    scenarios = generate_scenarios(seed=seed, n=50)
    build_duckdb_warehouse(scenarios)
    init_decision_ledger()

    policies = {
        "bi_threshold_rules": {"profit": 0.0, "violations": 0, "evidence_covered": 0},
        "unconstrained_heuristic": {"profit": 0.0, "violations": 0, "evidence_covered": 0},
        "constrained_di_engine": {"profit": 0.0, "violations": 0, "evidence_covered": 0},
    }

    exp2_point = {"expected_profit": 0.0, "p10_sum": 0.0, "cvar10_sum": 0.0, "severe_breach_scenarios": 0, "mean_breach_prob": []}
    exp2_cvar = {"expected_profit": 0.0, "p10_sum": 0.0, "cvar10_sum": 0.0, "severe_breach_scenarios": 0, "mean_breach_prob": []}

    scenario_details = []

    for idx, s in enumerate(scenarios):
        evals = []
        for a in s.actions:
            pe = evaluate_point_estimate(s, a)
            mc = simulate_monte_carlo(s, a, n_trials=1000, seed=seed + idx * 17)
            evals.append({"action": a, "pe": pe, "mc": mc})

        p_bi = next(e for e in evals if e["action"].strategy == "bi_default")
        p_uncon = max(evals, key=lambda e: e["pe"]["net_profit"])
        feasible = [e for e in evals if e["pe"]["feasible"]]
        if not feasible:
            feasible = evals
        p_di = max(feasible, key=lambda e: e["mc"]["risk_adjusted_score"])
        p_point = max(feasible, key=lambda e: e["pe"]["net_profit"])

        for key, chosen, has_evidence in [
            ("bi_threshold_rules", p_bi, False),
            ("unconstrained_heuristic", p_uncon, False),
            ("constrained_di_engine", p_di, True),
        ]:
            policies[key]["profit"] += chosen["mc"]["expected_profit"]
            if not chosen["pe"]["feasible"]:
                policies[key]["violations"] += 1
            if has_evidence:
                policies[key]["evidence_covered"] += 1

        exp2_point["expected_profit"] += p_point["mc"]["expected_profit"]
        exp2_point["p10_sum"] += p_point["mc"]["p10"]
        exp2_point["cvar10_sum"] += p_point["mc"]["cvar10"]
        exp2_point["mean_breach_prob"].append(p_point["mc"]["severe_sla_breach_prob"])
        if p_point["mc"]["severe_sla_breach_prob"] >= 0.15:
            exp2_point["severe_breach_scenarios"] += 1

        exp2_cvar["expected_profit"] += p_di["mc"]["expected_profit"]
        exp2_cvar["p10_sum"] += p_di["mc"]["p10"]
        exp2_cvar["cvar10_sum"] += p_di["mc"]["cvar10"]
        exp2_cvar["mean_breach_prob"].append(p_di["mc"]["severe_sla_breach_prob"])
        if p_di["mc"]["severe_sla_breach_prob"] >= 0.15:
            exp2_cvar["severe_breach_scenarios"] += 1

        scenario_details.append({
            "scenario_id": s.scenario_id,
            "family": s.family,
            "region": s.region,
            "product_line": s.product_line,
            "bi_alert_text": s.bi_alert_text,
            "bi_metric_sql": s.bi_metric_sql,
            "baseline_demand": s.baseline_demand,
            "inventory_on_hand": s.inventory_on_hand,
            "bi_choice": p_bi["action"].action_id,
            "di_choice": p_di["action"].action_id,
            "point_choice": p_point["action"].action_id,
            "options": [
                {
                    "action_id": e["action"].action_id,
                    "label": e["action"].label,
                    "strategy": e["action"].strategy,
                    "point_net_profit": e["pe"]["net_profit"],
                    "expected_profit": e["mc"]["expected_profit"],
                    "p10": e["mc"]["p10"],
                    "p50": e["mc"]["p50"],
                    "p90": e["mc"]["p90"],
                    "cvar10": e["mc"]["cvar10"],
                    "severe_sla_breach_prob": e["mc"]["severe_sla_breach_prob"],
                    "feasible": e["pe"]["feasible"],
                    "violations": e["pe"]["violations"],
                    "constraints": e["pe"]["constraints"],
                }
                for e in evals
            ],
        })

    n = len(scenarios)
    bi_profit = policies["bi_threshold_rules"]["profit"]
    uncon_profit = policies["unconstrained_heuristic"]["profit"]
    di_profit = policies["constrained_di_engine"]["profit"]

    exp1_summary = {
        "n_scenarios": n,
        "bi_threshold_rules": {
            "total_net_profit": round(bi_profit, 2),
            "violation_rate_pct": round(100.0 * policies["bi_threshold_rules"]["violations"] / n, 1),
            "violations_count": policies["bi_threshold_rules"]["violations"],
            "evidence_coverage_pct": 0.0,
        },
        "unconstrained_heuristic": {
            "total_net_profit": round(uncon_profit, 2),
            "violation_rate_pct": round(100.0 * policies["unconstrained_heuristic"]["violations"] / n, 1),
            "violations_count": policies["unconstrained_heuristic"]["violations"],
            "evidence_coverage_pct": 0.0,
        },
        "constrained_di_engine": {
            "total_net_profit": round(di_profit, 2),
            "lift_vs_bi_dollars": round(di_profit - bi_profit, 2),
            "lift_vs_bi_pct": round(100.0 * (di_profit - bi_profit) / abs(bi_profit), 1),
            "lift_vs_unconstrained_dollars": round(di_profit - uncon_profit, 2),
            "lift_vs_unconstrained_pct": round(100.0 * (di_profit - uncon_profit) / abs(uncon_profit), 1),
            "violation_rate_pct": round(100.0 * policies["constrained_di_engine"]["violations"] / n, 1),
            "violations_count": policies["constrained_di_engine"]["violations"],
            "evidence_coverage_pct": round(100.0 * policies["constrained_di_engine"]["evidence_covered"] / n, 1),
        },
    }

    p10_point_avg = exp2_point["p10_sum"] / n
    p10_cvar_avg = exp2_cvar["p10_sum"] / n
    cvar_point_avg = exp2_point["cvar10_sum"] / n
    cvar_cvar_avg = exp2_cvar["cvar10_sum"] / n
    point_tail_shortfall = (exp2_point["expected_profit"] / n) - cvar_point_avg
    cvar_tail_shortfall = (exp2_cvar["expected_profit"] / n) - cvar_cvar_avg
    tail_loss_reduction_pct = round(100.0 * (point_tail_shortfall - cvar_tail_shortfall) / point_tail_shortfall, 1)

    exp2_summary = {
        "n_trials_per_action": 1000,
        "point_estimate_di": {
            "total_expected_profit": round(exp2_point["expected_profit"], 2),
            "avg_p10_profit": round(p10_point_avg, 2),
            "avg_cvar10_profit": round(cvar_point_avg, 2),
            "avg_tail_shortfall": round(point_tail_shortfall, 2),
            "severe_sla_breach_rate_pct": round(100.0 * exp2_point["severe_breach_scenarios"] / n, 1),
            "mean_sla_breach_prob_pct": round(100.0 * float(np.mean(exp2_point["mean_breach_prob"])), 2),
        },
        "cvar_risk_aware_di": {
            "total_expected_profit": round(exp2_cvar["expected_profit"], 2),
            "avg_p10_profit": round(p10_cvar_avg, 2),
            "avg_cvar10_profit": round(cvar_cvar_avg, 2),
            "avg_tail_shortfall": round(cvar_tail_shortfall, 2),
            "severe_sla_breach_rate_pct": round(100.0 * exp2_cvar["severe_breach_scenarios"] / n, 1),
            "mean_sla_breach_prob_pct": round(100.0 * float(np.mean(exp2_cvar["mean_breach_prob"])), 2),
            "downside_tail_loss_reduction_pct": tail_loss_reduction_pct,
            "cvar10_uplift_per_decision": round(cvar_cvar_avg - cvar_point_avg, 2),
        },
    }

    # EXPERIMENT 3: Closed-Loop Decision Ledger & Outcome Recalibration across 3 Execution Cycles
    true_freight_mult = 1.42
    true_elasticity_bias = 0.82
    assumed_freight_mult = 1.00
    assumed_elasticity_bias = 1.18

    con = sqlite3.connect(str(LEDGER_DB_PATH))
    exp3_cycles = []
    rng_cl = np.random.default_rng(seed + 999)

    for cycle in (1, 2, 3):
        abs_errors = []
        ape_list = []
        total_realized = 0.0
        observed_freight_ratios = []
        observed_elast_ratios = []

        for idx, s in enumerate(scenarios):
            feasible_c = []
            for a in s.actions:
                pe_pred = evaluate_point_estimate(
                    s, a,
                    freight_mult=assumed_freight_mult,
                    elasticity_bias=assumed_elasticity_bias,
                )
                mc_pred = simulate_monte_carlo(s, a, n_trials=400, seed=seed + cycle * 100 + idx, true_freight_mult=assumed_freight_mult)
                if pe_pred["feasible"]:
                    feasible_c.append((a, pe_pred, mc_pred))
            if not feasible_c:
                a0 = s.actions[-1]
                feasible_c.append((a0, evaluate_point_estimate(s, a0, assumed_freight_mult, assumed_elasticity_bias), simulate_monte_carlo(s, a0, 400, seed + idx, assumed_freight_mult)))

            chosen_a, pred_pe, pred_mc = max(feasible_c, key=lambda item: item[2]["risk_adjusted_score"])
            predicted_profit = pred_pe["net_profit"]

            real_pe = evaluate_point_estimate(
                s, chosen_a,
                freight_mult=true_freight_mult,
                elasticity_bias=true_elasticity_bias,
            )
            noise = float(rng_cl.normal(0.0, 380.0))
            realized_profit = round(real_pe["net_profit"] + noise, 2)
            err = abs(realized_profit - predicted_profit)
            abs_errors.append(err)
            ape_list.append(100.0 * err / max(1.0, abs(realized_profit)))
            total_realized += realized_profit

            if chosen_a.freight_cost > 0:
                obs_f = (real_pe["freight"] + float(rng_cl.normal(0.0, 110.0))) / chosen_a.freight_cost
                observed_freight_ratios.append(obs_f)
            if chosen_a.discount_rate > 0:
                observed_elast_ratios.append(true_elasticity_bias + float(rng_cl.normal(0.0, 0.03)))

            evidence = {
                "sql_metric": s.bi_metric_sql,
                "assumed_freight_mult": round(assumed_freight_mult, 3),
                "assumed_elasticity_bias": round(assumed_elasticity_bias, 3),
                "constraints": pred_pe["constraints"],
                "cvar10": pred_mc["cvar10"],
            }
            con.execute(
                """INSERT INTO decision_ledger
                   (cycle, scenario_id, family, region, chosen_action_id, chosen_label,
                    policy_name, predicted_net_profit, realized_net_profit, forecast_error_abs,
                    cvar10, constraints_passed, evidence_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    cycle, s.scenario_id, s.family, s.region, chosen_a.action_id, chosen_a.label,
                    "Constrained CVaR DI Engine", round(predicted_profit, 2), realized_profit,
                    round(err, 2), pred_mc["cvar10"], 1 if pred_pe["feasible"] else 0,
                    json.dumps(evidence),
                ),
            )

        mae = float(np.mean(abs_errors))
        mape = float(np.mean(ape_list))
        con.execute(
            """INSERT INTO prior_recalibration VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                cycle, round(assumed_freight_mult, 4), round(assumed_elasticity_bias, 4),
                true_freight_mult, true_elasticity_bias, round(mae, 2), round(mape, 2), round(total_realized, 2),
            ),
        )
        exp3_cycles.append({
            "cycle": cycle,
            "assumed_freight_mult": round(assumed_freight_mult, 3),
            "assumed_elasticity_bias": round(assumed_elasticity_bias, 3),
            "mae_dollars": round(mae, 2),
            "mape_pct": round(mape, 2),
            "total_realized_profit": round(total_realized, 2),
        })

        if observed_freight_ratios:
            emp_f = float(np.mean(observed_freight_ratios))
            assumed_freight_mult = 0.35 * assumed_freight_mult + 0.65 * emp_f
        if observed_elast_ratios:
            emp_e = float(np.mean(observed_elast_ratios))
            assumed_elasticity_bias = 0.35 * assumed_elasticity_bias + 0.65 * emp_e

    con.commit()
    con.close()

    mae_c1 = exp3_cycles[0]["mae_dollars"]
    mae_c3 = exp3_cycles[2]["mae_dollars"]
    mae_reduction_pct = round(100.0 * (mae_c1 - mae_c3) / mae_c1, 1)

    return {
        "company": "Kestrel MedSupply Corp",
        "seed": seed,
        "constraints": {
            "min_margin_floor_pct": MIN_MARGIN_FLOOR * 100,
            "min_sla_target_pct": MIN_SLA_TARGET * 100,
            "max_working_capital_usd": MAX_WORKING_CAPITAL,
            "severe_sla_breach_pct": SEVERE_SLA_BREACH * 100,
        },
        "exp1": exp1_summary,
        "exp2": exp2_summary,
        "exp3": {
            "cycles": exp3_cycles,
            "mae_reduction_pct": mae_reduction_pct,
            "mae_c1_dollars": mae_c1,
            "mae_c3_dollars": mae_c3,
        },
        "scenarios": scenario_details,
    }


if __name__ == "__main__":
    res = run_full_benchmark()
    print(json.dumps({k: v for k, v in res.items() if k != "scenarios"}, indent=2))
