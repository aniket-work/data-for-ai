"""Daft multimodal ETL benchmark runner (Lesson 73 — Helios Solar Inspection)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import daft
import daft.functions as F
import numpy as np
import pyarrow as pa

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "solar_parquet"
OUT_DIR = BASE_DIR / "results" / "out_daft"


@daft.func.batch(return_dtype=daft.DataType.struct({
    "mean_r": daft.DataType.float64(),
    "mean_g": daft.DataType.float64(),
    "mean_b": daft.DataType.float64(),
    "luminance": daft.DataType.float64(),
    "hotspot_score": daft.DataType.float64(),
}))
def extract_image_features(resized_imgs: daft.Series) -> pa.Array:
    """Compute RGB means, ITU-R BT.601 luminance, and hotspot anomaly fraction on 224x224 tensors."""
    # Convert Arrow FixedShapeImage batch to numpy without building nested Python lists
    py_list = resized_imgs.to_arrow()
    mean_r, mean_g, mean_b, lum, hs = [], [], [], [], []
    # Zero-copy flat uint8 buffer view: (N, 224, 224, 3)
    n = len(py_list)
    flat = py_list.storage.values.to_numpy(zero_copy_only=False).reshape(n, 224, 224, 3).astype(np.float32)
    for i in range(n):
        a = flat[i]
        r = float(a[:, :, 0].mean())
        g = float(a[:, :, 1].mean())
        b = float(a[:, :, 2].mean())
        mean_r.append(r)
        mean_g.append(g)
        mean_b.append(b)
        lum.append(0.299 * r + 0.587 * g + 0.114 * b)
        hs.append(float(np.mean((a[:, :, 0] - a[:, :, 1]) > 45.0)))
    return pa.StructArray.from_arrays(
        [
            pa.array(mean_r, type=pa.float64()),
            pa.array(mean_g, type=pa.float64()),
            pa.array(mean_b, type=pa.float64()),
            pa.array(lum, type=pa.float64()),
            pa.array(hs, type=pa.float64()),
        ],
        names=["mean_r", "mean_g", "mean_b", "luminance", "hotspot_score"],
    )


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.parquet"):
        old.unlink()

    daft.set_execution_config(default_morsel_size=32)
    t0 = time.perf_counter()
    df = daft.read_parquet(str(DATA_DIR / "*.parquet"))
    # Native Rust JPEG decode + SIMD 224x224 resize (zero Python GIL for decode/resize)
    df = df.with_column("img_224", F.resize(F.decode_image(daft.col("jpeg_bytes"), mode="RGB"), 224, 224))
    df = df.with_column("feats", extract_image_features(daft.col("img_224")))
    df = df.select(
        daft.col("panel_id"),
        daft.col("farm_zone"),
        daft.col("irradiance_wm2"),
        daft.col("panel_temp_c"),
        daft.col("audio_rms_db"),
        daft.col("has_hotspot_gt"),
        daft.col("feats")["mean_r"].alias("mean_r"),
        daft.col("feats")["mean_g"].alias("mean_g"),
        daft.col("feats")["mean_b"].alias("mean_b"),
        daft.col("feats")["luminance"].alias("luminance"),
        daft.col("feats")["hotspot_score"].alias("hotspot_score"),
    )
    df = df.with_column(
        "risk_index",
        daft.col("hotspot_score") * 0.6
        + (daft.col("panel_temp_c") / 85.0) * 0.25
        + (daft.col("audio_rms_db") / 90.0) * 0.15,
    )
    filtered = df.where((daft.col("hotspot_score") > 0.02) | (daft.col("panel_temp_c") > 62.0))
    filtered.write_parquet(str(OUT_DIR))

    # Aggregate zone summary from written output
    out_df = daft.read_parquet(str(OUT_DIR / "*.parquet"))
    summary = (
        out_df.groupby("farm_zone")
        .agg(
            daft.col("panel_id").count().alias("anomaly_count"),
            daft.col("luminance").mean().alias("avg_luminance"),
            daft.col("hotspot_score").mean().alias("avg_hotspot_score"),
            daft.col("risk_index").max().alias("max_risk_index"),
        )
        .sort("farm_zone")
        .to_pydict()
    )
    elapsed = time.perf_counter() - t0
    total_rows = int(sum(summary["anomaly_count"]))

    result = {
        "engine": "Daft",
        "version": daft.__version__,
        "wall_seconds": round(elapsed, 3),
        "anomaly_rows": total_rows,
        "zone_summary": [
            {
                "farm_zone": summary["farm_zone"][i],
                "anomaly_count": int(summary["anomaly_count"][i]),
                "avg_luminance": round(float(summary["avg_luminance"][i]), 3),
                "avg_hotspot_score": round(float(summary["avg_hotspot_score"][i]), 5),
                "max_risk_index": round(float(summary["max_risk_index"][i]), 4),
            }
            for i in range(len(summary["farm_zone"]))
        ],
    }
    print("BENCH_JSON:" + json.dumps(result))


if __name__ == "__main__":
    main()
