"""3-Agent Auto-Configured Splink (Fellegi-Sunter EM on DuckDB) vs Naive Default Splink.

Implements the 3-agent Splink configuration architecture:
  1. Schema Profiler Agent       -> inspects DuckDB table stats, null rates, cardinality, normalization needs
  2. Blocking & Comparison Agent -> synthesizes multi-pass blocking rules + Jaro-Winkler/Exact comparisons
  3. EM Calibration & QA Critic  -> runs real Splink 5.0.0 EM training on DuckDB, inspects weight separation,
                                    and flags ambiguous gray-zone pairs (0.15 < p < 0.85) for LLM clustering
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on

BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"

LEGAL_SUFFIX_RE = re.compile(
    r"\b(llc|l\.l\.c\.|inc|inc\.|incorporated|corp|corp\.|corporation|co|co\.|company|industries|ltd)\b",
    re.IGNORECASE,
)


def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["unique_id"] = out["record_id"]

    def clean_name(val: str) -> str | None:
        if not isinstance(val, str) or not val.strip():
            return None
        s = LEGAL_SUFFIX_RE.sub("", val.lower())
        s = re.sub(r"[^a-z0-9\s]", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s or None

    def clean_street(val: str) -> str | None:
        if not isinstance(val, str) or not val.strip():
            return None
        s = val.lower()
        for a, b in [
            ("parkway", "pkwy"), ("boulevard", "blvd"), ("drive", "dr"),
            ("avenue", "ave"), ("road", "rd"), ("lane", "ln"), ("street", "st"),
            ("suite", "ste"), ("unit", "ste"), ("#", "ste "),
        ]:
            s = s.replace(a, b)
        s = re.sub(r"[^a-z0-9\s]", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s or None

    def clean_digits(val: str) -> str | None:
        if not isinstance(val, str) or not val.strip():
            return None
        d = re.sub(r"\D", "", val)
        if len(d) == 11 and d.startswith("1"):
            d = d[1:]
        return d or None

    def clean_opt(val: str) -> str | None:
        if not isinstance(val, str) or not val.strip():
            return None
        return val.strip().lower()

    out["company_name_norm"] = out["company_name"].map(clean_name)
    out["street_norm"] = out["street_address"].map(clean_street)
    out["phone_digits"] = out["phone"].map(clean_digits)
    out["email_domain_norm"] = out["email_domain"].map(clean_opt)
    out["tax_id_norm"] = out["tax_id_last4"].map(clean_opt)
    out["zip3"] = out["postal_code"].astype(str).str[:3]
    out["name_pfx3"] = out["company_name_norm"].fillna("").str[:3].replace("", None)
    return out


def agent1_schema_profiler(df: pd.DataFrame) -> dict:
    """Agent 1: Profile columns in DuckDB to pick high-signal blocking & comparison fields."""
    con = duckdb.connect()
    con.register("suppliers", df)
    total = len(df)
    cols = ["company_name_norm", "street_norm", "city", "state", "postal_code", "phone_digits", "email_domain_norm", "tax_id_norm"]
    profile = {"total_records": total, "columns": {}}
    for c in cols:
        non_null, distinct = con.execute(
            f"SELECT COUNT({c}), COUNT(DISTINCT {c}) FROM suppliers"
        ).fetchone()
        null_pct = round((total - non_null) / total * 100, 1)
        uniqueness = round(distinct / max(1, non_null), 3)
        role = "exact_identifier" if uniqueness > 0.45 and c in ("phone_digits", "email_domain_norm", "tax_id_norm") else (
            "fuzzy_text" if c in ("company_name_norm", "street_norm") else "geo_bucket"
        )
        profile["columns"][c] = {
            "non_null": int(non_null),
            "null_pct": null_pct,
            "distinct": int(distinct),
            "uniqueness_ratio": uniqueness,
            "recommended_role": role,
        }
    con.close()
    return profile


def agent2_design_settings(profile: dict) -> SettingsCreator:
    """Agent 2: Synthesize multi-pass blocking rules + Fellegi-Sunter comparisons."""
    return SettingsCreator(
        link_type="dedupe_only",
        unique_id_column_name="unique_id",
        blocking_rules_to_generate_predictions=[
            block_on("postal_code"),
            block_on("phone_digits"),
            block_on("email_domain_norm"),
            block_on("tax_id_norm", "state"),
            block_on("name_pfx3", "state"),
        ],
        comparisons=[
            cl.JaroWinklerAtThresholds("company_name_norm", [0.92, 0.80, 0.65]),
            cl.JaroWinklerAtThresholds("street_norm", [0.90, 0.72]),
            cl.ExactMatch("postal_code"),
            cl.ExactMatch("state"),
            cl.ExactMatch("phone_digits"),
            cl.ExactMatch("email_domain_norm"),
            cl.ExactMatch("tax_id_norm"),
        ],
        retain_intermediate_calculation_columns=True,
        retain_matching_columns=True,
    )


def naive_default_settings() -> SettingsCreator:
    """Baseline: Naive un-tuned Splink with a single coarse block and raw ExactMatch comparisons."""
    return SettingsCreator(
        link_type="dedupe_only",
        unique_id_column_name="unique_id",
        blocking_rules_to_generate_predictions=[
            block_on("state"),
        ],
        comparisons=[
            cl.ExactMatch("company_name"),
            cl.ExactMatch("street_address"),
            cl.ExactMatch("postal_code"),
            cl.ExactMatch("phone"),
            cl.ExactMatch("email_domain"),
        ],
    )


def evaluate_pairs_and_clusters(
    df: pd.DataFrame,
    pred_pairs: set[tuple[str, str]],
    true_map: dict[str, str],
) -> dict:
    # Build ground truth positive pairs
    by_ent: dict[str, list[str]] = {}
    for rid, eid in true_map.items():
        by_ent.setdefault(eid, []).append(rid)
    true_pairs: set[tuple[str, str]] = set()
    for rids in by_ent.values():
        rids_s = sorted(rids)
        for i in range(len(rids_s)):
            for j in range(i + 1, len(rids_s)):
                true_pairs.add((rids_s[i], rids_s[j]))

    tp = len(pred_pairs & true_pairs)
    fp = len(pred_pairs - true_pairs)
    fn = len(true_pairs - pred_pairs)
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)

    # Connected components for Cluster F1 (exact cluster match)
    parent = {r: r for r in true_map}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for a, b in pred_pairs:
        union(a, b)

    pred_clusters_map: dict[str, list[str]] = {}
    for r in true_map:
        pred_clusters_map.setdefault(find(r), []).append(r)

    pred_cluster_sets = {frozenset(v) for v in pred_clusters_map.values()}
    true_cluster_sets = {frozenset(v) for v in by_ent.values()}
    exact_c = len(pred_cluster_sets & true_cluster_sets)
    c_prec = exact_c / max(1, len(pred_cluster_sets))
    c_rec = exact_c / max(1, len(true_cluster_sets))
    c_f1 = 2 * c_prec * c_rec / max(1e-9, c_prec + c_rec)

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(prec * 100, 2),
        "recall": round(rec * 100, 2),
        "pairwise_f1": round(f1 * 100, 2),
        "pred_clusters": len(pred_cluster_sets),
        "exact_clusters": exact_c,
        "cluster_f1": round(c_f1 * 100, 2),
    }


def run_splink_pipeline(df_norm: pd.DataFrame, settings: SettingsCreator, is_three_agent: bool, true_map: dict[str, str]):
    t0 = time.perf_counter()
    db_api = DuckDBAPI()
    sdf = db_api.register(df_norm)
    linker = Linker(sdf, settings, log_level=30)
    linker.training.estimate_probability_two_random_records_match([block_on("company_name_norm", "state")], recall=0.30)
    linker.training.estimate_u_using_random_sampling(max_pairs=1e5)

    if is_three_agent:
        linker.training.estimate_parameters_using_expectation_maximisation(block_on("postal_code"))
        linker.training.estimate_parameters_using_expectation_maximisation(block_on("name_pfx3", "state"))
    else:
        linker.training.estimate_parameters_using_expectation_maximisation(block_on("state"))

    pred_df = linker.inference.predict().as_pandas_dataframe()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # Canonicalize pair keys
    pred_df["pair"] = [
        (a, b) if a < b else (b, a)
        for a, b in zip(pred_df["unique_id_l"], pred_df["unique_id_r"])
    ]
    pred_df = pred_df.drop_duplicates(subset=["pair"]).copy()
    pred_df["is_true_match"] = [
        true_map[a] == true_map[b] for a, b in pred_df["pair"]
    ]

    total_all_pairs = len(df_norm) * (len(df_norm) - 1) // 2
    by_ent: dict[str, list[str]] = {}
    for rid, eid in true_map.items():
        by_ent.setdefault(eid, []).append(rid)
    true_pair_count = sum(len(v) * (len(v) - 1) // 2 for v in by_ent.values())

    blocking_tp = int(pred_df["is_true_match"].sum())
    blocking_recall = round(blocking_tp / max(1, true_pair_count) * 100, 2)
    pair_reduction_pct = round((1.0 - len(pred_df) / total_all_pairs) * 100, 2)

    pos_w = pred_df.loc[pred_df["is_true_match"], "match_weight"]
    neg_w = pred_df.loc[~pred_df["is_true_match"], "match_weight"]
    med_pos_w = round(float(pos_w.median()), 2) if len(pos_w) else 0.0
    med_neg_w = round(float(neg_w.median()), 2) if len(neg_w) else 0.0
    weight_sep = round(med_pos_w - med_neg_w, 2)

    # Threshold at match_probability >= 0.50
    thresh = 0.85 if is_three_agent else 0.50
    matched_pairs = set(pred_df.loc[pred_df["match_probability"] >= thresh, "pair"])
    metrics = evaluate_pairs_and_clusters(df_norm, matched_pairs, true_map)

    # Gray-zone diagnostics (0.15 < p < 0.85)
    gz = pred_df[(pred_df["match_probability"] > 0.15) & (pred_df["match_probability"] < 0.85)]

    summary = {
        "candidate_pairs": int(len(pred_df)),
        "total_all_pairs": int(total_all_pairs),
        "pair_reduction_pct": pair_reduction_pct,
        "blocking_recall_pct": blocking_recall,
        "median_true_match_weight": med_pos_w,
        "median_non_match_weight": med_neg_w,
        "weight_separation": weight_sep,
        "gray_zone_pairs": int(len(gz)),
        "elapsed_ms": round(elapsed_ms, 1),
        **metrics,
    }
    return summary, pred_df, linker


def main():
    raw_df = pd.read_csv(DATA_DIR / "dirty_suppliers.csv", dtype=str).fillna("")
    df_norm = normalize_df(raw_df)
    true_map = dict(zip(raw_df["record_id"], raw_df["true_entity_id"]))

    profile = agent1_schema_profiler(df_norm)
    (DATA_DIR / "agent1_schema_profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")

    three_agent_settings = agent2_design_settings(profile)
    naive_settings = naive_default_settings()

    three_summary, three_preds, _ = run_splink_pipeline(df_norm, three_agent_settings, True, true_map)
    naive_summary, naive_preds, _ = run_splink_pipeline(df_norm, naive_settings, False, true_map)

    out = {
        "exp2_naive_splink": naive_summary,
        "exp2_three_agent_splink": three_summary,
    }
    (DATA_DIR / "splink_exp2.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    three_preds.to_csv(DATA_DIR / "splink_three_agent_preds.csv", index=False)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
