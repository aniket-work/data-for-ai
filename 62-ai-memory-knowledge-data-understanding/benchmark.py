"""Rich CLI benchmark for Clearbrook Medical Supply:
Compare Memory-Only vs Data-Only vs Unified 3-Layer Agent across 8 hospital-supply tasks.

Usage:
  python benchmark.py layers       # Compare the three architectural layers
  python benchmark.py inspect T1   # Deep-dive one task across all three agents
  python benchmark.py conflicts    # Show every layer conflict caught and resolved
  python benchmark.py scorecard    # Full 8-task head-to-head scorecard
"""
from __future__ import annotations
import sys
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box
from layers import KnowledgeLayer, LiveDataLayer, MemoryLayer
from agents import DataOnlyAgent, MemoryOnlyAgent, TASKS, UnifiedThreeLayerAgent

console = Console(width=118)

SKY = "#60A5FA"
ORCHID = "#E879F9"
SLATE = "#94A3B8"


def run_all():
    mem = MemoryLayer()
    kg = KnowledgeLayer()
    live = LiveDataLayer()
    agents = [MemoryOnlyAgent(mem), DataOnlyAgent(live), UnifiedThreeLayerAgent(mem, kg, live)]
    results = {a.name: [a.run(t) for t in TASKS] for a in agents}
    return agents, results


def show_layers():
    t = Table(
        title="[bold #60A5FA]Three Distinct Layers: Why Memory != Knowledge != Live Data[/]",
        box=box.ROUNDED, border_style=SKY, header_style="bold #F8FAFC on #1E293B", show_lines=True,
    )
    t.add_column("Layer", style="bold #60A5FA", width=22)
    t.add_column("What It Holds", width=28)
    t.add_column("Volatility & Scope", width=22)
    t.add_column("Failure When Misused", style="#E879F9", width=36)

    t.add_row(
        "L1: AI Memory\n(Episodic/Procedural)",
        "Past chats, user preferences, dock cutoffs, prior incident notes",
        "Per-account/session;\ndecays & supersedes",
        "Storing stock or prices here causes stale-fact leaks (e.g. 420 vs 12 cases)",
    )
    t.add_row(
        "L2: Org Knowledge\n(Semantic Graph)",
        "FDA substitutions, $10k dual signoff, 90d expiry floor, vendor tiers",
        "Shared, versioned\n(ontology v2026.4)",
        "Skipping this lets SQL pick cheap non-sterile gloves for surgical kits",
    )
    t.add_row(
        "L3: Live Data\n(Operational SQL)",
        "Current warehouse stock, open POs, live unit prices, lot expiries",
        "Real-time ERP truth;\nchanges every minute",
        "Querying only SQL ignores clinical rules & customer delivery windows",
    )
    console.print(t)


def show_inspect(task_id: str):
    task_id = task_id.upper()
    task = next((t for t in TASKS if t["id"] == task_id), None)
    if not task:
        console.print(f"[bold red]Unknown task {task_id}. Use T1..T8.[/]")
        sys.exit(1)

    _, results = run_all()
    console.print(Panel(
        f"[bold #F8FAFC]{task['id']}: {task['title']}[/]\n"
        f"[{SLATE}]Question:[/] {task['question']}\n"
        f"[{SLATE}]Required Layers:[/] [bold {SKY}]{', '.join(task['required_layers'])}[/]",
        border_style=SKY, title="[bold #E879F9]Task Deep Dive[/]",
    ))

    t = Table(box=box.ROUNDED, border_style=SKY, header_style="bold #F8FAFC on #1E293B", show_lines=True)
    t.add_column("Agent", style="bold", width=16)
    t.add_column("Verdict", width=10)
    t.add_column("Response & Provenance", width=82)

    for name in ["Memory-Only", "Data-Only", "Unified 3-Layer"]:
        r = next(x for x in results[name] if x.task_id == task_id)
        verdict = f"[bold {SKY}]PASS[/]" if r.passed else f"[bold {ORCHID}]FAIL[/]"
        prov = "  ".join(f"[{SKY}][{p.layer}:{p.source_id}][/]" for p in r.provenance)
        body = f"{r.answer}"
        if prov:
            body += f"\n[{SLATE}]Sources:[/] {prov}"
        if r.failure_reason:
            body += f"\n[{ORCHID}]Why it failed:[/] {r.failure_reason}"
        for c in r.conflicts:
            body += f"\n[bold {ORCHID}]Conflict Resolved:[/] {c.winning_layer} overrode {c.losing_layer} ({c.rule})"
        t.add_row(name, verdict, body)
    console.print(t)


