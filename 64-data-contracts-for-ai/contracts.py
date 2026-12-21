"""Versioned data contract engine for Harborline Payments (fictional fintech, 100% synthetic data).

Four pillars, all enforced from one machine-readable JSON contract:
  1. Schema evolution          semantic versions (MAJOR.MINOR): additive optional fields with defaults are a MINOR bump
                               (v1.0 -> v1.1); renames, removals, type narrowing and unit changes need a MAJOR bump
                               (v2.0) plus a dual-write migration window.
  2. Backward compatibility    check_compatibility(old, new): CI gate that diffs two contract versions.
  3. Runtime validation        validate_batch(rows, contract): structure, types, units, enums, ranges, required fields.
  4. Data quality + quarantine check_quality(rows, contract): freshness SLA, null-rate thresholds, duplicate keys,
                               distribution shift and outlier bounds; bad rows go to the dead-letter table quarantine_rows.
"""
from __future__ import annotations
import copy
import json
import sqlite3
import statistics
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "harborline.db"
CONTRACT_DIR = BASE / "contracts"

# Fixed evaluation clock so every run is reproducible (the newest upstream batch lands at 14:55).
NOW = "2026-12-18T15:00:00"

TYPE_RANK = {"integer": 1, "number": 2}  # integer -> number is widening; number -> integer is narrowing


# --------------------------------------------------------------------------- contract versions
def _v10() -> dict:
    return {
        "contract": "harborline.checkout.transactions",
        "version": "1.0",
        "producer": "checkout-service",
        "consumers": ["fraud-ai", "support-ai"],
        "primary_key": "txn_id",
        "fields": {
            "txn_id":            {"type": "string",    "required": True},
            "event_ts":          {"type": "timestamp", "required": True},
            "customer_id":       {"type": "string",    "required": True},
            "merchant_id":       {"type": "string",    "required": True},
            "amount_usd":        {"type": "number",    "required": True, "unit": "USD", "minimum": 0.01, "maximum": 5000.0},
            "merchant_category": {"type": "string",    "required": True, "nullable": True,
                                  "enum": ["grocery", "fuel", "restaurant", "electronics", "travel", "pharmacy"]},
            "channel":           {"type": "string",    "required": True,
                                  "enum": ["card_present", "ecommerce", "mobile_wallet"]},
            "risk_score":        {"type": "number",    "required": True, "minimum": 0.0, "maximum": 1.0},
        },
        "quality": {
            "freshness_sla_minutes": 60,
            "null_rate_max": {"merchant_category": 0.05},
            "duplicate_primary_key": "quarantine_row",
            "distribution": {"amount_usd": {"baseline_median": None, "median_ratio_max": 3.0}},
        },
        "migration": None,
    }


def _v11() -> dict:
    c = _v10()
    c["version"] = "1.1"
    c["fields"]["loyalty_tier"] = {"type": "string", "required": False, "default": "standard",
                                   "enum": ["standard", "silver", "gold", "platinum"]}
    return c


def _v20() -> dict:
    c = _v11()
    c["version"] = "2.0"
    f = c["fields"].pop("amount_usd")
    c["fields"]["amount_cents"] = {"type": "integer", "required": True, "unit": "USD_cents",
                                   "minimum": 1, "maximum": 500000, "renamed_from": "amount_usd"}
    c["quality"]["distribution"] = {"amount_cents": {"baseline_median": 6250, "median_ratio_max": 3.0}}
    c["migration"] = {"strategy": "dual_write", "window_days": 30,
                      "note": "producer writes amount_usd and amount_cents for 30 days; consumers migrate, then amount_usd is retired"}
    return c


def build_contracts() -> dict:
    CONTRACT_DIR.mkdir(exist_ok=True)
    out = {}
    for v, fn in (("1.0", _v10), ("1.1", _v11), ("2.0", _v20)):
        c = fn()
        (CONTRACT_DIR / f"transactions_v{v}.json").write_text(json.dumps(c, indent=2) + "\n")
        out[v] = c
    # upstream proposals used by the CI gate
    rename_minor = _v10()            # silent rename shipped as a harmless looking minor bump
    f = rename_minor["fields"].pop("amount_usd")
    rename_minor["fields"]["amount_cents"] = {"type": "integer", "required": True, "unit": "USD_cents",
                                              "minimum": 1, "maximum": 500000, "renamed_from": "amount_usd"}
    rename_minor["version"] = "1.2"
    type_change = _v11()
    type_change["fields"]["risk_score"] = {"type": "string", "required": True,
                                           "enum": ["low", "medium", "high"]}
    type_change["version"] = "1.2"
    props = {"rename_as_minor": rename_minor, "risk_score_to_string": type_change, "additive_v1_1": _v11(),
             "breaking_v2_0_with_migration": _v20()}
    for k, c in props.items():
        (CONTRACT_DIR / f"proposal_{k}.json").write_text(json.dumps(c, indent=2) + "\n")
    out["proposals"] = props
    return out


