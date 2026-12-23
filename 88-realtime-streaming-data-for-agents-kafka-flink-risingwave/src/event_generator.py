"""Deterministic event stream generator for VeloGrid Freight & Fleet (Lesson 88).

Generates a realistic 24-hour operational timeline with:
  - fleet.telemetry events (hub/dock status flips, voltage drops, queue spikes)
  - hub.inventory_state events (bay capacity & freeze flags)
  - ops.incident_notes (unstructured live dispatcher & driver notes)
  - 60 operational agent decision tasks (Exp 1: Batch vs Micro-Batch vs Streaming)
  - 30 cascading multi-signal anomaly & fraud-burst scenarios (Exp 2: Stateful vs Stateless)
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

HUBS = ["HUB-NORTH", "HUB-EAST", "HUB-WEST", "HUB-SOUTH", "HUB-CENTRAL", "HUB-PORT"]
DOCKS = ["D1", "D2", "D3", "D4"]

INCIDENT_TEMPLATES = [
    (
        "OUTAGE",
        "CRITICAL",
        "{hub} Dock {dock} inverter tripped to {volts}V; fast-charging offline, reroute EV vans to {alt_hub}.",
        "REROUTE_TO_{alt_hub}",
    ),
    (
        "CONGESTION",
        "HIGH",
        "{hub} Dock {dock} automated sorter jammed with queue depth {queue}; hold express dispatch and divert to {alt_hub}.",
        "DIVERT_EXPRESS_{alt_hub}",
    ),
    (
        "FRAUD_BURST",
        "CRITICAL",
        "Security alert at {hub}: {count} rapid address-override requests on Account {acct} from unverified relay; freeze parcel release.",
        "FREEZE_ACCOUNT_{acct}",
    ),
    (
        "WEATHER_CORRIDOR",
        "HIGH",
        "Flash flooding reported on {hub} south approach road; divert cold-chain vans to {alt_hub} via Corridor B.",
        "DIVERT_CORRIDOR_B_{alt_hub}",
    ),
    (
        "RECOVERY",
        "INFO",
        "{hub} Dock {dock} inverter replaced and verified at 240V; normal EV charging and parcel loading resumed.",
        "RESUME_NORMAL_{hub}",
    ),
]


def generate_dataset(seed: int = 88) -> dict[str, Any]:
    rng = random.Random(seed)
    base_ts = 1766448000.0  # 2025-12-23 00:00:00 UTC (simulated 24h day)

    # Track ground-truth live state per hub across the 24-hour timeline
    hub_state: dict[str, dict[str, Any]] = {
        h: {
            "status": "OPEN",
            "active_action": f"NORMAL_OPS_{h}",
            "volts": 240.0,
            "queue_depth": 3,
            "last_change_ts": base_ts,
            "active_note_id": None,
        }
        for h in HUBS
    }

    telemetry_events: list[dict[str, Any]] = []
    incident_notes: list[dict[str, Any]] = []
    exp1_tasks: list[dict[str, Any]] = []

    # Baseline morning health notes at t=0 so batch snapshots have an initial clean state
    for idx, hub in enumerate(HUBS):
        note_id = f"NOTE-BASE-{idx+1:03d}"
        note = {
            "note_id": note_id,
            "event_ts": base_ts + idx * 5.0,
            "hub_id": hub,
            "dock_id": "D1",
            "category": "BASELINE",
            "severity": "INFO",
            "note_text": f"{hub} morning pre-shift inspection passed: all 4 EV docks at 240V, queue depth 3, normal operations.",
            "expected_action": f"NORMAL_OPS_{hub}",
        }
        incident_notes.append(note)
        hub_state[hub]["active_note_id"] = note_id
        telemetry_events.append({
            "event_id": f"TEL-BASE-{idx+1:03d}",
            "event_ts": base_ts + idx * 5.0,
            "hub_id": hub,
            "dock_id": "D1",
            "dock_status": "OPEN",
            "inverter_volts": 240.0,
            "queue_depth": 3,
            "signal_type": "HEARTBEAT",
        })

    # Generate 60 realistic operational timeline intervals across 24 hours (every ~22 minutes)
    # Mix of:
    # - 18 steady-state normal checks (where batch also gets it right)
    # - 42 live state flips / incident notes arriving 15s to 20min before an agent query
    task_id = 0
    note_seq = 100
    tel_seq = 100

    for slot in range(60):
        slot_ts = base_ts + 900.0 + slot * 1380.0  # spaced across the 24h day
        hub = HUBS[slot % len(HUBS)]
        alt_hub = HUBS[(slot + 2) % len(HUBS)]
        dock = DOCKS[slot % len(DOCKS)]
        acct = f"AC-{8800 + slot}"

        # Decide if this slot has a live state flip right before the agent decision
        is_live_change = (slot % 10) not in (0, 5, 9)  # 42 live changes, 18 steady-state

        if is_live_change:
            # Choose how many seconds before the agent query the live event fires
            # Some fire within last 10-45 min (missed by hourly or daily batch)
            # Most fire within last 10-300 seconds (real-time operational burst)
            lead_sec = rng.choice([8, 15, 25, 40, 75, 120, 180, 290, 480, 900, 1500])
            ev_ts = slot_ts - lead_sec

            tpl_idx = slot % 4  # OUTAGE, CONGESTION, FRAUD_BURST, WEATHER_CORRIDOR
            cat, sev, tpl, act_tpl = INCIDENT_TEMPLATES[tpl_idx]
            volts = rng.choice([186.0, 192.0, 198.0]) if cat == "OUTAGE" else 239.0
            queue = rng.choice([14, 17, 21]) if cat == "CONGESTION" else 5
            count = rng.choice([9, 12, 16])

            note_seq += 1
            nid = f"NOTE-{note_seq:04d}"
            text = tpl.format(hub=hub, dock=dock, volts=int(volts), alt_hub=alt_hub, queue=queue, count=count, acct=acct)
            expected_action = act_tpl.format(hub=hub, alt_hub=alt_hub, acct=acct)
            new_status = "OFFLINE" if cat in ("OUTAGE", "FRAUD_BURST") else "CONGESTED"

            incident_notes.append({
                "note_id": nid,
                "event_ts": ev_ts,
                "hub_id": hub,
                "dock_id": dock,
                "category": cat,
                "severity": sev,
                "note_text": text,
                "expected_action": expected_action,
            })

            tel_seq += 1
            telemetry_events.append({
                "event_id": f"TEL-{tel_seq:04d}",
                "event_ts": ev_ts,
                "hub_id": hub,
                "dock_id": dock,
                "dock_status": new_status,
                "inverter_volts": volts,
                "queue_depth": queue,
                "signal_type": cat,
            })

            hub_state[hub].update({
                "status": new_status,
                "active_action": expected_action,
                "volts": volts,
                "queue_depth": queue,
                "last_change_ts": ev_ts,
                "active_note_id": nid,
            })

            query = {
                "OUTAGE": f"Can EV van VG-{400+slot} fast-charge at {hub} Dock {dock} right now, or should we reroute?",
                "CONGESTION": f"Should we dispatch express parcels through {hub} Dock {dock} or divert?",
                "FRAUD_BURST": f"Is Account {acct} at {hub} cleared for immediate high-value parcel release?",
                "WEATHER_CORRIDOR": f"Is the {hub} south approach corridor open for cold-chain vans right now?",
            }[cat]
        else:
            # Steady-state recovery or normal check
            if hub_state[hub]["status"] != "OPEN":
                # Recover back to normal at the previous hour boundary so hourly batch sees it too
                rec_ts = (slot_ts // 3600.0) * 3600.0 - 120.0
                if rec_ts < base_ts + 60:
                    rec_ts = slot_ts - 60.0
                note_seq += 1
                nid = f"NOTE-{note_seq:04d}"
                incident_notes.append({
                    "note_id": nid,
                    "event_ts": rec_ts,
                    "hub_id": hub,
                    "dock_id": dock,
                    "category": "RECOVERY",
                    "severity": "INFO",
                    "note_text": f"{hub} Dock {dock} cleared and verified at 240V; normal EV charging and parcel loading resumed.",
                    "expected_action": f"NORMAL_OPS_{hub}",
                })
                tel_seq += 1
                telemetry_events.append({
                    "event_id": f"TEL-{tel_seq:04d}",
                    "event_ts": rec_ts,
                    "hub_id": hub,
                    "dock_id": dock,
                    "dock_status": "OPEN",
                    "inverter_volts": 240.0,
                    "queue_depth": 4,
                    "signal_type": "RECOVERY",
                })
                hub_state[hub].update({
                    "status": "OPEN",
                    "active_action": f"NORMAL_OPS_{hub}",
                    "volts": 240.0,
                    "queue_depth": 4,
                    "last_change_ts": rec_ts,
                    "active_note_id": nid,
                })
            query = f"What is the current operational status and dispatch instruction for {hub} Dock {dock}?"

        task_id += 1
        exp1_tasks.append({
            "task_id": f"TASK-{task_id:03d}",
            "query_ts": slot_ts,
            "hub_id": hub,
            "dock_id": dock,
            "query": query,
            "ground_truth_status": hub_state[hub]["status"],
            "ground_truth_action": hub_state[hub]["active_action"],
            "ground_truth_note_id": hub_state[hub]["active_note_id"],
            "last_state_change_ts": hub_state[hub]["last_change_ts"],
            "is_live_change": is_live_change,
        })

    # Experiment 2: 30 cascading multi-signal anomaly & fraud-burst scenarios
    # 15 TRUE cascading anomalies (3+ correlated weak signals within a 5-min window + operator note)
    # 15 FALSE positives / benign single-signal noise (e.g. 1 brief voltage blip or 1 normal retry)
    exp2_scenarios: list[dict[str, Any]] = []
    for i in range(30):
        t0 = base_ts + 50000.0 + i * 600.0
        hub = HUBS[i % len(HUBS)]
        is_cascade = i < 15
        events = []
        if is_cascade:
            kind = ["BROWNOUT_CASCADE", "FRAUD_VELOCITY_BURST", "SORTER_STALL_CASCADE"][i % 3]
            if kind == "BROWNOUT_CASCADE":
                events = [
                    {"ts": t0 + 10, "hub_id": hub, "signal": "VOLTAGE_DIP", "val": 212.0, "severity": "WARN"},
                    {"ts": t0 + 65, "hub_id": hub, "signal": "HANDSHAKE_RETRY", "val": 3, "severity": "WARN"},
                    {"ts": t0 + 140, "hub_id": hub, "signal": "QUEUE_SPIKE", "val": 11, "severity": "WARN"},
                    {"ts": t0 + 185, "hub_id": hub, "signal": "NOTE_MATCH", "val": 1, "severity": "HIGH",
                     "note": f"{hub} technician smells ozone near dock transformer; load shedding imminent."},
                ]
            elif kind == "FRAUD_VELOCITY_BURST":
                events = [
                    {"ts": t0 + 15, "hub_id": hub, "signal": "ADDR_OVERRIDE", "val": 1, "severity": "WARN"},
                    {"ts": t0 + 55, "hub_id": hub, "signal": "NEW_RELAY_IP", "val": 1, "severity": "WARN"},
                    {"ts": t0 + 110, "hub_id": hub, "signal": "ADDR_OVERRIDE", "val": 2, "severity": "WARN"},
                    {"ts": t0 + 170, "hub_id": hub, "signal": "HIGH_VALUE_SKU", "val": 4200, "severity": "HIGH",
                     "note": f"{hub} fraud desk flags repeated address changes on high-value electronics order."},
                ]
            else:
                events = [
                    {"ts": t0 + 20, "hub_id": hub, "signal": "BELT_SLIP", "val": 1, "severity": "WARN"},
                    {"ts": t0 + 80, "hub_id": hub, "signal": "SCANNER_MISS", "val": 6, "severity": "WARN"},
                    {"ts": t0 + 155, "hub_id": hub, "signal": "QUEUE_SPIKE", "val": 13, "severity": "WARN"},
                    {"ts": t0 + 200, "hub_id": hub, "signal": "NOTE_MATCH", "val": 1, "severity": "HIGH",
                     "note": f"{hub} sorter diverter arm grinding; express parcels piling up on belt 2."},
                ]
        else:
            # Benign single-signal noise or spread > 15 min apart (not a 5-min cascade)
            kind = "BENIGN_NOISE"
            if i % 2 == 0:
                # Single isolated warn signal (e.g. one voltage blip, immediately normal)
                events = [
                    {"ts": t0 + 40, "hub_id": hub, "signal": "VOLTAGE_DIP", "val": 216.0, "severity": "WARN"},
                    {"ts": t0 + 90, "hub_id": hub, "signal": "HEARTBEAT", "val": 240.0, "severity": "INFO"},
                ]
            else:
                # Two unrelated weak events separated by 18 minutes (outside 5-min window)
                events = [
                    {"ts": t0 - 1100, "hub_id": hub, "signal": "HANDSHAKE_RETRY", "val": 1, "severity": "WARN"},
                    {"ts": t0 + 120, "hub_id": hub, "signal": "HEARTBEAT", "val": 240.0, "severity": "INFO"},
                    {"ts": t0 + 180, "hub_id": hub, "signal": "BELT_SLIP", "val": 1, "severity": "WARN"},
                ]

        exp2_scenarios.append({
            "scenario_id": f"SCEN-{i+1:02d}",
            "hub_id": hub,
            "eval_ts": t0 + 210,
            "kind": kind,
            "ground_truth_anomaly": is_cascade,
            "events": events,
        })

    telemetry_events.sort(key=lambda e: e["event_ts"])
    incident_notes.sort(key=lambda e: e["event_ts"])

    return {
        "company": "VeloGrid Freight & Fleet",
        "base_ts": base_ts,
        "hubs": HUBS,
        "telemetry_events": telemetry_events,
        "incident_notes": incident_notes,
        "exp1_tasks": exp1_tasks,
        "exp2_scenarios": exp2_scenarios,
    }


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "data" / "velogrid_stream_dataset.json"
    ds = generate_dataset(88)
    out.write_text(json.dumps(ds, indent=2), encoding="utf-8")
    print(f"Generated {len(ds['telemetry_events'])} telemetry events, {len(ds['incident_notes'])} notes, {len(ds['exp1_tasks'])} Exp1 tasks, {len(ds['exp2_scenarios'])} Exp2 scenarios.")
