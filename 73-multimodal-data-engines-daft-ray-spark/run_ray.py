"""Ray Data multimodal ETL benchmark runner (Lesson 73 — Helios Solar Inspection)."""
from __future__ import annotations

import io
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import ray
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "solar_parquet"
OUT_DIR = BASE_DIR / "results" / "out_ray"


def decode_and_extract_batch(batch: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    jpegs = batch["jpeg_bytes"]
    temps = batch["panel_temp_c"]
    audios = batch["audio_rms_db"]
    n = len(jpegs)

    mean_r = np.empty(n, dtype=np.float64)
    mean_g = np.empty(n, dtype=np.float64)
    mean_b = np.empty(n, dtype=np.float64)
    lum = np.empty(n, dtype=np.float64)
    hs = np.empty(n, dtype=np.float64)

    for i, jb in enumerate(jpegs):
        with Image.open(io.BytesIO(jb)) as im:
            im_rgb = im.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
            a = np.asarray(im_rgb, dtype=np.float32)
        r = float(a[:, :, 0].mean())
        g = float(a[:, :, 1].mean())
        b = float(a[:, :, 2].mean())
        mean_r[i] = r
        mean_g[i] = g
        mean_b[i] = b
        lum[i] = 0.299 * r + 0.587 * g + 0.114 * b
        hs[i] = float(np.mean((a[:, :, 0] - a[:, :, 1]) > 45.0))

    risk = hs * 0.6 + (temps / 85.0) * 0.25 + (audios / 90.0) * 0.15
    mask = (hs > 0.02) | (temps > 62.0)

    return {
        "panel_id": batch["panel_id"][mask],
        "farm_zone": batch["farm_zone"][mask],
        "irradiance_wm2": batch["irradiance_wm2"][mask],
        "panel_temp_c": temps[mask],
        "audio_rms_db": audios[mask],
        "has_hotspot_gt": batch["has_hotspot_gt"][mask],
        "mean_r": mean_r[mask],
        "mean_g": mean_g[mask],
        "mean_b": mean_b[mask],
        "luminance": lum[mask],
        "hotspot_score": hs[mask],
        "risk_index": risk[mask],
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.parquet"):
        old.unlink()

    os.environ["RAY_DEDUP_LOGS"] = "0"
    t0 = time.perf_counter()
    ray.init(num_cpus=os.cpu_count() or 8, ignore_reinit_error=True, logging_level="ERROR", include_dashboard=False)
    try:
        ds = ray.data.read_parquet(str(DATA_DIR))
        processed = ds.map_batches(decode_and_extract_batch, batch_format="numpy", batch_size=64)
        processed.write_parquet(str(OUT_DIR))

        # Aggregate zone summary from written output
        table = pq.read_table(str(OUT_DIR))
        pdf = table.to_pandas()
        grouped = (
            pdf.groupby("farm_zone", as_index=False)
            .agg(
                anomaly_count=("panel_id", "count"),
                avg_luminance=("luminance", "mean"),
                avg_hotspot_score=("hotspot_score", "mean"),
                max_risk_index=("risk_index", "max"),
            )
            .sort_values("farm_zone")
        )
        elapsed = time.perf_counter() - t0
    finally:
        ray.shutdown()

    result = {
        "engine": "Ray Data",
        "version": ray.__version__,
        "wall_seconds": round(elapsed, 3),
        "anomaly_rows": int(grouped["anomaly_count"].sum()),
        "zone_summary": [
            {
                "farm_zone": row["farm_zone"],
                "anomaly_count": int(row["anomaly_count"]),
                "avg_luminance": round(float(row["avg_luminance"]), 3),
                "avg_hotspot_score": round(float(row["avg_hotspot_score"]), 5),
                "max_risk_index": round(float(row["max_risk_index"]), 4),
            }
            for _, row in grouped.iterrows()
        ],
    }
    print("BENCH_JSON:" + json.dumps(result))


if __name__ == "__main__":
    main()
