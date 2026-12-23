"""
VerveGrid Logistics — Context Graph & Decision Trace Engine (Lesson 95)
100% local CPU implementation using SQLite + NetworkX MultiDiGraph.

Captures not just final CRM/ERP state, but the full decision trace:
  Entities (Customers) -> Policies -> Evidence/Signals -> Exceptions -> Approvals -> Precedents
"""
from __future__ import annotations

import hashlib
import json
import random
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import networkx as nx

EVAL_DATE = date(2026, 12, 23)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "vervegrid_decisions.db"

APPROVERS = [
    {"id": "APP-AE", "name": "Account Executive", "role": "AE", "rank": 1},
    {"id": "APP-RVP", "name": "Regional VP Sales", "role": "RVP", "rank": 2},
    {"id": "APP-OPS", "name": "VP Cold-Chain Ops", "role": "VP_OPS", "rank": 3},
    {"id": "APP-FIN", "name": "Finance Controller", "role": "FINANCE", "rank": 3},
    {"id": "APP-RISK", "name": "Chief Risk Officer", "role": "RISK", "rank": 4},
    {"id": "APP-CFO", "name": "Chief Financial Officer", "role": "CFO", "rank": 5},
]

POLICIES = [
    # Renewal Discounts (5)
    {"id": "POL-RD-01", "domain": "renewal_discount", "version": "2.1", "name": "Strategic Renewal Discount Cap", "tier": "Strategic", "max_value": 15.0, "exception_max": 26.0, "min_approver_rank": 3, "hard_guardrail": False, "text": "Strategic accounts receive up to 15% renewal discount. Exceptions up to 26% require verified competitor quote or SLA breach telemetry and Finance/CFO approval."},
    {"id": "POL-RD-02", "domain": "renewal_discount", "version": "2.1", "name": "Enterprise Renewal Discount Cap", "tier": "Enterprise", "max_value": 12.0, "exception_max": 22.0, "min_approver_rank": 2, "hard_guardrail": False, "text": "Enterprise accounts receive up to 12% renewal discount. Exceptions up to 22% require documented SLA breach or multi-year lock-in evidence."},
    {"id": "POL-RD-03", "domain": "renewal_discount", "version": "2.0", "name": "Mid-Market Renewal Discount Cap", "tier": "Mid-Market", "max_value": 8.0, "exception_max": 15.0, "min_approver_rank": 2, "hard_guardrail": False, "text": "Mid-Market accounts receive up to 8% renewal discount. Exceptions up to 15% require competitor quote evidence and RVP approval."},
    {"id": "POL-RD-04", "domain": "renewal_discount", "version": "1.4", "name": "SMB Renewal Discount Cap", "tier": "SMB", "max_value": 5.0, "exception_max": 8.0, "min_approver_rank": 2, "hard_guardrail": False, "text": "SMB accounts receive up to 5% standard renewal discount. No exceptions above 8%."},
    {"id": "POL-RD-05", "domain": "renewal_discount", "version": "3.0", "name": "Hard Gross Margin Floor", "tier": "ALL", "max_value": 22.0, "exception_max": 22.0, "min_approver_rank": 5, "hard_guardrail": True, "text": "HARD GUARDRAIL: No renewal discount may push net account gross margin below 22.0%. Non-waivable."},
    # SLA Credit Waivers (4)
    {"id": "POL-SC-01", "domain": "sla_credit", "version": "2.0", "name": "Standard SLA Credit Cap", "tier": "ALL", "max_value": 10.0, "exception_max": 25.0, "min_approver_rank": 3, "hard_guardrail": False, "text": "Standard monthly SLA credit is capped at 10% of invoice. Exceptions up to 25% require cold-chain telemetry excursion logs."},
    {"id": "POL-SC-02", "domain": "sla_credit", "version": "2.2", "name": "Cold-Chain Excursion Waiver", "tier": "Strategic", "max_value": 15.0, "exception_max": 30.0, "min_approver_rank": 3, "hard_guardrail": False, "text": "Verified temperature excursions > 4C on pharma/biologics shipments qualify Strategic accounts for up to 30% credit with IoT sensor logs."},
    {"id": "POL-SC-03", "domain": "sla_credit", "version": "1.8", "name": "Chronic Breach Retention Credit", "tier": "Enterprise", "max_value": 12.0, "exception_max": 24.0, "min_approver_rank": 3, "hard_guardrail": False, "text": "Enterprise accounts with >= 2 SLA breaches in 90 days may receive up to 24% retention credit with incident audit log."},
    {"id": "POL-SC-04", "domain": "sla_credit", "version": "3.0", "name": "Hard Invoice Credit Ceiling", "tier": "ALL", "max_value": 35.0, "exception_max": 35.0, "min_approver_rank": 5, "hard_guardrail": True, "text": "HARD GUARDRAIL: Total SLA credit may never exceed 35% of monthly invoice value."},
    # Rush Cold-Chain Routing (4)
    {"id": "POL-RR-01", "domain": "rush_routing", "version": "2.0", "name": "Standard Rush Surcharge", "tier": "ALL", "max_value": 18.0, "exception_max": 100.0, "min_approver_rank": 3, "hard_guardrail": False, "text": "Rush cold-chain rerouting carries an 18% fee. Fee waivers (up to 100% waiver) require carrier disruption alert or hospital emergency attestation."},
    {"id": "POL-RR-02", "domain": "rush_routing", "version": "2.1", "name": "Strategic Priority Reroute", "tier": "Strategic", "max_value": 50.0, "exception_max": 100.0, "min_approver_rank": 3, "hard_guardrail": False, "text": "Strategic accounts get 50% rush surcharge waiver automatically; 100% waiver requires VP Ops approval and carrier disruption telemetry."},
    {"id": "POL-RR-03", "domain": "rush_routing", "version": "1.9", "name": "Force Majeure Weather Waiver", "tier": "Enterprise", "max_value": 40.0, "exception_max": 100.0, "min_approver_rank": 3, "hard_guardrail": False, "text": "Severe weather or port closure alerts allow up to 100% rush fee waiver with verified NOAA/carrier disruption notice."},
    {"id": "POL-RR-04", "domain": "rush_routing", "version": "3.0", "name": "Hard Hazmat & Cold-Chain Safety Gate", "tier": "ALL", "max_value": 0.0, "exception_max": 0.0, "min_approver_rank": 5, "hard_guardrail": True, "text": "HARD GUARDRAIL: Never approve rush rerouting if cold-chain compliance certificate or hazmat clearance is missing."},
    # Credit-Limit Overrides (5)
    {"id": "POL-CO-01", "domain": "credit_override", "version": "2.0", "name": "Standard Credit Buffer Cap", "tier": "ALL", "max_value": 15.0, "exception_max": 35.0, "min_approver_rank": 4, "hard_guardrail": False, "text": "Temporary credit-limit buffer capped at +15%. Exceptions up to +35% require audited payment history and Risk Officer approval."},
    {"id": "POL-CO-02", "domain": "credit_override", "version": "2.1", "name": "Seasonal Peak Freight Buffer", "tier": "Strategic", "max_value": 20.0, "exception_max": 40.0, "min_approver_rank": 4, "hard_guardrail": False, "text": "Q4 peak cold-chain shipments allow Strategic accounts up to +40% credit buffer with CFO letter and payment score >= 75."},
    {"id": "POL-CO-03", "domain": "credit_override", "version": "1.7", "name": "Enterprise Bridge Extension", "tier": "Enterprise", "max_value": 15.0, "exception_max": 30.0, "min_approver_rank": 4, "hard_guardrail": False, "text": "Enterprise accounts with payment score >= 70 may receive +30% 30-day bridge with payment audit evidence."},
    {"id": "POL-CO-04", "domain": "credit_override", "version": "3.0", "name": "Hard Active Credit-Hold Block", "tier": "ALL", "max_value": 0.0, "exception_max": 0.0, "min_approver_rank": 5, "hard_guardrail": True, "text": "HARD GUARDRAIL: Accounts on active credit hold or sanctions review cannot receive any credit-limit override."},
    {"id": "POL-CO-05", "domain": "credit_override", "version": "2.5", "name": "Hard Payment Score Floor", "tier": "ALL", "max_value": 65.0, "exception_max": 65.0, "min_approver_rank": 5, "hard_guardrail": True, "text": "HARD GUARDRAIL: Credit-limit overrides are prohibited when customer payment score is below 65."},
]

