"""Deterministic paginated REST API generator for Sunstone Roastery.

Produces realistic deeply nested coffee-roastery orders with:
- line_items (nested array of dicts) -> lot_tags (nested array of strings)
- shipment_events (nested array of dicts)
- Optional injected schema-drift events:
  1. new_nested_field: adds loyalty_tier + shipping_address.delivery_instructions
  2. new_child_array: adds promo_discounts (list of dicts)
  3. breaking_type_change: switches order_total_usd from float to string ("48.50 USD")
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterator, List

ROASTS = [
    ("SR-ETH-01", "Yirgacheffe Washed", 19.50, ["single-origin", "washed", "floral"]),
    ("SR-COL-02", "Huila Pink Bourbon", 22.00, ["single-origin", "honey", "citrus"]),
    ("SR-GUA-03", "Antigua Espresso Blend", 17.25, ["blend", "espresso", "chocolate"]),
    ("SR-KEN-04", "Nyeri AA Peaberry", 24.00, ["single-origin", "peaberry", "berry"]),
    ("SR-SUM-05", "Gayo Mountain Dark", 18.00, ["dark-roast", "wet-hulled", "earthy"]),
]
GRINDS = ["whole_bean", "pour_over", "espresso", "french_press"]
CITIES = [
    ("Portland", "OR", "97205"),
    ("Seattle", "WA", "98101"),
    ("Austin", "TX", "78701"),
    ("Denver", "CO", "80202"),
    ("Chicago", "IL", "60607"),
    ("Boston", "MA", "02116"),
]
CARRIERS = ["NorthStar Parcel", "Cascadia Express", "Metro Freight"]
STAGES = ["label_created", "picked_up", "in_transit", "delivered"]
LOYALTY_TIERS = ["bronze", "silver", "gold", "roaster_club"]


def generate_order(
    idx: int,
    base_ts: datetime,
    *,
    drift_new_field: bool = False,
    drift_new_array: bool = False,
    drift_breaking_type: bool = False,
) -> Dict[str, Any]:
    """Generate one deterministic deeply nested order record."""
    order_ts = base_ts + timedelta(minutes=idx * 3)
    city, region, postal = CITIES[idx % len(CITIES)]
    n_items = 1 + (idx % 3)
    line_items: List[Dict[str, Any]] = []
    total = 0.0
    for j in range(n_items):
        sku, roast_name, price, tags = ROASTS[(idx + j) % len(ROASTS)]
        qty = 1 + ((idx + j) % 2)
        total += price * qty
        line_items.append(
            {
                "sku": sku,
                "roast_name": roast_name,
                "grind": GRINDS[(idx + j) % len(GRINDS)],
                "qty": qty,
                "unit_price_usd": price,
                "lot_tags": tags[: 2 + (j % 2)],
            }
        )

    n_events = 2 + (idx % 3)
    shipment_events = [
        {
            "event_id": f"EVT-{idx:06d}-{k}",
            "carrier": CARRIERS[idx % len(CARRIERS)],
            "stage": STAGES[k % len(STAGES)],
            "event_ts": (order_ts + timedelta(hours=k * 6)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "hub_code": f"{region}-HUB-{(idx % 4) + 1}",
        }
        for k in range(n_events)
    ]

    shipping_address: Dict[str, Any] = {
        "city": city,
        "region": region,
        "postal_code": postal,
    }
    if drift_new_field:
        shipping_address["delivery_instructions"] = (
            "Leave at shaded porch" if idx % 2 == 0 else "Ring bell on arrival"
        )

    order_total: Any = round(total, 2)
    if drift_breaking_type:
        order_total = f"{total:.2f} USD"

    record: Dict[str, Any] = {
        "order_id": f"ORD-{idx:06d}",
        "customer_id": f"CUST-{(idx % 400) + 1:04d}",
        "customer_email": f"buyer{(idx % 400) + 1}@example.com",
        "updated_at": order_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "order_total_usd": order_total,
        "currency": "USD",
        "status": "fulfilled" if idx % 5 != 0 else "in_transit",
        "shipping_address": shipping_address,
        "line_items": line_items,
        "shipment_events": shipment_events,
    }

    if drift_new_field:
        record["loyalty_tier"] = LOYALTY_TIERS[idx % len(LOYALTY_TIERS)]

    if drift_new_array:
        record["promo_discounts"] = [
            {
                "code": "ROAST10" if idx % 2 == 0 else "FREESHIP",
                "discount_usd": 4.50 if idx % 2 == 0 else 6.00,
                "campaign": "spring_drop_2026",
            }
        ]

    return record


def iter_order_pages(
    start_idx: int,
    count: int,
    page_size: int = 500,
    *,
    base_ts: datetime | None = None,
    drift_new_field: bool = False,
    drift_new_array: bool = False,
    drift_breaking_type: bool = False,
) -> Iterator[List[Dict[str, Any]]]:
    """Yield paginated batches of nested order records."""
    origin = base_ts or datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    end_idx = start_idx + count
    for offset in range(start_idx, end_idx, page_size):
        batch_end = min(offset + page_size, end_idx)
        yield [
            generate_order(
                i,
                origin,
                drift_new_field=drift_new_field,
                drift_new_array=drift_new_array,
                drift_breaking_type=drift_breaking_type,
            )
            for i in range(offset, batch_end)
        ]
