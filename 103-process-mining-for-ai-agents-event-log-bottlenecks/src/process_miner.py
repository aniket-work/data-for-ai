"""
Alderbrook Freight & Claims — Event-Log Process Mining Engine
100% local CPU: DuckDB + NetworkX + NumPy
Discovers Directly-Follows Graphs (DFG), Waiting vs Service Time Bottlenecks,
Execution Variants, Conformance Violations, and What-If Cycle-Time Simulations.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import networkx as nx
import numpy as np

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "alderbrook_event_log.duckdb"
PARQUET_PATH = DATA_DIR / "event_log.parquet"

# Normative reference model: allowed transitions for conformant execution
NORMATIVE_EDGES = {
    ("Claim_Submitted", "Doc_Intake_Check"),
    ("Doc_Intake_Check", "Carrier_Liability_Verify"),
    ("Carrier_Liability_Verify", "Adjuster_Valuation"),
    ("Adjuster_Valuation", "Compliance_Approval"),
    ("Adjuster_Valuation", "Auto_Threshold_Clear"),
    ("Compliance_Approval", "Payout_Issued"),
    ("Auto_Threshold_Clear", "Payout_Issued"),
    ("Adjuster_Valuation", "Claim_Rejected"),
}

HIGH_VALUE_THRESHOLD = 15000.0
REWORK_UNIT_COST_USD = 185.0
ESCALATION_UNIT_COST_USD = 140.0


def generate_event_log(n_cases: int = 6000, seed: int = 103) -> Path:
    """Generate 6,000 realistic commercial cargo claim cases (~45,000 events) in DuckDB + Parquet."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    regions = ["North", "South", "Midwest", "West", "Coastal"]
    region_probs = [0.22, 0.18, 0.20, 0.21, 0.19]
    priorities = ["Standard", "Expedited", "HighValue"]

    intake_staff = [f"INT-{i:02d}" for i in range(1, 9)]
    carrier_staff = [f"CAR-{i:02d}" for i in range(1, 6)]  # Understaffed bottleneck desk!
    adjuster_staff = [f"ADJ-{i:02d}" for i in range(1, 13)]
    compliance_staff = [f"CMP-{i:02d}" for i in range(1, 7)]
    treasury_staff = [f"TRS-{i:02d}" for i in range(1, 5)]

    start_epoch = datetime(2026, 1, 2, 8, 0, 0)
    rows: list[tuple[Any, ...]] = []

    for idx in range(1, n_cases + 1):
        case_id = f"CLM-{100000 + idx}"
        region = str(rng.choice(regions, p=region_probs))
        # Log-normal claim amounts: ~38% are >= $15,000 (HighValue compliance threshold)
        claim_amt = float(np.round(np.clip(rng.lognormal(mean=9.35, sigma=0.88), 850.0, 145000.0), 2))
        if claim_amt >= HIGH_VALUE_THRESHOLD:
            priority = "HighValue"
            sla_hours = 72.0
        elif rng.random() < 0.28:
            priority = "Expedited"
            sla_hours = 48.0
        else:
            priority = "Standard"
            sla_hours = 72.0

        # Spread arrivals over 180 days
        arrival_offset_min = float(rng.uniform(0, 180 * 24 * 60))
        cur = start_epoch + timedelta(minutes=arrival_offset_min)

        def add_event(activity: str, dept: str, resource: str, wait_h: float, svc_h: float) -> None:
            nonlocal cur
            start_t = cur + timedelta(hours=max(0.02, wait_h))
            end_t = start_t + timedelta(hours=max(0.05, svc_h))
            rows.append((
                case_id,
                activity,
                start_t,
                end_t,
                resource,
                dept,
                claim_amt,
                region,
                priority,
                sla_hours,
            ))
            cur = end_t

        # 1. Claim_Submitted
        add_event("Claim_Submitted", "Intake", "PORTAL-AUTO", 0.0, float(rng.uniform(0.08, 0.25)))

        # 2. Doc_Intake_Check
        add_event(
            "Doc_Intake_Check",
            "Intake",
            str(rng.choice(intake_staff)),
            float(rng.gamma(2.0, 1.4)),  # ~2.8h wait
            float(rng.uniform(0.4, 1.1)),
        )

        # Regional congestion factor for CarrierDesk bottleneck
        carrier_mult = 1.32 if region in ("Coastal", "West") else 0.92

        # 3. Carrier_Liability_Verify (SEVERE QUEUE BOTTLENECK: long wait, short service!)
        add_event(
            "Carrier_Liability_Verify",
            "CarrierDesk",
            str(rng.choice(carrier_staff)),
            float(rng.gamma(4.2, 9.8) * carrier_mult),  # ~38-54h wait!
            float(rng.uniform(0.5, 1.2)),
        )

        # 4. Adjuster_Valuation
        adj_res = str(rng.choice(adjuster_staff))
        add_event(
            "Adjuster_Valuation",
            "Adjusting",
            adj_res,
            float(rng.gamma(2.2, 2.5)),  # ~5.5h wait
            float(rng.uniform(0.9, 2.4)),
        )

        # Defect A: Rework Loop (missing BOL / damaged-photo re-check)
        rework_prob = 0.30 if region in ("Coastal", "South") else 0.21
        rework_loops = 0
        if rng.random() < rework_prob:
            rework_loops = 2 if rng.random() < 0.18 else 1
            for _ in range(rework_loops):
                add_event(
                    "Doc_Rework_Request",
                    "Documentation",
                    str(rng.choice(intake_staff)),
                    float(rng.gamma(2.0, 2.2)),
                    float(rng.uniform(0.6, 1.5)),
                )
                add_event(
                    "Doc_Intake_Check",
                    "Intake",
                    str(rng.choice(intake_staff)),
                    float(rng.gamma(2.0, 1.8)),
                    float(rng.uniform(0.4, 1.0)),
                )
                add_event(
                    "Carrier_Liability_Verify",
                    "CarrierDesk",
                    str(rng.choice(carrier_staff)),
                    float(rng.gamma(3.8, 8.8) * carrier_mult),  # Re-enters bottleneck queue!
                    float(rng.uniform(0.4, 1.0)),
                )
                add_event(
                    "Adjuster_Valuation",
                    "Adjusting",
                    adj_res,
                    float(rng.gamma(2.0, 2.2)),
                    float(rng.uniform(0.7, 1.8)),
                )

        # Defect B: Ping-Pong Escalation between Adjusting and CarrierDesk (~8.5% of cases)
        if rng.random() < 0.085:
            add_event(
                "Escalation_Review",
                "CarrierDesk",
                str(rng.choice(carrier_staff)),
                float(rng.gamma(3.0, 4.5)),
                float(rng.uniform(0.8, 2.0)),
            )
            add_event(
                "Adjuster_Valuation",
                "Adjusting",
                adj_res,
                float(rng.gamma(2.0, 2.0)),
                float(rng.uniform(0.6, 1.4)),
            )

        # Rejection branch (~7.5% of cases)
        if rng.random() < 0.075:
            add_event(
                "Claim_Rejected",
                "Adjusting",
                adj_res,
                float(rng.gamma(1.8, 1.5)),
                float(rng.uniform(0.3, 0.7)),
            )
            # Small fraction disputed and reopened
            if rng.random() < 0.24:
                add_event(
                    "Dispute_Reopened",
                    "Compliance",
                    str(rng.choice(compliance_staff)),
                    float(rng.gamma(3.0, 5.0)),
                    float(rng.uniform(1.0, 2.5)),
                )
                add_event(
                    "Payout_Issued",
                    "Treasury",
                    str(rng.choice(treasury_staff)),
                    float(rng.gamma(2.0, 2.0)),
                    float(rng.uniform(0.2, 0.5)),
                )
            continue

        # Compliance / Approval Gate vs Defect C: Maverick Compliance Bypass
        if claim_amt >= HIGH_VALUE_THRESHOLD:
            # Maverick bypass concentrated in Coastal/West regions
            bypass_prob = 0.135 if region in ("Coastal", "West") else 0.042
            if rng.random() < bypass_prob:
                # MAVERICK BYPASS: skips Compliance_Approval straight to Payout_Issued!
                add_event(
                    "Payout_Issued",
                    "Treasury",
                    str(rng.choice(treasury_staff)),
                    float(rng.gamma(1.6, 1.8)),
                    float(rng.uniform(0.2, 0.6)),
                )
            else:
                add_event(
                    "Compliance_Approval",
                    "Compliance",
                    str(rng.choice(compliance_staff)),
                    float(rng.gamma(2.5, 3.6)),  # ~9h wait
                    float(rng.uniform(0.5, 1.4)),
                )
                add_event(
                    "Payout_Issued",
                    "Treasury",
                    str(rng.choice(treasury_staff)),
                    float(rng.gamma(1.8, 1.9)),
                    float(rng.uniform(0.2, 0.5)),
                )
        else:
            # Low/medium value auto threshold clear
            if rng.random() < 0.06:
                # Unnecessary manual compliance review on low-value claim (minor over-processing)
                add_event(
                    "Compliance_Approval",
                    "Compliance",
                    str(rng.choice(compliance_staff)),
                    float(rng.gamma(2.2, 3.0)),
                    float(rng.uniform(0.4, 1.0)),
                )
            else:
                add_event(
                    "Auto_Threshold_Clear",
                    "Compliance",
                    "RULES-BOT",
                    float(rng.uniform(0.05, 0.25)),
                    float(rng.uniform(0.05, 0.12)),
                )
            add_event(
                "Payout_Issued",
                "Treasury",
                str(rng.choice(treasury_staff)),
                float(rng.gamma(1.8, 1.8)),
                float(rng.uniform(0.2, 0.5)),
            )

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))
    con.execute("""
        CREATE TABLE event_log (
            case_id VARCHAR,
            activity VARCHAR,
            start_ts TIMESTAMP,
            end_ts TIMESTAMP,
            resource VARCHAR,
            department VARCHAR,
            claim_amount_usd DOUBLE,
            region VARCHAR,
            priority VARCHAR,
            sla_target_hours DOUBLE
        )
    """)
    con.executemany("INSERT INTO event_log VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute(f"COPY event_log TO '{PARQUET_PATH}' (FORMAT PARQUET)")
    con.close()
    return DB_PATH


class ProcessMiner:
    """DuckDB + NetworkX Process Mining Engine for AI Agents."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        if not db_path.exists():
            generate_event_log()
        self.db_path = db_path
        self.con = duckdb.connect(str(db_path), read_only=True)

    def overview(self) -> dict[str, Any]:
        row = self.con.execute("""
            WITH cases AS (
                SELECT
                    case_id,
                    MIN(start_ts) AS c_start,
                    MAX(end_ts) AS c_end,
                    ANY_VALUE(claim_amount_usd) AS claim_amt,
                    ANY_VALUE(sla_target_hours) AS sla_h,
                    EXTRACT(EPOCH FROM (MAX(end_ts) - MIN(start_ts))) / 3600.0 AS cycle_h,
                    SUM(EXTRACT(EPOCH FROM (end_ts - start_ts))) / 3600.0 AS service_h
                FROM event_log
                GROUP BY case_id
            )
            SELECT
                (SELECT COUNT(*) FROM event_log) AS total_events,
                COUNT(*) AS total_cases,
                COUNT(DISTINCT (SELECT COUNT(DISTINCT activity) FROM event_log)) AS _unused,
                ROUND(MEDIAN(cycle_h), 2) AS median_cycle_h,
                ROUND(QUANTILE_CONT(cycle_h, 0.95), 2) AS p95_cycle_h,
                ROUND(AVG(cycle_h), 2) AS mean_cycle_h,
                ROUND(AVG(service_h), 2) AS mean_service_h,
                ROUND(AVG(cycle_h - service_h), 2) AS mean_wait_h,
                ROUND(100.0 * AVG(CASE WHEN cycle_h <= sla_h THEN 1.0 ELSE 0.0 END), 2) AS sla_compliance_pct,
                ROUND(SUM(claim_amt), 2) AS total_claim_volume_usd
            FROM cases
        """).fetchone()
        n_acts = self.con.execute("SELECT COUNT(DISTINCT activity) FROM event_log").fetchone()[0]
        mean_cycle = float(row[5])
        mean_wait = float(row[7])
        return {
            "company": "Alderbrook Freight & Claims",
            "total_events": int(row[0]),
            "total_cases": int(row[1]),
            "distinct_activities": int(n_acts),
            "median_cycle_h": float(row[3]),
            "p95_cycle_h": float(row[4]),
            "mean_cycle_h": mean_cycle,
            "mean_service_h": float(row[6]),
            "mean_wait_h": mean_wait,
            "wait_share_pct": round(100.0 * mean_wait / mean_cycle, 2),
            "sla_compliance_pct": float(row[8]),
            "total_claim_volume_usd": float(row[9]),
        }

    def mine_dfg(self) -> dict[str, Any]:
        """Discover Directly-Follows Graph with edge counts, waiting times, and NetworkX centrality."""
        edges_raw = self.con.execute("""
            WITH ordered AS (
                SELECT
                    case_id,
                    activity,
                    start_ts,
                    end_ts,
                    LEAD(activity) OVER (PARTITION BY case_id ORDER BY start_ts, end_ts) AS next_act,
                    LEAD(start_ts) OVER (PARTITION BY case_id ORDER BY start_ts, end_ts) AS next_start
                FROM event_log
            )
            SELECT
                activity AS src,
                next_act AS dst,
                COUNT(*) AS freq,
                COUNT(DISTINCT case_id) AS case_count,
                ROUND(MEDIAN(EXTRACT(EPOCH FROM (next_start - end_ts)) / 3600.0), 2) AS median_wait_h,
                ROUND(QUANTILE_CONT(EXTRACT(EPOCH FROM (next_start - end_ts)) / 3600.0, 0.95), 2) AS p95_wait_h,
                ROUND(AVG(EXTRACT(EPOCH FROM (next_start - end_ts)) / 3600.0), 2) AS mean_wait_h,
                ROUND(SUM(EXTRACT(EPOCH FROM (next_start - end_ts)) / 3600.0), 1) AS total_wait_h
            FROM ordered
            WHERE next_act IS NOT NULL
            GROUP BY activity, next_act
            ORDER BY total_wait_h DESC
        """).fetchall()

        nodes_raw = self.con.execute("""
            SELECT
                activity,
                ANY_VALUE(department) AS department,
                COUNT(*) AS event_count,
                COUNT(DISTINCT case_id) AS case_count,
                ROUND(AVG(EXTRACT(EPOCH FROM (end_ts - start_ts)) / 3600.0), 2) AS mean_service_h,
                ROUND(MEDIAN(EXTRACT(EPOCH FROM (end_ts - start_ts)) / 3600.0), 2) AS median_service_h
            FROM event_log
            GROUP BY activity
            ORDER BY event_count DESC
        """).fetchall()

        G = nx.DiGraph()
        edges = []
        total_wait_all = sum(float(r[7]) for r in edges_raw)
        for r in edges_raw:
            src, dst = r[0], r[1]
            is_norm = (src, dst) in NORMATIVE_EDGES
            wait_share = round(100.0 * float(r[7]) / total_wait_all, 2) if total_wait_all > 0 else 0.0
            edge_obj = {
                "src": src,
                "dst": dst,
                "freq": int(r[2]),
                "case_count": int(r[3]),
                "median_wait_h": float(r[4]),
                "p95_wait_h": float(r[5]),
                "mean_wait_h": float(r[6]),
                "total_wait_h": float(r[7]),
                "wait_share_pct": wait_share,
                "is_normative": is_norm,
            }
            edges.append(edge_obj)
            G.add_edge(src, dst, weight=float(r[7]), freq=int(r[2]))

        betweenness = nx.betweenness_centrality(G)
        nodes = [
            {
                "activity": r[0],
                "department": r[1],
                "event_count": int(r[2]),
                "case_count": int(r[3]),
                "mean_service_h": float(r[4]),
                "median_service_h": float(r[5]),
                "betweenness": round(float(betweenness.get(r[0], 0.0)), 3),
            }
            for r in nodes_raw
        ]

        return {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "total_wait_hours": round(total_wait_all, 1),
            "top_bottleneck_edge": edges[0] if edges else None,
            "nodes": nodes,
            "edges": edges,
        }

    def mine_variants(self, top_k: int = 12) -> dict[str, Any]:
        """Cluster cases into exact execution variants."""
        rows = self.con.execute("""
            WITH seq AS (
                SELECT
                    case_id,
                    STRING_AGG(activity, ' -> ' ORDER BY start_ts, end_ts) AS trace,
                    EXTRACT(EPOCH FROM (MAX(end_ts) - MIN(start_ts))) / 3600.0 AS cycle_h,
                    ANY_VALUE(sla_target_hours) AS sla_h,
                    ANY_VALUE(claim_amount_usd) AS claim_amt
                FROM event_log
                GROUP BY case_id
            )
            SELECT
                trace,
                COUNT(*) AS cases,
                ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM seq), 2) AS pct_cases,
                ROUND(MEDIAN(cycle_h), 2) AS median_cycle_h,
                ROUND(QUANTILE_CONT(cycle_h, 0.95), 2) AS p95_cycle_h,
                ROUND(100.0 * AVG(CASE WHEN cycle_h <= sla_h THEN 1.0 ELSE 0.0 END), 2) AS sla_pct,
                ROUND(AVG(claim_amt), 2) AS avg_claim_usd
            FROM seq
            GROUP BY trace
            ORDER BY cases DESC
        """).fetchall()

        variants = []
        for idx, r in enumerate(rows, 1):
            trace = r[0]
            has_rework = "Doc_Rework_Request" in trace
            has_bypass = "Adjuster_Valuation -> Payout_Issued" in trace
            has_escalation = "Escalation_Review" in trace
            variants.append({
                "variant_id": f"V{idx:02d}",
                "trace": trace,
                "cases": int(r[1]),
                "pct_cases": float(r[2]),
                "median_cycle_h": float(r[3]),
                "p95_cycle_h": float(r[4]),
                "sla_pct": float(r[5]),
                "avg_claim_usd": float(r[6]),
                "flags": [
                    f for f, cond in [
                        ("rework_loop", has_rework),
                        ("maverick_bypass", has_bypass),
                        ("escalation_pingpong", has_escalation),
                    ] if cond
                ],
            })
        return {
            "total_variants": len(variants),
            "top_variants": variants[:top_k],
            "all_variants": variants,
        }

    def check_conformance(self) -> dict[str, Any]:
        """Replay all 6,000 cases against the normative model and quantify rework & bypass waste."""
        rows = self.con.execute("""
            SELECT
                case_id,
                LIST(activity ORDER BY start_ts, end_ts) AS acts,
                ANY_VALUE(claim_amount_usd) AS claim_amt,
                ANY_VALUE(region) AS region,
                ANY_VALUE(priority) AS priority,
                ANY_VALUE(sla_target_hours) AS sla_h,
                EXTRACT(EPOCH FROM (MAX(end_ts) - MIN(start_ts))) / 3600.0 AS cycle_h
            FROM event_log
            GROUP BY case_id
        """).fetchall()

        total_cases = len(rows)
        conformant = 0
        fitness_scores: list[float] = []

        rework_cases = 0
        rework_loop_instances = 0
        rework_extra_hours = 0.0

        maverick_cases = 0
        maverick_exposure_usd = 0.0
        maverick_by_region: Counter[str] = Counter()

        escalation_cases = 0
        reopen_cases = 0
        overprocess_low_val_cases = 0

        violation_examples: list[dict[str, Any]] = []
        happy_cycles: list[float] = []
        rework_cycles: list[float] = []

        for case_id, acts, claim_amt, region, priority, sla_h, cycle_h in rows:
            transitions = list(zip(acts[:-1], acts[1:]))
            valid_t = sum(1 for t in transitions if t in NORMATIVE_EDGES)
            rework_cnt = acts.count("Doc_Rework_Request")
            is_maverick = (
                claim_amt >= HIGH_VALUE_THRESHOLD
                and "Payout_Issued" in acts
                and "Compliance_Approval" not in acts
            )
            is_escalation = "Escalation_Review" in acts
            is_reopen = "Dispute_Reopened" in acts
            is_overproc = (claim_amt < HIGH_VALUE_THRESHOLD and "Compliance_Approval" in acts)

            # Edge-based token replay fitness with compliance penalty
            base_fit = valid_t / max(1, len(transitions))
            if is_maverick:
                base_fit = max(0.0, base_fit - 0.35)
            fitness_scores.append(base_fit)

            case_violations = []
            if rework_cnt > 0:
                rework_cases += 1
                rework_loop_instances += rework_cnt
                rework_cycles.append(float(cycle_h))
                case_violations.append(f"rework_x{rework_cnt}")
            if is_maverick:
                maverick_cases += 1
                maverick_exposure_usd += float(claim_amt)
                maverick_by_region[str(region)] += 1
                case_violations.append("maverick_compliance_bypass")
            if is_escalation:
                escalation_cases += 1
                case_violations.append("escalation_pingpong")
            if is_reopen:
                reopen_cases += 1
                case_violations.append("dispute_reopened")
            if is_overproc:
                overprocess_low_val_cases += 1

            if not case_violations:
                conformant += 1
                happy_cycles.append(float(cycle_h))
            elif len(violation_examples) < 25:
                violation_examples.append({
                    "case_id": case_id,
                    "region": region,
                    "claim_amount_usd": round(float(claim_amt), 2),
                    "cycle_h": round(float(cycle_h), 2),
                    "violations": case_violations,
                    "trace": " -> ".join(acts),
                })

        median_happy = float(np.median(happy_cycles)) if happy_cycles else 0.0
        median_rework = float(np.median(rework_cycles)) if rework_cycles else 0.0
        rework_extra_hours = max(0.0, (median_rework - median_happy) * rework_cases)
        rework_cost_usd = rework_loop_instances * REWORK_UNIT_COST_USD
        escalation_cost_usd = escalation_cases * ESCALATION_UNIT_COST_USD

        return {
            "total_cases": total_cases,
            "conformant_cases": conformant,
            "non_conformant_cases": total_cases - conformant,
            "conformant_rate_pct": round(100.0 * conformant / total_cases, 2),
            "non_conformant_rate_pct": round(100.0 * (total_cases - conformant) / total_cases, 2),
            "mean_replay_fitness": round(float(np.mean(fitness_scores)), 4),
            "rework_cases": rework_cases,
            "rework_case_rate_pct": round(100.0 * rework_cases / total_cases, 2),
            "rework_loop_instances": rework_loop_instances,
            "rework_cost_usd": round(rework_cost_usd, 2),
            "rework_extra_cycle_hours": round(rework_extra_hours, 1),
            "median_happy_cycle_h": round(median_happy, 2),
            "median_rework_cycle_h": round(median_rework, 2),
            "maverick_bypass_cases": maverick_cases,
            "maverick_high_val_bypass_pct": round(
                100.0 * maverick_cases / max(1, sum(1 for r in rows if r[2] >= HIGH_VALUE_THRESHOLD and "Payout_Issued" in r[1])),
                2,
            ),
            "maverick_exposure_usd": round(maverick_exposure_usd, 2),
            "maverick_by_region": dict(maverick_by_region.most_common()),
            "escalation_cases": escalation_cases,
            "escalation_cost_usd": round(escalation_cost_usd, 2),
            "dispute_reopen_cases": reopen_cases,
            "overprocess_low_val_cases": overprocess_low_val_cases,
            "total_avoidable_waste_usd": round(rework_cost_usd + escalation_cost_usd, 2),
            "violation_examples": violation_examples,
        }

    def regional_breakdown(self) -> list[dict[str, Any]]:
        """Regional breakdown of cycle time, CarrierDesk wait, rework rate, and maverick bypasses."""
        rows = self.con.execute("""
            WITH ordered AS (
                SELECT
                    case_id,
                    region,
                    activity,
                    start_ts,
                    end_ts,
                    claim_amount_usd,
                    sla_target_hours,
                    LEAD(activity) OVER (PARTITION BY case_id ORDER BY start_ts, end_ts) AS next_act,
                    LEAD(start_ts) OVER (PARTITION BY case_id ORDER BY start_ts, end_ts) AS next_start
                FROM event_log
            ),
            case_agg AS (
                SELECT
                    case_id,
                    ANY_VALUE(region) AS region,
                    ANY_VALUE(claim_amount_usd) AS claim_amt,
                    ANY_VALUE(sla_target_hours) AS sla_h,
                    EXTRACT(EPOCH FROM (MAX(end_ts) - MIN(start_ts))) / 3600.0 AS cycle_h,
                    MAX(CASE WHEN activity = 'Doc_Rework_Request' THEN 1 ELSE 0 END) AS has_rework,
                    MAX(CASE WHEN activity = 'Compliance_Approval' THEN 1 ELSE 0 END) AS has_comp,
                    MAX(CASE WHEN activity = 'Payout_Issued' THEN 1 ELSE 0 END) AS has_payout,
                    AVG(CASE WHEN activity = 'Doc_Intake_Check' AND next_act = 'Carrier_Liability_Verify'
                        THEN EXTRACT(EPOCH FROM (next_start - end_ts)) / 3600.0 END) AS carrier_wait_h
                FROM ordered
                GROUP BY case_id
            )
            SELECT
                region,
                COUNT(*) AS cases,
                ROUND(MEDIAN(cycle_h), 2) AS median_cycle_h,
                ROUND(AVG(carrier_wait_h), 2) AS avg_carrier_wait_h,
                ROUND(100.0 * AVG(has_rework), 2) AS rework_pct,
                SUM(CASE WHEN claim_amt >= 15000 AND has_payout = 1 AND has_comp = 0 THEN 1 ELSE 0 END) AS maverick_cases,
                ROUND(100.0 * AVG(CASE WHEN cycle_h <= sla_h THEN 1.0 ELSE 0.0 END), 2) AS sla_pct
            FROM case_agg
            GROUP BY region
            ORDER BY median_cycle_h DESC
        """).fetchall()
        return [
            {
                "region": r[0],
                "cases": int(r[1]),
                "median_cycle_h": float(r[2]),
                "avg_carrier_wait_h": float(r[3]),
                "rework_pct": float(r[4]),
                "maverick_cases": int(r[5]),
                "sla_pct": float(r[6]),
            }
            for r in rows
        ]

    def simulate_what_if(
        self,
        rework_reduction_pct: float = 0.0,
        carrier_wait_reduction_pct: float = 0.0,
        enforce_compliance_gate: bool = False,
    ) -> dict[str, Any]:
        """
        Counterfactual What-If simulation over all 6,000 cases:
        - rework_reduction_pct: 0..100 (% of Doc_Rework_Request loops eliminated via pre-intake AI validation)
        - carrier_wait_reduction_pct: 0..100 (% reduction in Doc_Intake_Check -> Carrier_Liability_Verify queue wait)
        - enforce_compliance_gate: if True, eliminates 100% of maverick high-value compliance bypasses
          (adding Compliance_Approval service+wait of 6.5h on bypassed cases while removing audit exposure)
        """
        rows = self.con.execute("""
            WITH ordered AS (
                SELECT
                    case_id,
                    activity,
                    start_ts,
                    end_ts,
                    claim_amount_usd,
                    sla_target_hours,
                    LEAD(activity) OVER (PARTITION BY case_id ORDER BY start_ts, end_ts) AS next_act,
                    LEAD(start_ts) OVER (PARTITION BY case_id ORDER BY start_ts, end_ts) AS next_start
                FROM event_log
            )
            SELECT
                case_id,
                LIST(activity ORDER BY start_ts, end_ts) AS acts,
                LIST(EXTRACT(EPOCH FROM (end_ts - start_ts)) / 3600.0 ORDER BY start_ts, end_ts) AS svcs,
                LIST(COALESCE(EXTRACT(EPOCH FROM (next_start - end_ts)) / 3600.0, 0.0) ORDER BY start_ts, end_ts) AS waits,
                LIST(next_act ORDER BY start_ts, end_ts) AS next_acts,
                ANY_VALUE(claim_amount_usd) AS claim_amt,
                ANY_VALUE(sla_target_hours) AS sla_h
            FROM ordered
            GROUP BY case_id
        """).fetchall()

        rng = np.random.default_rng(103)
        r_frac = max(0.0, min(1.0, rework_reduction_pct / 100.0))
        w_frac = max(0.0, min(1.0, carrier_wait_reduction_pct / 100.0))

        sim_cycles: list[float] = []
        sla_hits = 0
        rework_loops_remaining = 0
        maverick_remaining = 0
        maverick_exposure_remaining = 0.0

        for case_id, acts, svcs, waits, next_acts, claim_amt, sla_h in rows:
            total_h = 0.0
            i = 0
            n = len(acts)
            is_maverick = (
                claim_amt >= HIGH_VALUE_THRESHOLD
                and "Payout_Issued" in acts
                and "Compliance_Approval" not in acts
            )

            while i < n:
                act = acts[i]
                # If a rework block starts (Doc_Rework_Request -> Doc_Intake_Check -> Carrier_Liability_Verify -> Adjuster_Valuation)
                if act == "Doc_Rework_Request" and r_frac > 0.0 and rng.random() < r_frac:
                    # Skip the 4-step rework loop
                    i += 4
                    continue
                if act == "Doc_Rework_Request":
                    rework_loops_remaining += 1

                svc = float(svcs[i])
                wait = float(waits[i])
                nxt = next_acts[i]
                if act == "Doc_Intake_Check" and nxt == "Carrier_Liability_Verify":
                    wait = wait * (1.0 - w_frac)
                total_h += svc + wait
                i += 1

            if is_maverick:
                if enforce_compliance_gate:
                    total_h += 6.5  # Automated pre-checked compliance gate
                else:
                    maverick_remaining += 1
                    maverick_exposure_remaining += float(claim_amt)

            sim_cycles.append(total_h)
            if total_h <= float(sla_h):
                sla_hits += 1

        arr = np.array(sim_cycles, dtype=np.float64)
        return {
            "rework_reduction_pct": rework_reduction_pct,
            "carrier_wait_reduction_pct": carrier_wait_reduction_pct,
            "enforce_compliance_gate": enforce_compliance_gate,
            "median_cycle_h": round(float(np.median(arr)), 2),
            "p95_cycle_h": round(float(np.percentile(arr, 95)), 2),
            "mean_cycle_h": round(float(np.mean(arr)), 2),
            "sla_compliance_pct": round(100.0 * sla_hits / len(rows), 2),
            "rework_loops_remaining": rework_loops_remaining,
            "rework_cost_remaining_usd": round(rework_loops_remaining * REWORK_UNIT_COST_USD, 2),
            "maverick_cases_remaining": maverick_remaining,
            "maverick_exposure_remaining_usd": round(maverick_exposure_remaining, 2),
        }

    def build_agent_context_packet(self) -> dict[str, Any]:
        """Compact, structured process-mining context packet ready for an AI agent."""
        ov = self.overview()
        dfg = self.mine_dfg()
        variants = self.mine_variants(top_k=8)
        conf = self.check_conformance()
        regions = self.regional_breakdown()
        return {
            "overview": ov,
            "top_dfg_edges": dfg["edges"][:10],
            "nodes": dfg["nodes"],
            "top_variants": variants["top_variants"],
            "total_variants": variants["total_variants"],
            "conformance": {k: v for k, v in conf.items() if k != "violation_examples"},
            "regions": regions,
        }


if __name__ == "__main__":
    import time
    t0 = time.perf_counter()
    generate_event_log()
    miner = ProcessMiner()
    ov = miner.overview()
    dfg = miner.mine_dfg()
    conf = miner.check_conformance()
    dt = time.perf_counter() - t0
    print(f"Built Alderbrook event log & mined process in {dt:.2f}s")
    print(json.dumps({"overview": ov, "top_edge": dfg["top_bottleneck_edge"], "conformance": {k: v for k, v in conf.items() if k != 'violation_examples'}}, indent=2))
