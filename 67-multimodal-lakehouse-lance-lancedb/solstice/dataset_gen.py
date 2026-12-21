"""Generate 2,000 real multimodal marine survey records (PNG + WAV + text + 128-d embeddings).

Stores the exact same records in both:
  1. A LanceDB multimodal lakehouse table (Lance v2 format + native FTS index)
  2. A standard Apache Parquet file (for apples-to-apples random access benchmarking)
"""
from __future__ import annotations

import io
import math
import struct
import time
import wave
from pathlib import Path

import lancedb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from PIL import Image, ImageDraw

HABITATS = [
    {
        "name": "staghorn_coral",
        "rgb": (24, 155, 148),
        "accent": (255, 142, 92),
        "audio_hz": 1450.0,
        "acoustic": "snapping_shrimp",
        "temp_base": 26.8,
        "risk_probs": [0.75, 0.20, 0.05],
        "notes_pool": [
            "Dense staghorn coral branches with active reef fish and healthy snapping shrimp chorus.",
            "Intact branching coral colony showing vibrant pigmentation and clear visibility.",
            "Healthy staghorn reef crest with strong biodiversity and steady tidal flow.",
        ],
    },
    {
        "name": "bleached_coral",
        "rgb": (218, 224, 228),
        "accent": (255, 95, 120),
        "audio_hz": 95.0,
        "acoustic": "propeller_hum",
        "temp_base": 30.6,
        "risk_probs": [0.05, 0.20, 0.75],
        "notes_pool": [
            "Severe coral bleaching event under acute thermal stress with low-frequency boat propeller noise.",
            "Paling brain and staghorn colonies showing thermal stress bleaching and sparse acoustic activity.",
            "High-risk bleaching transect with elevated surface temperature and vessel propeller disturbance.",
        ],
    },
    {
        "name": "kelp_canopy",
        "rgb": (28, 108, 72),
        "accent": (122, 206, 114),
        "audio_hz": 420.0,
        "acoustic": "parrotfish_grazing",
        "temp_base": 19.4,
        "risk_probs": [0.85, 0.13, 0.02],
        "notes_pool": [
            "Tall kelp canopy swaying in cool upwelling current with rhythmic parrotfish grazing clicks.",
            "Healthy cold-water kelp forest showing dense fronds and strong acoustic grazing activity.",
            "Cool-water kelp transect with high dissolved oxygen and zero bleaching indicators.",
        ],
    },
    {
        "name": "seagrass_meadow",
        "rgb": (48, 146, 98),
        "accent": (176, 222, 118),
        "audio_hz": 680.0,
        "acoustic": "reef_ambient",
        "temp_base": 25.2,
        "risk_probs": [0.70, 0.25, 0.05],
        "notes_pool": [
            "Broad seagrass meadow stabilizing sandy seabed with calm ambient hydrophone signature.",
            "Juvenile fish nursery across dense seagrass blades under moderate warm current.",
            "Coastal seagrass transect showing minor sediment plume after afternoon swell.",
        ],
    },
    {
        "name": "thermal_vent",
        "rgb": (42, 54, 78),
        "accent": (255, 183, 3),
        "audio_hz": 180.0,
        "acoustic": "vent_rumble",
        "temp_base": 32.1,
        "risk_probs": [0.10, 0.30, 0.60],
        "notes_pool": [
            "Shallow volcanic thermal vent plume creating localized heat anomaly and low rumble.",
            "Mineral-rich thermal seep elevating bottom temperature with adjacent coral bleaching stress.",
            "Active vent fissure monitored for thermal stress plume drift toward nearby reef wall.",
        ],
    },
]

SITES = [
    ("REEF-NORTH-01", "North Atoll"),
    ("REEF-NORTH-02", "North Atoll"),
    ("REEF-CENTRAL-01", "Central Lagoon"),
    ("REEF-CENTRAL-02", "Central Lagoon"),
    ("REEF-SOUTH-03", "South Barrier"),
    ("REEF-SOUTH-04", "South Barrier"),
]


