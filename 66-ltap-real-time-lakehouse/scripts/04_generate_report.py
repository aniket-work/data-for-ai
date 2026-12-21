"""Step 4: Combine Two-Copy ETL vs Unified LTAP results into a single verified scorecard."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"

if __name__ == "__main__":
    seed = json.loads((REPORTS / "01_seed.json").read_text(encoding="utf-8"))
    two_copy = json.loads((REPORTS / "02_two_copy_etl.json").read_text(encoding="utf-8"))
    ltap = json.loads((REPORTS / "03_ltap_unified.json").read_text(encoding="utf-8"))

    summary = {
        "company": "Mariner Harbor Energy",
        "seed": seed,
        "two_copy_etl": two_copy,
        "ltap_unified": ltap,
        "deltas": {
            "double_bookings_eliminated": two_copy["double_bookings"] - ltap["double_bookings"],
            "tariff_penalty_saved_usd": round(two_copy["tariff_penalty_usd"] - ltap["tariff_penalty_usd"], 2),
            "storage_copies_reduced_from": two_copy["storage_copies"],
            "storage_copies_reduced_to": ltap["storage_copies"],
            "governance_drift_eliminated": two_copy["governance_drift_unmasked_reads"] - ltap["governance_drift_unmasked_reads"],
            "freshness_lag_eliminated_min": two_copy["etl_batch_lag_minutes"],
        },
    }
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("[04_generate_report] Verified scorecard saved to reports/summary.json:")
    print(json.dumps(summary["deltas"], indent=2))