def load_contract(version: str) -> dict:
    """Load a contract version; the distribution baseline is the median of the clean baseline batch."""
    c = json.loads((CONTRACT_DIR / f"transactions_v{version}.json").read_text())
    for col, d in c["quality"].get("distribution", {}).items():
        if d.get("baseline_median") is None:
            import sqlite3, statistics
            conn = sqlite3.connect(DB_PATH)
            vals = [r[0] for r in conn.execute(f"SELECT {col} FROM baseline_transactions")]
            conn.close()
            d["baseline_median"] = round(statistics.median(vals), 2)
    return c


def parse_version(v: str) -> tuple[int, int]:
    a, b = str(v).split(".")[:2]
    return int(a), int(b)


# --------------------------------------------------------------------------- pillar 2: compatibility gate
def check_compatibility(old: dict, new: dict) -> dict:
    """Diff two contract versions. Returns compatible flag, change list and the version bump the change requires."""
    changes = []
    of, nf = old["fields"], new["fields"]

    def add(kind, field, detail, breaking):
        changes.append({"kind": kind, "field": field, "detail": detail, "breaking": breaking})

    renamed_to = {spec.get("renamed_from"): name for name, spec in nf.items() if spec.get("renamed_from")}
    for name, spec in of.items():
        if name not in nf:
            if name in renamed_to:
                tgt = renamed_to[name]
                add("rename", name, f"{name} renamed to {tgt}", True)
                if spec.get("unit") != nf[tgt].get("unit"):
                    add("unit_change", tgt, f"unit {spec.get('unit')} -> {nf[tgt].get('unit')}", True)
            else:
                add("removed_field", name, f"{name} removed" + (" (required)" if spec.get("required") else " (optional)"), True)
            continue
        ns = nf[name]
        ot, nt = spec["type"], ns["type"]
        if ot != nt:
            if TYPE_RANK.get(ot, 0) and TYPE_RANK.get(nt, 0) and TYPE_RANK[nt] > TYPE_RANK[ot]:
                add("type_widening", name, f"type {ot} -> {nt}", False)
            elif TYPE_RANK.get(ot, 0) and TYPE_RANK.get(nt, 0):
                add("type_narrowing", name, f"type {ot} -> {nt}", True)
            else:
                add("type_change", name, f"type {ot} -> {nt}", True)
        if spec.get("unit") != ns.get("unit"):
            add("unit_change", name, f"unit {spec.get('unit')} -> {ns.get('unit')}", True)
        if spec.get("required") is False and ns.get("required") is True and "default" not in ns:
            add("optional_to_required", name, f"{name} became required without a default", True)
        if spec.get("nullable", False) and not ns.get("nullable", False):
            add("nullable_removed", name, f"{name} no longer nullable", True)
        if "enum" in spec:
            removed = [v for v in spec["enum"] if v not in ns.get("enum", [])]
            if removed:
                add("enum_values_removed", name, f"enum values removed: {', '.join(removed)}", True)
            added = [v for v in ns.get("enum", []) if v not in spec["enum"]]
            if added:
                add("enum_values_added", name, f"enum values added: {', '.join(added)}", False)
        if "minimum" in ns and ns["minimum"] > spec.get("minimum", float("-inf")):
            add("range_narrowed", name, f"minimum {spec.get('minimum')} -> {ns['minimum']}", True)
        if "maximum" in ns and ns["maximum"] < spec.get("maximum", float("inf")):
            add("range_narrowed", name, f"maximum {spec.get('maximum')} -> {ns['maximum']}", True)
    for name, ns in nf.items():
        if name in of or ns.get("renamed_from") in of:
            continue
        if ns.get("required") and "default" not in ns:
            add("new_required_field", name, f"new required field {name} without a default", True)
        elif "default" not in ns:
            add("new_field_without_default", name, f"new field {name} has no default for old producers", True)
        else:
            add("added_optional_field", name, f"optional {name} added with default {json.dumps(ns['default'])}", False)
    # quality promises may not be weakened silently
    oq, nq = old.get("quality", {}), new.get("quality", {})
    for col, lim in oq.get("null_rate_max", {}).items():
        if nq.get("null_rate_max", {}).get(col, lim) > lim:
            add("quality_weakened", col, f"null-rate limit {lim} -> {nq['null_rate_max'][col]}", True)

    breaking = [c for c in changes if c["breaking"]]
    om, on = parse_version(old["version"]), parse_version(new["version"])
    issues = []
    if breaking:
        required_bump = "MAJOR"
        if on[0] <= om[0]:
            issues.append(f"breaking change shipped as {new['version']}: requires MAJOR bump to {om[0] + 1}.0")
        mig = new.get("migration") or {}
        if mig.get("strategy") != "dual_write" or not mig.get("window_days"):
            issues.append("breaking change requires a dual-write migration window")
    else:
        required_bump = "MINOR" if changes else "NONE"
        if on < om:
            issues.append(f"version went backwards: {old['version']} -> {new['version']}")
    allowed = not issues
    return {"old": old["version"], "new": new["version"], "changes": changes, "breaking": bool(breaking),
            "required_bump": required_bump, "issues": issues, "allowed": allowed,
            "verdict": "ALLOW" if allowed else "BLOCK"}


