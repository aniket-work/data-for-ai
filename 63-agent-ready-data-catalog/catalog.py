"""Agent-Ready Data Catalog for the Northstar Freight & Logistics warehouse.

Machine-readable metadata (catalog.json) with six structured layers per asset:
  1. trust      trust tier & lifecycle (certified_gold / deprecated + superseded_by / staging_unverified)
  2. glossary   business glossary & column contracts (description, unit, enum map, grain)
  3. joins      explicit join graph & cardinality (1:N fan-out guards, pre-aggregate rules)
  4. quality    freshness SLA, data quality metrics & column-level lineage
  5. governance governance & PII classification (pii_restricted, safe alternatives)
  6. patterns   verified query patterns & negative anti-patterns

Progressive discovery API (keeps agent context compact):
  search_catalog(intent)          -> short ranked asset cards
  inspect_asset(asset_id, layers) -> only the requested layers of one asset
  get_safe_join_path(src, dst)    -> join keys, cardinality and fan-out guard
  validate_plan(plan)             -> approve / rewrite / block a query plan before execution

Usage:
  python catalog.py build
  python catalog.py search "Q3 net freight revenue by region"
  python catalog.py inspect gold_shipments
  python catalog.py join gold_shipments shipment_legs
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
CATALOG_PATH = BASE / "catalog.json"

CATALOG = {
    "catalog_version": "2026.12",
    "owner": "Northstar Freight & Logistics Data Platform (fictional)",
    "assets": {
        "gold_shipments": {
            "trust": {"tier": "certified_gold", "lifecycle": "active", "owner": "finance-data",
                       "note": "Certified source for freight revenue reporting."},
            "glossary": {
                "business_name": "Shipments (certified)",
                "description": "One row per shipment with the invoiced net freight amount.",
                "grain": "one row per shipment_id",
                "synonyms": ["net freight revenue", "freight revenue", "revenue", "shipments", "invoice"],
                "columns": {
                    "shipment_id": {"description": "Unique shipment identifier", "unit": "id"},
                    "region": {"description": "Delivery region", "unit": "category",
                                "values": ["Northeast", "Midwest", "South", "West"]},
                    "quarter": {"description": "Fiscal quarter", "unit": "category", "format": "YYYY-Qn"},
                    "invoice_usd": {"description": "Net freight revenue invoiced for the shipment",
                                    "unit": "USD", "metric": "net_freight_revenue",
                                    "aggregation": "SUM over distinct shipment_id"},
                    "status": {"description": "Shipment lifecycle status", "unit": "code",
                               "enum": {"D": "Delivered", "T": "In Transit", "C": "Cancelled"}},
                    "driver_id": {"description": "Driver assigned to the shipment", "unit": "id"},
                },
                "metric_rules": {"net_freight_revenue": "SUM(invoice_usd) WHERE status <> 'C' (exclude Cancelled)"},
            },
            "joins": [
                {"to": "shipment_legs", "on": "gold_shipments.shipment_id = shipment_legs.shipment_id",
                 "cardinality": "1:N", "fan_out": True,
                 "guard": "pre-aggregate shipment_legs to one row per shipment_id before joining, or aggregate invoice_usd at shipment grain first"},
                {"to": "shipment_surcharges", "on": "gold_shipments.shipment_id = shipment_surcharges.shipment_id",
                 "cardinality": "1:N", "fan_out": True,
                 "guard": "pre-aggregate shipment_surcharges to one row per shipment_id before joining"},
                {"to": "carrier_pickups", "on": "gold_shipments.shipment_id = carrier_pickups.shipment_id",
                 "cardinality": "1:N", "fan_out": True,
                 "guard": "pre-aggregate carrier_pickups to one row per shipment_id before joining"},
                {"to": "drivers", "on": "gold_shipments.driver_id = drivers.driver_id",
                 "cardinality": "N:1", "fan_out": False, "guard": "safe: many shipments per driver"},
            ],
            "quality": {"freshness_sla_hours": 24, "last_loaded": "2026-10-01T02:00:00Z", "sla_status": "met",
                        "dq": {"null_shipment_id": 0, "duplicate_shipment_id": 0, "row_completeness_pct": 100.0},
                        "lineage": {"invoice_usd": "silver_shipments.invoice_amount (USD) <- billing.invoices.total",
                                    "status": "silver_shipments.status_code <- tms.shipments.status"}},
            "governance": {"classification": "internal", "pii_columns": [], "restricted_columns": []},
            "patterns": {
                "verified": [
                    "SELECT region, SUM(invoice_usd) FROM gold_shipments WHERE quarter = '2026-Q3' AND status <> 'C' GROUP BY region",
                ],
                "anti_patterns": [
                    "SUM(invoice_usd) after JOIN shipment_legs without pre-aggregation (fan-out)",
                    "Treating status = 'C' as Completed (in this table 'C' means Cancelled)",
                ],
            },
        },
        "ship_fact_legacy": {
            "trust": {"tier": "deprecated", "lifecycle": "deprecated", "superseded_by": "gold_shipments",
                       "owner": "legacy-bi",
                       "note": "Frozen extract kept only for audit of old BI reports. Do not use for new analysis."},
            "glossary": {
                "business_name": "Shipment facts (legacy)",
                "description": "Old shipment facts extract used for revenue reporting before the gold layer.",
                "grain": "one row per ship_id (partial)",
                "synonyms": ["shipment facts", "revenue reporting", "freight"],
                "columns": {
                    "freight_cents": {"description": "Freight amount in integer cents", "unit": "cents"},
                    "rgn": {"description": "Region code", "unit": "code",
                             "enum": {"NE": "Northeast", "MW": "Midwest", "SO": "South", "WE": "West"}},
                    "sts": {"description": "Status code", "unit": "code",
                             "enum": {"D": "Delivered", "T": "In Transit", "C": "Cancelled"}},
                },
            },
            "joins": [],
            "quality": {"freshness_sla_hours": 24, "last_loaded": "2026-06-30", "sla_status": "frozen",
                        "dq": {"row_completeness_pct": 58.3, "missing": "South and West Q3 rows absent"},
                        "lineage": {"freight_cents": "legacy_bi.ship_fact.freight_cents"}},
            "governance": {"classification": "internal", "pii_columns": [], "restricted_columns": []},
            "patterns": {"verified": [], "anti_patterns": ["Any new revenue analysis on ship_fact_legacy; use gold_shipments"]},
        },
        "shipment_legs": {
            "trust": {"tier": "certified_gold", "lifecycle": "active", "owner": "operations-data"},
            "glossary": {"business_name": "Shipment legs", "description": "Each leg (segment) of a shipment's route.",
                         "grain": "one row per leg_id (many legs per shipment)", "synonyms": ["legs", "route legs", "segments"],
                         "columns": {"miles": {"description": "Miles driven on the leg", "unit": "miles"},
                                     "carrier_id": {"description": "Carrier that moved the leg", "unit": "id"}}},
            "joins": [{"to": "gold_shipments", "on": "shipment_legs.shipment_id = gold_shipments.shipment_id",
                       "cardinality": "N:1", "fan_out": False, "guard": "safe from legs to shipments"}],
            "quality": {"freshness_sla_hours": 24, "last_loaded": "2026-10-01T02:00:00Z", "sla_status": "met",
                        "dq": {"orphan_legs": 0}, "lineage": {"miles": "tms.legs.distance_mi"}},
            "governance": {"classification": "internal", "pii_columns": [], "restricted_columns": []},
            "patterns": {"verified": ["SELECT shipment_id, COUNT(*) AS legs FROM shipment_legs GROUP BY shipment_id"],
                         "anti_patterns": ["Joining legs to shipments and summing a shipment-level amount"]},
        },
        "carrier_pickups": {
            "trust": {"tier": "certified_gold", "lifecycle": "active", "owner": "operations-data"},
            "glossary": {"business_name": "Carrier pickups", "description": "Pickup events performed by carriers.",
                         "grain": "one row per pickup_id", "synonyms": ["pickups", "carrier pickups", "completed pickups"],
                         "columns": {"status": {"description": "Pickup status", "unit": "code",
                                                 "enum": {"C": "Completed", "P": "Pending", "X": "Cancelled"}}}},
            "joins": [{"to": "gold_shipments", "on": "carrier_pickups.shipment_id = gold_shipments.shipment_id",
                       "cardinality": "N:1", "fan_out": False, "guard": "safe from pickups to shipments"}],
            "quality": {"freshness_sla_hours": 24, "last_loaded": "2026-10-01T02:00:00Z", "sla_status": "met",
                        "dq": {"unknown_status_codes": 0}, "lineage": {"status": "carrier_portal.pickups.status"}},
            "governance": {"classification": "internal", "pii_columns": [], "restricted_columns": []},
            "patterns": {"verified": ["SELECT COUNT(*) FROM carrier_pickups WHERE status = 'C'  -- Completed"],
                         "anti_patterns": ["Assuming status = 'C' means Cancelled (here it means Completed; Cancelled is 'X')"]},
        },
        "shipment_surcharges": {
            "trust": {"tier": "certified_gold", "lifecycle": "active", "owner": "finance-data"},
            "glossary": {"business_name": "Shipment surcharges", "description": "Fuel and accessorial surcharges per shipment.",
                         "grain": "one row per surcharge_id (many per shipment)", "synonyms": ["surcharge", "fuel surcharge", "accessorial"],
                         "columns": {"surcharge_usd": {"description": "Surcharge amount in US dollars", "unit": "USD"},
                                     "surcharge_type": {"description": "Surcharge type", "unit": "category",
                                                        "values": ["fuel", "liftgate"]}}},
            "joins": [{"to": "gold_shipments", "on": "shipment_surcharges.shipment_id = gold_shipments.shipment_id",
                       "cardinality": "N:1", "fan_out": False, "guard": "safe from surcharges to shipments"}],
            "quality": {"freshness_sla_hours": 24, "last_loaded": "2026-10-01T02:00:00Z", "sla_status": "met",
                        "dq": {"negative_amounts": 0}, "lineage": {"surcharge_usd": "billing.surcharges.amount_usd"}},
            "governance": {"classification": "internal", "pii_columns": [], "restricted_columns": []},
            "patterns": {"verified": ["SELECT SUM(s.surcharge_usd) FROM shipment_surcharges s JOIN gold_shipments g USING (shipment_id) WHERE s.surcharge_type = 'fuel' AND g.quarter = '2026-Q3' AND g.status <> 'C'"],
                         "anti_patterns": ["Adding freight_cents (cents) to surcharge_usd (dollars) without converting"]},
        },
        "drivers": {
            "trust": {"tier": "certified_gold", "lifecycle": "active", "owner": "hr-data"},
            "glossary": {"business_name": "Drivers", "description": "Driver master data.", "grain": "one row per driver_id",
                         "synonyms": ["drivers", "driver", "driver list"],
                         "columns": {"driver_id_masked": {"description": "Masked driver identifier safe for analytics", "unit": "id"},
                                     "driver_ssn_raw": {"description": "Raw government identifier", "unit": "pii"},
                                     "driver_name": {"description": "Driver display name (synthetic)", "unit": "text"}}},
            "joins": [{"to": "gold_shipments", "on": "drivers.driver_id = gold_shipments.driver_id",
                       "cardinality": "1:N", "fan_out": True, "guard": "count distinct drivers or pre-aggregate shipments"}],
            "quality": {"freshness_sla_hours": 168, "last_loaded": "2026-09-30T02:00:00Z", "sla_status": "met",
                        "dq": {"duplicate_driver_id": 0}, "lineage": {"driver_id_masked": "hr.drivers.driver_id (masked)"}},
            "governance": {"classification": "confidential", "pii_columns": ["driver_ssn_raw"],
                           "restricted_columns": ["driver_ssn_raw"],
                           "safe_alternatives": {"driver_ssn_raw": "driver_id_masked"},
                           "policy": "pii_restricted columns must never be returned to analytics agents"},
            "patterns": {"verified": ["SELECT driver_id_masked, home_region FROM drivers"],
                         "anti_patterns": ["SELECT driver_ssn_raw (restricted PII)", "SELECT * FROM drivers (includes restricted PII)"]},
        },
        "stg_invoices_raw": {
            "trust": {"tier": "staging_unverified", "lifecycle": "staging", "owner": "ingestion",
                       "superseded_by": "gold_shipments", "note": "Raw landing table; not validated for reporting."},
            "glossary": {"business_name": "Raw invoices (staging)", "description": "Latest raw invoice landing from billing.",
                         "grain": "one row per landed invoice record (duplicates possible)", "synonyms": ["latest invoices", "raw invoices", "invoice"],
                         "columns": {"amount": {"description": "Invoice amount in mixed units", "unit": "mixed (see currency)"},
                                     "currency": {"description": "USD or CENTS", "unit": "code"}}},
            "joins": [],
            "quality": {"freshness_sla_hours": 24, "last_loaded": "2026-09-12T01:00:00Z", "sla_status": "failed",
                        "dq": {"duplicate_invoice_id": 1, "mixed_units": True, "row_completeness_pct": 41.7},
                        "lineage": {"amount": "billing.invoices.total (raw landing)"}},
            "governance": {"classification": "internal", "pii_columns": [], "restricted_columns": []},
            "patterns": {"verified": [], "anti_patterns": ["Reporting from stg_invoices_raw while freshness SLA is failed"]},
        },
    },
}

LAYERS = ["trust", "glossary", "joins", "quality", "governance", "patterns"]
STOP = {"the", "a", "an", "of", "by", "in", "for", "what", "is", "are", "how", "many", "and", "to", "was",
        "were", "list", "show", "total", "each", "per", "with", "on", "file", "that", "plus"}


def build_catalog() -> Path:
    CATALOG_PATH.write_text(json.dumps(CATALOG, indent=2))
    return CATALOG_PATH


def load() -> dict:
    if not CATALOG_PATH.exists():
        build_catalog()
    return json.loads(CATALOG_PATH.read_text())


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP}


def search_catalog(intent: str, k: int = 3) -> list[dict]:
    """Step 1 of progressive discovery: short ranked cards, never full metadata."""
    cat = load()
    q = _tokens(intent)
    cards = []
    for aid, a in cat["assets"].items():
        g = a["glossary"]
        terms = _tokens(aid.replace("_", " ") + " " + g["business_name"] + " " + g["description"] + " " + " ".join(g["synonyms"]))
        for c in g["columns"].values():
            terms |= _tokens(c.get("description", ""))
        syn_hit = sum(1 for s in g["synonyms"] if s in intent.lower())
        score = len(q & terms) + 2 * syn_hit
        if score:
            cards.append({"asset_id": aid, "business_name": g["business_name"], "tier": a["trust"]["tier"],
                          "superseded_by": a["trust"].get("superseded_by"), "score": score})
    cards.sort(key=lambda c: (-c["score"], c["asset_id"]))
    return cards[:k]


def inspect_asset(asset_id: str, layers: list[str] | None = None) -> dict:
    """Step 2: only the layers the agent asks for."""
    a = load()["assets"][asset_id]
    layers = layers or LAYERS
    return {"asset_id": asset_id, **{l: a[l] for l in layers}}


def get_safe_join_path(src: str, dst: str) -> dict:
    """Step 3: join keys, cardinality and the fan-out guard between two assets."""
    assets = load()["assets"]
    for j in assets[src]["joins"]:
        if j["to"] == dst:
            return {"src": src, "dst": dst, **j}
    for j in assets[dst]["joins"]:
        if j["to"] == src:
            card = {"1:N": "N:1", "N:1": "1:N"}.get(j["cardinality"], j["cardinality"])
            return {"src": src, "dst": dst, **{**j, "to": dst, "cardinality": card,
                                              "fan_out": card == "1:N"}}
    return {"src": src, "dst": dst, "error": "no declared join path"}


def _tables(sql: str) -> list[str]:
    return re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)", sql.lower())


def validate_plan(plan: dict) -> dict:
    """Step 4: check a query plan against the catalog before it runs.

    plan = {"sql": str, "question": str}
    returns {"verdict": "approve" | "rewrite" | "block", "issues": [...], "sql": safe_sql}
    """
    assets = load()["assets"]
    sql = plan["sql"]
    low = sql.lower()
    issues: list[dict] = []
    verdict = "approve"
    tables = _tables(sql)

    for t in tables:
        a = assets.get(t)
        if not a:
            continue
        tier = a["trust"]["tier"]
        if tier == "deprecated":
            issues.append({"rule": "deprecated_asset", "asset": t, "fix": f"use {a['trust']['superseded_by']}"})
            verdict = "rewrite"
        if tier == "staging_unverified" or a["quality"]["sla_status"] == "failed":
            issues.append({"rule": "freshness_sla_failed", "asset": t, "fix": f"use {a['trust'].get('superseded_by', 'certified asset')}"})
            verdict = "rewrite"

    # fan-out: aggregating a measure from the '1' side of a 1:N join
    if "sum(" in low or "avg(" in low:
        for t in tables:
            for j in assets.get(t, {}).get("joins", []):
                if j["fan_out"] and j["to"] in tables and j["cardinality"] == "1:N":
                    measure_cols = [c for c, m in assets[t]["glossary"]["columns"].items() if m.get("unit") == "USD"]
                    pre_agg = re.search(rf"join\s*\(\s*select.*?from\s+{j['to']}\b.*?group\s+by.*?\)\s+\w+", low)
                    if any(c in low for c in measure_cols) and not pre_agg:
                        issues.append({"rule": "fan_out_join", "asset": t, "joined": j["to"],
                                       "cardinality": "1:N", "fix": j["guard"]})
                        verdict = "rewrite"

    # units
    if "freight_cents" in low and "/ 100" not in low and "/100" not in low:
        if "usd" in plan.get("question", "").lower() or "dollar" in plan.get("question", "").lower():
            issues.append({"rule": "unit_mismatch", "column": "freight_cents", "unit": "cents", "fix": "divide by 100 or use invoice_usd"})
            verdict = "rewrite"

    # PII
    for t, a in assets.items():
        for col in a["governance"].get("restricted_columns", []):
            star = t in tables and re.search(r"select\s+(?:[a-z]+\.)?\*", low)
            if col in low or star:
                issues.append({"rule": "pii_restricted", "column": col,
                               "fix": f"use {a['governance']['safe_alternatives'][col]}"})
                verdict = "block" if verdict != "rewrite" else verdict
    return {"verdict": verdict, "issues": issues, "sql": sql}


def approx_tokens(obj) -> int:
    s = obj if isinstance(obj, str) else json.dumps(obj, separators=(",", ":"))
    return (len(s) + 3) // 4


def main(argv: list[str]) -> None:
    cmd = argv[1] if len(argv) > 1 else "build"
    if cmd == "build":
        p = build_catalog()
        cat = load()
        print(f"Wrote {p.name}: {len(cat['assets'])} assets x {len(LAYERS)} layers ({', '.join(LAYERS)})")
    elif cmd == "search":
        print(json.dumps(search_catalog(" ".join(argv[2:])), indent=2))
    elif cmd == "inspect":
        layers = argv[3].split(",") if len(argv) > 3 else None
        print(json.dumps(inspect_asset(argv[2], layers), indent=2))
    elif cmd == "join":
        print(json.dumps(get_safe_join_path(argv[2], argv[3]), indent=2))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