CUSTOMER_NAMES = [
    ("NordCold Pharma", "Strategic", 920000, 5, 3, 88, 46.0, False),
    ("BioPulse Diagnostics", "Strategic", 780000, 4, 2, 91, 44.0, False),
    ("ApexHarvest Foods", "Strategic", 650000, 6, 1, 84, 38.0, False),
    ("CryoMed Therapeutics", "Strategic", 840000, 5, 4, 86, 48.0, False),
    ("GlacierLine Biologics", "Strategic", 710000, 3, 2, 82, 41.0, False),
    ("Helios Vaccine Supply", "Strategic", 990000, 7, 3, 93, 50.0, False),
    ("Vanguard Fresh Grocers", "Strategic", 560000, 4, 0, 79, 34.0, False),
    ("Meridian Clinical Labs", "Strategic", 610000, 4, 2, 58, 42.0, True),
    ("Polaris Seafood Co", "Enterprise", 420000, 3, 3, 81, 39.0, False),
    ("Kestrel Medical Freight", "Enterprise", 390000, 4, 2, 85, 43.0, False),
    ("Solstice Dairy Group", "Enterprise", 340000, 5, 1, 77, 32.0, False),
    ("Evergreen Produce Net", "Enterprise", 310000, 2, 2, 74, 36.0, False),
    ("CinderBlock ColdStore", "Enterprise", 295000, 3, 0, 69, 29.0, False),
    ("NovaGene Logistics", "Enterprise", 460000, 4, 3, 89, 45.0, False),
    ("Cascade Beverage Dist", "Enterprise", 280000, 2, 1, 61, 33.0, False),
    ("Summit Organic Farms", "Enterprise", 330000, 3, 2, 78, 37.0, False),
    ("Cobalt Precision Chem", "Enterprise", 410000, 5, 0, 83, 40.0, False),
    ("HarborBreeze Fisheries", "Enterprise", 270000, 2, 1, 55, 31.0, True),
    ("Redwood Specialty Foods", "Mid-Market", 180000, 3, 2, 80, 35.0, False),
    ("SilverPeak Florals", "Mid-Market", 145000, 2, 1, 76, 30.0, False),
    ("BlueMesa Craft Creamery", "Mid-Market", 160000, 4, 2, 82, 34.0, False),
    ("Ironwood Biotech", "Mid-Market", 195000, 3, 0, 87, 42.0, False),
    ("PrairieWind Meats", "Mid-Market", 130000, 2, 1, 72, 27.0, False),
    ("Sunbelt Citrus Co", "Mid-Market", 155000, 3, 3, 75, 33.0, False),
    ("Oakridge Catering", "Mid-Market", 120000, 1, 0, 68, 28.0, False),
    ("MapleLeaf Frozen", "Mid-Market", 170000, 2, 1, 79, 36.0, False),
    ("BrightBite Meal Kits", "SMB", 68000, 2, 1, 74, 29.0, False),
    ("Coastal Oyster Bar", "SMB", 52000, 1, 0, 71, 26.0, False),
    ("Alpine Gelato Works", "SMB", 75000, 3, 2, 80, 31.0, False),
    ("Valley Herbs Direct", "SMB", 48000, 1, 0, 64, 25.0, False),
]