# --------------------------------------------------------------------------- pillar 3: runtime validation
def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _valid_ts(v) -> bool:
    try:
        datetime.fromisoformat(str(v))
        return True
    except ValueError:
        return False


def validate_batch(rows: list[dict], contract: dict) -> dict:
    """Structural + row validation against the contract. Never mutates the input rows."""
    fields = contract["fields"]
    cols = set()
    for r in rows:
        cols.update(r.keys())
    structural = []
    renames = {s["renamed_from"]: n for n, s in fields.items() if s.get("renamed_from")}
    for name, spec in fields.items():
        if spec.get("required") and rows and name not in cols:
            hint = ""
            if name in renames and renames[name] in cols:
                hint = f" (renamed to {renames[name]}?)"
            elif name == "amount_usd" and "amount_cents" in cols:
                hint = " (renamed to amount_cents?)"
            structural.append({"rule": "missing_required_column", "field": name, "detail": f"required column {name} missing{hint}"})
    unknown = sorted(c for c in cols if c not in fields)
    row_issues: dict[int, list[dict]] = {}
    coerced = []
    for i, r in enumerate(rows):
        rr = dict(r)
        for name, spec in fields.items():
            if name not in rr:
                if "default" in spec:
                    rr[name] = spec["default"]          # additive evolution: old producers omit the new field
                elif spec.get("required") and not structural:
                    row_issues.setdefault(i, []).append({"rule": "missing_required_field", "field": name,
                                                         "detail": f"{name} missing"})
                continue
            v = rr[name]
            if v is None:
                if spec.get("required") and not spec.get("nullable"):
                    row_issues.setdefault(i, []).append({"rule": "null_required_field", "field": name, "detail": f"{name} is null"})
                continue
            t = spec["type"]
            ok = ((t == "string" and isinstance(v, str)) or (t == "number" and _is_number(v))
                  or (t == "integer" and isinstance(v, int) and not isinstance(v, bool))
                  or (t == "timestamp" and isinstance(v, str) and _valid_ts(v)))
            if not ok:
                row_issues.setdefault(i, []).append({"rule": "type_mismatch", "field": name,
                                                     "detail": f"{name} expected {t}, got {type(v).__name__} {json.dumps(v)}"})
                continue
            if "enum" in spec and v not in spec["enum"]:
                row_issues.setdefault(i, []).append({"rule": "enum_violation", "field": name,
                                                     "detail": f"{name}={json.dumps(v)} not in contract enum"})
            if _is_number(v):
                if "minimum" in spec and v < spec["minimum"]:
                    row_issues.setdefault(i, []).append({"rule": "range_violation", "field": name,
                                                         "detail": f"{name}={v} below minimum {spec['minimum']}"})
                if "maximum" in spec and v > spec["maximum"]:
                    row_issues.setdefault(i, []).append({"rule": "range_violation", "field": name,
                                                         "detail": f"{name}={v} above maximum {spec['maximum']} {spec.get('unit', '')}".rstrip()})
        coerced.append(rr)
    return {"structural": structural, "unknown_columns": unknown, "row_issues": row_issues, "rows": coerced,
            "columns": sorted(cols)}