def make_reef_png(rng: np.random.Generator, hab: dict, temp_c: float) -> tuple[bytes, np.ndarray]:
    """Render a real 128x128 RGB underwater survey PNG and return (png_bytes, 16-d visual signature)."""
    w, h = 128, 128
    base = np.array(hab["rgb"], dtype=np.float32)
    # Depth-tinted water gradient + subtle noise so every PNG has realistic compressed entropy
    yy = np.linspace(0.75, 1.15, h, dtype=np.float32)[:, None, None]
    noise = rng.normal(0, 12, size=(h, w, 3)).astype(np.float32)
    arr = np.clip(base[None, None, :] * yy + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)

    acc = hab["accent"]
    name = hab["name"]
    if name in ("staghorn_coral", "bleached_coral"):
        for _ in range(9):
            x0 = int(rng.integers(12, 116))
            y0 = int(rng.integers(70, 124))
            dx = int(rng.integers(-22, 23))
            dy = int(rng.integers(-48, -18))
            col = (242, 245, 248) if name == "bleached_coral" else acc
            draw.line((x0, y0, x0 + dx, y0 + dy), fill=col, width=4)
            draw.ellipse((x0 + dx - 4, y0 + dy - 4, x0 + dx + 4, y0 + dy + 4), fill=acc)
    elif name == "kelp_canopy":
        for _ in range(10):
            x0 = int(rng.integers(10, 118))
            draw.line((x0, 126, x0 + int(rng.integers(-16, 17)), 14), fill=acc, width=3)
    elif name == "seagrass_meadow":
        for _ in range(18):
            x0 = int(rng.integers(6, 122))
            draw.line((x0, 126, x0 + int(rng.integers(-10, 11)), int(rng.integers(44, 88))), fill=acc, width=2)
    else:
        cx = int(rng.integers(38, 90))
        draw.polygon([(cx - 24, 126), (cx, 66), (cx + 24, 126)], fill=(68, 78, 96))
        for _ in range(10):
            bx = cx + int(rng.integers(-18, 19))
            by = int(rng.integers(16, 68))
            draw.ellipse((bx - 4, by - 4, bx + 4, by + 4), fill=acc)

    # Small water-temp indicator bar in bottom-left corner
    bar_w = int(np.clip((temp_c - 18.0) / 16.0, 0.1, 1.0) * 44)
    draw.rectangle((6, 116, 6 + bar_w, 122), fill=acc)

    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    png_bytes = buf.getvalue()

    # 16-dim visual feature vector (mean/std RGB + 10 spatial brightness bins)
    final_arr = np.asarray(img, dtype=np.float32) / 255.0
    rgb_mean = final_arr.mean(axis=(0, 1))
    rgb_std = final_arr.std(axis=(0, 1))
    lum = final_arr.mean(axis=2)
    bins = np.histogram(lum, bins=10, range=(0.0, 1.0))[0].astype(np.float32)
    bins /= max(1.0, bins.sum())
    vis_feat = np.concatenate([rgb_mean, rgb_std, bins]).astype(np.float32)
    return png_bytes, vis_feat


def make_hydrophone_wav(rng: np.random.Generator, hab: dict) -> tuple[bytes, np.ndarray]:
    """Synthesize a real 0.4s 8kHz 16-bit mono PCM WAV hydrophone clip and 16-d spectral signature."""
    sr = 8000
    n = int(sr * 0.4)  # 3200 samples -> ~6.4 KB WAV
    t = np.arange(n, dtype=np.float32) / sr
    freq = hab["audio_hz"] * float(rng.uniform(0.92, 1.08))
    sig = 0.35 * np.sin(2.0 * math.pi * freq * t) + 0.15 * np.sin(2.0 * math.pi * (freq * 2.0) * t)
    sig += rng.normal(0.0, 0.08, size=n).astype(np.float32)
    if hab["acoustic"] == "snapping_shrimp":
        clicks = rng.integers(0, n, size=14)
        sig[clicks] += rng.uniform(0.45, 0.85, size=14).astype(np.float32)
    pcm = np.clip(sig, -1.0, 1.0)
    pcm16 = (pcm * 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())
    wav_bytes = buf.getvalue()

    # 16-dim spectral energy feature vector
    spec = np.abs(np.fft.rfft(pcm))[:512]
    bands = spec.reshape(16, 32).mean(axis=1).astype(np.float32)
    bands /= max(1e-6, float(np.linalg.norm(bands)))
    return wav_bytes, bands


def build_embedding(rng: np.random.Generator, hab_idx: int, vis: np.ndarray, aud: np.ndarray, risk: str) -> list[float]:
    """Build a deterministic 128-dim L2-normalized multimodal embedding."""
    vec = np.zeros(128, dtype=np.float32)
    # Habitat cluster anchor (dims 0..31)
    anchor_rng = np.random.default_rng(1000 + hab_idx * 37)
    vec[0:32] = anchor_rng.normal(0, 1.0, size=32).astype(np.float32) * 1.4
    # Visual features (dims 32..47)
    vec[32:48] = vis * 1.8
    # Audio spectral features (dims 48..63)
    vec[48:64] = aud * 1.8
    # Risk & thermal signal (dims 64..79)
    risk_val = {"LOW": -1.0, "MEDIUM": 0.2, "HIGH": 1.4}[risk]
    vec[64:80] = risk_val + rng.normal(0, 0.2, size=16).astype(np.float32)
    # Fine-grained instance variation (dims 80..127)
    vec[80:128] = rng.normal(0, 0.35, size=48).astype(np.float32)
    norm = float(np.linalg.norm(vec))
    vec = vec / max(1e-6, norm)
    return vec.tolist()


