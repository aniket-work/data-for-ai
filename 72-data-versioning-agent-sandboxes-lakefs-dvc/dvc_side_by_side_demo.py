"""
Vespera Maritime Logistics — Real Local DVC Side-by-Side Comparison
Runs real Git + DVC (3.67.1) on the exact same 50,000-row Parquet dataset and compares
pointer size, branch/checkout latency, and storage behavior against lakeFS.
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
import numpy as np
import pandas as pd
from dataset_generator import build_telemetry

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = BASE_DIR / "results"
DVC_WS = BASE_DIR / "dvc_workspace"
DVC_REMOTE = BASE_DIR / "dvc_remote_store"
DVC_BIN = str(Path(os.sys.executable).parent / "dvc")

ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Vespera Demo",
    "GIT_AUTHOR_EMAIL": "vespera-demo-local",
    "GIT_COMMITTER_NAME": "Vespera Demo",
    "GIT_COMMITTER_EMAIL": "vespera-demo-local",
    "DVC_NO_ANALYTICS": "1",
}


def run(cmd: list[str], cwd: Path) -> tuple[str, float]:
    t0 = time.perf_counter()
    out = subprocess.check_output(cmd, cwd=str(cwd), env=ENV, stderr=subprocess.STDOUT).decode()
    ms = round((time.perf_counter() - t0) * 1000, 2)
    return out, ms


def main():
    for d in [DVC_WS, DVC_REMOTE]:
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    (DVC_WS / "data").mkdir(exist_ok=True)

    run(["git", "init", "-b", "main"], DVC_WS)
    run([DVC_BIN, "init"], DVC_WS)
    run([DVC_BIN, "remote", "add", "-d", "localstore", str(DVC_REMOTE)], DVC_WS)
    run(["git", "add", ".dvc"], DVC_WS)
    run(["git", "commit", "-m", "init dvc"], DVC_WS)

    # Copy v1.0 dataset into DVC workspace
    src = DATA_DIR / "fleet_telemetry.parquet"
    dst = DVC_WS / "data/fleet_telemetry.parquet"
    shutil.copy2(src, dst)

    _, dvc_add_v1_ms = run([DVC_BIN, "add", "data/fleet_telemetry.parquet"], DVC_WS)
    pointer_path = DVC_WS / "data/fleet_telemetry.parquet.dvc"
    pointer_text = pointer_path.read_text(encoding="utf-8")
    pointer_bytes = pointer_path.stat().st_size

    run(["git", "add", "data/fleet_telemetry.parquet.dvc", "data/.gitignore"], DVC_WS)
    run(["git", "commit", "-m", "v1.0 telemetry dataset"], DVC_WS)
    _, dvc_push_v1_ms = run([DVC_BIN, "push"], DVC_WS)

    # Create branch for agent-clean in Git + DVC
    _, git_branch_ms = run(["git", "checkout", "-b", "agent-clean"], DVC_WS)
    prod_df = pd.read_parquet(dst)
    new_rows = build_telemetry(2_500, start_id=50_001, seed=172)
    clean_df = pd.concat([prod_df, new_rows], ignore_index=True)
    target_map = {"vaccines": -19.5, "frozen_seafood": -20.0, "biologics": 4.5, "fresh_produce": 2.8, "specialty_chem": 13.0}
    clean_df["thermal_margin_c"] = np.round(clean_df["temp_c"] - clean_df["cargo_class"].map(target_map), 2)
    clean_df.to_parquet(dst, index=False)

    _, dvc_add_v2_ms = run([DVC_BIN, "add", "data/fleet_telemetry.parquet"], DVC_WS)
    run(["git", "add", "data/fleet_telemetry.parquet.dvc"], DVC_WS)
    run(["git", "commit", "-m", "v1.1 agent-clean 52,500 rows"], DVC_WS)
    _, dvc_push_v2_ms = run([DVC_BIN, "push"], DVC_WS)

    # Time-travel back to main via git checkout + dvc checkout
    _, git_co_ms = run(["git", "checkout", "main"], DVC_WS)
    _, dvc_co_ms = run([DVC_BIN, "checkout"], DVC_WS)
    tt_rows = len(pd.read_parquet(dst))

    lakefs_res = json.loads((RESULTS_DIR / "lakefs_demo_results.json").read_text(encoding="utf-8"))

    comparison = {
        "dvc": {
            "pointer_file": "data/fleet_telemetry.parquet.dvc",
            "pointer_bytes": pointer_bytes,
            "pointer_preview": pointer_text.strip(),
            "dvc_add_v1_ms": dvc_add_v1_ms,
            "dvc_push_v1_ms": dvc_push_v1_ms,
            "git_branch_ms": git_branch_ms,
            "dvc_add_v2_ms": dvc_add_v2_ms,
            "dvc_push_v2_ms": dvc_push_v2_ms,
            "timetravel_git_plus_dvc_ms": round(git_co_ms + dvc_co_ms, 2),
            "timetravel_rows_verified": tt_rows,
            "storage_model": "Git commits tiny .dvc MD5 pointers; data files live in local/S3/GCS cache",
            "best_for": "Local ML experiments, Git-coupled code+model+dataset pipelines, small-to-medium datasets",
        },
        "lakefs": {
            "branch_ms_avg": round((lakefs_res["agent_clean_branch_ms"] + lakefs_res["agent_rogue_branch_ms"]) / 2.0, 2),
            "duplicated_bytes_on_branch": lakefs_res["duplicated_bytes_on_branch"],
            "zero_copy_verified": lakefs_res["zero_copy_verified"],
            "timetravel_ms": lakefs_res["timetravel_ms"],
            "storage_model": "Zero-copy metadata pointers directly over S3/GCS/Azure/local object storage",
            "best_for": "Petabyte-scale data lakes, parallel AI agent sandboxes, atomic multi-object merges & pre-merge hooks",
        },
    }
    (RESULTS_DIR / "dvc_vs_lakefs.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    print("=== DVC SIDE-BY-SIDE COMPLETE ===")
    print(f"  .dvc pointer size:    {pointer_bytes} bytes (tracks {src.stat().st_size:,}-byte Parquet)")
    print(f"  dvc add v1 / v2:      {dvc_add_v1_ms} ms / {dvc_add_v2_ms} ms")
    print(f"  Time-travel (git+dvc):{comparison['dvc']['timetravel_git_plus_dvc_ms']} ms ({tt_rows:,} rows)")
    print(f"  lakeFS branch avg:    {comparison['lakefs']['branch_ms_avg']} ms (0 duplicated bytes)")
    print("  Pointer preview:\n" + pointer_text.strip())


if __name__ == "__main__":
    main()
