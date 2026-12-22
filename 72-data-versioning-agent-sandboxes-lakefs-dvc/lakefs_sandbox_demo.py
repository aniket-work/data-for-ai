"""
Vespera Maritime Logistics — Real Local lakeFS Agent Sandbox Demo
Demonstrates:
  1. Production branch (main) with 50,000-row cold-chain Parquet dataset
  2. Instant zero-copy branching (agent-clean & agent-rogue) with ms latency and 0 duplicated bytes
  3. Rogue AI agent corrupting data in its isolated sandbox while production main stays 100% untouched
  4. Automated 5-rule pre-merge data-quality gate blocking agent-rogue and merging agent-clean atomically
  5. Instant time-travel & EU AI Act compliance lineage manifest
"""
import io
import json
import os
import time
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from requests.auth import HTTPBasicAuth
from dataset_generator import build_telemetry, sha256_file

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

LAKEFS_URL = os.environ.get("LAKEFS_URL", "http://127.0.0.1:8072/api/v1")
LAKEFS_KEY = os.environ.get("LAKEFS_KEY", "VESPERA_LOCAL_KEY_72")
LAKEFS_SECRET = os.environ.get("LAKEFS_SECRET", "vespera_local_demo_token_72")
REPO = "vespera-fleet"
OBJ_PATH = "datasets/fleet_telemetry.parquet"

auth = HTTPBasicAuth(LAKEFS_KEY, LAKEFS_SECRET)
sess = requests.Session()
sess.auth = auth


def api(method: str, path: str, **kwargs):
    url = f"{LAKEFS_URL}{path}"
    r = sess.request(method, url, timeout=30, **kwargs)
    if not r.ok:
        raise RuntimeError(f"lakeFS {method} {path} -> {r.status_code}: {r.text}")
    return r.json() if r.text and r.headers.get("content-type", "").startswith("application/json") else r


def upload_parquet(branch: str, df: pd.DataFrame) -> dict:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    raw = buf.getvalue()
    r = sess.post(
        f"{LAKEFS_URL}/repositories/{REPO}/branches/{branch}/objects",
        params={"path": OBJ_PATH},
        files={"content": ("fleet_telemetry.parquet", raw, "application/octet-stream")},
        timeout=30,
    )
    if not r.ok:
        raise RuntimeError(f"Upload failed: {r.status_code} {r.text}")
    stat = r.json()
    stat["sha256"] = hashlib.sha256(raw).hexdigest()
    stat["bytes"] = len(raw)
    return stat


def download_parquet(ref: str) -> tuple[pd.DataFrame, str, int]:
    r = sess.get(
        f"{LAKEFS_URL}/repositories/{REPO}/refs/{ref}/objects",
        params={"path": OBJ_PATH},
        timeout=30,
    )
    if not r.ok:
        raise RuntimeError(f"Download failed for {ref}: {r.status_code} {r.text}")
    raw = r.content
    df = pd.read_parquet(io.BytesIO(raw))
    return df, hashlib.sha256(raw).hexdigest(), len(raw)


def stat_object(ref: str) -> dict:
    return api("GET", f"/repositories/{REPO}/refs/{ref}/objects/stat", params={"path": OBJ_PATH})


