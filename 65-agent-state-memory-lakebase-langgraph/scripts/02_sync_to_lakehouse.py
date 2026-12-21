"""Step 2: Sync operational Postgres tables -> Parquet Lakehouse + run DuckDB analytics."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from rich.console import Console
from rich.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kestrel.config import LAKEHOUSE_DIR, REPORTS_DIR
from kestrel.sync_lakehouse import sync_postgres_to_lakehouse, run_lakehouse_analytics

console = Console()


def main() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    # Clean previous parquet files for reproducible demo run
    if LAKEHOUSE_DIR.exists():
        for p in LAKEHOUSE_DIR.glob("*.parquet"):
            p.unlink()

    sync_info = sync_postgres_to_lakehouse()
    # Second incremental sync should transfer 0 delta rows (watermark idempotency proof)
    sync_second = sync_postgres_to_lakehouse()
    analytics = run_lakehouse_analytics()

    console.print(
        f"[bold cyan]Synced Tables -> Parquet Lakehouse:[/bold cyan] "
        f"{sync_info['audit_rows_synced_delta']} audit events, "
        f"{sync_info['checkpoints_synced_total']} checkpoints, "
        f"{sync_info['memory_entries_synced_total']} memory entries in {sync_info['sync_elapsed_ms']} ms "
        f"(2nd watermark sync: {sync_second['audit_rows_synced_delta']} delta rows)"
    )

    tbl = Table(title="Lakehouse Offline Audit (DuckDB on Synced Parquet — Zero Load on Live Postgres)")
    for col in ("Shipper", "Shipments", "Total Claims", "Unsafe Routes"):
        tbl.add_column(col)
    for row in analytics["by_shipper"]:
        bad = f"[bold red]{row['unsafe_routes']}[/bold red]" if row["unsafe_routes"] else "[green]0[/green]"
        tbl.add_row(row["shipper_id"], str(row["shipments"]), f"${row['total_claims_usd']:.0f}", bad)
    console.print(tbl)

    if analytics["unsafe_shipments"]:
        console.print("[bold red]Lakehouse Audit Alert — Unsafe Cold-Chain Routing Detected:[/bold red]")
        for u in analytics["unsafe_shipments"]:
            console.print(f"  -> {u['shipment_id']} ({u['shipper_id']}) routed to {u['depot_id']} | details={u['details']}")

    report = {
        "first_sync": sync_info,
        "idempotent_second_sync": sync_second,
        "analytics": analytics,
    }
    (REPORTS_DIR / "02_lakehouse_sync.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
