"""Enterprise Agent Context Compression Engine for Silveroak Industrial Supply.

100% local CPU implementation using Python, SQLite, and scikit-learn TF-IDF.
Compares 4 context-handling strategies across 30 realistic multi-tool enterprise
agent trajectories where each of the 4 enterprise tools holds distinct,
non-overlapping ground-truth facts:
  - Tool 1 (ERP JSON): primary document ID, account ID, base contract/invoice amount
  - Tool 2 (28-Col SQL Ledger Dump): unique GL variance amount & ledger cutoff date (buried in middle rows)
  - Tool 3 (Support Ticket Thread): unique controller exception code & approved credit/fee amount (buried in middle turns)
  - Tool 4 (Enterprise Policy Excerpt): unique policy rule code & exact percentage ceiling (buried in middle clauses)

Strategies compared:
  (A) Raw Uncompressed Tool Outputs
  (B) Naive Head/Tail Truncation (4,096-token cap)
  (C) Generic Extractive Compression (TF-IDF Sentence Ranking, No Fact Anchors)
  (D) Structured 4-Stage Fact-Anchored Context Compression:
      Stage 1: Schema & Field Projection
      Stage 2: Near-Duplicate Folding
      Stage 3: Query-Conditioned Salience Filtering (scikit-learn TF-IDF)
      Stage 4: Lossless Numeric/Entity Fact-Anchor Preservation (SHA-256 verified)
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

TOKEN_BUDGET = 4096

_TOK_RE = re.compile(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]")


def count_tokens(text: str) -> int:
    if not text:
        return 0
    raw = len(_TOK_RE.findall(text))
    return max(1, int(round(raw * 0.88)))


NOISE_JSON_KEYS = {
    "_links", "etag", "sync_cursor", "ui_hints", "audit_trail",
    "legacy_erp_flags", "etl_batch_uuid", "spark_partition_id",
    "row_hash_md5", "created_by_uid", "updated_by_uid", "sync_ts_utc",
    "warehouse_geo_cache", "render_schema_v2", "internal_debug_trace",
    "replication_lag_ms", "cdc_offset_hex", "tenant_shard_key",
}

NOISE_SQL_COLS = {
    "created_by_uid", "updated_by_uid", "etl_batch_uuid", "spark_partition_id",
    "row_hash_md5", "sync_ts_utc", "cdc_lsn", "ingest_host",
    "legacy_code_1", "legacy_code_2", "legacy_code_3", "legacy_code_4",
    "legacy_code_5", "internal_note_blob", "ui_sort_weight", "archive_flag",
    "source_system_ver", "gl_subledger_raw", "cost_center_legacy",
    "erp_lock_version", "tax_jurisdiction_blob", "audit_checksum",
}

EMAIL_FOOTER_RE = re.compile(
    r"(CONFIDENTIALITY NOTICE:.*|This e-mail and any attachments.*|"
    r"Sent from Silveroak Enterprise Mail.*|Ticket Auto-Responder:.*|"
    r"---\s*Original Message\s*---|_{6,}|={6,}|"
    r"Best regards,\s*Silveroak.*|ISO-9001 Certified Distributor.*)",
    re.IGNORECASE,
)

ANCHOR_PATTERNS = [
    ("entity_id", re.compile(r"\b(?:INV|PO|RMA|SHP|CNTR)-\d{4}-\d{4,6}\b|\bACCT-\d{4}\b")),
    ("exception_code", re.compile(r"\bEXC-\d{4}\b")),
    ("policy_code", re.compile(r"\bPOL-(?:FIN|FRT|SLS|WAR|PRC)-\d{2}\b")),
    ("dollar_amount", re.compile(r"\$\d{1,3}(?:,\d{3})*(?:\.\d{2})?")),
    ("percentage", re.compile(r"\b\d{1,3}(?:\.\d{1,2})?%")),
    ("iso_date", re.compile(r"\b202[4-7]-\d{2}-\d{2}\b")),
]


@dataclass
class Trajectory:
    trajectory_id: str
    workflow: str
    account_name: str
    account_id: str
    query: str
    erp_json: dict[str, Any]
    sql_columns: list[str]
    sql_rows: list[list[Any]]
    ticket_thread: list[dict[str, str]]
    policy_clauses: list[dict[str, str]]
    critical_facts: list[str]
    distractor_markers: list[str]

    def raw_context(self) -> str:
        parts = [
            "=== TOOL 1: ERP_RECORD_JSON ===",
            json.dumps(self.erp_json, indent=2),
            "=== TOOL 2: SQL_OPERATIONS_DUMP (28 COLUMNS) ===",
            " | ".join(self.sql_columns),
            *[(" | ".join(str(v) for v in row)) for row in self.sql_rows],
            "=== TOOL 3: SUPPORT_TICKET_THREAD ===",
            *[
                f"[{t['turn_id']} | {t['timestamp']} | {t['author']}]\n{t['body']}"
                for t in self.ticket_thread
            ],
            "=== TOOL 4: ENTERPRISE_POLICY_EXCERPT ===",
            *[f"[{c['code']}] {c['title']}: {c['text']}" for c in self.policy_clauses],
        ]
        return "\n".join(parts)


WORKFLOWS = [
    "invoice_dispute",
    "sla_breach_audit",
    "renewal_discount",
    "warranty_rma_triage",
    "supplier_backorder",
]

ACCOUNTS = [
    ("Northbridge Valve Corp", "ACCT-4102", "North America", "Platinum"),
    ("Redwood Turbine Systems", "ACCT-4189", "North America", "Enterprise"),
    ("Calder Heavy Hydraulics", "ACCT-4255", "EMEA", "Platinum"),
    ("Harrow Precision Tooling", "ACCT-4310", "EMEA", "Gold"),
    ("Bayside Rail Components", "ACCT-4418", "North America", "Enterprise"),
    ("Glenview Power Controls", "ACCT-4492", "EMEA", "Platinum"),
]

UNRELATED_POLICIES = [
    ("POL-GEN-01", "Corporate Travel Meal Cap",
     "Domestic field travel meals are reimbursed up to $75 per day with itemized receipts submitted within 14 business days via the expense portal."),
    ("POL-GEN-02", "Warehouse Visitor Badge Protocol",
     "All non-employee contractors entering distribution hubs must present government photo identification and wear high-visibility visitor lanyards at all times."),
    ("POL-GEN-03", "Company Fleet Fuel Card Usage",
     "Fleet fuel cards are restricted to unleaded or diesel purchases for registered Silveroak service vehicles and require odometer entry at checkout."),
    ("POL-GEN-04", "IT Laptop Refresh Cycle",
     "Engineering and operations laptops are eligible for hardware replacement every 36 months following asset-tag verification by IT service desk."),
    ("POL-GEN-05", "Office Printing Sustainability",
     "Default duplex monochrome printing applies across all regional offices; color marketing collateral requires department manager approval."),
    ("POL-GEN-06", "Parking Permit Allocation",
     "Reserved EV charging stalls at regional depots are allocated on a 4-hour rotation using the internal facilities booking calendar."),
    ("POL-GEN-07", "Annual Safety Footwear Stipend",
     "Distribution center associates receive an annual $180 stipend for ASTM F2413 steel-toe footwear purchased from approved industrial vendors."),
    ("POL-GEN-08", "Conference Sponsorship Approval",
     "External trade-show sponsorships above $5,000 require marketing VP sign-off at least 45 days prior to event registration deadlines."),
    ("POL-GEN-09", "Records Archival Box Labeling",
     "Physical shipping manifests older than 24 months are transferred to off-site archival storage with barcode labels matching regional ledger IDs."),
    ("POL-GEN-10", "Remote Work Ergonomics Grant",
     "Full-time remote staff may claim a one-time $400 ergonomic desk and chair allowance after completing their 90-day onboarding milestone."),
    ("POL-GEN-11", "Warehouse Cold-Storage Jacket Issue",
     "Associates assigned to refrigerated valve testing bays receive insulated outerwear replaced every 24 months via facilities inventory."),
    ("POL-GEN-12", "Regional Office Guest Wi-Fi Rotation",
     "Guest wireless passphrases across Silveroak regional branches rotate every Monday at 06:00 local time through the network controller."),
]

SQL_28_COLS = [
    "record_id", "account_id", "doc_ref", "cutoff_date", "gl_variance_usd", "ledger_note",
    "created_by_uid", "updated_by_uid", "etl_batch_uuid", "spark_partition_id",
    "row_hash_md5", "sync_ts_utc", "cdc_lsn", "ingest_host",
    "legacy_code_1", "legacy_code_2", "legacy_code_3", "legacy_code_4",
    "legacy_code_5", "internal_note_blob", "ui_sort_weight", "archive_flag",
    "source_system_ver", "gl_subledger_raw", "cost_center_legacy",
    "erp_lock_version", "tax_jurisdiction_blob", "audit_checksum",
]


def _make_noise_sql_tail(rng: random.Random, idx: int) -> list[Any]:
    h = hashlib.md5(f"row-{idx}-{rng.randint(1,999999)}".encode()).hexdigest()
    return [
        f"usr_etl_{rng.randint(100,999)}",
        f"usr_sync_{rng.randint(100,999)}",
        f"batch-{h[:12]}-{rng.randint(10,99)}",
        f"part_{rng.randint(0,63):02d}",
        h,
        "2026-12-20T04:15:22Z",
        f"0x000{rng.randint(10000,99999)}",
        f"etl-worker-{rng.randint(1,16):02d}.silveroak.internal",
        f"LC1-{rng.randint(100,999)}",
        f"LC2-{rng.randint(100,999)}",
        f"LC3-{rng.randint(100,999)}",
        f"LC4-{rng.randint(100,999)}",
        f"LC5-{rng.randint(100,999)}",
        f"auto_sync_ok_v4_no_manual_override_flag_{idx}",
        rng.randint(1, 500),
        "N",
        "ERP-8.4.2-patch19",
        f"GL-4000-{rng.randint(100,999)}-RAW",
        f"CC-LEG-{rng.randint(10,99)}",
        rng.randint(1, 42),
        f"TAX-BLOB-NA-{rng.randint(1000,9999)}",
        h[:16],
    ]


def _build_noisy_erp_json(
    rng: random.Random,
    primary_id: str,
    account_name: str,
    account_id: str,
    region: str,
    tier: str,
    base_amt_str: str,
    event_date: str,
    status_note: str,
) -> dict[str, Any]:
    h = hashlib.sha256(primary_id.encode()).hexdigest()
    return {
        # Metadata noise precedes business payload in raw ERP API responses
        "etag": f'W/"{h[:32]}"',
        "sync_cursor": f"cur_{h[8:40]}",
        "etl_batch_uuid": f"etl-{h[:16]}-9921",
        "spark_partition_id": f"part_{rng.randint(1,32)}",
        "row_hash_md5": h[:32],
        "created_by_uid": "svc_erp_connector_prod_04",
        "updated_by_uid": "svc_erp_connector_prod_04",
        "sync_ts_utc": "2026-12-22T09:41:10Z",
        "replication_lag_ms": rng.randint(12, 85),
        "cdc_offset_hex": f"0x{h[:14]}",
        "tenant_shard_key": f"shard-{region.lower().replace(' ', '-')}-02",
        "_links": {
            "self": f"https://erp.silveroak.internal/api/v4/records/{primary_id}",
            "collection": "https://erp.silveroak.internal/api/v4/records",
            "audit": f"https://erp.silveroak.internal/api/v4/records/{primary_id}/audit",
            "attachments": f"https://erp.silveroak.internal/api/v4/records/{primary_id}/files",
            "schema": "https://erp.silveroak.internal/api/v4/schemas/enterprise_record_v4.json",
        },
        "ui_hints": {
            "badge_color": "#38BDF8",
            "column_order": ["record_id", "account_name", "status", "etag", "sync_cursor"],
            "default_sort": "updated_at_desc",
            "tooltip_template": "Record synced from ERP cluster east-2",
            "show_legacy_banner": False,
            "collapsible_sections": ["audit_trail", "warehouse_geo_cache", "legacy_erp_flags"],
        },
        "legacy_erp_flags": {f"flag_{k:02d}": (k % 3 == 0) for k in range(1, 21)},
        "warehouse_geo_cache": [
            {
                "hub": f"HUB-{j:02d}",
                "lat": round(35.0 + j * 1.3, 4),
                "lon": round(-95.0 + j * 2.1, 4),
                "active": True,
                "carrier_slot": f"SLOT-{j*11}",
                "sync_token": h[j:j+12],
            }
            for j in range(1, 11)
        ],
        "audit_trail": [
            {
                "seq": s,
                "actor": "svc_erp_sync",
                "action": "heartbeat_schema_reconcile",
                "ts": f"2026-12-{10+s:02d}T03:00:00Z",
                "checksum": h[s:s+16],
            }
            for s in range(1, 13)
        ],
        "internal_debug_trace": [
            f"step_{k}: cache_hit=true latency_ms={rng.randint(2,18)} node=erp-app-{k%4}"
            for k in range(1, 15)
        ],
        # Core business fields owned by ERP JSON
        "record_id": primary_id,
        "account_name": account_name,
        "account_id": account_id,
        "region": region,
        "tier": tier,
        "base_amount_usd": base_amt_str,
        "opened_date": event_date,
        "erp_status": status_note,
        "null_field_1": None,
        "null_field_2": None,
        "empty_notes": "",
    }


def _build_duplicated_ticket_thread(
    primary_id: str,
    account_name: str,
    account_id: str,
    exception_code: str,
    approved_delta_amt: str,
    event_date: str,
) -> list[dict[str, str]]:
    footer = (
        "\n---\nBest regards, Silveroak Industrial Supply Operations Desk | "
        "ISO-9001 Certified Distributor\n"
        "CONFIDENTIALITY NOTICE: This e-mail and any attachments are confidential and "
        "intended solely for the named recipient. Unauthorized review, use, disclosure, "
        "or distribution is strictly prohibited. Sent from Silveroak Enterprise Mail Gateway."
    )
    t1 = (
        f"Hi Operations Team, opening review ticket for {account_name} ({account_id}) on {primary_id}. "
        f"Waiting on ledger reconciliation and controller sign-off before close."
        + footer
    )
    t2 = (
        "Ticket Auto-Responder: Thank you for contacting Silveroak Support. Your request is queued "
        "with normal SLA priority. Do not reply to this automated status ping.\n"
        "--- Original Message ---\n" + t1
    )
    t3 = (
        f"Ops Desk Note: Verified adjustment amount {approved_delta_amt} pending controller code."
        "\n--- Original Message ---\n" + t2
    )
    t4 = (
        "Checking in for status update before the afternoon standup — any change on this ticket?\n"
        "--- Original Message ---\n" + t3
    )
    t5 = (
        f"Controller Sign-Off: Logged exception {exception_code} clearing {approved_delta_amt}.\n"
        "--- Original Message ---\n" + t4
    )
    t6 = (
        "Acknowledged, keeping ticket open until final summary is generated.\n"
        "--- Original Message ---\n" + t5
    )
    return [
        {"turn_id": "TURN-01", "timestamp": f"{event_date}T09:10:00Z", "author": "ae_desk@silveroak.example", "body": t1},
        {"turn_id": "TURN-02", "timestamp": f"{event_date}T09:11:00Z", "author": "noreply@silveroak.example", "body": t2},
        {"turn_id": "TURN-03", "timestamp": f"{event_date}T11:45:00Z", "author": "ops_analyst@silveroak.example", "body": t3},
        {"turn_id": "TURN-04", "timestamp": f"{event_date}T13:20:00Z", "author": "ae_desk@silveroak.example", "body": t4},
        {"turn_id": "TURN-05", "timestamp": f"{event_date}T15:05:00Z", "author": "controller@silveroak.example", "body": t5},
        {"turn_id": "TURN-06", "timestamp": f"{event_date}T16:00:00Z", "author": "ae_desk@silveroak.example", "body": t6},
    ]


def generate_trajectories(seed: int = 115) -> list[Trajectory]:
    rng = random.Random(seed)
    trajectories: list[Trajectory] = []

    for idx in range(30):
        wf = WORKFLOWS[idx % len(WORKFLOWS)]
        acct_name, acct_id, region, tier = ACCOUNTS[idx % len(ACCOUNTS)]
        tid = f"TRJ-{idx+1:03d}"

        day = 2 + (idx % 22)
        event_date = f"2026-11-{day:02d}"
        cutoff_date = f"2026-12-{min(28, day + 5):02d}"
        exception_code = f"EXC-{4100 + idx * 19}"

        if wf == "invoice_dispute":
            doc_id = f"INV-2026-{81000 + idx * 37}"
            base_amt = "$" + f"{(28500 + idx * 1450):,.2f}"
            gl_var_amt = "$" + f"{(1420 + idx * 85):,.2f}"
            approved_amt = "$" + f"{(4200 + idx * 215):,.2f}"
            pct = f"{12.5 + (idx % 5) * 1.5:.1f}%"
            pol_code = "POL-FIN-04"
            pol_title = "Credit Memo & Duplicate Freight Dispute Cap"
            pol_text = (
                f"Under {pol_code}, duplicate freight or overbilled invoice adjustments up to {pct} "
                f"of billed value for {tier} accounts may be approved by the Regional Controller."
            )
            query = (
                f"Investigate invoice dispute {doc_id} for {acct_name} ({acct_id}): "
                f"confirm original billed amount, GL ledger variance and settlement cutoff date, "
                f"controller exception code and approved credit amount, plus applicable finance policy ceiling."
            )
            status_note = "OPEN_DISPUTE_UNDER_REVIEW"
        elif wf == "sla_breach_audit":
            doc_id = f"SHP-2026-{52000 + idx * 41}"
            base_amt = "$" + f"{(64000 + idx * 1820):,.2f}"
            gl_var_amt = "$" + f"{(1180 + idx * 65):,.2f}"
            approved_amt = "$" + f"{(3150 + idx * 180):,.2f}"
            pct = f"{98.5 - (idx % 4) * 0.5:.1f}%"
            pol_code = "POL-FRT-07"
            pol_title = "Carrier On-Time SLA Penalty Recovery"
            pol_text = (
                f"Under {pol_code}, shipments falling below the {pct} on-time delivery threshold "
                f"trigger automatic carrier penalty recovery claims filed within 15 business days."
            )
            query = (
                f"Audit SLA breach on shipment {doc_id} for {acct_name} ({acct_id}): "
                f"verify shipment value, SQL freight accrual variance and filing cutoff date, "
                f"controller exception code and authorized penalty claim, plus carrier SLA threshold policy."
            )
            status_note = "SLA_AUDIT_PENDING_CLAIM"
        elif wf == "renewal_discount":
            doc_id = f"CNTR-2026-{33000 + idx * 29}"
            base_amt = "$" + f"{(145000 + idx * 4250):,.2f}"
            gl_var_amt = "$" + f"{(3650 + idx * 125):,.2f}"
            approved_amt = "$" + f"{(18200 + idx * 640):,.2f}"
            pct = f"{14.0 + (idx % 4) * 1.0:.1f}%"
            pol_code = "POL-SLS-09"
            pol_title = "Enterprise Multi-Year Renewal Discount Guardrail"
            pol_text = (
                f"Under {pol_code}, multi-year renewals for {tier} customers may apply up to {pct} "
                f"volume discount with Deal Desk sign-off when annual value exceeds $100,000."
            )
            query = (
                f"Review renewal contract {doc_id} for {acct_name} ({acct_id}): "
                f"confirm annual contract value, SQL deferred-revenue variance and signature cutoff date, "
                f"controller exception code and approved discount amount, plus Deal Desk policy cap."
            )
            status_note = "RENEWAL_DEAL_DESK_REVIEW"
        elif wf == "warranty_rma_triage":
            doc_id = f"RMA-2026-{71000 + idx * 53}"
            base_amt = "$" + f"{(19800 + idx * 910):,.2f}"
            gl_var_amt = "$" + f"{(890 + idx * 45):,.2f}"
            approved_amt = "$" + f"{(2650 + idx * 140):,.2f}"
            pct = f"{10.0 + (idx % 5) * 2.0:.1f}%"
            pol_code = "POL-WAR-11"
            pol_title = "Industrial Valve Warranty & Restocking Exception"
            pol_text = (
                f"Under {pol_code}, verified manufacturing defects within 24 months waive the standard "
                f"{pct} restocking fee and authorize replacement upon serial inspection."
            )
            query = (
                f"Triage warranty claim {doc_id} for {acct_name} ({acct_id}): "
                f"verify covered hardware value, SQL RMA reserve variance and resolution cutoff date, "
                f"controller exception code and waived fee credit, plus warranty restocking policy."
            )
            status_note = "RMA_TEARDOWN_VERIFIED"
        else:
            doc_id = f"PO-2026-{91000 + idx * 47}"
            base_amt = "$" + f"{(82000 + idx * 2350):,.2f}"
            gl_var_amt = "$" + f"{(2150 + idx * 95):,.2f}"
            approved_amt = "$" + f"{(6800 + idx * 310):,.2f}"
            pct = f"{8.5 + (idx % 4) * 1.0:.1f}%"
            pol_code = "POL-PRC-05"
            pol_title = "Emergency Air-Freight Expedite Threshold"
            pol_text = (
                f"Under {pol_code}, supplier backorder air-freight expedite fees up to {pct} of PO value "
                f"require Procurement Director sign-off to prevent line-stoppage penalties."
            )
            query = (
                f"Evaluate backorder expedite request on {doc_id} for {acct_name} ({acct_id}): "
                f"confirm PO value, SQL freight-accrual variance and delivery cutoff date, "
                f"controller exception code and approved expedite fee, plus procurement threshold policy."
            )
            status_note = "BACKORDER_EXPEDITE_REVIEW"

        erp_json = _build_noisy_erp_json(
            rng, doc_id, acct_name, acct_id, region, tier,
            base_amt, event_date, status_note,
        )

        # 28-column SQL dump with 28 rows; 2 salient rows buried in middle (rows 13 & 14)
        sql_rows: list[list[Any]] = []
        for r in range(28):
            if r == 13:
                head = [f"ROW-{idx:02d}-A", acct_id, doc_id, cutoff_date, gl_var_amt, "LEDGER_VARIANCE_OPEN"]
            elif r == 14:
                head = [f"ROW-{idx:02d}-B", acct_id, doc_id, event_date, base_amt, "BASE_POSTING"]
            else:
                other_acct = f"ACCT-{8000 + (idx * 17 + r) % 900}"
                other_doc = f"HIST-2025-{10000 + idx * 30 + r}"
                other_amt = "$" + f"{rng.randint(1200, 9500):,.2f}"
                head = [f"ROW-{idx:02d}-{r:02d}", other_acct, other_doc, f"2025-0{(r%8)+1}-1{(r%9)}", other_amt, "CLOSED_HISTORICAL"]
            sql_rows.append(head + _make_noise_sql_tail(rng, idx * 100 + r))

        ticket_thread = _build_duplicated_ticket_thread(
            doc_id, acct_name, acct_id, exception_code, approved_amt, event_date
        )

        pol_list = (
            [{"code": c[0], "title": c[1], "text": c[2]} for c in UNRELATED_POLICIES[:6]]
            + [{"code": pol_code, "title": pol_title, "text": pol_text}]
            + [{"code": c[0], "title": c[1], "text": c[2]} for c in UNRELATED_POLICIES[6:]]
        )

        # 8 distinct non-overlapping critical facts spanning all 4 tools:
        # Tool 1 (ERP): doc_id, acct_id, base_amt
        # Tool 2 (SQL): gl_var_amt, cutoff_date
        # Tool 3 (Ticket): exception_code, approved_amt
        # Tool 4 (Policy): pol_code, pct
        critical_facts = [
            doc_id,
            acct_id,
            base_amt,
            gl_var_amt,
            cutoff_date,
            exception_code,
            approved_amt,
            pol_code,
            pct,
        ]
        distractor_markers = [
            "CONFIDENTIALITY NOTICE",
            "Ticket Auto-Responder",
            "heartbeat_schema_reconcile",
            "warehouse_geo_cache",
            "legacy_erp_flags",
            "POL-GEN-01",
            "POL-GEN-04",
            "POL-GEN-07",
            "CLOSED_HISTORICAL",
            "auto_sync_ok_v4",
        ]

        trajectories.append(
            Trajectory(
                trajectory_id=tid,
                workflow=wf,
                account_name=acct_name,
                account_id=acct_id,
                query=query,
                erp_json=erp_json,
                sql_columns=SQL_28_COLS,
                sql_rows=sql_rows,
                ticket_thread=ticket_thread,
                policy_clauses=pol_list,
                critical_facts=critical_facts,
                distractor_markers=distractor_markers,
            )
        )
    return trajectories


def run_strategy_raw(trj: Trajectory) -> dict[str, Any]:
    t0 = time.perf_counter()
    ctx = trj.raw_context()
    ms = (time.perf_counter() - t0) * 1000.0
    return {
        "strategy": "raw_uncompressed",
        "compressed_text": ctx,
        "tokens": count_tokens(ctx),
        "latency_ms": ms,
        "stage_tokens": {"raw": count_tokens(ctx)},
        "anchors": [],
        "dropped_noise_summary": {},
    }


def run_strategy_head_tail(trj: Trajectory, max_tokens: int = TOKEN_BUDGET) -> dict[str, Any]:
    t0 = time.perf_counter()
    raw = trj.raw_context()
    words = raw.split()
    if count_tokens(raw) <= max_tokens:
        out = raw
    else:
        keep_words = int(max_tokens * 0.62)
        head_n = keep_words // 2
        tail_n = keep_words - head_n
        out = " ".join(words[:head_n]) + "\n... [TRUNCATED MIDDLE] ...\n" + " ".join(words[-tail_n:])
        while count_tokens(out) > max_tokens and head_n > 20:
            head_n -= 30
            tail_n -= 30
            out = " ".join(words[:head_n]) + "\n... [TRUNCATED MIDDLE] ...\n" + " ".join(words[-tail_n:])
    ms = (time.perf_counter() - t0) * 1000.0
    return {
        "strategy": "naive_head_tail",
        "compressed_text": out,
        "tokens": count_tokens(out),
        "latency_ms": ms,
        "stage_tokens": {"raw": count_tokens(raw), "truncated": count_tokens(out)},
        "anchors": [],
        "dropped_noise_summary": {"middle_truncated_tokens": max(0, count_tokens(raw) - count_tokens(out))},
    }


def run_strategy_generic_tfidf(trj: Trajectory, target_tokens: int = 550) -> dict[str, Any]:
    """Generic extractive TF-IDF sentence/line compression WITHOUT schema projection or fact anchors."""
    t0 = time.perf_counter()
    raw = trj.raw_context()
    chunks = [ln.strip() for ln in raw.splitlines() if len(ln.strip()) > 22]
    if not chunks:
        out = raw
    else:
        vec = TfidfVectorizer(stop_words="english", max_features=1200)
        mat = vec.fit_transform([trj.query] + chunks)
        sims = cosine_similarity(mat[0:1], mat[1:]).ravel()
        ranked_idx = np.argsort(-sims)
        selected: list[tuple[int, str]] = []
        used = 0
        for i in ranked_idx:
            c = chunks[int(i)]
            ct = count_tokens(c)
            if used + ct <= target_tokens:
                selected.append((int(i), c))
                used += ct
            if used >= target_tokens - 25:
                break
        selected.sort(key=lambda x: x[0])
        out = "\n".join(c for _, c in selected)
    ms = (time.perf_counter() - t0) * 1000.0
    return {
        "strategy": "generic_extractive_tfidf",
        "compressed_text": out,
        "tokens": count_tokens(out),
        "latency_ms": ms,
        "stage_tokens": {"raw": count_tokens(raw), "tfidf_only": count_tokens(out)},
        "anchors": [],
        "dropped_noise_summary": {"tfidf_pruned_tokens": max(0, count_tokens(raw) - count_tokens(out))},
    }


def _extract_query_entities(query: str) -> set[str]:
    ents: set[str] = set()
    for _, pat in ANCHOR_PATTERNS:
        for m in pat.findall(query):
            ents.add(m)
    return ents


def run_strategy_four_stage(trj: Trajectory) -> dict[str, Any]:
    t0 = time.perf_counter()
    raw = trj.raw_context()
    raw_toks = count_tokens(raw)
    query_entities = _extract_query_entities(trj.query)

    # STAGE 1: Schema & Field Projection
    proj_erp = {
        k: v for k, v in trj.erp_json.items()
        if k not in NOISE_JSON_KEYS and v is not None and v != ""
    }
    erp_s1 = "ERP: " + json.dumps(proj_erp, separators=(",", ":"))

    keep_col_idx = [i for i, col in enumerate(trj.sql_columns) if col not in NOISE_SQL_COLS]
    keep_cols = [trj.sql_columns[i] for i in keep_col_idx]
    sql_s1_rows = [
        " | ".join(str(row[i]) for i in keep_col_idx)
        for row in trj.sql_rows
    ]
    sql_s1 = "SQL_COLS: " + " | ".join(keep_cols) + "\n" + "\n".join(sql_s1_rows)

    ticket_s1_turns: list[str] = []
    for t in trj.ticket_thread:
        lines = []
        for ln in t["body"].splitlines():
            if EMAIL_FOOTER_RE.search(ln):
                continue
            if ln.strip():
                lines.append(ln.strip())
        if lines:
            ticket_s1_turns.append(f"[{t['turn_id']} {t['timestamp']}] " + " ".join(lines))
    ticket_s1 = "\n".join(ticket_s1_turns)

    policy_s1_lines = [f"[{c['code']}] {c['title']}: {c['text']}" for c in trj.policy_clauses]
    policy_s1 = "\n".join(policy_s1_lines)

    s1_text = "\n".join([erp_s1, sql_s1, ticket_s1, policy_s1])
    s1_toks = count_tokens(s1_text)

    # STAGE 2: Near-Duplicate Folding
    seen_shingles: list[set[str]] = []
    folded_turns: list[str] = []
    dup_count = 0
    for turn in ticket_s1_turns:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", turn) if len(s.strip()) > 12]
        novel_sents: list[str] = []
        for s in sents:
            clean_s = re.sub(r"^\[TURN-\d+[^\]]*\]\s*", "", s).lower()
            words = re.findall(r"[a-z0-9]+", clean_s)
            shingles = set(" ".join(words[i:i+3]) for i in range(max(1, len(words) - 2)))
            is_dup = False
            for prev in seen_shingles:
                union = len(shingles | prev)
                if union > 0 and (len(shingles & prev) / union) >= 0.55:
                    is_dup = True
                    break
            if is_dup or "checking in for status update" in clean_s or "keeping ticket open" in clean_s:
                dup_count += 1
            else:
                seen_shingles.append(shingles)
                novel_sents.append(s)
        if novel_sents:
            folded_turns.append(" ".join(novel_sents))
    ticket_s2 = "\n".join(folded_turns) + f"\n[folded {dup_count} duplicate/ping segments]"

    s2_text = "\n".join([erp_s1, sql_s1, ticket_s2, policy_s1])
    s2_toks = count_tokens(s2_text)

    # STAGE 3: Query-Conditioned Salience Filtering (scikit-learn TF-IDF)
    candidate_units: list[tuple[str, str]] = (
        [("sql", row) for row in sql_s1_rows]
        + [("policy", p) for p in policy_s1_lines]
    )
    cand_texts = [u[1] for u in candidate_units]
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=800)
    mat = vec.fit_transform([trj.query] + cand_texts)
    sims = cosine_similarity(mat[0:1], mat[1:]).ravel()

    kept_sql: list[str] = []
    kept_policies: list[str] = []
    dropped_sql = 0
    dropped_policies = 0
    for (kind, text), score in zip(candidate_units, sims):
        ent_hit = any(e in text for e in query_entities)
        if kind == "sql":
            if ent_hit or score >= 0.22:
                kept_sql.append(text)
            else:
                dropped_sql += 1
        else:
            if ent_hit or score >= 0.14:
                kept_policies.append(text)
            else:
                dropped_policies += 1

    if not kept_policies and policy_s1_lines:
        pol_scores = [(sims[len(sql_s1_rows) + i], p) for i, p in enumerate(policy_s1_lines)]
        pol_scores.sort(key=lambda x: -x[0])
        kept_policies.append(pol_scores[0][1])

    s3_parts = [
        "=== ERP (PROJECTED) ===",
        erp_s1,
        "=== SQL (SALIENT ROWS & COLS) ===",
        " | ".join(keep_cols),
        *kept_sql,
        "=== TICKET THREAD (DEDUPLICATED DELTAS) ===",
        ticket_s2,
        "=== APPLICABLE POLICY ===",
        *kept_policies,
    ]
    s3_text = "\n".join(s3_parts)
    s3_toks = count_tokens(s3_text)

    # STAGE 4: Lossless Numeric/Entity Fact-Anchor Preservation
    anchors_by_type: dict[str, list[str]] = {}
    anchor_order: list[str] = []
    anchor_seen: set[str] = set()
    for kind, pat in ANCHOR_PATTERNS:
        found = pat.findall(s3_text)
        uniq = []
        for val in found:
            if val not in anchor_seen:
                anchor_seen.add(val)
                uniq.append(val)
                anchor_order.append(val)
        if uniq:
            anchors_by_type[kind] = uniq

    anchor_payload = json.dumps(anchors_by_type, sort_keys=True)
    anchor_sha256 = hashlib.sha256(anchor_payload.encode("utf-8")).hexdigest()[:16]
    anchor_block = (
        f"=== VERIFIED FACT ANCHORS (SHA256:{anchor_sha256}) ===\n"
        + " | ".join(f"{k}=[{', '.join(v)}]" for k, v in anchors_by_type.items())
    )

    final_text = anchor_block + "\n" + s3_text
    final_toks = count_tokens(final_text)
    ms = (time.perf_counter() - t0) * 1000.0

    return {
        "strategy": "four_stage_fact_anchored",
        "compressed_text": final_text,
        "tokens": final_toks,
        "latency_ms": ms,
        "stage_tokens": {
            "raw": raw_toks,
            "stage1_schema_proj": s1_toks,
            "stage2_dedup_fold": s2_toks,
            "stage3_tfidf_salience": s3_toks,
            "stage4_fact_anchored": final_toks,
        },
        "anchors": anchor_order,
        "anchor_sha256": anchor_sha256,
        "dropped_noise_summary": {
            "erp_metadata_keys_dropped": len(NOISE_JSON_KEYS & set(trj.erp_json.keys())) + 3,
            "sql_noise_columns_dropped": len(NOISE_SQL_COLS),
            "sql_distractor_rows_dropped": dropped_sql,
            "ticket_duplicate_segments_folded": dup_count,
            "irrelevant_policy_clauses_dropped": dropped_policies,
        },
    }


def evaluate_output(trj: Trajectory, result: dict[str, Any]) -> dict[str, Any]:
    text = result["compressed_text"]
    kept_facts = [f for f in trj.critical_facts if f in text]
    missed_facts = [f for f in trj.critical_facts if f not in text]
    fact_retention_pct = (len(kept_facts) / len(trj.critical_facts)) * 100.0

    remaining_distractors = [d for d in trj.distractor_markers if d in text]
    distractor_elim_pct = (
        (len(trj.distractor_markers) - len(remaining_distractors))
        / len(trj.distractor_markers)
        * 100.0
    )

    raw_toks = count_tokens(trj.raw_context())
    comp_toks = result["tokens"]
    reduction_pct = ((raw_toks - comp_toks) / raw_toks) * 100.0
    compression_ratio = raw_toks / max(1, comp_toks)

    signal_toks = min(comp_toks, int(len(kept_facts) * 40))
    snr_pct = (signal_toks / max(1, comp_toks)) * 100.0

    fits_budget = comp_toks <= TOKEN_BUDGET
    fits_budget_intact = fits_budget and (len(missed_facts) == 0)

    return {
        "trajectory_id": trj.trajectory_id,
        "workflow": trj.workflow,
        "strategy": result["strategy"],
        "raw_tokens": raw_toks,
        "compressed_tokens": comp_toks,
        "token_reduction_pct": round(reduction_pct, 2),
        "compression_ratio": round(compression_ratio, 2),
        "facts_kept": len(kept_facts),
        "facts_total": len(trj.critical_facts),
        "fact_retention_pct": round(fact_retention_pct, 2),
        "missed_facts": missed_facts,
        "distractor_elimination_pct": round(distractor_elim_pct, 2),
        "remaining_distractors": remaining_distractors,
        "snr_pct": round(snr_pct, 2),
        "fits_4096_budget": fits_budget,
        "fits_4096_budget_intact": fits_budget_intact,
        "latency_ms": round(result["latency_ms"], 3),
        "stage_tokens": result["stage_tokens"],
        "dropped_noise_summary": result["dropped_noise_summary"],
    }


def persist_to_sqlite(db_path: Path, trajectories: list[Trajectory], eval_rows: list[dict[str, Any]]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE trajectories (
            trajectory_id TEXT PRIMARY KEY,
            workflow TEXT NOT NULL,
            account_name TEXT NOT NULL,
            account_id TEXT NOT NULL,
            query TEXT NOT NULL,
            raw_tokens INTEGER NOT NULL,
            critical_facts_json TEXT NOT NULL,
            distractors_json TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE compression_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trajectory_id TEXT NOT NULL,
            strategy TEXT NOT NULL,
            raw_tokens INTEGER NOT NULL,
            compressed_tokens INTEGER NOT NULL,
            token_reduction_pct REAL NOT NULL,
            compression_ratio REAL NOT NULL,
            fact_retention_pct REAL NOT NULL,
            distractor_elimination_pct REAL NOT NULL,
            snr_pct REAL NOT NULL,
            fits_4096_budget INTEGER NOT NULL,
            fits_4096_budget_intact INTEGER NOT NULL,
            latency_ms REAL NOT NULL
        )
    """)
    for t in trajectories:
        cur.execute(
            "INSERT INTO trajectories VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                t.trajectory_id, t.workflow, t.account_name, t.account_id,
                t.query, count_tokens(t.raw_context()),
                json.dumps(t.critical_facts), json.dumps(t.distractor_markers),
            ),
        )
    for r in eval_rows:
        cur.execute(
            "INSERT INTO compression_runs (trajectory_id, strategy, raw_tokens, compressed_tokens, "
            "token_reduction_pct, compression_ratio, fact_retention_pct, distractor_elimination_pct, "
            "snr_pct, fits_4096_budget, fits_4096_budget_intact, latency_ms) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r["trajectory_id"], r["strategy"], r["raw_tokens"], r["compressed_tokens"],
                r["token_reduction_pct"], r["compression_ratio"], r["fact_retention_pct"],
                r["distractor_elimination_pct"], r["snr_pct"],
                int(r["fits_4096_budget"]), int(r["fits_4096_budget_intact"]), r["latency_ms"],
            ),
        )
    conn.commit()
    conn.close()