def run_quality_gate(prod_df: pd.DataFrame, cand_df: pd.DataFrame, branch_name: str) -> dict:
    prod_rows = len(prod_df)
    cand_rows = len(cand_df)
    row_delta_pct = round(((cand_rows - prod_rows) / prod_rows) * 100.0, 2)

    null_temp = int(cand_df["temp_c"].isna().sum())
    null_risk = int(cand_df["risk_class"].isna().sum())
    null_rate_pct = round(((null_temp + null_risk) / max(cand_rows, 1)) * 100.0, 2)

    required_cols = {"record_id", "vessel_code", "port_code", "cargo_class", "temp_c", "humidity_pct", "seal_intact", "risk_class"}
    missing_cols = sorted(required_cols - set(cand_df.columns))

    prod_dist = prod_df["risk_class"].value_counts(normalize=True).to_dict()
    cand_dist = cand_df["risk_class"].value_counts(normalize=True).to_dict()
    all_classes = sorted(prod_dist.keys())
    max_shift_pp = round(max(abs(cand_dist.get(c, 0.0) - prod_dist.get(c, 0.0)) * 100.0 for c in all_classes), 2)
    missing_classes = [c for c in all_classes if cand_dist.get(c, 0.0) == 0.0]

    valid_temps = cand_df["temp_c"].dropna()
    out_of_bounds = int(((valid_temps < -40.0) | (valid_temps > 40.0)).sum())

    checks = [
        {
            "rule": "row_count_guard",
            "threshold": "delta >= -2.0%",
            "observed": f"{row_delta_pct:+.2f}% ({cand_rows:,} vs {prod_rows:,})",
            "passed": row_delta_pct >= -2.0,
        },
        {
            "rule": "zero_critical_nulls",
            "threshold": "null_rate == 0.0%",
            "observed": f"{null_rate_pct:.2f}% ({null_temp + null_risk:,} nulls)",
            "passed": (null_temp + null_risk) == 0,
        },
        {
            "rule": "schema_compatibility",
            "threshold": "all 8 base columns present",
            "observed": "OK" if not missing_cols else f"missing {missing_cols}",
            "passed": len(missing_cols) == 0,
        },
        {
            "rule": "label_drift_guard",
            "threshold": "max_shift <= 5.0 pp & all 4 classes present",
            "observed": f"max_shift={max_shift_pp:.2f} pp, missing={missing_classes}",
            "passed": (max_shift_pp <= 5.0) and (len(missing_classes) == 0),
        },
        {
            "rule": "physical_temp_bounds",
            "threshold": "-40.0C <= temp_c <= 40.0C",
            "observed": f"{out_of_bounds:,} out-of-range readings",
            "passed": out_of_bounds == 0,
        },
    ]
    passed_count = sum(1 for c in checks if c["passed"])
    approved = passed_count == len(checks)
    return {
        "branch": branch_name,
        "approved": approved,
        "verdict": "APPROVED" if approved else "BLOCKED",
        "passed_count": passed_count,
        "total_checks": len(checks),
        "checks": checks,
        "row_count": cand_rows,
        "prod_class_dist_pct": {k: round(v * 100, 2) for k, v in prod_dist.items()},
        "cand_class_dist_pct": {k: round(v * 100, 2) for k, v in cand_dist.items()},
    }


