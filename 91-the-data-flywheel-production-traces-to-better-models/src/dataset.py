"""Deterministic generator for BeaconPort Logistics production routing traces (1,200 traces).

Models realistic Zipfian (head-heavy) production traffic in the 800-trace production pool:
- 68% of incoming traces are repetitive common operational requests (2 head sub-intents per queue)
- 32% span a diverse long tail of cross-domain edge cases and production slang drift (6 tail sub-intents per queue)
Held-out test set (400 traces) evaluates across both common and long-tail/drift modes.
"""
from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

LABELS = [
    "customs_hold",
    "cold_chain_alert",
    "freight_claims",
    "billing_dispute",
    "route_reroute",
    "edi_api_sync",
]

PORTS = ["Long Beach", "Savannah", "Rotterdam", "Vancouver", "Newark", "Houston", "Seattle", "Montreal"]
CARRIERS = ["Maersk", "Hapag-Lloyd", "MSC", "CMA CGM", "ZIM", "ONE Line", "Kuehne Freight"]
ACCOUNTS = ["enterprise", "mid_market", "strategic"]
CHANNELS = ["email", "slack_ops", "portal", "edi_alert"]

# Head (repetitive high-volume production boilerplate: 2 per queue)
HEAD_TEMPLATES = {
    "customs_hold": [
        "Shipment {ref} held at {port} customs inspection due to missing commercial invoice for {carrier}.",
        "Customs clearance delayed on container {ref} at {port}; broker requested updated packing list.",
    ],
    "cold_chain_alert": [
        "Reefer container {ref} on {carrier} exceeded 8C temperature threshold near {port}; check cooling unit.",
        "Cold-chain sensor alarm on trailer {ref}; refrigerated pharma cargo requires immediate temperature check.",
    ],
    "freight_claims": [
        "Three pallets arrived crushed with transit damage on delivery {ref}; receiver noted damage on POD.",
        "Shortage of 12 cartons reported upon unloading {carrier} shipment {ref}; opening cargo claim.",
    ],
    "billing_dispute": [
        "Carrier {carrier} billed detention fee on invoice {inv} for {ref}; requesting billing review.",
        "Duplicate fuel surcharge appears on monthly freight invoice {inv} for shipment {ref}.",
    ],
    "route_reroute": [
        "Severe weather closed highway corridor; please reroute {carrier} truckload {ref} toward {port}.",
        "Port congestion at {port} delayed vessel for {ref}; reschedule dock delivery appointment.",
    ],
    "edi_api_sync": [
        "EDI 214 shipment status webhook returning HTTP 422 validation error for {carrier} on {ref}.",
        "Tracking API for {carrier} hitting 429 rate limits and dropping milestone updates for {ref}.",
    ],
}

