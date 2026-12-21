"""Step 1: Run 12 Kestrel Freight exception workflows with LangGraph PostgresSaver + PostgresStore.
Demonstrates durable checkpointing, mid-run crash recovery, and human-in-the-loop interrupt/resume."""
from __future__ import annotations
import json
import sys
import time
from pathlib import Path
import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore
from langgraph.types import Command
from rich.console import Console
from rich.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kestrel.config import DATA_DIR, REPORTS_DIR, pg_uri, PROD_DB
from kestrel.memory import init_operational_tables, seed_shipper_memory
from kestrel.agent import build_agent

console = Console()


def reset_prod_schema(uri: str) -> None:
    with psycopg.connect(uri, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")


def main() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    uri = pg_uri(PROD_DB)
    reset_prod_schema(uri)

    shipments = json.loads((DATA_DIR / "shipments.json").read_text())
    crash_ids = {s["shipment_id"] for s in shipments if s.get("simulate_crash")}

    t_start = time.perf_counter()
    results = []
    crashes_recovered = 0
    human_interrupts = 0

    with (
        PostgresSaver.from_conn_string(uri) as checkpointer,
        PostgresStore.from_conn_string(uri) as store,
        psycopg.connect(uri) as audit_conn,
    ):
        checkpointer.setup()
        store.setup()
        init_operational_tables(audit_conn)
        seeded = seed_shipper_memory(store)

        graph = build_agent(checkpointer, store, audit_conn, crash_once_ids=crash_ids)

        for shp in shipments:
            cfg = {"configurable": {"thread_id": shp["shipment_id"]}}
            crashed = False
            interrupted = False

            try:
                out = graph.invoke(shp, config=cfg)
            except RuntimeError as exc:
                crashed = True
                crashes_recovered += 1
                console.print(f"[yellow]CRASH RECOVERED[/yellow] {shp['shipment_id']}: {exc}")
                # Resume directly from the last PostgresSaver checkpoint (pass None as input!)
                out = graph.invoke(None, config=cfg)

            # Check if paused at human_approval interrupt()
            state_snap = graph.get_state(cfg)
            if state_snap.next:
                interrupted = True
                human_interrupts += 1
                out = graph.invoke(
                    Command(resume={"approved": True, "credit_usd": shp["claim_estimate_usd"]}),
                    config=cfg,
                )

            history = list(graph.get_state_history(cfg))
            results.append({
                "shipment_id": shp["shipment_id"],
                "shipper_id": shp["shipper_id"],
                "cargo": shp["cargo"],
                "temp_class": shp["temp_class"],
                "selected_depot_id": out["selected_depot_id"],
                "temp_safe": out["temp_safe"],
                "approval_decision": out["approval_decision"],
                "approved_credit_usd": out["approved_credit_usd"],
                "crashed_and_recovered": crashed,
                "human_interrupted": interrupted,
                "checkpoint_count": len(history),
            })

    total_ms = round((time.perf_counter() - t_start) * 1000, 2)
    unsafe = [r for r in results if not r["temp_safe"]]

    tbl = Table(title="Kestrel Freight — Production Agent Run (PostgresSaver + PostgresStore)")
    for col in ("Shipment", "Shipper", "Depot", "Temp Safe", "Decision", "Credit", "Ckpts"):
        tbl.add_column(col)
    for r in results:
        safe_str = "[green]YES[/green]" if r["temp_safe"] else "[bold red]NO (BUG!)[/bold red]"
        tbl.add_row(
            r["shipment_id"], r["shipper_id"], r["selected_depot_id"],
            safe_str, r["approval_decision"], f"${r['approved_credit_usd']:.0f}", str(r["checkpoint_count"])
        )
    console.print(tbl)
    console.print(
        f"[bold]Summary:[/bold] {len(results)} shipments | {seeded} policies in PostgresStore | "
        f"{crashes_recovered} crashes recovered from checkpoint | {human_interrupts} human approvals resumed | "
        f"[red]{len(unsafe)} unsafe routing bugs[/red] | {total_ms} ms"
    )

    report = {
        "shipments_processed": len(results),
        "policies_seeded": seeded,
        "crashes_recovered": crashes_recovered,
        "human_interrupts_resumed": human_interrupts,
        "unsafe_routing_count": len(unsafe),
        "total_elapsed_ms": total_ms,
        "results": results,
    }
    (REPORTS_DIR / "01_prod_run.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