def generate_datasets(root: Path, n_rows: int = 2000, seed: int = 67) -> dict:
    """Create both LanceDB table and Parquet file with identical multimodal rows."""
    t0 = time.perf_counter()
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    lance_dir = data_dir / "solstice_lancedb"
    parquet_path = data_dir / "reef_surveys.parquet"

    rng = np.random.default_rng(seed)
    rows = []
    total_png_bytes = 0
    total_wav_bytes = 0

    for i in range(n_rows):
        hab_idx = int(rng.integers(0, len(HABITATS)))
        hab = HABITATS[hab_idx]
        site_id, region = SITES[int(rng.integers(0, len(SITES)))]
        temp_c = round(float(hab["temp_base"] + rng.normal(0, 1.1)), 2)
        depth_m = round(float(rng.uniform(3.5, 28.0)), 1)
        risk = str(rng.choice(["LOW", "MEDIUM", "HIGH"], p=hab["risk_probs"]))
        note_base = hab["notes_pool"][int(rng.integers(0, len(hab["notes_pool"])))]
        field_notes = f"{note_base} Site {site_id} at {depth_m}m depth, water temp {temp_c}C, risk {risk}."

        png_bytes, vis_feat = make_reef_png(rng, hab, temp_c)
        wav_bytes, aud_feat = make_hydrophone_wav(rng, hab)
        emb = build_embedding(rng, hab_idx, vis_feat, aud_feat, risk)

        total_png_bytes += len(png_bytes)
        total_wav_bytes += len(wav_bytes)

        rows.append({
            "record_id": f"SRV-{i:05d}",
            "row_idx": i,
            "site_id": site_id,
            "region": region,
            "depth_m": depth_m,
            "water_temp_c": temp_c,
            "habitat_class": hab["name"],
            "bleaching_risk": risk,
            "acoustic_event": hab["acoustic"],
            "captured_day": f"2026-12-{1 + (i % 20):02d}",
            "transect_km": round(float(rng.uniform(0.2, 4.8)), 2),
            "field_notes": field_notes,
            "image_png": png_bytes,
            "audio_wav": wav_bytes,
            "embedding": emb,
        })

    schema = pa.schema([
        ("record_id", pa.string()),
        ("row_idx", pa.int32()),
        ("site_id", pa.string()),
        ("region", pa.string()),
        ("depth_m", pa.float32()),
        ("water_temp_c", pa.float32()),
        ("habitat_class", pa.string()),
        ("bleaching_risk", pa.string()),
        ("acoustic_event", pa.string()),
        ("captured_day", pa.string()),
        ("transect_km", pa.float32()),
        ("field_notes", pa.string()),
        ("image_png", pa.binary()),
        ("audio_wav", pa.binary()),
        ("embedding", pa.list_(pa.float32(), 128)),
    ])
    table = pa.Table.from_pylist(rows, schema=schema)

    # 1. Write Parquet (standard 500-row groups, Snappy)
    t_pq0 = time.perf_counter()
    pq.write_table(table, parquet_path, row_group_size=500, compression="snappy")
    pq_write_ms = (time.perf_counter() - t_pq0) * 1000.0
    pq_size_mb = parquet_path.stat().st_size / (1024 * 1024)

    # 2. Write LanceDB table + native BM25 FTS index
    t_la0 = time.perf_counter()
    db = lancedb.connect(str(lance_dir))
    tbl = db.create_table("reef_surveys", data=table, mode="overwrite")
    tbl.create_fts_index("field_notes", use_tantivy=False, replace=True)
    lance_write_ms = (time.perf_counter() - t_la0) * 1000.0

    lance_size_bytes = sum(p.stat().st_size for p in lance_dir.rglob("*") if p.is_file())
    lance_size_mb = lance_size_bytes / (1024 * 1024)

    elapsed = time.perf_counter() - t0
    return {
        "n_rows": n_rows,
        "total_png_mb": round(total_png_bytes / (1024 * 1024), 2),
        "total_wav_mb": round(total_wav_bytes / (1024 * 1024), 2),
        "parquet_size_mb": round(pq_size_mb, 2),
        "lance_size_mb": round(lance_size_mb, 2),
        "parquet_write_ms": round(pq_write_ms, 2),
        "lance_write_ms": round(lance_write_ms, 2),
        "total_gen_sec": round(elapsed, 2),
        "parquet_path": str(parquet_path),
        "lancedb_path": str(lance_dir),
    }


if __name__ == "__main__":
    summary = generate_datasets(Path(__file__).resolve().parent.parent)
    print(summary)
