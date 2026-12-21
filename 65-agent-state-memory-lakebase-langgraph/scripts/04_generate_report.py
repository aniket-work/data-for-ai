"""Step 4: Consolidate all verified outputs into reports/summary.json."""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"


def main() -> None:
    r1 = json.loads((REPORTS / "01_prod_run.json").read_text())
    r2 = json.loads((REPORTS / "02_lakehouse_sync.json").read_text())
    r3 = json.loads((REPORTS / "03_branch_debug.json").read_text())

    summary = {
        "company": "Kestrel Freight",
        "shipments_processed": r1["shipments_processed"],
        "crashes_recovered": r1["crashes_recovered"],
        "human_interrupts_resumed": r1["human_interrupts_resumed"],
        "unsafe_routing_bugs_found": r1["unsafe_routing_count"],
        "prod_run_ms": r1["total_elapsed_ms"],
        "sync_elapsed_ms": r2["first_sync"]["sync_elapsed_ms"],
        "audit_events_synced": r2["first_sync"]["audit_rows_synced_delta"],
        "checkpoints_synced": r2["first_sync"]["checkpoints_synced_total"],
        "memory_entries_synced": r2["first_sync"]["memory_entries_synced_total"],
        "second_sync_delta": r2["idempotent_second_sync"]["audit_rows_synced_delta"],
        "duckdb_analytics_ms": r2["analytics"]["duckdb_query_ms"],
        "total_approved_claims_usd": r2["analytics"]["total_approved_claims_usd"],
        "branch_create_ms": r3["branch_meta"]["branch_create_ms"],
        "pii_mask_ms": r3["branch_meta"]["pii_mask_ms"],
        "pii_rows_masked": r3["branch_meta"]["pii_rows_masked"],
        "bug_shipment": r3["target_shipment"],
        "old_depot": r3["old_depot"],
        "fixed_depot": r3["fixed_depot"],
        "fixed_temp_safe": r3["fixed_temp_safe"],
        "prod_untouched": r3["prod_untouched"],
        "prod_checkpoints": r3["prod_after"]["checkpoints"],
        "branch_checkpoints": r3["branch_after"]["checkpoints"],
    }
    (REPORTS / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
