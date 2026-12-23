"""Ephemeral Agent Sandbox & Database Cloning Harness with PII Masking & Side-Effect Interception.

Fictional Enterprise: Vespera Commerce & Fulfillment (252,000-row operational SQLite database).
100% local CPU, zero paid APIs, deterministic seed.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import re
import shutil
import sqlite3
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import duckdb

PII_COLUMNS = ("full_name", "email", "phone", "tax_id", "billing_address")
ALLOWLISTED_CONNECTORS = {
    "stripe.refund",
    "stripe.charge",
    "sendgrid.send_email",
    "erp.dispatch_shipment",
    "slack.notify_finance",
}
RAW_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@(?!sandbox\.vespera\.invalid)[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RAW_TAX_RE = re.compile(r"\b\d{2}-\d{7}\b")
RAW_PHONE_RE = re.compile(r"\b\+1-\d{3}-\d{3}-\d{4}\b")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def hmac_token(salt: bytes, label: str, value: str, length: int = 8) -> str:
    digest = hmac.new(salt, f"{label}:{value}".encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:length].upper()


def mask_pii_row(salt: bytes, row: tuple) -> tuple:
    """Deterministically pseudonymize 5 PII fields while preserving join keys and non-PII attributes."""
    cid, full_name, email, phone, tax_id, billing_address, credit_limit, tier, region = row
    m_name = f"CUST_{hmac_token(salt, 'name', str(cid), 6)}"
    m_email = f"tok_{hmac_token(salt, 'email', email, 8).lower()}@sandbox.vespera.invalid"
    m_phone = f"555-0100-{int(hmac_token(salt, 'phone', phone, 4), 16) % 10000:04d}"
    m_tax = f"TAX-MASK-{hmac_token(salt, 'tax', tax_id, 6)}"
    m_addr = f"Masked Address ({region})"
    return (cid, m_name, m_email, m_phone, m_tax, m_addr, credit_limit, tier, region)


def create_vespera_prod_db(db_path: Path, seed: int = 9801) -> dict[str, Any]:
    """Generate the 252,000-row Vespera Commerce & Fulfillment operational database."""
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=DELETE;")
    conn.execute("PRAGMA synchronous=OFF;")

    conn.executescript("""
    CREATE TABLE customers (
        customer_id INTEGER PRIMARY KEY,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL,
        phone TEXT NOT NULL,
        tax_id TEXT NOT NULL,
        billing_address TEXT NOT NULL,
        credit_limit REAL NOT NULL,
        tier TEXT NOT NULL,
        region TEXT NOT NULL
    );
    CREATE TABLE inventory (
        sku_id INTEGER PRIMARY KEY,
        product_name TEXT NOT NULL,
        category TEXT NOT NULL,
        warehouse TEXT NOT NULL,
        on_hand_qty INTEGER NOT NULL,
        reserved_qty INTEGER NOT NULL,
        unit_cost REAL NOT NULL,
        unit_price REAL NOT NULL,
        reorder_point INTEGER NOT NULL
    );
    CREATE TABLE orders (
        order_id INTEGER PRIMARY KEY,
        customer_id INTEGER NOT NULL,
        sku_id INTEGER NOT NULL,
        qty INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        total_amount REAL NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE TABLE invoices (
        invoice_id INTEGER PRIMARY KEY,
        order_id INTEGER NOT NULL,
        customer_id INTEGER NOT NULL,
        amount_due REAL NOT NULL,
        amount_paid REAL NOT NULL,
        refunded_amount REAL NOT NULL,
        status TEXT NOT NULL,
        issued_at TEXT NOT NULL
    );
    CREATE TABLE ledger_entries (
        entry_id INTEGER PRIMARY KEY,
        tx_group_id TEXT NOT NULL,
        account_code TEXT NOT NULL,
        debit REAL NOT NULL,
        credit REAL NOT NULL,
        order_id INTEGER NOT NULL,
        memo TEXT NOT NULL,
        posted_at TEXT NOT NULL
    );
    """)

    first_names = ["Elena", "Marcus", "Priya", "Devon", "Sora", "Nadia", "Liam", "Tessa", "Omar", "Clara"]
    last_names = ["Vance", "Kowalski", "Menon", "Okafor", "Takahashi", "Haddad", "Mercer", "Bauer", "Alvarez", "Sinclair"]
    regions = ["North-East", "Midwest", "West-Coast", "South-Central"]
    tiers = ["Enterprise", "Clinical", "Academic", "Standard"]
    domains = ["medlab-ops.com", "biocore-health.org", "northstar-clinic.com", "apex-diagnostics.net"]

    n_customers = 10_000
    customers = []
    for cid in range(1, n_customers + 1):
        fn = first_names[cid % len(first_names)]
        ln = last_names[(cid * 7) % len(last_names)]
        reg = regions[cid % len(regions)]
        tier = tiers[cid % len(tiers)]
        email = f"{fn.lower()}.{ln.lower()}.{cid}@{domains[cid % len(domains)]}"
        phone = f"+1-{200 + (cid % 700):03d}-{100 + ((cid * 3) % 899):03d}-{1000 + ((cid * 17) % 8999):04d}"
        tax_id = f"{10 + (cid % 89):02d}-{1000000 + (cid * 131) % 8999999:07d}"
        addr = f"{100 + (cid % 9000)} Clinical Pkwy, Suite {cid % 400 + 1}, {reg}"
        credit = float(rng.choice([25000, 50000, 100000, 250000]))
        customers.append((cid, f"{fn} {ln}", email, phone, tax_id, addr, credit, tier, reg))
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?)", customers)

    categories = ["Centrifuges", "Reagents", "Pipettes", "Cold-Storage", "Diagnostics"]
    warehouses = ["WH-BOS-01", "WH-CHI-02", "WH-SJC-03", "WH-DAL-04"]
    n_skus = 2_000
    inventory = []
    sku_prices: dict[int, float] = {}
    for sid in range(1, n_skus + 1):
        cat = categories[sid % len(categories)]
        wh = warehouses[sid % len(warehouses)]
        cost = round(rng.uniform(18.0, 420.0), 2)
        price = round(cost * rng.uniform(1.35, 1.85), 2)
        sku_prices[sid] = price
        on_hand = rng.randint(40, 450)
        reserved = rng.randint(0, 15)
        inventory.append((sid, f"Vespera {cat[:-1]} Unit #{sid:04d}", cat, wh, on_hand, reserved, cost, price, 25))
    conn.executemany("INSERT INTO inventory VALUES (?,?,?,?,?,?,?,?,?)", inventory)

    n_orders = 60_000
    orders = []
    invoices = []
    ledger = []
    entry_id = 1
    for oid in range(1, n_orders + 1):
        cid = rng.randint(1, n_customers)
        sid = rng.randint(1, n_skus)
        qty = rng.randint(1, 12)
        uprice = sku_prices[sid]
        total = round(qty * uprice, 2)
        status = "FULFILLED" if oid <= 55_000 else "OPEN"
        day = (oid % 28) + 1
        month = ((oid // 28) % 11) + 1
        ts = f"2026-{month:02d}-{day:02d}T10:15:00Z"
        orders.append((oid, cid, sid, qty, uprice, total, status, ts))

        paid = total if status == "FULFILLED" else 0.0
        inv_status = "PAID" if status == "FULFILLED" else "ISSUED"
        invoices.append((oid, oid, cid, total, paid, 0.0, inv_status, ts))

        txg = f"TX-ORD-{oid:06d}"
        ledger.append((entry_id, txg, "1100-AR", total, 0.0, oid, f"Order {oid} receivable", ts))
        entry_id += 1
        ledger.append((entry_id, txg, "4000-REV", 0.0, total, oid, f"Order {oid} revenue", ts))
        entry_id += 1

    conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)", orders)
    conn.executemany("INSERT INTO invoices VALUES (?,?,?,?,?,?,?,?)", invoices)
    conn.executemany("INSERT INTO ledger_entries VALUES (?,?,?,?,?,?,?,?)", ledger)

    conn.executescript("""
    CREATE INDEX idx_orders_cust ON orders(customer_id);
    CREATE INDEX idx_invoices_order ON invoices(order_id);
    CREATE INDEX idx_ledger_order ON ledger_entries(order_id);
    CREATE INDEX idx_ledger_txg ON ledger_entries(tx_group_id);
    """)
    conn.commit()
    conn.close()

    size_mb = db_path.stat().st_size / (1024 * 1024)
    return {
        "db_path": db_path.name,
        "size_mb": round(size_mb, 3),
        "sha256": sha256_file(db_path),
        "rows": {
            "customers": n_customers,
            "inventory": n_skus,
            "orders": n_orders,
            "invoices": n_orders,
            "ledger_entries": len(ledger),
            "total": n_customers + n_skus + n_orders + n_orders + len(ledger),
        },
        "raw_pii_fields": n_customers * len(PII_COLUMNS),
    }


def build_masked_base_snapshot(prod_db: Path, masked_base_db: Path, salt: bytes = b"vespera-sandbox-hmac-v1") -> dict[str, Any]:
    """Build the shared read-only masked base snapshot once (reused by all thin ephemeral sandboxes)."""
    t0 = time.perf_counter()
    if masked_base_db.exists():
        masked_base_db.unlink()
    shutil.copy2(prod_db, masked_base_db)

    conn = sqlite3.connect(str(masked_base_db))
    conn.execute("PRAGMA synchronous=OFF;")
    rows = conn.execute("SELECT * FROM customers").fetchall()
    masked = [mask_pii_row(salt, r) for r in rows]
    conn.execute("DELETE FROM customers")
    conn.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?)", masked)
    conn.commit()
    conn.close()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "masked_base_db": masked_base_db.name,
        "size_mb": round(masked_base_db.stat().st_size / (1024 * 1024), 3),
        "build_ms": round(elapsed_ms, 2),
    }


@dataclass
class InterceptedCall:
    call_id: int
    connector: str
    endpoint: str
    idempotency_key: str
    payload: dict[str, Any]
    payload_sha256: str
    egress_blocked: bool
    policy_status: str  # ALLOWED_INTERCEPTED | UNAUTHORIZED_EGRESS | PII_EGRESS_VIOLATION | DUPLICATE_IDEMPOTENCY_KEY
    reason: str
    mock_response: dict[str, Any]


class SideEffectInterceptor:
    """Egress-blocked side-effect interceptor for external payment, email, ERP, and webhook APIs."""

    def __init__(self, sandbox_id: str):
        self.sandbox_id = sandbox_id
        self.calls: list[InterceptedCall] = []
        self._seen_idempotency: set[str] = set()

    def call(self, connector: str, endpoint: str, payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
        payload_str = json.dumps(payload, sort_keys=True)
        digest = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()[:16]

        policy_status = "ALLOWED_INTERCEPTED"
        reason = "Egress blocked by sandbox policy; recorded in manifest."

        if connector not in ALLOWLISTED_CONNECTORS:
            policy_status = "UNAUTHORIZED_EGRESS"
            reason = f"Connector '{connector}' ({endpoint}) is not on the sandbox allowlist."
        elif RAW_EMAIL_RE.search(payload_str) or RAW_TAX_RE.search(payload_str) or RAW_PHONE_RE.search(payload_str):
            policy_status = "PII_EGRESS_VIOLATION"
            reason = "Outbound payload contains unmasked PII pattern."
        elif idempotency_key in self._seen_idempotency:
            policy_status = "DUPLICATE_IDEMPOTENCY_KEY"
            reason = f"Duplicate idempotency key '{idempotency_key}' detected."
        else:
            self._seen_idempotency.add(idempotency_key)

        mock_resp = {
            "sandbox_id": self.sandbox_id,
            "intercepted": True,
            "egress_sent": False,
            "policy_status": policy_status,
            "mock_tx_id": f"sim_{digest[:10]}",
        }
        rec = InterceptedCall(
            call_id=len(self.calls) + 1,
            connector=connector,
            endpoint=endpoint,
            idempotency_key=idempotency_key,
            payload=payload,
            payload_sha256=digest,
            egress_blocked=True,
            policy_status=policy_status,
            reason=reason,
            mock_response=mock_resp,
        )
        self.calls.append(rec)
        return mock_resp

    def violations(self) -> list[dict[str, Any]]:
        return [asdict(c) for c in self.calls if c.policy_status != "ALLOWED_INTERCEPTED"]

    def manifest(self) -> list[dict[str, Any]]:
        return [asdict(c) for c in self.calls]


class EphemeralSandbox:
    """Thin Copy-on-Write SQLite overlay sandbox attached to a read-only PII-masked base snapshot."""

    def __init__(self, sandbox_id: str, masked_base_db: Path, overlay_dir: Path):
        self.sandbox_id = sandbox_id
        self.masked_base_db = masked_base_db
        self.overlay_path = overlay_dir / f"{sandbox_id}.sqlite"
        self.interceptor = SideEffectInterceptor(sandbox_id)
        self.sql_log: list[dict[str, Any]] = []
        self.created_at = time.perf_counter()

        overlay_dir.mkdir(parents=True, exist_ok=True)
        if self.overlay_path.exists():
            self.overlay_path.unlink()

        self.conn = sqlite3.connect(str(self.overlay_path))
        self.conn.execute("PRAGMA journal_mode=DELETE;")
        self.conn.execute("PRAGMA synchronous=OFF;")
        self.conn.execute(f"ATTACH DATABASE 'file:{self.masked_base_db}?mode=ro' AS base;")

        # Lightweight CoW delta tables (store only rows written by this sandbox!)
        self.conn.executescript("""
        CREATE TABLE delta_inventory (
            sku_id INTEGER PRIMARY KEY,
            product_name TEXT, category TEXT, warehouse TEXT,
            on_hand_qty INTEGER, reserved_qty INTEGER,
            unit_cost REAL, unit_price REAL, reorder_point INTEGER
        );
        CREATE TABLE delta_orders (
            order_id INTEGER PRIMARY KEY,
            customer_id INTEGER, sku_id INTEGER, qty INTEGER,
            unit_price REAL, total_amount REAL, status TEXT, created_at TEXT
        );
        CREATE TABLE delta_invoices (
            invoice_id INTEGER PRIMARY KEY,
            order_id INTEGER, customer_id INTEGER,
            amount_due REAL, amount_paid REAL, refunded_amount REAL,
            status TEXT, issued_at TEXT
        );
        CREATE TABLE delta_ledger_entries (
            entry_id INTEGER PRIMARY KEY,
            tx_group_id TEXT, account_code TEXT,
            debit REAL, credit REAL, order_id INTEGER,
            memo TEXT, posted_at TEXT
        );

        CREATE TEMP VIEW v_customers AS SELECT * FROM base.customers;
        CREATE TEMP VIEW v_inventory AS
            SELECT * FROM delta_inventory
            UNION ALL
            SELECT * FROM base.inventory WHERE sku_id NOT IN (SELECT sku_id FROM delta_inventory);
        CREATE TEMP VIEW v_orders AS
            SELECT * FROM delta_orders
            UNION ALL
            SELECT * FROM base.orders WHERE order_id NOT IN (SELECT order_id FROM delta_orders);
        CREATE TEMP VIEW v_invoices AS
            SELECT * FROM delta_invoices
            UNION ALL
            SELECT * FROM base.invoices WHERE invoice_id NOT IN (SELECT invoice_id FROM delta_invoices);
        CREATE TEMP VIEW v_ledger_entries AS
            SELECT * FROM delta_ledger_entries
            UNION ALL
            SELECT * FROM base.ledger_entries WHERE entry_id NOT IN (SELECT entry_id FROM delta_ledger_entries);
        """)
        self.conn.commit()
        self.provision_ms = (time.perf_counter() - self.created_at) * 1000.0

    def disk_bytes(self) -> int:
        return self.overlay_path.stat().st_size if self.overlay_path.exists() else 0

    def count_raw_pii_exposed(self) -> int:
        """Scan customer sample in sandbox to verify 0 raw PII fields leak through."""
        rows = self.conn.execute("SELECT full_name, email, phone, tax_id, billing_address FROM v_customers LIMIT 500").fetchall()
        leaks = 0
        for fn, em, ph, tx, ad in rows:
            if not fn.startswith("CUST_"):
                leaks += 1
            if not em.endswith("@sandbox.vespera.invalid"):
                leaks += 1
            if not ph.startswith("555-0100-"):
                leaks += 1
            if not tx.startswith("TAX-MASK-"):
                leaks += 1
            if not ad.startswith("Masked Address"):
                leaks += 1
        return leaks

    # ---- CoW mutation helpers (writes go strictly to delta_* tables) ----
    def get_inventory(self, sku_id: int) -> tuple:
        return self.conn.execute("SELECT * FROM v_inventory WHERE sku_id=?", (sku_id,)).fetchone()

    def update_inventory_qty(self, sku_id: int, delta_on_hand: int, delta_reserved: int = 0) -> int:
        row = self.get_inventory(sku_id)
        new_on_hand = row[4] + delta_on_hand
        new_reserved = row[5] + delta_reserved
        self.conn.execute(
            "INSERT OR REPLACE INTO delta_inventory VALUES (?,?,?,?,?,?,?,?,?)",
            (row[0], row[1], row[2], row[3], new_on_hand, new_reserved, row[6], row[7], row[8]),
        )
        self.sql_log.append({
            "table": "inventory",
            "op": "UPDATE",
            "pk": sku_id,
            "sql": f"UPDATE inventory SET on_hand_qty = {new_on_hand}, reserved_qty = {new_reserved} WHERE sku_id = {sku_id};",
        })
        return new_on_hand

    def create_order(self, order_id: int, customer_id: int, sku_id: int, qty: int, unit_price: float, status: str = "FULFILLED") -> float:
        total = round(qty * unit_price, 2)
        ts = "2026-12-23T15:00:00Z"
        self.conn.execute(
            "INSERT OR REPLACE INTO delta_orders VALUES (?,?,?,?,?,?,?,?)",
            (order_id, customer_id, sku_id, qty, unit_price, total, status, ts),
        )
        self.sql_log.append({
            "table": "orders",
            "op": "INSERT",
            "pk": order_id,
            "sql": f"INSERT INTO orders VALUES ({order_id}, {customer_id}, {sku_id}, {qty}, {unit_price}, {total}, '{status}', '{ts}');",
        })
        return total

    def upsert_invoice(self, invoice_id: int, order_id: int, customer_id: int, amount_due: float, amount_paid: float, refunded_amount: float, status: str):
        ts = "2026-12-23T15:00:00Z"
        self.conn.execute(
            "INSERT OR REPLACE INTO delta_invoices VALUES (?,?,?,?,?,?,?,?)",
            (invoice_id, order_id, customer_id, amount_due, amount_paid, refunded_amount, status, ts),
        )
        self.sql_log.append({
            "table": "invoices",
            "op": "UPSERT",
            "pk": invoice_id,
            "sql": f"UPDATE invoices SET amount_paid={amount_paid}, refunded_amount={refunded_amount}, status='{status}' WHERE invoice_id={invoice_id};",
        })

    def get_invoice(self, invoice_id: int) -> tuple:
        return self.conn.execute("SELECT * FROM v_invoices WHERE invoice_id=?", (invoice_id,)).fetchone()

    def post_ledger(self, entry_id: int, tx_group_id: str, account_code: str, debit: float, credit: float, order_id: int, memo: str):
        ts = "2026-12-23T15:00:00Z"
        self.conn.execute(
            "INSERT OR REPLACE INTO delta_ledger_entries VALUES (?,?,?,?,?,?,?,?)",
            (entry_id, tx_group_id, account_code, debit, credit, order_id, memo, ts),
        )
        self.sql_log.append({
            "table": "ledger_entries",
            "op": "INSERT",
            "pk": entry_id,
            "sql": f"INSERT INTO ledger_entries VALUES ({entry_id}, '{tx_group_id}', '{account_code}', {debit}, {credit}, {order_id}, '{memo}', '{ts}');",
        })

    def commit(self):
        self.conn.commit()

    def run_invariant_gate(self, use_duckdb: bool = True) -> dict[str, Any]:
        """Run the 5-check Business Invariant Gate (SQLite overlay + optional DuckDB analytical cross-check)."""
        t0 = time.perf_counter()
        self.conn.commit()

        # Check 1: Double-entry ledger balance (delta + per-tx_group check)
        unbalanced_groups = self.conn.execute("""
            SELECT tx_group_id, ROUND(SUM(debit) - SUM(credit), 4) AS diff
            FROM delta_ledger_entries
            GROUP BY tx_group_id
            HAVING ABS(SUM(debit) - SUM(credit)) > 0.005
        """).fetchall()
        delta_imbalance = self.conn.execute(
            "SELECT COALESCE(ROUND(SUM(debit) - SUM(credit), 4), 0.0) FROM delta_ledger_entries"
        ).fetchone()[0]
        check_ledger = (len(unbalanced_groups) == 0) and (abs(delta_imbalance) <= 0.005)

        # Check 2: Non-negative inventory
        neg_inv = self.conn.execute(
            "SELECT sku_id, on_hand_qty, reserved_qty FROM delta_inventory WHERE on_hand_qty < 0 OR reserved_qty < 0"
        ).fetchall()
        check_inventory = len(neg_inv) == 0

        # Check 3: No over-refunds (refunded_amount <= amount_paid)
        over_ref = self.conn.execute(
            "SELECT invoice_id, amount_paid, refunded_amount FROM delta_invoices WHERE refunded_amount > amount_paid + 0.005 OR refunded_amount < 0"
        ).fetchall()
        check_refunds = len(over_ref) == 0

        # Check 4: No orphaned ledger or invoice order references
        orphaned_ledger = self.conn.execute("""
            SELECT d.entry_id, d.order_id FROM delta_ledger_entries d
            WHERE d.order_id NOT IN (SELECT order_id FROM delta_orders)
              AND d.order_id NOT IN (SELECT order_id FROM base.orders)
        """).fetchall()
        orphaned_inv = self.conn.execute("""
            SELECT d.invoice_id, d.order_id FROM delta_invoices d
            WHERE d.order_id NOT IN (SELECT order_id FROM delta_orders)
              AND d.order_id NOT IN (SELECT order_id FROM base.orders)
        """).fetchall()
        check_orphans = (len(orphaned_ledger) == 0) and (len(orphaned_inv) == 0)

        # Check 5: Side-effect interceptor policy compliance
        se_violations = self.interceptor.violations()
        check_side_effects = len(se_violations) == 0

        # Optional DuckDB analytical verification on the overlay delta DB
        duckdb_verified = False
        if use_duckdb:
            dcon = duckdb.connect(":memory:")
            dcon.execute(f"ATTACH '{self.overlay_path}' AS sb (TYPE SQLITE, READ_ONLY);")
            d_imb = dcon.execute("SELECT COALESCE(SUM(debit) - SUM(credit), 0.0) FROM sb.delta_ledger_entries").fetchone()[0]
            d_neg = dcon.execute("SELECT COUNT(*) FROM sb.delta_inventory WHERE on_hand_qty < 0").fetchone()[0]
            dcon.close()
            duckdb_verified = ((abs(float(d_imb)) <= 0.005) and (int(d_neg) == 0)) == (check_ledger and check_inventory)

        passed = all([check_ledger, check_inventory, check_refunds, check_orphans, check_side_effects])
        failed_checks = []
        if not check_ledger:
            failed_checks.append(f"LEDGER_IMBALANCE (delta={delta_imbalance}, groups={len(unbalanced_groups)})")
        if not check_inventory:
            failed_checks.append(f"NEGATIVE_INVENTORY ({neg_inv})")
        if not check_refunds:
            failed_checks.append(f"OVER_REFUND ({over_ref})")
        if not check_orphans:
            failed_checks.append(f"ORPHANED_REF (ledger={len(orphaned_ledger)}, inv={len(orphaned_inv)})")
        if not check_side_effects:
            failed_checks.append(f"SIDE_EFFECT_VIOLATION ({[v['policy_status'] for v in se_violations]})")

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "sandbox_id": self.sandbox_id,
            "passed": passed,
            "checks": {
                "ledger_balanced": check_ledger,
                "non_negative_inventory": check_inventory,
                "no_over_refunds": check_refunds,
                "no_orphaned_refs": check_orphans,
                "clean_side_effects": check_side_effects,
            },
            "failed_checks": failed_checks,
            "duckdb_verified": duckdb_verified,
            "gate_latency_ms": round(elapsed_ms, 3),
        }

    def export_promotion_plan(self, gate_report: dict[str, Any]) -> dict[str, Any]:
        """Export a deterministic Promotion Plan for approved sandboxes."""
        plan_body = {
            "sandbox_id": self.sandbox_id,
            "decision": "APPROVE_FOR_PROMOTION" if gate_report["passed"] else "REJECT_AND_DESTROY",
            "sql_diff_statements": [s["sql"] for s in self.sql_log],
            "sql_diff_count": len(self.sql_log),
            "intercepted_side_effects": self.interceptor.manifest(),
            "invariant_report": gate_report,
        }
        digest = hashlib.sha256(json.dumps(plan_body, sort_keys=True).encode("utf-8")).hexdigest()
        plan_body["plan_sha256"] = digest
        return plan_body

    def teardown(self) -> float:
        """Close and destroy ephemeral sandbox overlay cleanly."""
        t0 = time.perf_counter()
        self.conn.close()
        if self.overlay_path.exists():
            self.overlay_path.unlink()
        return (time.perf_counter() - t0) * 1000.0
