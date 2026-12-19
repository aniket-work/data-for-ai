"""context_engine.py: the Context Engineering Engine for Lesson 61. Four pillars:

  WRITE     Scratchpad: typed session state (decisions, active_constraints, verified_facts) persisted in SQLite,
            outside the raw chat log. New policy versions supersede older ones, which are evicted.
  SELECT    token budgeted assembler: always keeps the scratchpad, then pulls only the top K schema cards,
            policy rules and episodic facts that match the current turn, until the budget is spent.
  COMPRESS  deterministic tool output compactor (400 row reefer log -> 6 line verified summary with provenance
            event ids) and a rolling conversation summarizer for older turns.
  ISOLATE   a scoped worker window that reads a noisy diagnostic log on its own and returns only a structured
            verdict (with provenance) to the main context.

Token counts are REAL tiktoken counts (cl100k_base encoding). There is no LLM anywhere in this project.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass

import tiktoken

from setup_data import DB, RUNS

ENC = tiktoken.get_encoding("cl100k_base")
BUDGET_B = 1500          # System B: strict per turn context budget
WINDOW_A = 12000         # Baseline A: the stuffed context overflows past this model window
LONG_CONTEXT = 4000      # above this, a fact buried in the middle counts as lost in the middle
MIDDLE_LO, MIDDLE_HI = 0.25, 0.75
TOP_K = 3


def ntok(text: str) -> int:
    return len(ENC.encode(text))


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


# ---------------------------------------------------------------- WRITE
class Scratchpad:
    # Typed session state persisted outside the chat log.

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(RUNS, "scratchpad.db")
        if os.path.exists(self.path):
            os.remove(self.path)
        self.con = sqlite3.connect(self.path)
        self.con.executescript("""
        CREATE TABLE decisions(turn INTEGER, key TEXT, value TEXT);
        CREATE TABLE active_constraints(key TEXT PRIMARY KEY, version INTEGER, value TEXT, source TEXT, written_turn INTEGER);
        CREATE TABLE verified_facts(key TEXT PRIMARY KEY, value TEXT, provenance TEXT, written_turn INTEGER);
        CREATE TABLE superseded(key TEXT, version INTEGER, value TEXT, superseded_by INTEGER, turn INTEGER);
        """)

    def decide(self, turn: int, key: str, value: str):
        self.con.execute("INSERT INTO decisions VALUES (?,?,?)", (turn, key, value))
        self.con.commit()

    def constrain(self, turn: int, key: str, version: int, value: str, source: str) -> list:
        # Write an active constraint. An older version of the same key is moved to superseded (evicted).
        evicted = []
        cur = self.con.execute("SELECT version, value FROM active_constraints WHERE key=?", (key,)).fetchone()
        if cur and cur[0] < version:
            self.con.execute("INSERT INTO superseded VALUES (?,?,?,?,?)", (key, cur[0], cur[1], version, turn))
            evicted.append((key, cur[0]))
        if not cur or cur[0] < version:
            self.con.execute("INSERT OR REPLACE INTO active_constraints VALUES (?,?,?,?,?)", (key, version, value, source, turn))
        self.con.commit()
        return evicted

    def verify_fact(self, turn: int, key: str, value: str, provenance: str):
        self.con.execute("INSERT OR REPLACE INTO verified_facts VALUES (?,?,?,?)", (key, value, provenance, turn))
        self.con.commit()

    def render(self) -> str:
        lines = ["SCRATCHPAD (typed session state)"]
        for k, v, p, t in self.con.execute("SELECT key, value, provenance, written_turn FROM verified_facts ORDER BY key"):
            lines.append(f"  verified_fact {k} = {v} [{p}] (turn {t})")
        for k, ver, v, s in self.con.execute("SELECT key, version, value, source FROM active_constraints ORDER BY key"):
            lines.append(f"  active_constraint {k} v{ver} = {v} [{s}]")
        for t, k, v in self.con.execute("SELECT turn, key, value FROM decisions ORDER BY rowid"):
            lines.append(f"  decision turn {t}: {k} = {v}")
        return "\n".join(lines)

    def dump(self) -> dict:
        q = lambda s: [list(r) for r in self.con.execute(s)]
        return dict(verified_facts=q("SELECT key, value, provenance, written_turn FROM verified_facts ORDER BY key"),
                    active_constraints=q("SELECT key, version, value, source, written_turn FROM active_constraints ORDER BY key"),
                    decisions=q("SELECT turn, key, value FROM decisions ORDER BY rowid"),
                    superseded=q("SELECT key, version, value, superseded_by, turn FROM superseded ORDER BY rowid"))


# ---------------------------------------------------------------- SELECT
STOP = set("the a an of for to is are was were what which did do does we our on in at and or with by be it this that "
           "can may should how many much from has have had will would any all me my you your".split())


def terms(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}


@dataclass
class Item:
    kind: str
    ident: str
    text: str
    score: float = 0.0

    def render(self) -> str:
        return f"[{self.kind} {self.ident}] {self.text}"


def candidates() -> list[Item]:
    con = db()
    out = []
    for r in con.execute("SELECT card_id, table_name, description FROM schema_cards ORDER BY card_id"):
        out.append(Item("schema_card", r["card_id"], f"{r['table_name']}: {r['description']}"))
    for r in con.execute("SELECT policy_key, version, rule_text, status, topic FROM policies WHERE status='active' ORDER BY policy_key"):
        out.append(Item("policy", f"{r['policy_key']} v{r['version']}", r["rule_text"] + " keywords: " + r["topic"]))
    for r in con.execute("SELECT episode_id, happened_on, shipment_id, summary FROM episodes ORDER BY episode_id"):
        out.append(Item("episode", r["episode_id"], f"{r['happened_on']} {r['shipment_id']}: {r['summary']}"))
    con.close()
    return out


def select(question: str, budget_left: int, top_k: int = TOP_K) -> tuple[list[Item], list[dict]]:
    # Hybrid selection: keyword overlap (lexical) plus a metadata kind boost, top K per kind, within the budget.
    qt = terms(question)
    boost = {"policy": 1.0, "schema_card": 0.6, "episode": 0.4}
    scored = []
    for it in candidates():
        overlap = len(qt & terms(it.text + " " + it.ident))
        it.score = overlap + (boost[it.kind] if overlap else 0.0)
        scored.append(it)
    scored.sort(key=lambda x: (-x.score, x.kind, x.ident))
    picked, trace, per_kind = [], [], {}
    for it in scored:
        if it.score <= 0 or per_kind.get(it.kind, 0) >= top_k:
            continue
        cost = ntok(it.render())
        if cost > budget_left:
            trace.append(dict(kind=it.kind, id=it.ident, score=round(it.score, 2), tokens=cost, kept=False, why="budget"))
            continue
        picked.append(it)
        per_kind[it.kind] = per_kind.get(it.kind, 0) + 1
        budget_left -= cost
        trace.append(dict(kind=it.kind, id=it.ident, score=round(it.score, 2), tokens=cost, kept=True, why="selected"))
    return picked, trace


# ---------------------------------------------------------------- COMPRESS
def telemetry_dump(shipment: str) -> str:
    con = db()
    rows = [dict(r) for r in con.execute("SELECT * FROM reefer_telemetry WHERE shipment_id=? ORDER BY event_id", (shipment,))]
    con.close()
    return json.dumps(rows, indent=1)


def compact_telemetry(shipment: str) -> dict:
    # Collapse the raw reefer log into a 6 line summary that keeps every alarm code and its provenance ids.
    con = db()
    rows = [dict(r) for r in con.execute("SELECT * FROM reefer_telemetry WHERE shipment_id=? ORDER BY event_id", (shipment,))]
    con.close()
    hot = [r for r in rows if r["temp_c"] > 8.0]
    hotter = [r for r in rows if r["temp_c"] > 10.0]
    alarms: dict[str, list] = {}
    for r in rows:
        if r["alarm_code"]:
            alarms.setdefault(r["alarm_code"], []).append(r["event_id"])
    peak = max(rows, key=lambda r: r["temp_c"])
    span = lambda rs: len(rs) * 5 if rs else 0   # n readings, one every 5 minutes, cover n * 5 minutes
    lines = [
        f"TELEMETRY SUMMARY shipment {shipment}: {len(rows)} readings, {rows[0]['recorded_at']} to {rows[-1]['recorded_at']}, provenance {rows[0]['event_id']}..{rows[-1]['event_id']}",
        f"  peak temperature {peak['temp_c']} C at {peak['event_id']} ({peak['recorded_at']})",
        f"  above 8 C: {len(hot)} readings, about {span(hot)} minutes, {hot[0]['event_id'] if hot else 'none'}..{hot[-1]['event_id'] if hot else 'none'}",
        f"  above 10 C: {len(hotter)} readings, about {span(hotter)} minutes",
        "  alarm codes: " + "; ".join(f"{k} at {', '.join(v)}" for k, v in sorted(alarms.items())),
        f"  door open readings: {sum(r['door_open'] for r in rows)} ({', '.join(r['event_id'] for r in rows if r['door_open'])})",
    ]
    return dict(text="\n".join(lines), lines=lines, rows=len(rows), hot=len(hot), hot_minutes=span(hot),
                hotter=len(hotter), peak=peak["temp_c"], peak_id=peak["event_id"], alarms=alarms,
                hot_ids=[r["event_id"] for r in hot])


SHORT_Q = {1: "SLA for NS-48217", 2: "bulletin: cold chain rule v2", 3: "peak temperature", 4: "reject the load?",
           5: "alarm code", 6: "goodwill credit cap", 7: "reroute to Calgary?", 8: "handover"}


def rolling_summary(history: list[tuple[int, str, str]], keep_last: int = 2) -> str:
    # Older turns collapse to one line each; the last keep_last turns stay verbatim.
    if len(history) <= keep_last:
        return "\n".join(f"Turn {t} dispatcher: {q}\nTurn {t} agent: {a}" for t, q, a in history)
    old, recent = history[:-keep_last], history[-keep_last:]
    lines = ["EARLIER TURNS (rolling summary)"] + [f"  turn {t}: {SHORT_Q.get(t, q)} -> {a}" for t, q, a in old]
    lines += [f"Turn {t} dispatcher: {q}\nTurn {t} agent: {a}" for t, q, a in recent]
    return "\n".join(lines)


# ---------------------------------------------------------------- ISOLATE
def depot_dump(hub: str) -> str:
    con = db()
    rows = [dict(r) for r in con.execute("SELECT * FROM depot_events WHERE hub=? ORDER BY log_id", (hub,))]
    con.close()
    return json.dumps(rows, indent=1)


def isolate_hub_check(hub: str) -> dict:
    # Worker with its own scoped window: reads the noisy diagnostic log, keeps the LATEST status line,
    # and returns only a structured verdict. The raw log never enters the main context.
    con = db()
    rows = [dict(r) for r in con.execute("SELECT * FROM depot_events WHERE hub=? ORDER BY logged_at, log_id", (hub,))]
    con.close()
    worker_window = depot_dump(hub)
    status = [r for r in rows if "STATUS:" in r["message"] or "NOTICE:" in r["message"]]
    latest = status[-1]
    verdict = dict(hub=hub, open=("open" in latest["message"]), cold_storage_available=("cold storage available" in latest["message"]),
                   as_of=latest["logged_at"], provenance=latest["log_id"], superseded=[r["log_id"] for r in status[:-1]],
                   lines_scanned=len(rows))
    verdict["text"] = (f"WORKER VERDICT {hub}: {'open' if verdict['open'] else 'closed'}, "
                       f"{'cold storage available' if verdict['cold_storage_available'] else 'cold storage unavailable'}, "
                       f"as of {verdict['as_of']} [{verdict['provenance']}]; superseded notice {', '.join(verdict['superseded'])}")
    verdict["worker_tokens"] = ntok(worker_window)
    verdict["returned_tokens"] = ntok(verdict["text"])
    return verdict