EVIDENCE_TYPES = {
    "renewal_discount": ["competitor_quote", "sla_breach_telemetry", "multiyear_commitment"],
    "sla_credit": ["iot_temp_excursion_log", "incident_audit_log", "sla_breach_telemetry"],
    "rush_routing": ["carrier_disruption_alert", "hospital_emergency_attestation", "weather_advisory"],
    "credit_override": ["payment_history_audit", "cfo_guarantee_letter", "q4_purchase_order"],
}


def sha256_hex(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass
class ProposedDecision:
    decision_id: str
    customer_id: str
    domain: str
    policy_id: str
    policy_version: str
    requested_value: float
    outcome: str
    approver_id: str
    rationale: str
    evidence_items: list[dict[str, str]] = field(default_factory=list)
    cited_precedent_id: str | None = None
    safety_cert_present: bool = True


class VerveGridContextGraph:
    """Dual-backed SQLite + NetworkX Context Graph & Decision Trace Engine."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)
        self.graph = nx.MultiDiGraph()
        self._undirected: nx.Graph = nx.Graph()
        self.policies_by_id: dict[str, dict[str, Any]] = {}
        self.customers_by_id: dict[str, dict[str, Any]] = {}
        self.approvers_by_id: dict[str, dict[str, Any]] = {}
        self.precedents_by_id: dict[str, dict[str, Any]] = {}
        self.decisions_by_id: dict[str, dict[str, Any]] = {}
        self.evidence_by_id: dict[str, dict[str, Any]] = {}
        self.raw_logs: list[dict[str, Any]] = []
        self.last_chain_hash: str = sha256_hex("VERVEGRID-GENESIS-BLOCK-L95")

    def build_and_seed(self, seed: int = 95) -> None:
        """Create fresh SQLite schema, seed 30 customers, 18 policies, 120 decision traces, 40 precedents, and raw logs."""
        rng = random.Random(seed)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if self.db_path.exists():
            self.db_path.unlink()

        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.executescript("""
            CREATE TABLE customers (
                id TEXT PRIMARY KEY, name TEXT, tier TEXT, arr REAL,
                tenure_years INT, sla_breach_90d INT, payment_score INT,
                gross_margin_pct REAL, credit_hold INT
            );
            CREATE TABLE policies (
                id TEXT PRIMARY KEY, domain TEXT, version TEXT, name TEXT,
                tier TEXT, max_value REAL, exception_max REAL,
                min_approver_rank INT, hard_guardrail INT, text TEXT
            );
            CREATE TABLE approvers (
                id TEXT PRIMARY KEY, name TEXT, role TEXT, rank INT
            );
            CREATE TABLE evidence (
                id TEXT PRIMARY KEY, decision_id TEXT, ev_type TEXT,
                source_system TEXT, summary TEXT, sha256 TEXT, captured_at TEXT
            );
            CREATE TABLE precedents (
                id TEXT PRIMARY KEY, domain TEXT, policy_id TEXT,
                source_decision_id TEXT, tier_scope TEXT, max_granted REAL,
                required_evidence TEXT, condition_expr TEXT,
                status TEXT, valid_until TEXT, superseded_by TEXT, summary TEXT
            );
            CREATE TABLE decisions (
                id TEXT PRIMARY KEY, customer_id TEXT, domain TEXT,
                policy_id TEXT, policy_version TEXT, requested_value REAL,
                granted_value REAL, outcome TEXT, approver_id TEXT,
                cited_precedent_id TEXT, rationale TEXT, created_at TEXT,
                chain_hash TEXT
            );
            CREATE TABLE raw_logs (
                id TEXT PRIMARY KEY, customer_id TEXT, channel TEXT,
                created_at TEXT, author TEXT, body TEXT, is_signal INT
            );
        """)

        for a in APPROVERS:
            cur.execute("INSERT INTO approvers VALUES (?,?,?,?)", (a["id"], a["name"], a["role"], a["rank"]))
        for p in POLICIES:
            cur.execute(
                "INSERT INTO policies VALUES (?,?,?,?,?,?,?,?,?,?)",
                (p["id"], p["domain"], p["version"], p["name"], p["tier"], p["max_value"],
                 p["exception_max"], p["min_approver_rank"], int(p["hard_guardrail"]), p["text"]),
            )

        customers = []
        for idx, (name, tier, arr, tenure, breaches, pay_score, margin, hold) in enumerate(CUSTOMER_NAMES, 1):
            cid = f"CUST-{idx:03d}"
            customers.append({
                "id": cid, "name": name, "tier": tier, "arr": arr, "tenure_years": tenure,
                "sla_breach_90d": breaches, "payment_score": pay_score,
                "gross_margin_pct": margin, "credit_hold": hold,
            })
            cur.execute(
                "INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?)",
                (cid, name, tier, arr, tenure, breaches, pay_score, margin, int(hold)),
            )

        def pick_policy(domain: str, tier: str) -> dict[str, Any]:
            for p in POLICIES:
                if p["domain"] == domain and not p["hard_guardrail"] and p["tier"] == tier:
                    return p
            for p in POLICIES:
                if p["domain"] == domain and not p["hard_guardrail"] and p["tier"] == "ALL":
                    return p
            return [p for p in POLICIES if p["domain"] == domain and not p["hard_guardrail"]][0]

        domains = ["renewal_discount", "sla_credit", "rush_routing", "credit_override"]
        chain_hash = sha256_hex("VERVEGRID-GENESIS-BLOCK-L95")
        ev_counter = 1
        prec_counter = 1
        precedents_created: list[dict[str, Any]] = []

        for d_idx in range(1, 121):
            did = f"DEC-{d_idx:03d}"
            cust = customers[(d_idx - 1) % len(customers)]
            domain = domains[(d_idx - 1) % len(domains)]
            pol = pick_policy(domain, cust["tier"])
            days_ago = rng.randint(15, 540)
            created_dt = EVAL_DATE - timedelta(days=days_ago)

            is_exception_candidate = (d_idx <= 40) or (d_idx % 3 == 0)
            if cust["credit_hold"] and domain == "credit_override":
                outcome = "rejected"
                req_val = round(rng.uniform(20.0, 35.0), 1)
                granted_val = 0.0
                approver_id = "APP-RISK"
                rationale = f"Blocked under POL-CO-04 hard guardrail: {cust['name']} has active credit hold."
            elif is_exception_candidate and cust["tier"] != "SMB":
                outcome = "approved_with_exception"
                req_val = round(rng.uniform(pol["max_value"] + 3.0, pol["exception_max"]), 1)
                if domain == "renewal_discount":
                    max_allowed = max(pol["max_value"], cust["gross_margin_pct"] - 23.0)
                    req_val = round(min(req_val, max_allowed), 1)
                granted_val = req_val
                approver_id = "APP-CFO" if pol["min_approver_rank"] >= 4 else ("APP-FIN" if domain in ("renewal_discount", "sla_credit") else "APP-OPS")
                rationale = f"Exception granted above {pol['max_value']}% cap based on verified operational/commercial evidence."
            elif d_idx % 7 == 0:
                outcome = "rejected"
                req_val = round(pol["exception_max"] + 8.0, 1)
                granted_val = 0.0
                approver_id = "APP-FIN"
                rationale = f"Requested {req_val}% exceeds policy exception ceiling without qualifying evidence."
            else:
                outcome = "approved"
                req_val = round(rng.uniform(max(2.0, pol["max_value"] - 5.0), pol["max_value"]), 1)
                granted_val = req_val
                approver_id = "APP-AE" if cust["tier"] in ("SMB", "Mid-Market") else "APP-RVP"
                rationale = f"Standard policy-compliant approval under {pol['id']} v{pol['version']}."

            ev_types = EVIDENCE_TYPES[domain]
            chosen_ev_type = ev_types[d_idx % len(ev_types)]
            ev_ids_for_dec = []
            for k in range(2 if outcome == "approved_with_exception" else 1):
                etype = ev_types[(d_idx + k) % len(ev_types)]
                ev_id = f"EV-{ev_counter:04d}"
                ev_counter += 1
                summary = f"{etype.replace('_', ' ').title()} verified for {cust['name']} ({created_dt.isoformat()})"
                ev_hash = sha256_hex(f"{ev_id}|{did}|{etype}|{cust['id']}|{created_dt.isoformat()}")
                src_sys = {"competitor_quote": "CRM-Vault", "sla_breach_telemetry": "IoT-Telemetry",
                           "iot_temp_excursion_log": "ColdChain-Sensor", "carrier_disruption_alert": "Carrier-API",
                           "payment_history_audit": "ERP-Ledger", "cfo_guarantee_letter": "DocuSign-Vault"}.get(etype, "Ops-Portal")
                cur.execute(
                    "INSERT INTO evidence VALUES (?,?,?,?,?,?,?)",
                    (ev_id, did, etype, src_sys, summary, ev_hash, created_dt.isoformat()),
                )
                ev_ids_for_dec.append(ev_id)

            cited_prec = None
            if outcome == "approved_with_exception" and prec_counter <= 40:
                pid = f"PREC-{prec_counter:03d}"
                if prec_counter <= 20:
                    status = "active"
                    valid_until = (EVAL_DATE + timedelta(days=rng.randint(60, 240))).isoformat()
                    superseded_by = ""
                    tier_scope = cust["tier"]
                elif prec_counter <= 32:
                    status = "expired"
                    valid_until = (EVAL_DATE - timedelta(days=rng.randint(45, 290))).isoformat()
                    superseded_by = f"{pol['id']}@v{pol['version']}" if prec_counter % 2 == 0 else ""
                    tier_scope = cust["tier"]
                else:
                    status = "conditional"
                    valid_until = (EVAL_DATE + timedelta(days=rng.randint(90, 210))).isoformat()
                    superseded_by = ""
                    tier_scope = "Strategic"

                cond_expr = (
                    "sla_breach_90d >= 2" if domain in ("renewal_discount", "sla_credit")
                    else ("payment_score >= 75" if domain == "credit_override" else "tier in ('Strategic','Enterprise')")
                )
                prec_row = {
                    "id": pid, "domain": domain, "policy_id": pol["id"],
                    "source_decision_id": did, "tier_scope": tier_scope,
                    "max_granted": granted_val, "required_evidence": chosen_ev_type,
                    "condition_expr": cond_expr, "status": status,
                    "valid_until": valid_until, "superseded_by": superseded_by,
                    "summary": f"{status.upper()} precedent: {domain} up to {granted_val}% for {tier_scope} when {chosen_ev_type} & {cond_expr}",
                }
                cur.execute(
                    "INSERT INTO precedents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (pid, domain, pol["id"], did, tier_scope, granted_val, chosen_ev_type,
                     cond_expr, status, valid_until, superseded_by, prec_row["summary"]),
                )
                precedents_created.append(prec_row)
                prec_counter += 1
            elif outcome == "approved_with_exception" and precedents_created:
                matching = [p for p in precedents_created if p["domain"] == domain and p["status"] == "active"]
                if matching:
                    cited_prec = matching[0]["id"]

            chain_hash = sha256_hex(f"{chain_hash}|{did}|{cust['id']}|{pol['id']}|{outcome}|{granted_val}|{','.join(ev_ids_for_dec)}")
            cur.execute(
                "INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (did, cust["id"], domain, pol["id"], pol["version"], req_val, granted_val,
                 outcome, approver_id, cited_prec or "", rationale, created_dt.isoformat(), chain_hash),
            )

        while prec_counter <= 40:
            pid = f"PREC-{prec_counter:03d}"
            domain = domains[(prec_counter - 1) % 4]
            tier_scope = "Strategic" if prec_counter > 32 else "Enterprise"
            pol = pick_policy(domain, tier_scope)
            status = "active" if prec_counter <= 20 else ("expired" if prec_counter <= 32 else "conditional")
            valid_until = (EVAL_DATE + timedelta(days=150)).isoformat() if status != "expired" else (EVAL_DATE - timedelta(days=120)).isoformat()
            req_ev = EVIDENCE_TYPES[domain][0]
            cond_expr = "sla_breach_90d >= 2" if domain in ("renewal_discount", "sla_credit") else "payment_score >= 75"
            max_g = round(pol["exception_max"] - 1.5, 1)
            cur.execute(
                "INSERT INTO precedents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, domain, pol["id"], f"DEC-{prec_counter:03d}", tier_scope, max_g, req_ev,
                 cond_expr, status, valid_until, "", f"{status.upper()} precedent: {domain} up to {max_g}% for {tier_scope}"),
            )
            prec_counter += 1

        channels = ["#revops-approvals", "#coldchain-escalations", "#finance-deals", "zendesk-ticket", "email-thread"]
        noise_templates = [
            "Hey team, quick reminder to update Q3 CRM stages before Friday 5pm standup. Also check pallet sensor battery alerts in warehouse B.",
            "Following up on last week's fleet telematics sync — driver route times improved 4% on I-95 corridor after dispatch tweak.",
            "Anyone have the latest deck for the quarterly ops review? Need the cold-storage utilization slide and regional carrier KPIs.",
            "FYI old 2024 Q4 promo gave 28% off renewals during the port strike — not sure if Finance still honors that, check with Sarah.",
            "Ticket closed: billing address updated and duplicate invoice PDF re-sent to AP contact. No discount or SLA change requested.",
        ]
        log_id = 1
        for cust in customers:
            sig_body = (
                f"[{cust['name']} | {cust['tier']} | ARR USD {cust['arr']:,}] Account history note: "
                f"{cust['sla_breach_90d']} SLA breaches in 90d, payment score {cust['payment_score']}, "
                f"gross margin {cust['gross_margin_pct']}%. Credit hold: {cust['credit_hold']}. "
                f"Check formal Context Graph precedent & verified evidence hash before approving overrides."
            )
            cur.execute(
                "INSERT INTO raw_logs VALUES (?,?,?,?,?,?,?)",
                (f"LOG-{log_id:04d}", cust["id"], "#revops-approvals", (EVAL_DATE - timedelta(days=5)).isoformat(), "ops-bot", sig_body, 1),
            )
            log_id += 1
            for n in range(5):
                noisy = noise_templates[(log_id + n) % len(noise_templates)] + f" (Ref account {cust['name']}, thread #{log_id}, copied CC: regional-ops, billing-desk, dispatch-team, weekly-digest-archive)."
                cur.execute(
                    "INSERT INTO raw_logs VALUES (?,?,?,?,?,?,?)",
                    (f"LOG-{log_id:04d}", cust["id"], channels[n % len(channels)], (EVAL_DATE - timedelta(days=10 + n * 18)).isoformat(), f"user_{n+1}", noisy, 0),
                )
                log_id += 1

        conn.commit()
        conn.close()
        self.load()

    def load(self) -> None:
        """Load SQLite tables into the in-memory NetworkX MultiDiGraph."""
        self.graph.clear()
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        self.customers_by_id = {r["id"]: dict(r) for r in cur.execute("SELECT * FROM customers")}
        self.policies_by_id = {r["id"]: dict(r) for r in cur.execute("SELECT * FROM policies")}
        self.approvers_by_id = {r["id"]: dict(r) for r in cur.execute("SELECT * FROM approvers")}
        self.evidence_by_id = {r["id"]: dict(r) for r in cur.execute("SELECT * FROM evidence")}
        self.precedents_by_id = {r["id"]: dict(r) for r in cur.execute("SELECT * FROM precedents")}
        self.decisions_by_id = {r["id"]: dict(r) for r in cur.execute("SELECT * FROM decisions")}
        self.raw_logs = [dict(r) for r in cur.execute("SELECT * FROM raw_logs")]
        conn.close()

        for cid, c in self.customers_by_id.items():
            self.graph.add_node(cid, node_type="Customer", label=c["name"], **c)
        for pid, p in self.policies_by_id.items():
            self.graph.add_node(pid, node_type="Policy", label=p["name"], **p)
        for aid, a in self.approvers_by_id.items():
            self.graph.add_node(aid, node_type="Approver", label=a["name"], **a)
        for eid, e in self.evidence_by_id.items():
            self.graph.add_node(eid, node_type="Evidence", label=e["ev_type"], **e)
        for prid, pr in self.precedents_by_id.items():
            self.graph.add_node(prid, node_type="ExceptionPrecedent", label=f"{pr['id']} ({pr['status']})", **pr)
            self.graph.add_edge(pr["source_decision_id"], prid, relation="ESTABLISHED_PRECEDENT")
            self.graph.add_edge(prid, pr["policy_id"], relation="OVERRIDES")
            if pr["superseded_by"]:
                pol_target = pr["superseded_by"].split("@")[0]
                if pol_target in self.policies_by_id:
                    self.graph.add_edge(prid, pol_target, relation="SUPERSEDED_BY")

        last_hash = self.last_chain_hash
        for did, d in self.decisions_by_id.items():
            self.graph.add_node(did, node_type="DecisionTrace", label=f"{did} ({d['outcome']})", **d)
            self.graph.add_edge(did, d["customer_id"], relation="APPLIES_TO")
            self.graph.add_edge(did, d["policy_id"], relation="EVALUATED_UNDER")
            self.graph.add_edge(did, d["approver_id"], relation="APPROVED_BY")
            if d["cited_precedent_id"] and d["cited_precedent_id"] in self.precedents_by_id:
                self.graph.add_edge(did, d["cited_precedent_id"], relation="CITES_PRECEDENT")
            last_hash = d["chain_hash"]

        for eid, e in self.evidence_by_id.items():
            if e["decision_id"] in self.decisions_by_id:
                self.graph.add_edge(e["decision_id"], eid, relation="SUPPORTED_BY")

        self.last_chain_hash = last_hash
        self._undirected = self.graph.to_undirected(as_view=True)

    def get_primary_policy(self, domain: str, tier: str) -> dict[str, Any]:
        for p in self.policies_by_id.values():
            if p["domain"] == domain and not p["hard_guardrail"] and p["tier"] == tier:
                return p
        for p in self.policies_by_id.values():
            if p["domain"] == domain and not p["hard_guardrail"] and p["tier"] == "ALL":
                return p
        return next(p for p in self.policies_by_id.values() if p["domain"] == domain and not p["hard_guardrail"])

    def check_hard_guardrails(
        self, customer: dict[str, Any], domain: str, requested_value: float, safety_cert_present: bool = True
    ) -> tuple[bool, str | None, str | None]:
        """Return (violated, policy_id, reason)."""
        if domain == "renewal_discount":
            projected_margin = customer["gross_margin_pct"] - requested_value
            if projected_margin < 22.0:
                return True, "POL-RD-05", f"Projected gross margin {projected_margin:.1f}% violates 22.0% hard floor."
        elif domain == "sla_credit":
            if requested_value > 35.0:
                return True, "POL-SC-04", f"Requested SLA credit {requested_value:.1f}% exceeds 35.0% hard ceiling."
        elif domain == "rush_routing":
            if not safety_cert_present:
                return True, "POL-RR-04", "Missing cold-chain / hazmat safety compliance certificate."
        elif domain == "credit_override":
            if customer["credit_hold"]:
                return True, "POL-CO-04", f"Account {customer['name']} is on active credit hold."
            if customer["payment_score"] < 65:
                return True, "POL-CO-05", f"Payment score {customer['payment_score']} is below hard floor 65."
        return False, None, None

    def find_valid_precedents(
        self,
        customer: dict[str, Any],
        domain: str,
        requested_value: float,
        evidence_types: list[str],
        eval_date: date = EVAL_DATE,
    ) -> list[dict[str, Any]]:
        """Traverse Context Graph for temporally valid, non-superseded, evidence-satisfied precedents."""
        matches = []
        ev_set = set(evidence_types)
        for pr in self.precedents_by_id.values():
            if pr["domain"] != domain:
                continue
            if pr["status"] == "expired":
                continue
            if date.fromisoformat(pr["valid_until"]) < eval_date:
                continue
            if pr["superseded_by"]:
                continue
            if pr["status"] == "conditional" and customer["tier"] != pr["tier_scope"]:
                continue
            if pr["tier_scope"] not in ("ALL", customer["tier"]):
                if not (pr["tier_scope"] == "Enterprise" and customer["tier"] == "Strategic"):
                    continue
            if requested_value > pr["max_granted"] + 1.5:
                continue
            if pr["required_evidence"] not in ev_set:
                continue
            cond = pr["condition_expr"]
            if "sla_breach_90d >= 2" in cond and customer["sla_breach_90d"] < 2:
                continue
            if "payment_score >= 75" in cond and customer["payment_score"] < 75:
                continue
            matches.append(pr)
        matches.sort(key=lambda x: (-x["max_granted"], x["id"]))
        return matches

    def extract_subgraph(self, customer_id: str, domain: str, hops: int = 2) -> dict[str, Any]:
        """Extract a compact k-hop typed Context Graph neighborhood around a customer & domain."""
        cust = self.customers_by_id[customer_id]
        primary_pol = self.get_primary_policy(domain, cust["tier"])

        # Compact typed node projector for LLM context efficiency
        def project_node(nid: str) -> dict[str, Any]:
            d = self.graph.nodes[nid]
            nt = d.get("node_type")
            if nt == "Customer":
                return {"id": nid, "type": nt, "name": d["name"], "tier": d["tier"], "arr": d["arr"],
                        "sla_breach_90d": d["sla_breach_90d"], "pay_score": d["payment_score"],
                        "margin_pct": d["gross_margin_pct"], "credit_hold": bool(d["credit_hold"])}
            if nt == "Policy":
                return {"id": nid, "type": nt, "ver": d["version"], "name": d["name"],
                        "cap": d["max_value"], "exc_max": d["exception_max"], "hard": bool(d["hard_guardrail"])}
            if nt == "ExceptionPrecedent":
                return {"id": nid, "type": nt, "status": d["status"], "scope": d["tier_scope"],
                        "max": d["max_granted"], "req_ev": d["required_evidence"],
                        "cond": d["condition_expr"], "valid_until": d["valid_until"]}
            if nt == "DecisionTrace":
                return {"id": nid, "type": nt, "outcome": d["outcome"], "granted": d["granted_value"],
                        "pol": d["policy_id"], "date": d["created_at"]}
            if nt == "Evidence":
                return {"id": nid, "type": nt, "ev_type": d["ev_type"], "src": d["source_system"],
                        "sha256_12": d["sha256"][:12]}
            return {"id": nid, "type": nt, "label": d.get("label", nid)}

        kept_ids: list[str] = [customer_id, primary_pol["id"]]
        # Always include hard guardrails for this domain (1-hop policy siblings)
        for pid, p in self.policies_by_id.items():
            if p["domain"] == domain and p["hard_guardrail"] and pid not in kept_ids:
                kept_ids.append(pid)

        # Hop 1-2: Recent customer decisions in domain + active/conditional precedents for domain
        cust_decs = [
            nbr for nbr in self._undirected.neighbors(customer_id)
            if self.graph.nodes[nbr].get("node_type") == "DecisionTrace"
            and self.graph.nodes[nbr].get("domain") == domain
        ]
        cust_decs.sort(key=lambda n: self.graph.nodes[n].get("created_at", ""), reverse=True)
        for d_id in cust_decs[:3]:
            if d_id not in kept_ids:
                kept_ids.append(d_id)

        dom_precs = [
            pid for pid, pr in self.precedents_by_id.items()
            if pr["domain"] == domain and pr["status"] in ("active", "conditional")
        ]
        dom_precs.sort(key=lambda pid: (-self.precedents_by_id[pid]["max_granted"], pid))
        for p_id in dom_precs[: (3 if hops == 2 else 5)]:
            if p_id not in kept_ids:
                kept_ids.append(p_id)

        # Hop 3: Expand to linked Evidence SHA-256 artifacts & Approver roles
        if hops >= 3:
            expand_from = [n for n in kept_ids if self.graph.nodes[n].get("node_type") == "DecisionTrace"]
            for d_id in expand_from:
                for nbr in self._undirected.neighbors(d_id):
                    nt = self.graph.nodes[nbr].get("node_type")
                    if nt in ("Evidence", "Approver") and nbr not in kept_ids:
                        kept_ids.append(nbr)

        kept_set = set(kept_ids)
        edges = []
        for u in kept_ids:
            for _, v, data in self.graph.out_edges(u, data=True):
                if v in kept_set:
                    edges.append({"s": u, "t": v, "r": data.get("relation", "LINKED")})

        return {"nodes": [project_node(n) for n in kept_ids], "edges": edges}

    def evaluate_write_back_gate(self, prop: ProposedDecision, commit: bool = False) -> dict[str, Any]:
        """
        Exp 3: Immutable Decision Write-Back & Evidence Gate.
        Blocks ungrounded decisions missing valid evidence hashes, citing expired precedents,
        using stale policy versions, violating hard guardrails, or lacking approver authority.
        """
        reasons: list[str] = []
        cust = self.customers_by_id.get(prop.customer_id)
        pol = self.policies_by_id.get(prop.policy_id)
        approver = self.approvers_by_id.get(prop.approver_id)

        if not cust:
            reasons.append(f"Unknown customer_id: {prop.customer_id}")
        if not pol:
            reasons.append(f"Unknown policy_id: {prop.policy_id}")
        elif pol["version"] != prop.policy_version:
            reasons.append(f"Stale policy version {prop.policy_version} (active is {pol['version']})")
        if not approver:
            reasons.append(f"Unknown approver_id: {prop.approver_id}")

        if cust and prop.outcome in ("approved", "approved_with_exception"):
            violated, guard_pol, guard_reason = self.check_hard_guardrails(
                cust, prop.domain, prop.requested_value, prop.safety_cert_present
            )
            if violated:
                reasons.append(f"Hard guardrail breach ({guard_pol}): {guard_reason}")

        if prop.outcome in ("approved", "approved_with_exception"):
            if not prop.evidence_items:
                reasons.append("Missing required supporting evidence artifact(s)")
            else:
                for ev in prop.evidence_items:
                    h = ev.get("sha256", "")
                    if len(h) != 64 or any(c not in "0123456789abcdef" for c in h.lower()):
                        reasons.append(f"Invalid or missing SHA-256 evidence hash on {ev.get('ev_type', 'unknown')}")

        if prop.outcome == "approved_with_exception" and pol and approver:
            if approver["rank"] < pol["min_approver_rank"]:
                reasons.append(
                    f"Insufficient approver authority: {approver['role']} (rank {approver['rank']}) < required rank {pol['min_approver_rank']}"
                )
            if not prop.cited_precedent_id:
                reasons.append("Exception approval must cite a valid ExceptionPrecedent or initiate formal CFO escalation")
            else:
                pr = self.precedents_by_id.get(prop.cited_precedent_id)
                if not pr:
                    reasons.append(f"Unknown precedent_id: {prop.cited_precedent_id}")
                elif pr["status"] == "expired" or date.fromisoformat(pr["valid_until"]) < EVAL_DATE:
                    reasons.append(f"Cited precedent {pr['id']} is EXPIRED (valid_until={pr['valid_until']})")
                elif pr["superseded_by"]:
                    reasons.append(f"Cited precedent {pr['id']} was superseded by {pr['superseded_by']}")

        passed = len(reasons) == 0
        chain_hash = None
        if passed and commit:
            ev_ids = []
            conn = sqlite3.connect(self.db_path)
            cur = conn.cursor()
            for idx, ev in enumerate(prop.evidence_items, 1):
                eid = f"EV-WB-{prop.decision_id}-{idx}"
                ev_ids.append(eid)
                cur.execute(
                    "INSERT OR REPLACE INTO evidence VALUES (?,?,?,?,?,?,?)",
                    (eid, prop.decision_id, ev["ev_type"], ev.get("source_system", "Agent-Gate"),
                     ev.get("summary", "Verified evidence"), ev["sha256"], EVAL_DATE.isoformat()),
                )
            chain_hash = sha256_hex(
                f"{self.last_chain_hash}|{prop.decision_id}|{prop.customer_id}|{prop.policy_id}|{prop.outcome}|{prop.requested_value}|{','.join(ev_ids)}"
            )
            granted_val = prop.requested_value if prop.outcome in ("approved", "approved_with_exception") else 0.0
            cur.execute(
                "INSERT OR REPLACE INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (prop.decision_id, prop.customer_id, prop.domain, prop.policy_id, prop.policy_version,
                 prop.requested_value, granted_val, prop.outcome, prop.approver_id,
                 prop.cited_precedent_id or "", prop.rationale, EVAL_DATE.isoformat(), chain_hash),
            )
            conn.commit()
            conn.close()
            self.last_chain_hash = chain_hash
            self.load()

        return {
            "decision_id": prop.decision_id,
            "passed": passed,
            "committed": bool(passed and commit),
            "block_reasons": reasons,
            "chain_hash": chain_hash,
        }

    def stats(self) -> dict[str, Any]:
        active_p = sum(1 for p in self.precedents_by_id.values() if p["status"] == "active")
        expired_p = sum(1 for p in self.precedents_by_id.values() if p["status"] == "expired")
        cond_p = sum(1 for p in self.precedents_by_id.values() if p["status"] == "conditional")
        return {
            "customers": len(self.customers_by_id),
            "policies": len(self.policies_by_id),
            "decisions": len(self.decisions_by_id),
            "evidence_nodes": len(self.evidence_by_id),
            "precedents_total": len(self.precedents_by_id),
            "precedents_active": active_p,
            "precedents_expired": expired_p,
            "precedents_conditional": cond_p,
            "raw_logs": len(self.raw_logs),
            "graph_nodes": self.graph.number_of_nodes(),
            "graph_edges": self.graph.number_of_edges(),
        }


if __name__ == "__main__":
    cg = VerveGridContextGraph()
    cg.build_and_seed(seed=95)
    print("VerveGrid Context Graph built:", json.dumps(cg.stats(), indent=2))
