"""
Helios Solar Inspection — Multimodal Dataset Generator (Lesson 73)
Generates 2,000 real 1024x1024 compressed JPEG solar-panel inspection images
plus acoustic inverter telemetry across 20 sharded Parquet files (parallelized).
Measures exact JPEG-on-disk vs decoded-in-RAM inflation factor (~20x+).
"""
from __future__ import annotations

import io
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image, ImageDraw

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "solar_parquet"
SAMPLE_DIR = BASE_DIR / "data" / "samples"
RESULTS_DIR = BASE_DIR / "results"

NUM_IMAGES = 2000
NUM_SHARDS = 20
IMG_SIZE = 1024
JPEG_QUALITY = 75
ZONES = ["AZ-Mojave-North", "CA-Imperial-East", "NV-Eldorado-West", "TX-Pecos-South"]


def build_base_panel_grid(size: int = IMG_SIZE) -> np.ndarray:
    """Create a realistic base photovoltaic cell grid (1024x1024x3 uint8)."""
    img = Image.new("RGB", (size, size), (22, 42, 82))
    draw = ImageDraw.Draw(img)
    cell = size // 8
    for i in range(0, size, cell):
        draw.rectangle([i, 0, i + 4, size], fill=(168, 182, 200))
        draw.rectangle([0, i, size, i + 4], fill=(168, 182, 200))
        for sub in (cell // 3, (2 * cell) // 3):
            draw.line([(i + sub, 0), (i + sub, size)], fill=(95, 125, 162), width=1)
    return np.asarray(img, dtype=np.uint8).copy()


def generate_shard(shard_idx: int) -> dict:
    rng = np.random.default_rng(73073 + shard_idx * 997)
    base_grid = build_base_panel_grid(IMG_SIZE)
    per_shard = NUM_IMAGES // NUM_SHARDS
    h = w = IMG_SIZE

    # Pre-build a 256x256 sensor/dust noise tile we roll/scale per image (super fast, realistic JPEG entropy)
    noise_bank = rng.integers(-12, 13, size=(8, 128, 128, 3), dtype=np.int16)

    panel_ids, farm_zones, irradiance, panel_temp, audio_rms = [], [], [], [], []
    has_hotspot_col, jpeg_col, jpeg_size_col = [], [], []
    total_jpeg = 0
    total_raw = 0
    hotspots = 0

    for j in range(per_shard):
        idx = shard_idx * per_shard + j
        zone = ZONES[idx % len(ZONES)]
        has_hs = bool(rng.random() < 0.24)
        irr = float(rng.uniform(620.0, 1080.0))
        temp = float(rng.normal(52.0 + (14.0 if has_hs else 0.0), 5.5))
        audio = float(rng.normal(54.0 + (12.0 if has_hs else 0.0), 6.0))

        arr = base_grid.astype(np.int16)
        tile = noise_bank[j % 8]
        # Shift tile uniquely per image and tile 4x4 -> 1024x1024
        sx = int(rng.integers(0, 128))
        sy = int(rng.integers(0, 128))
        rolled = np.roll(tile, (sy, sx), axis=(0, 1))
        # Smooth 2x2 optical grain + 4x4 tiling -> realistic drone JPEG ~20x inflation
        grain = np.repeat(np.repeat(rolled, 2, axis=0), 2, axis=1)
        arr += np.tile(grain, (4, 4, 1))

        # Slight per-image brightness offset
        bright = int(rng.integers(-18, 22))
        arr += bright

        if has_hs:
            cx = int(rng.integers(140, w - 140))
            cy = int(rng.integers(140, h - 140))
            rad = int(rng.integers(70, 130))
            y0, y1 = max(0, cy - rad), min(h, cy + rad)
            x0, x1 = max(0, cx - rad), min(w, cx + rad)
            yy, xx = np.ogrid[y0:y1, x0:x1]
            mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= rad ** 2
            patch = arr[y0:y1, x0:x1]
            patch[mask, 0] += 185
            patch[mask, 1] += 32
            patch[mask, 2] -= 28
            hotspots += 1

        rgb = np.clip(arr, 0, 255).astype(np.uint8)
        buf = io.BytesIO()
        Image.fromarray(rgb, mode="RGB").save(buf, format="JPEG", quality=JPEG_QUALITY)
        jb = buf.getvalue()
        rb = rgb.nbytes
        total_jpeg += len(jb)
        total_raw += rb

        if shard_idx == 0 and j < 4:
            (SAMPLE_DIR / f"panel_{idx:04d}.jpg").write_bytes(jb)

        panel_ids.append(f"HSI-{idx:05d}")
        farm_zones.append(zone)
        irradiance.append(round(irr, 2))
        panel_temp.append(round(temp, 2))
        audio_rms.append(round(audio, 2))
        has_hotspot_col.append(has_hs)
        jpeg_col.append(jb)
        jpeg_size_col.append(len(jb))

    table = pa.table(
        {
            "panel_id": pa.array(panel_ids, type=pa.string()),
            "farm_zone": pa.array(farm_zones, type=pa.string()),
            "irradiance_wm2": pa.array(irradiance, type=pa.float64()),
            "panel_temp_c": pa.array(panel_temp, type=pa.float64()),
            "audio_rms_db": pa.array(audio_rms, type=pa.float64()),
            "has_hotspot_gt": pa.array(has_hotspot_col, type=pa.bool_()),
            "jpeg_size_bytes": pa.array(jpeg_size_col, type=pa.int64()),
            "jpeg_bytes": pa.array(jpeg_col, type=pa.binary()),
        }
    )
    pq.write_table(table, DATA_DIR / f"part-{shard_idx:03d}.parquet", compression="snappy")
    return {"jpeg_bytes": total_jpeg, "raw_bytes": total_raw, "hotspots": hotspots}


def main() -> None:
    t0 = time.perf_counter()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    for old in DATA_DIR.glob("*.parquet"):
        old.unlink()

    workers = min(os.cpu_count() or 4, 8)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        shard_stats = list(ex.map(generate_shard, range(NUM_SHARDS)))

    total_jpeg_bytes = sum(s["jpeg_bytes"] for s in shard_stats)
    total_raw_bytes = sum(s["raw_bytes"] for s in shard_stats)
    hotspot_count = sum(s["hotspots"] for s in shard_stats)
    parquet_disk_bytes = sum(p.stat().st_size for p in DATA_DIR.glob("*.parquet"))

    avg_jpeg_kb = (total_jpeg_bytes / NUM_IMAGES) / 1024.0
    avg_raw_kb = (total_raw_bytes / NUM_IMAGES) / 1024.0
    inflation_factor = total_raw_bytes / total_jpeg_bytes
    elapsed = time.perf_counter() - t0

    stats = {
        "company": "Helios Solar Inspection",
        "num_images": NUM_IMAGES,
        "num_shards": NUM_SHARDS,
        "resolution": f"{IMG_SIZE}x{IMG_SIZE}",
        "jpeg_quality": JPEG_QUALITY,
        "hotspot_gt_count": hotspot_count,
        "total_jpeg_mb": round(total_jpeg_bytes / (1024 * 1024), 2),
        "total_parquet_mb": round(parquet_disk_bytes / (1024 * 1024), 2),
        "total_decoded_ram_mb": round(total_raw_bytes / (1024 * 1024), 2),
        "total_decoded_ram_gb": round(total_raw_bytes / (1024 ** 3), 2),
        "avg_jpeg_kb": round(avg_jpeg_kb, 2),
        "avg_decoded_kb": round(avg_raw_kb, 2),
        "inflation_factor": round(inflation_factor, 2),
        "generation_seconds": round(elapsed, 2),
    }
    (RESULTS_DIR / "dataset_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
