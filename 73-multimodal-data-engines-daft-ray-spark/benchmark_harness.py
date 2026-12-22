"""
Parent Benchmark Harness (Lesson 73 — Helios Solar Inspection)
Runs Daft, Ray Data, and PySpark in isolated subprocesses, sampling full
process-tree RSS memory every 50 ms via psutil, verifying output parity,
and saving benchmark_results.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"


def run_isolated(script_name: str, env: dict[str, str], num_images: int) -> dict:
    cmd = [sys.executable, str(BASE_DIR / script_name)]
    t0 = time.perf_counter()
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    peak_rss_bytes = 0
    rss_timeline: list[tuple[float, float]] = []

    p = psutil.Process(proc.pid)
    while proc.poll() is None:
        total_rss = 0
        try:
            procs = [p] + p.children(recursive=True)
            for child in procs:
                try:
                    total_rss += child.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        if total_rss > peak_rss_bytes:
            peak_rss_bytes = total_rss
        rss_timeline.append((round(time.perf_counter() - t0, 2), round(total_rss / (1024 * 1024), 1)))
        time.sleep(0.05)

    stdout, stderr = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"{script_name} failed (rc={proc.returncode}):\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr[-2000:]}")

    bench_line = next((ln for ln in stdout.splitlines() if ln.startswith("BENCH_JSON:")), None)
    if not bench_line:
        raise RuntimeError(f"No BENCH_JSON in {script_name} output:\n{stdout}\nSTDERR:\n{stderr[-1000:]}")

    data = json.loads(bench_line.split("BENCH_JSON:", 1)[1])
    data["peak_rss_mb"] = round(peak_rss_bytes / (1024 * 1024), 1)
    data["throughput_img_per_sec"] = round(num_images / data["wall_seconds"], 1)
    # Downsample timeline to ~40 points for UI chart
    step = max(1, len(rss_timeline) // 40)
    data["rss_timeline"] = rss_timeline[::step]
    return data


def main() -> None:
    ds_stats = json.loads((RESULTS_DIR / "dataset_stats.json").read_text(encoding="utf-8"))
    num_images = int(ds_stats["num_images"])

    env = os.environ.copy()
    jdk_home = BASE_DIR.parent / "jdk"
    if jdk_home.exists():
        env["JAVA_HOME"] = str(jdk_home)
        env["PATH"] = f"{jdk_home / 'bin'}:{env.get('PATH', '')}"

    runs = []
    for script in ["run_daft.py", "run_ray.py", "run_spark.py"]:
        print(f"Running {script}...", flush=True)
        r = run_isolated(script, env, num_images)
        print(
            f"  -> {r['engine']} v{r['version']}: {r['wall_seconds']}s | "
            f"{r['throughput_img_per_sec']} img/s | peak RSS {r['peak_rss_mb']} MB | "
            f"anomaly_rows={r['anomaly_rows']}",
            flush=True,
        )
        runs.append(r)

    daft_r, ray_r, spark_r = runs
    summary = {
        "hardware": {
            "cpu_cores": os.cpu_count(),
            "ram_gb": round(psutil.virtual_memory().total / (1024 ** 3), 1),
        },
        "dataset": ds_stats,
        "engines": runs,
        "speedups": {
            "daft_vs_ray_x": round(ray_r["wall_seconds"] / daft_r["wall_seconds"], 2),
            "daft_vs_spark_x": round(spark_r["wall_seconds"] / daft_r["wall_seconds"], 2),
            "ray_vs_spark_x": round(spark_r["wall_seconds"] / ray_r["wall_seconds"], 2),
        },
        "parity_check": {
            "all_anomaly_counts": [r["anomaly_rows"] for r in runs],
            "exact_row_match": len({r["anomaly_rows"] for r in runs}) == 1,
        },
    }
    (RESULTS_DIR / "benchmark_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n=== SUMMARY ===")
    print(json.dumps(summary["speedups"], indent=2))
    print("Parity:", summary["parity_check"])


if __name__ == "__main__":
    main()