def main():
    # Reset repo if re-running
    repos = api("GET", "/repositories")["results"]
    if any(r["id"] == REPO for r in repos):
        api("DELETE", f"/repositories/{REPO}")

    # 1. Create repository & upload v1.0 production baseline to main
    api("POST", "/repositories", json={
        "name": REPO,
        "storage_namespace": f"local://{REPO}",
        "default_branch": "main",
    })

    prod_path = DATA_DIR / "fleet_telemetry.parquet"
    if not prod_path.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        build_telemetry(50_000, start_id=1, seed=72).to_parquet(prod_path, index=False)
    prod_df = pd.read_parquet(prod_path)

    up_v1 = upload_parquet("main", prod_df)
    commit_v1 = api("POST", f"/repositories/{REPO}/branches/main/commits", json={
        "message": "v1.0 production baseline: 50,000 cold-chain telemetry records",
        "metadata": {
            "dataset_version": "v1.0",
            "row_count": str(len(prod_df)),
            "sha256": up_v1["sha256"],
            "owner": "vespera-data-platform",
        },
    })
    main_stat_v1 = stat_object("main")

    # 2. Instant zero-copy branching for two AI agents
    t0 = time.perf_counter()
    api("POST", f"/repositories/{REPO}/branches", json={"name": "agent-clean", "source": "main"})
    clean_branch_ms = round((time.perf_counter() - t0) * 1000, 2)

    t0 = time.perf_counter()
    api("POST", f"/repositories/{REPO}/branches", json={"name": "agent-rogue", "source": "main"})
    rogue_branch_ms = round((time.perf_counter() - t0) * 1000, 2)

    clean_stat_init = stat_object("agent-clean")
    rogue_stat_init = stat_object("agent-rogue")
    zero_copy_verified = (
        clean_stat_init["physical_address"] == main_stat_v1["physical_address"]
        and rogue_stat_init["physical_address"] == main_stat_v1["physical_address"]
    )

    # 3. Rogue AI Agent corrupts its isolated sandbox
    rogue_df = prod_df.copy()
    rogue_df = rogue_df.iloc[:31_500].copy()  # drops 18,500 rows (-37%)
    rng = np.random.default_rng(999)
    nan_idx = rng.choice(len(rogue_df), size=4_200, replace=False)
    rogue_df.iloc[nan_idx, rogue_df.columns.get_loc("temp_c")] = np.nan
    # Poisons all critical safety labels to "normal"
    rogue_df.loc[rogue_df["risk_class"].isin(["seal_breach", "reroute_urgent"]), "risk_class"] = "normal"
    # Injects physically impossible sensor spikes
    spike_idx = rng.choice(len(rogue_df), size=350, replace=False)
    rogue_df.iloc[spike_idx, rogue_df.columns.get_loc("temp_c")] = 185.0

    up_rogue = upload_parquet("agent-rogue", rogue_df)
    commit_rogue = api("POST", f"/repositories/{REPO}/branches/agent-rogue/commits", json={
        "message": "agent-rogue: automated label cleanup and outlier trim",
        "metadata": {"agent_id": "prep-agent-09", "sandbox": "agent-rogue"},
    })

    # Verify production main is 100% untouched!
    main_check_df, main_check_sha, main_check_bytes = download_parquet("main")
    prod_untouched = (main_check_sha == up_v1["sha256"]) and (len(main_check_df) == 50_000)

    # 4. Clean AI Agent enriches its isolated sandbox safely
    new_rows = build_telemetry(2_500, start_id=50_001, seed=172)
    clean_df = pd.concat([prod_df, new_rows], ignore_index=True)
    # Add derived feature column without breaking base schema
    target_map = {"vaccines": -19.5, "frozen_seafood": -20.0, "biologics": 4.5, "fresh_produce": 2.8, "specialty_chem": 13.0}
    clean_df["thermal_margin_c"] = np.round(clean_df["temp_c"] - clean_df["cargo_class"].map(target_map), 2)

    up_clean = upload_parquet("agent-clean", clean_df)
    commit_clean = api("POST", f"/repositories/{REPO}/branches/agent-clean/commits", json={
        "message": "agent-clean: append 2,500 verified telemetry rows + thermal_margin_c feature",
        "metadata": {"agent_id": "enrich-agent-04", "sandbox": "agent-clean"},
    })

    # 5. Automated Pre-Merge Data-Quality Gates
    rogue_gate = run_quality_gate(prod_df, rogue_df, "agent-rogue")
    clean_gate = run_quality_gate(prod_df, clean_df, "agent-clean")

    # Atomic merge of approved agent-clean into main
    merge_res = None
    if clean_gate["approved"]:
        merge_res = api("POST", f"/repositories/{REPO}/refs/agent-clean/merge/main", json={
            "message": "Merge approved agent-clean (5/5 quality gate checks passed)",
            "metadata": {
                "quality_gate": "5/5 PASSED",
                "approved_by": "vespera-pre-merge-gate",
            },
        })

    # Tag the release for EU AI Act auditability
    api("POST", f"/repositories/{REPO}/tags", json={"id": "eu-ai-act-v1.1", "ref": "main"})

    # 6. Instant Time-Travel Verification (read v1.0 baseline vs v1.1 merged)
    t0 = time.perf_counter()
    tt_v1_df, tt_v1_sha, _ = download_parquet(commit_v1["id"])
    timetravel_ms = round((time.perf_counter() - t0) * 1000, 2)
    v11_df, v11_sha, v11_bytes = download_parquet("eu-ai-act-v1.1")

    # 7. EU AI Act Compliance Lineage Manifest
    manifest = {
        "regulation": "EU AI Act (Art. 10 Data Governance & Art. 12 Record-Keeping)",
        "organization": "Vespera Maritime Logistics",
        "repository": REPO,
        "release_tag": "eu-ai-act-v1.1",
        "active_commit_id": merge_res["reference"],
        "parent_baseline_commit_id": commit_v1["id"],
        "dataset_path": OBJ_PATH,
        "sha256": v11_sha,
        "bytes": v11_bytes,
        "row_count": len(v11_df),
        "columns": list(v11_df.columns),
        "baseline_row_count": len(tt_v1_df),
        "baseline_sha256": tt_v1_sha,
        "agent_audit_trail": [
            {"branch": "agent-rogue", "commit_id": commit_rogue["id"], "verdict": rogue_gate["verdict"], "score": f"{rogue_gate['passed_count']}/{rogue_gate['total_checks']}"},
            {"branch": "agent-clean", "commit_id": commit_clean["id"], "verdict": clean_gate["verdict"], "score": f"{clean_gate['passed_count']}/{clean_gate['total_checks']}"},
        ],
    }

    summary = {
        "repo": REPO,
        "dataset_path": OBJ_PATH,
        "v1_commit_id": commit_v1["id"],
        "v1_rows": len(prod_df),
        "v1_bytes": up_v1["bytes"],
        "v1_sha256": up_v1["sha256"],
        "v1_physical_address": main_stat_v1["physical_address"],
        "zero_copy_verified": zero_copy_verified,
        "duplicated_bytes_on_branch": 0 if zero_copy_verified else up_v1["bytes"],
        "agent_clean_branch_ms": clean_branch_ms,
        "agent_rogue_branch_ms": rogue_branch_ms,
        "prod_untouched_after_rogue": prod_untouched,
        "rogue_commit_id": commit_rogue["id"],
        "clean_commit_id": commit_clean["id"],
        "merged_commit_id": merge_res["reference"],
        "rogue_gate": rogue_gate,
        "clean_gate": clean_gate,
        "timetravel_ms": timetravel_ms,
        "timetravel_rows_verified": len(tt_v1_df),
        "v11_rows": len(v11_df),
        "v11_bytes": v11_bytes,
        "v11_sha256": v11_sha,
        "eu_ai_act_manifest": manifest,
    }

    (RESULTS_DIR / "lakefs_demo_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (RESULTS_DIR / "eu_ai_act_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("=== LAKEFS SANDBOX DEMO COMPLETE ===")
    print(f"  v1.0 main commit:     {commit_v1['id'][:12]} ({len(prod_df):,} rows, {up_v1['bytes']:,} bytes)")
    print(f"  Zero-copy branches:   agent-clean={clean_branch_ms} ms, agent-rogue={rogue_branch_ms} ms, verified={zero_copy_verified}, dup_bytes=0")
    print(f"  Prod untouched:       {prod_untouched} (sha256 match: {main_check_sha[:12]})")
    print(f"  Gate agent-rogue:     {rogue_gate['verdict']} ({rogue_gate['passed_count']}/{rogue_gate['total_checks']})")
    print(f"  Gate agent-clean:     {clean_gate['verdict']} ({clean_gate['passed_count']}/{clean_gate['total_checks']}) -> merged {merge_res['reference'][:12]}")
    print(f"  Time-travel to v1.0:  {timetravel_ms} ms ({len(tt_v1_df):,} rows verified)")


if __name__ == "__main__":
    main()
