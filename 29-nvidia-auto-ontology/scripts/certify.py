#!/usr/bin/env python3
"""Create and certify the two Copperkettle metrics over the Auto-Ontology REST interface.

Set AUTO_ONTOLOGY_URL and AUTO_ONTOLOGY_TOKEN in the environment. Run this after
semantic compilation has finished, or do the same steps in the Business Glossary UI.
"""
import os, sys, requests

BASE = os.environ.get("AUTO_ONTOLOGY_URL", "http://127.0.0.1:3000")
TOKEN = os.environ.get("AUTO_ONTOLOGY_TOKEN")
if not TOKEN:
    sys.exit("Set AUTO_ONTOLOGY_TOKEN in the environment (user menu, New token).")
H = {"x-api-key": TOKEN}

NET = (
    "SELECT SUM(o.subtotal - o.discount_amount - COALESCE(r.refund_amount, 0)) AS net_revenue "
    "FROM sales.orders o LEFT JOIN billing.refunds r ON r.order_id = o.order_id "
    "WHERE o.shipped_date IS NOT NULL"
)
ACTIVE = (
    "SELECT COUNT(DISTINCT s.customer_id) AS active_subscribers "
    "FROM billing.subscriptions s WHERE s.subscription_status = 'active'"
)
METRICS = [
    (
        "Order Details",
        "Net Revenue",
        "Net revenue is what we keep from shipped orders: item subtotal minus discounts minus refunds. "
        "It excludes tax and shipping, ignores cancelled and unshipped orders, and is dated by ship date, not order date.",
        NET,
    ),
    (
        "Subscription Details",
        "Active Subscribers",
        "An active subscriber has a subscription whose status is active. Paused and cancelled subscriptions do not count. "
        "Do not use customers.is_active: the old CRM set it at signup and never cleared it.",
        ACTIVE,
    ),
]

def main():
    terms = {t["name"]: t["id"] for t in requests.get(f"{BASE}/api/terms", headers=H).json()["terms"]}
    for term, name, desc, expr in METRICS:
        if term not in terms:
            sys.exit(f"Term not found: {term}. Wait until compilation finishes.")
        r = requests.post(
            f"{BASE}/api/sql-attributes",
            headers=H,
            json={"name": name, "description": desc, "expression": expr, "term_id": terms[term]},
        )
        print(name, r.status_code)
        r.raise_for_status()
        aid = r.json()["data"]["id"]
        p = requests.patch(f"{BASE}/api/sql-attributes/{aid}", headers=H, json={"certified": True})
        print("  certified", p.status_code)
        p.raise_for_status()

if __name__ == "__main__":
    main()