# Long-tail (rare edge cases with cross-domain distractors + production drift jargon: 6 per queue)
TAIL_TEMPLATES = {
    "customs_hold": [
        ("edge_case", "Reefer {ref} sits at {port} with normal 3C temp, yet cannot gate out until phytosanitary cert clears CBP hold; carrier warns of detention."),
        ("edge_case", "Customer questioned $900 demurrage estimate on {ref}, but root blocker is still open HS-8471 tariff exam at {port}."),
        ("edge_case", "Portal shows red tracking alert on {ref} after port diversion, actual blocker is CBSA bonded entry rejection missing IOR tax ID."),
        ("edge_case", "Outer shrink-wrap scuffed during dock check on {ref}, however container stays locked at {port} pending ISF-10+2 customs filing."),
        ("drift", "CBP-exam flag on {ref} @ {port}: HS-code mismatch, need CI + COO asap for bonded release."),
        ("drift", "ISF reject on {carrier} {ref} - broker blocked on IOR EIN & phyto cert renewal at {port}."),
    ],
    "cold_chain_alert": [
        ("edge_case", "Container {ref} stuck at {port} customs with $1,200 D&D warning, PLUS thermal logger just spiked to 9.8C on live biologics - stabilize cargo first!"),
        ("edge_case", "During storm reroute near {port}, {carrier} reefer {ref} lost genset power and temp hit 10.4C on vaccine pallets; urgent thermal intervention."),
        ("edge_case", "Billing team flagged {ref} earlier, but right now trailer probe is climbing past 8.7C and produce will spoil within two hours."),
        ("edge_case", "EDI portal synced late for {ref} revealing an active 12.1C reefer excursion inside {port} yard; dispatch cold-chain technician now."),
        ("drift", "REEFER-TRIP {ref}: T-800 logger reading +9.9C (>8C SLA) on cold-pack SKU, genset down @ {port}!"),
        ("drift", "Temp-excursion P1 on {ref} ({carrier}): pulp probe +11.4C, need dry-ice top-off & cold-box triage."),
    ],
    "freight_claims": [
        ("edge_case", "Customs cleared {ref} yesterday and invoice is paid, but on opening container at dock 9 pharma cartons were crushed by shifted pallets."),
        ("edge_case", "After {carrier} rerouted {ref} via {port}, load arrived on time yet 18 cases were soaked from roof leak; photos uploaded for OS&D claim."),
        ("edge_case", "API tracking showed delivered cleanly for {ref}, however warehouse tally is short 11 boxes against signed POD - open shortage claim."),
        ("edge_case", "Customer first questioned fuel invoice {inv} on {ref}, then inspected pallets and found forklift punctures needing formal cargo liability packet."),
        ("drift", "OS&D filed on {ref}: POD signed 12 ctns short + 2 crushed skids via {carrier}."),
        ("drift", "Cargo-loss ticket {ref}: wet pallet damage on unload, receiver refusing 6 cases, concealed loss claim."),
    ],
    "billing_dispute": [
        ("edge_case", "Last week {port} customs hold on {ref} is already released and delivered, yet {carrier} sent an erroneous $1,650 D&D invoice {inv} to credit."),
        ("edge_case", "Following storm reroute of {ref}, cargo arrived undamaged, but invoice {inv} double-charged the expedite accessorial fee."),
        ("edge_case", "Cold-chain alarm on {ref} was a false sensor spike and cargo passed QA, so we dispute the $780 emergency dispatch fee on {inv}."),
        ("edge_case", "EDI 210 freight bill {inv} synced cleanly into ERP for {ref}, however contracted base rate is $440 above our master lane tariff."),
        ("drift", "D&D dispute inv {inv} ({ref}): {carrier} billed 4 days demurrage during terminal port-closure."),
        ("drift", "Rate-var audit fail on {inv}: FSC doubled + bogus liftgate accessorial on completed load {ref}."),
    ],
    "route_reroute": [
        ("edge_case", "Customs already cleared {ref} at {port}, no damage found, but port strike blocked exit gates - divert drayage to alternate rail ramp."),
        ("edge_case", "Customer worried about potential detention fees on {ref}; to avoid them, expedite via air charter out of {port} before Friday cutoff."),
        ("edge_case", "Reefer {ref} temperature is rock-steady at 3C, however blizzard closed I-90 ahead and receiver needs rescheduled dock slot."),
        ("edge_case", "Partner EDI feed is healthy, showing vessel for {ref} omitted {port} call; shift urgent SKUs to backup regional team-driver carrier."),
        ("drift", "Chassis-out @ {port} for {ref} - bump dock appt +24h & swap to backup dray carrier."),
        ("drift", "WX-divert {ref}: rail embargo active, hot-shot transship to secondary DC before cutoff."),
    ],
    "edi_api_sync": [
        ("edge_case", "Reefer {ref} is actually fine at 4C per driver phone check, but IoT thermal webhook is spamming HTTP 500 and failing JSON schema check."),
        ("edge_case", "Customer thinks invoice {inv} is wrong on {ref}, yet root cause is our EDI 210 parser dropping decimal places after last night deploy."),
        ("edge_case", "Customs broker already approved {ref} manually, but automated ACE clearance webhook timed out with HTTP 504 and never updated ERP."),
        ("edge_case", "No pallets are actually damaged or short on {ref}; warehouse ASN 856 feed duplicated line items due to an SFTP retry bug."),
        ("drift", "214-drop on {carrier} feed for {ref}: webhook 422 schema fail on milestone_ts in DLQ."),
        ("drift", "ASN-856 SFTP key-exp @ {port} hub - nightly X12 batch stuck in dead-letter queue since 02:00 UTC."),
    ],
}



# Unseen phrasing templates used ONLY in held_out_test (zero template overlap with train_pool)
UNSEEN_TEST_TEMPLATES = {
    "customs_hold": [
        ("edge_case", "Broker flagged entry {ref} at {port} after carrier estimated demurrage; primary issue is missing country-of-origin affidavit blocking release."),
        ("drift", "Entry-packet reject on {ref} ({carrier}): tariff subheading mismatch at {port} border gate, release frozen."),
    ],
    "cold_chain_alert": [
        ("edge_case", "Even though {ref} cleared {port} port paperwork, cabin telemetry shows chilled cargo rising to 9.4C; dispatch reefer crew immediately."),
        ("drift", "Thermal-warn {ref}: chiller tripped off at {port} staging lane, biologics warming past +8.8C threshold."),
    ],
    "freight_claims": [
        ("edge_case", "Transit reroute finished and freight bill is settled for {ref}, but receiver documented 15 smashed cartons on delivery receipt."),
        ("drift", "Short-landed cargo {ref} via {carrier}: 8 pallets wet/collapsed at consignee dock, initiating loss claim."),
    ],
    "billing_dispute": [
        ("edge_case", "Port hold on {ref} resolved last week with zero cargo loss, yet statement {inv} adds $1,120 in uncontracted storage charges."),
        ("drift", "Audit-hold {inv} ({ref}): carrier overbilled chassis rental & duplicated fuel line against master rate card."),
    ],
    "route_reroute": [
        ("edge_case", "Thermal probe on {ref} is steady at 2.5C and paperwork is approved, but rail washout requires immediate highway diversion from {port}."),
        ("drift", "Berth-skip on {carrier} {ref}: re-book drayage & shift delivery slot +36h to alternate regional hub."),
    ],
    "edi_api_sync": [
        ("edge_case", "Driver confirmed container {ref} arrived intact with no temp fault, yet automated X12 214 status feed is throwing schema 422 rejections."),
        ("drift", "Connector-fail {carrier} ({ref}): SFTP credential expired & JSON tracking webhook stuck retrying 503s."),
    ],
}

