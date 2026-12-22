"""PySpark multimodal ETL benchmark runner (Lesson 73 — Helios Solar Inspection)."""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    BooleanType,
    DoubleType,
    StringType,
    StructField,
    StructType,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "solar_parquet"
OUT_DIR = BASE_DIR / "results" / "out_spark"

OUT_SCHEMA = StructType([
    StructField("panel_id", StringType(), False),
    StructField("farm_zone", StringType(), False),
    StructField("irradiance_wm2", DoubleType(), False),
    StructField("panel_temp_c", DoubleType(), False),
    StructField("audio_rms_db", DoubleType(), False),
    StructField("has_hotspot_gt", BooleanType(), False),
    StructField("mean_r", DoubleType(), False),
    StructField("mean_g", DoubleType(), False),
    StructField("mean_b", DoubleType(), False),
    StructField("luminance", DoubleType(), False),
    StructField("hotspot_score", DoubleType(), False),
    StructField("risk_index", DoubleType(), False),
])


def process_pandas_iter(pdf_iter):
    for pdf in pdf_iter:
        if len(pdf) == 0:
            continue
        jpegs = pdf["jpeg_bytes"].tolist()
        temps = pdf["panel_temp_c"].to_numpy(dtype=np.float64)
        audios = pdf["audio_rms_db"].to_numpy(dtype=np.float64)
        n = len(jpegs)

        mean_r = np.empty(n, dtype=np.float64)
        mean_g = np.empty(n, dtype=np.float64)
        mean_b = np.empty(n, dtype=np.float64)
        lum = np.empty(n, dtype=np.float64)
        hs = np.empty(n, dtype=np.float64)

        for i, jb in enumerate(jpegs):
            with Image.open(io.BytesIO(bytes(jb))) as im:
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
        if not np.any(mask):
            continue

        out = pd.DataFrame({
            "panel_id": pdf["panel_id"].to_numpy()[mask],
            "farm_zone": pdf["farm_zone"].to_numpy()[mask],
            "irradiance_wm2": pdf["irradiance_wm2"].to_numpy(dtype=np.float64)[mask],
            "panel_temp_c": temps[mask],
            "audio_rms_db": audios[mask],
            "has_hotspot_gt": pdf["has_hotspot_gt"].to_numpy(dtype=bool)[mask],
            "mean_r": mean_r[mask],
            "mean_g": mean_g[mask],
            "mean_b": mean_b[mask],
            "luminance": lum[mask],
            "hotspot_score": hs[mask],
            "risk_index": risk[mask],
        })
        yield out


def main() -> None:
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable

    t0 = time.perf_counter()
    spark = (
        SparkSession.builder
        .master("local[*]")
        .appName("HeliosSolarMultimodalBench")
        .config("spark.driver.memory", "4g")
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.sql.execution.arrow.maxRecordsPerBatch", "64")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    try:
        df = spark.read.parquet(str(DATA_DIR))
        processed = df.mapInPandas(process_pandas_iter, schema=OUT_SCHEMA)
        processed.write.mode("overwrite").parquet(str(OUT_DIR))

        out_df = spark.read.parquet(str(OUT_DIR))
        summary_rows = (
            out_df.groupBy("farm_zone")
            .agg(
                F.count("panel_id").alias("anomaly_count"),
                F.avg("luminance").alias("avg_luminance"),
                F.avg("hotspot_score").alias("avg_hotspot_score"),
                F.max("risk_index").alias("max_risk_index"),
            )
            .orderBy("farm_zone")
            .collect()
        )
        elapsed = time.perf_counter() - t0
    finally:
        spark.stop()

    result = {
        "engine": "PySpark",
        "version": spark.version,
        "wall_seconds": round(elapsed, 3),
        "anomaly_rows": int(sum(r["anomaly_count"] for r in summary_rows)),
        "zone_summary": [
            {
                "farm_zone": r["farm_zone"],
                "anomaly_count": int(r["anomaly_count"]),
                "avg_luminance": round(float(r["avg_luminance"]), 3),
                "avg_hotspot_score": round(float(r["avg_hotspot_score"]), 5),
                "max_risk_index": round(float(r["max_risk_index"]), 4),
            }
            for r in summary_rows
        ],
    }
    print("BENCH_JSON:" + json.dumps(result))


if __name__ == "__main__":
    main()