# --------------------------------------------------------------------------- pillar 4: data quality
def check_quality(rows: list[dict], contract: dict, produced_at: str, now: str = NOW) -> dict:
    """Batch-level and row-level quality checks. Batch failures isolate the whole batch."""
    q = contract["quality"]
    pk = contract["primary_key"]
    batch, row_flags = [], {}
    age_min = (datetime.fromisoformat(now) - datetime.fromisoformat(produced_at)).total_seconds() / 60
    if age_min > q["freshness_sla_minutes"]:
        batch.append({"rule": "freshness_sla", "detail": f"batch is {age_min:.0f} min old, SLA is {q['freshness_sla_minutes']} min"})
    null_rates = {}
    for col, lim in q.get("null_rate_max", {}).items():
        rate = (sum(1 for r in rows if r.get(col) is None) / len(rows)) if rows else 0.0
        null_rates[col] = rate
        if rate > lim:
            batch.append({"rule": "null_rate_sla", "detail": f"{col} null rate {rate:.0%} exceeds {lim:.0%} SLA"})
    stats = {}
    for col, d in q.get("distribution", {}).items():
        vals = [r[col] for r in rows if _is_number(r.get(col))]
        if vals:
            med = statistics.median(vals)
            ratio = med / d["baseline_median"] if d["baseline_median"] else 1.0
            stats[col] = {"median": med, "baseline_median": d["baseline_median"], "ratio": ratio}
            if ratio > d["median_ratio_max"] or ratio < 1 / d["median_ratio_max"]:
                batch.append({"rule": "distribution_shift",
                              "detail": f"{col} median {med:,.2f} is {ratio:.1f}x the baseline {d['baseline_median']:,} (limit {d['median_ratio_max']}x)"})
    seen = {}
    for i, r in enumerate(rows):
        k = r.get(pk)
        if k in seen:
            row_flags.setdefault(i, []).append({"rule": "duplicate_primary_key", "detail": f"{pk}={k} already seen in this batch"})
        seen[k] = i
    for col, d in q.get("distribution", {}).items():   # per-row outliers vs baseline (catches a partial unit flip)
        for i, r in enumerate(rows):
            v = r.get(col)
            if _is_number(v) and v > 20 * d["baseline_median"] and v <= contract["fields"].get(col, {}).get("maximum", float("inf")):
                row_flags.setdefault(i, []).append({"rule": "outlier", "detail": f"{col}={v} is over 20x the baseline median"})
    return {"batch_issues": batch, "row_flags": row_flags, "age_minutes": age_min, "null_rates": null_rates, "stats": stats}


# --------------------------------------------------------------------------- quarantine (dead-letter table)
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS quarantine_rows (
    quarantine_id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident TEXT NOT NULL, pipeline TEXT NOT NULL, batch_id TEXT NOT NULL,
    txn_id TEXT, stage TEXT NOT NULL, rule TEXT NOT NULL, detail TEXT NOT NULL, row_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feature_store (
    pipeline TEXT NOT NULL, incident TEXT NOT NULL, txn_id TEXT, amount_usd REAL, merchant_category TEXT,
    channel TEXT, risk_score TEXT, loyalty_tier TEXT, fraud_flag INTEGER, support_reply TEXT
);
CREATE TABLE IF NOT EXISTS batch_log (
    pipeline TEXT NOT NULL, incident TEXT NOT NULL, batch_id TEXT, decision TEXT, detail TEXT
);
"""


def connect() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db(reset: bool = True) -> None:
    c = connect()
    if reset:
        c.executescript("DROP TABLE IF EXISTS quarantine_rows; DROP TABLE IF EXISTS feature_store; DROP TABLE IF EXISTS batch_log;")
    c.executescript(SCHEMA_SQL)
    c.commit()
    c.close()


def quarantine(conn, incident, pipeline, batch_id, rows_with_reasons) -> int:
    n = 0
    for row, stage, issues in rows_with_reasons:
        for iss in issues:
            conn.execute("INSERT INTO quarantine_rows (incident, pipeline, batch_id, txn_id, stage, rule, detail, row_json) VALUES (?,?,?,?,?,?,?,?)",
                         (incident, pipeline, batch_id, str(row.get("txn_id")), stage, iss["rule"], iss["detail"], json.dumps(row)))
            n += 1
    return n