def generate_dataset(db_path: Path, seed: int = 91) -> dict:
    rng = random.Random(seed)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE production_traces (
            trace_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            account_tier TEXT NOT NULL,
            channel TEXT NOT NULL,
            text TEXT NOT NULL,
            true_label TEXT NOT NULL,
            teacher_70b_label TEXT NOT NULL,
            teacher_70b_latency_ms REAL NOT NULL,
            teacher_70b_cost_usd REAL NOT NULL,
            difficulty TEXT NOT NULL,
            is_drift INTEGER NOT NULL,
            split TEXT NOT NULL
        );
        CREATE TABLE expert_labels (
            trace_id TEXT NOT NULL,
            strategy TEXT NOT NULL,
            budget INTEGER NOT NULL,
            label TEXT NOT NULL,
            labeled_by TEXT NOT NULL,
            PRIMARY KEY (trace_id, strategy, budget)
        );
        CREATE TABLE regression_suite (
            test_id TEXT PRIMARY KEY,
            source_trace_id TEXT NOT NULL,
            input_text TEXT NOT NULL,
            expected_label TEXT NOT NULL,
            failure_mode TEXT NOT NULL,
            severity TEXT NOT NULL,
            added_in_version TEXT NOT NULL
        );
        CREATE TABLE benchmark_runs (
            run_id INTEGER PRIMARY KEY AUTOINCREMENT,
            experiment TEXT NOT NULL,
            variant TEXT NOT NULL,
            metrics_json TEXT NOT NULL
        );
        """
    )

    base_time = datetime(2026, 11, 1, 8, 0, 0)
    rows = []
    idx = 0

    # Train pool (800 traces): realistic head-heavy production traffic (76% head boilerplate, 24% long-tail edge+drift)
    # Held-out test (400 traces): stratified realistic eval (45% head, 55% long-tail edge+drift so tail regressions really show!)
    split_specs = [("train_pool", 800, 0.76), ("held_out_test", 400, 0.45)]

    for split_name, total_n, head_prob in split_specs:
        for i in range(total_n):
            idx += 1
            label = LABELS[i % len(LABELS)]
            r_pick = rng.random()
            if split_name == "held_out_test" and r_pick > 0.62:
                difficulty, tpl = rng.choice(UNSEEN_TEST_TEMPLATES[label])
                is_drift = 1 if difficulty == "drift" else 0
            elif r_pick < head_prob:
                difficulty = "standard"
                is_drift = 0
                tpl = rng.choice(HEAD_TEMPLATES[label])
            else:
                difficulty, tpl = rng.choice(TAIL_TEMPLATES[label])
                is_drift = 1 if difficulty == "drift" else 0

            ref = f"BP-{rng.randint(100000, 999999)}"
            inv = f"INV-{rng.randint(40000, 99999)}"
            port = rng.choice(PORTS)
            carrier = rng.choice(CARRIERS)
            text = tpl.format(ref=ref, inv=inv, port=port, carrier=carrier)

            suffix_opts = [
                "",
                " Please prioritize for today shift.",
                " Account manager copied on thread.",
                " SLA clock is running.",
                f" Logged via {rng.choice(['ops-desk', 'carrier-portal', 'dispatch-bot'])}.",
            ]
            text = text + rng.choice(suffix_opts)

            # 70B teacher accuracy: ~98.5% on standard, ~95.5% on edge/drift
            teacher_acc_prob = 0.985 if difficulty == "standard" else 0.955
            if rng.random() < teacher_acc_prob:
                teacher_label = label
            else:
                other = [l for l in LABELS if l != label]
                teacher_label = rng.choice(other)

            teacher_latency = round(max(410.0, rng.gauss(690.0, 88.0)), 1)
            teacher_cost = round(0.00116 + rng.uniform(0.0, 0.00016), 6)

            ts = (base_time + timedelta(minutes=idx * 17)).isoformat()
            rows.append((
                f"tr_{idx:04d}", ts, rng.choice(ACCOUNTS), rng.choice(CHANNELS),
                text, label, teacher_label, teacher_latency, teacher_cost,
                difficulty, is_drift, split_name,
            ))

    cur.executemany("INSERT INTO production_traces VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    conn.close()
    return {"total_traces": len(rows), "train_pool": 800, "held_out_test": 400, "labels": LABELS, "db_path": str(db_path)}


if __name__ == "__main__":
    print(generate_dataset(Path(__file__).resolve().parent.parent / "data" / "flywheel.db"))
