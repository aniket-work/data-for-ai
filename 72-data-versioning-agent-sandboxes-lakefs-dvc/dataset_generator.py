"""
Vespera Maritime Logistics — Cold-Chain Container Telemetry Dataset Generator
Deterministic 50,000-row Parquet dataset for AI risk-classification training.
"""
from pathlib import Path
import hashlib
import numpy as np
import pandas as pd

VESSELS = [
    "MV-BOREALIS", "MV-ALTAIR", "MV-CASPIAN", "MV-SOLSTICE",
    "MV-ORION", "MV-HALCYON", "MV-PELAGIC", "MV-MERIDIAN",
    "MV-NORTHSTAR", "MV-CORALIS", "MV-TRITON", "MV-VANGUARD",
]
PORTS = ["RTM", "SIN", "HAM", "BUS", "ANT", "SAV", "VAN", "YOK"]
CARGO_SPECS = {
    "vaccines":       (-19.5, 0.7),
    "frozen_seafood": (-20.0, 0.9),
    "biologics":      (4.5,   1.1),
    "fresh_produce":  (2.8,   0.8),
    "specialty_chem": (13.0,  1.2),
}
CARGO_NAMES = list(CARGO_SPECS.keys())


def build_telemetry(n_rows: int = 50_000, start_id: int = 1, seed: int = 72) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ids = [f"VSP-{i:06d}" for i in range(start_id, start_id + n_rows)]
    vessels = rng.choice(VESSELS, size=n_rows)
    ports = rng.choice(PORTS, size=n_rows)
    cargos = rng.choice(CARGO_NAMES, size=n_rows, p=[0.20, 0.22, 0.24, 0.18, 0.16])

    temps = np.empty(n_rows, dtype=np.float64)
    for cname, (mu, sigma) in CARGO_SPECS.items():
        mask = cargos == cname
        temps[mask] = rng.normal(mu, sigma, size=int(mask.sum()))
    temps = np.round(temps, 2)

    humidity = np.round(rng.uniform(42.0, 84.0, size=n_rows), 1)
    seal_intact = rng.random(n_rows) > 0.06

    # Deterministic risk_class label assignment
    risk = np.full(n_rows, "normal", dtype=object)
    drift_mask = rng.random(n_rows) < 0.12
    risk[drift_mask] = "temp_drift"
    temps[drift_mask] = np.round(temps[drift_mask] + rng.uniform(3.5, 7.5, size=int(drift_mask.sum())), 2)
    risk[~seal_intact] = "seal_breach"
    urgent_mask = (~seal_intact) & drift_mask
    # Ensure ~4% reroute_urgent
    extra_urgent = rng.random(n_rows) < 0.035
    risk[urgent_mask | extra_urgent] = "reroute_urgent"

    return pd.DataFrame({
        "record_id": ids,
        "vessel_code": vessels,
        "port_code": ports,
        "cargo_class": cargos,
        "temp_c": temps,
        "humidity_pct": humidity,
        "seal_intact": seal_intact,
        "risk_class": risk,
    })


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


if __name__ == "__main__":
    out_dir = Path(__file__).parent / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    df = build_telemetry(50_000, start_id=1, seed=72)
    p = out_dir / "fleet_telemetry.parquet"
    df.to_parquet(p, index=False)
    print(f"GENERATED {p} rows={len(df):,} bytes={p.stat().st_size:,} sha256={sha256_file(p)[:16]}")
    print("CLASS_DIST:", df["risk_class"].value_counts().to_dict())