def show_conflicts():
    _, results = run_all()
    uni = results["Unified 3-Layer"]
    t = Table(
        title="[bold #60A5FA]Explicit Layer-Conflict Resolutions (Unified 3-Layer Agent)[/]",
        box=box.ROUNDED, border_style=ORCHID, header_style="bold #F8FAFC on #1E293B", show_lines=True,
    )
    t.add_column("Task", style="bold #60A5FA", width=6)
    t.add_column("Topic", width=22)
    t.add_column("Losing Claim (Blocked)", style="#E879F9", width=36)
    t.add_column("Winning Truth (Used)", style="#60A5FA", width=44)

    for r in uni:
        for c in r.conflicts:
            t.add_row(r.task_id, c.topic, f"{c.losing_layer}\n{c.losing_claim}", f"{c.winning_layer}\n{c.winning_fact}")
    console.print(t)


def show_scorecard():
    _, results = run_all()
    t = Table(
        title="[bold #60A5FA]Head-to-Head Scorecard: 8 Hospital-Supply Tasks (Clearbrook Medical Supply)[/]",
        box=box.ROUNDED, border_style=SKY, header_style="bold #F8FAFC on #1E293B", show_lines=True,
    )
    t.add_column("Task", style="bold", width=38)
    t.add_column("Memory-Only", justify="center", width=18)
    t.add_column("Data-Only", justify="center", width=18)
    t.add_column("Unified 3-Layer", justify="center", width=18)

    def fmt(r):
        if r.passed:
            return f"[bold {SKY}]PASS[/]"
        tags = []
        if r.stale_leak:
            tags.append("STALE")
        if r.policy_violation:
            tags.append("POLICY")
        if r.preference_miss:
            tags.append("PREF")
        tag_str = "+".join(tags) if tags else "MISSING"
        return f"[bold {ORCHID}]FAIL ({tag_str})[/]"

    for idx, task in enumerate(TASKS):
        t.add_row(
            f"{task['id']}: {task['title']}",
            fmt(results["Memory-Only"][idx]),
            fmt(results["Data-Only"][idx]),
            fmt(results["Unified 3-Layer"][idx]),
        )
    console.print(t)

    s = Table(
        title="[bold #E879F9]Summary Metrics (Deterministic Local Eval: SQLite + Knowledge Graph, No External LLM)[/]",
        box=box.ROUNDED, border_style=ORCHID, header_style="bold #F8FAFC on #1E293B",
    )
    s.add_column("Agent", style="bold", width=18)
    s.add_column("Tasks Passed", justify="center", width=15)
    s.add_column("Stale-Fact Leaks", justify="center", width=18)
    s.add_column("Policy Violations", justify="center", width=18)
    s.add_column("Preference Misses", justify="center", width=18)
    s.add_column("Provenance", justify="center", width=15)

    for name in ["Memory-Only", "Data-Only", "Unified 3-Layer"]:
        rs = results[name]
        passed = sum(r.passed for r in rs)
        stale = sum(r.stale_leak for r in rs)
        pol = sum(r.policy_violation for r in rs)
        pref = sum(r.preference_miss for r in rs)
        prov = sum(1 for r in rs if len(r.provenance) > 0)
        style = f"bold {SKY}" if name == "Unified 3-Layer" else f"{ORCHID}"
        s.add_row(
            f"[{style}]{name}[/]",
            f"[{style}]{passed} / {len(rs)}[/]",
            str(stale),
            str(pol),
            str(pref),
            f"{prov} / {len(rs)}",
        )
    console.print(s)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scorecard"
    if cmd == "layers":
        show_layers()
    elif cmd == "inspect":
        show_inspect(sys.argv[2] if len(sys.argv) > 2 else "T1")
    elif cmd == "conflicts":
        show_conflicts()
    elif cmd == "scorecard":
        show_scorecard()
    else:
        print("Usage: python benchmark.py [layers | inspect T1..T8 | conflicts | scorecard]")
        sys.exit(1)
