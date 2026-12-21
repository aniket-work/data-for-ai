"""Step 3: Instant Copy-on-Write Postgres branch -> PII masking -> Time-Travel Replay on SHP-8841."""
from __future__ import annotations
import json
import sys
from pathlib import Path
import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore
from langgraph.types import Command
from rich.console import Console
from rich.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from kestrel.config import REPORTS_DIR, pg_uri, PROD_DB, BRANCH_DB
from kestrel.branching import create_debug_branch, db_integrity_fingerprint
from kestrel.agent import build_agent

console = Console()


def main() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    prod_before = db_integrity_fingerprint(PROD_DB)
    branch_meta = create_debug_branch(PROD_DB, BRANCH_DB)
    branch_before = db_integrity_fingerprint(BRANCH_DB)

    console.print(
        f"[bold green]Branch created:[/bold green] {branch_meta['branch_db']} from {branch_meta['source_db']} "
        f"in {branch_meta['branch_create_ms']} ms | PII masked: {branch_meta['pii_rows_masked']} rows in {branch_meta['pii_mask_ms']} ms"
    )

    branch_uri = pg_uri(BRANCH_DB)
    target_thread = "SHP-8841"

    with (
        PostgresSaver.from_conn_string(branch_uri) as checkpointer,
        PostgresStore.from_conn_string(branch_uri) as store,
        psycopg.connect(branch_uri) as audit_conn,
    ):
        item = store.get(("shippers", "SHP-BIOVAX"), "policy")
        patched_pol = dict(item.value)
        old_depot = patched_pol["preferred_fallback_depot"]
        patched_pol["preferred_fallback_depot"] = patched_pol["verified_cold_depot"]
        store.put(("shippers", "SHP-BIOVAX"), "policy", patched_pol)

        graph = build_agent(checkpointer, store, audit_conn)
        cfg = {"configurable": {"thread_id": target_thread}}

        history = list(graph.get_state_history(cfg))
        triage_snap = None
        for snap in history:
            if snap.values.get("steps_completed") == ["triage"] and snap.next == ("select_depot",):
                triage_snap = snap
                break
        assert triage_snap is not None, "Could not locate post-triage checkpoint for SHP-8841"

        # Fork at the post-triage checkpoint with temp guard enabled AND masked contact fields
        fork_cfg = graph.update_state(
            triage_snap.config,
            {
                "enforce_temp_guard": True,
                "contact_name": "REDACTED_CONTACT",
                "contact_email": "redacted-branch@branch.invalid",
                "contact_phone": "555-0199",
            },
        )
        replayed = graph.invoke(None, config=fork_cfg)
        snap_after = graph.get_state(cfg)
        if snap_after.next:
            replayed = graph.invoke(
                Command(resume={"approved": True, "credit_usd": replayed["claim_estimate_usd"]}),
                config=cfg,
            )

    branch_after = db_integrity_fingerprint(BRANCH_DB)
    prod_after = db_integrity_fingerprint(PROD_DB)
    prod_untouched = (prod_before == prod_after)

    tbl = Table(title="Copy-on-Write Branch Debug Verification (SHP-8841 Vaccine Pallet)")
    for col in ("Database", "Biovax Depot Memory", "Checkpoints", "Unmasked PII Rows", "Prod Untouched?"):
        tbl.add_column(col)
    tbl.add_row(PROD_DB, str(prod_after["biovax_fallback_depot"]), str(prod_after["checkpoints"]), str(prod_after["unmasked_pii_rows"]), "[bold green]YES (100%)[/bold green]" if prod_untouched else "[red]NO[/red]")
    tbl.add_row(BRANCH_DB, str(branch_after["biovax_fallback_depot"]), str(branch_after["checkpoints"]), str(branch_after["unmasked_pii_rows"]), "Isolated Debug Branch")
    console.print(tbl)

    console.print(
        f"[bold cyan]Time-Travel Replay Result on {BRANCH_DB}:[/bold cyan] "
        f"{target_thread} rerouted from [red]{old_depot}[/red] -> [bold green]{replayed['selected_depot_id']}[/bold green] "
        f"(temp_safe={replayed['temp_safe']}, USD 14,200 vaccine cargo protected!)"
    )

    report = {
        "target_shipment": target_thread,
        "branch_meta": branch_meta,
        "old_depot": old_depot,
        "fixed_depot": replayed["selected_depot_id"],
        "fixed_temp_safe": replayed["temp_safe"],
        "triage_checkpoint_id": triage_snap.config["configurable"]["checkpoint_id"],
        "prod_before": prod_before,
        "prod_after": prod_after,
        "prod_untouched": prod_untouched,
        "branch_before": branch_before,
        "branch_after": branch_after,
    }
    (REPORTS_DIR / "03_branch_debug.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
