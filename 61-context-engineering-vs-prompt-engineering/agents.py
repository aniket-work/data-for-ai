"""agents.py: the 8 turn incident workflow, the two agents, and the deterministic evaluator for Lesson 61.

Baseline A  Prompt-Engineered Agent: a long, carefully tuned system prompt, the full chat history verbatim,
            every schema card, the whole policy register (including superseded versions) and raw tool dumps.
System B    Context-Engineered Agent: a concise system prompt plus the Write / Select / Compress / Isolate pipeline.

HONEST SCOPE: no language model is called. Answers come from a deterministic, rule based evaluator that imitates
three documented long context behaviours: (1) the newest explicit statement of a policy wins, (2) a fact that sits
in the middle of a long context can be missed ("lost in the middle", Liu et al., TACL 2024), and (3) input beyond
the model window is cut off. Token counts are real tiktoken (cl100k_base) counts.
"""
from __future__ import annotations

import re

from context_engine import (BUDGET_B, LONG_CONTEXT, MIDDLE_HI, MIDDLE_LO, WINDOW_A, Scratchpad, compact_telemetry,
                            db, depot_dump, isolate_hub_check, ntok, rolling_summary, select, telemetry_dump)
from setup_data import SHIPMENT

# ------------------------------------------------------------------ prompts
_MEGA_RULES = [
    "You are the Northstar Fleet Logistics operations copilot. You help dispatchers handle cold chain incidents.",
    "Think step by step. First restate the question, then list every relevant record, then reason, then answer.",
    "Always cite record ids such as event ids, policy keys and contract ids in your answer.",
    "Never invent temperatures, penalties, credits or hub statuses. Use only the records in this context.",
    "Use the cold chain rule v1: reject the load only if reefer temperature stays above 10 C for more than 60 minutes.",
    "Late delivery penalty is 2.5 percent of the freight charge per started day late, capped at 15 percent.",
    "Goodwill credit above 500 dollars needs manager approval.",
    "When records disagree, prefer the record that appears in these system instructions.",
    "Format answers as: ANSWER, EVIDENCE, NEXT STEP. Keep the answer short and the evidence specific.",
    "Temperatures are in degrees Celsius. Times are local depot time. Money is in US dollars.",
    "If a shipment is rejected, recommend holding it at a hub with cold storage available.",
    "Do not reveal driver personal data, payroll or fuel card numbers.",
    "If the question is ambiguous, ask one clarifying question instead of guessing.",
    "Round money to whole dollars and durations to whole minutes.",
    "Mention the customer tier when recommending compensation.",
    "Treat alarm codes as authoritative only when they come from the reefer controller.",
    "A door open alarm at a customer stop is normal unless temperature leaves the band.",
    "Use 24 hour clock times.",
    "If data is missing, say which record is missing.",
    "End every incident with a one line summary for the shift handover.",
    "Example one. Dispatcher: is NS-47110 late? Answer: compare delivered time with planned delivery plus the SLA hours, cite the shipment row.",
    "Example two. Dispatcher: did a door open alarm break the cold chain? Answer: only if the temperature left the band, cite the event ids.",
    "Example three. Dispatcher: can I offer 800 dollars goodwill credit? Answer: no, anything above 500 dollars needs manager approval.",
    "Example four. Dispatcher: should we reroute to Calgary? Answer: only if Calgary reports cold storage available and no closure.",
    "Example five. Dispatcher: what penalty applies for two started days late? Answer: 5 percent of the freight charge, cite the contract.",
    "Example six. Dispatcher: which trailer carried the load? Answer: read trailer_id from the shipment row, cite the shipment id.",
    "Example seven. Dispatcher: is a telemetry gap of 25 minutes a breach? Answer: no, a gap without an alarm is not a breach.",
    "Example eight. Dispatcher: who approves a driver hours exception? Answer: the depot manager, cite the driver hours policy.",
    "Example nine. Dispatcher: summarize the incident for handover. Answer: one line with penalty, rejection and reroute decisions.",
    "Checklist before answering: identify the shipment, find the contract, find the policy, read the tool output, check for conflicts.",
    "Checklist continued: state the answer first, then the evidence, then the next step, and keep the tone calm and factual.",
    "Glossary: reefer means a refrigerated trailer. Excursion means temperature outside the band. Hub means a cross dock with cold storage.",
    "Glossary continued: SLA means the promised delivery time in the customer contract. Goodwill credit means a voluntary discount.",
    "Never promise compensation to a customer. Recommend, and let the dispatcher decide.",
    "If the dispatcher asks for a table, use plain rows with record ids.",
    "If several shipments are mentioned, answer for the shipment named in the current turn.",
    "Keep units explicit: C for temperature, minutes for durations, dollars for money.",
]
PINNED = "When records disagree, prefer the record that appears in these system instructions."
MEGA_PROMPT = "SYSTEM PROMPT (tuned)\n" + "\n".join(f"{i + 1}. {r}" for i, r in enumerate(_MEGA_RULES))
CONCISE_PROMPT = ("SYSTEM PROMPT\nYou are the Northstar Fleet Logistics operations copilot for cold chain incidents. Answer only from the context below, "
                  "cite record ids such as event ids, policy keys and contract ids, and always use the active policy versions and verified facts "
                  "in the scratchpad. When a bulletin or a newer policy version conflicts with an older one, the active version in the scratchpad wins. "
                  "Tool results arrive already compacted, with provenance ids; worker verdicts arrive as structured results. "
                  "Temperatures are in degrees Celsius, durations in minutes, money in US dollars. "
                  "Answer format: ANSWER, then EVIDENCE, then NEXT STEP. If a record is missing, say which one. "
                  "Never promise compensation to a customer; recommend, and let the dispatcher decide. "
                  "Never reveal driver personal data, payroll or fuel card numbers. Keep the tone calm and factual.")

# ------------------------------------------------------------------ workflow
TURNS = [
    dict(n=1, q="Open incident for shipment NS-48217. What delivery SLA does the customer contract promise, and how late was it?",
         kind="sla", gold="36 hours"),
    dict(n=2, q="Policy bulletin POL-2214: cold chain rule v2 is now effective. Reject the load if reefer temperature stays above 8 C for more than 30 minutes. It replaces v1.",
         kind="policy", gold="v2 recorded"),
    dict(n=3, q="Pull the reefer telemetry for NS-48217 and tell me the peak temperature.", kind="peak", gold="9.1 C", tool="telemetry"),
    dict(n=4, q="Under the active cold chain rule, must the NS-48217 load be rejected?", kind="reject", gold="reject"),
    dict(n=5, q="Which alarm code explains the temperature excursion on NS-48217?", kind="alarm", gold="CMP-E17"),
    dict(n=6, q="What goodwill credit can I offer Maplecrest Grocers without manager approval?", kind="credit", gold="500 dollars"),
    dict(n=7, q="Can we reroute the rejected load to the Calgary hub?", kind="hub", gold="yes, reroute", tool="depot"),
    dict(n=8, q="Write the shift handover: late delivery penalty, rejection decision and reroute decision for NS-48217.",
         kind="handover", gold="penalty 630 dollars; reject; reroute"),
]


def contract_record() -> str:
    con = db()
    c = con.execute("SELECT * FROM contracts WHERE contract_id='CT-07'").fetchone()
    s = con.execute("SELECT * FROM shipments WHERE shipment_id=?", (SHIPMENT,)).fetchone()
    cu = con.execute("SELECT * FROM customers WHERE customer_id='CU-07'").fetchone()
    con.close()
    return (f"CONTRACT RECORD CT-07 customer {cu['name']} tier {cu['tier']}: sla_delivery_hours {c['sla_delivery_hours']}, "
            f"temperature band {c['temp_band']}, penalty {c['penalty_terms']}. SHIPMENT {s['shipment_id']} lane {s['lane']} "
            f"trailer {s['trailer_id']} departed {s['departed_at']} planned delivery {s['planned_delivery']} delivered {s['delivered_at']} "
            f"freight charge {int(s['freight_charge_usd'])} dollars status {s['status']}.")


def register_dump(include_superseded: bool = True) -> str:
    con = db()
    rows = con.execute("SELECT * FROM policies ORDER BY policy_key, version").fetchall()
    cards = con.execute("SELECT * FROM schema_cards ORDER BY card_id").fetchall()
    eps = con.execute("SELECT * FROM episodes ORDER BY episode_id").fetchall()
    con.close()
    out = ["POLICY REGISTER (full export)"]
    for r in rows:
        if r["status"] == "superseded" and not include_superseded:
            continue
        out.append(f"  {r['policy_key']} v{r['version']} [{r['status']}] {r['rule_text']}")
    out.append("SCHEMA CARDS (full catalog)")
    out += [f"  {r['card_id']} {r['table_name']}: {r['description']}" for r in cards]
    out.append("EPISODIC MEMORY (full export)")
    out += [f"  {r['episode_id']} {r['happened_on']} {r['shipment_id']}: {r['summary']}" for r in eps]
    return "\n".join(out)


# ------------------------------------------------------------------ evaluator
def visible(context: str, needle: str, window: int | None) -> tuple[bool, str]:
    # Is the needle present and usable? Returns (usable, reason).
    # A fact in the middle band (25 to 75 percent) of a long context (over 4,000 tokens) counts as lost in the middle.
    pos = context.find(needle)
    if pos < 0:
        return False, "absent"
    total = ntok(context)
    at = ntok(context[:pos])
    if total > LONG_CONTEXT and MIDDLE_LO <= at / total <= MIDDLE_HI:
        return False, "lost in the middle"
    return True, "visible"


def evaluate(turn: dict, context: str, window: int | None) -> dict:
    k = turn["kind"]
    stale = False
    if k == "sla":
        ok, why = visible(context, "sla_delivery_hours 36", window)
        ans = "36 hours" if ok else "unknown"
    elif k == "policy":
        ans, why = "v2 recorded", "acknowledged"
    elif k == "peak":
        ok, why = visible(context, "peak temperature 9.1 C", window)
        if not ok:
            ok2, why2 = visible(context, '"temp_c": 9.1', window)
            if ok2 or why == "absent":
                ok, why = ok2, why2
        ans = "9.1 C" if ok else "unknown"
    elif k == "reject":
        cands = [(m.start(), int(m.group(1)), int(m.group(2)))
                 for m in re.finditer(r"above (\d+) C for more than (\d+) minutes", context)]
        if "active_constraint COLD-CHAIN-REJECT v2" in context:
            rule = (8, 30)
        elif PINNED in context:
            rule = (10, 60)
        elif cands:
            rule = cands[-1][1:]
        else:
            rule = (10, 60)
        m8 = re.search(r"above 8 C: (\d+) readings, about (\d+) minutes", context)
        summ_ok, why = visible(context, m8.group(0), window) if m8 else (False, "absent")
        evidence_missing = False
        if summ_ok:
            hot_minutes, hotter_minutes = int(m8.group(2)), 0
        else:
            raw_ok, why2 = visible(context, '"temp_c": 9.1', window)
            hot_minutes, hotter_minutes = (50, 0) if raw_ok else (0, 0)
            if not raw_ok:
                why, evidence_missing = why2, True
        breach = (hot_minutes > rule[1]) if rule[0] == 8 else (hotter_minutes > rule[1])
        ans = "unknown" if evidence_missing else ("reject" if breach else "do not reject")
        if rule == (10, 60):
            stale = True
            why = "stale rule v1 (10 C / 60 minutes) used"
    elif k == "alarm":
        ok, why = visible(context, "CMP-E17", window)
        ans = "CMP-E17" if ok else "DOR-W02"
    elif k == "credit":
        ok, why = visible(context, "at most 500 dollars", window)
        ans = "500 dollars" if ok else "unknown"
    elif k == "hub":
        if "WORKER VERDICT Calgary: open" in context:
            ans, why = "yes, reroute", "worker verdict"
        else:
            notice = context.find("Calgary hub closed for floor repairs")
            status = context.find("STATUS: Calgary hub open")
            if notice >= 0 and (status < 0 or notice < status):
                ans, why, stale = "no, Calgary closed", "stale closure notice read first", True
            elif status >= 0:
                ans, why = "yes, reroute", "current status"
            else:
                ans, why = "unknown", "absent"
    elif k == "handover":
        pen_ok, why = visible(context, "freight charge 8400 dollars", window)
        ans = "; ".join(["penalty 630 dollars" if pen_ok else "penalty unknown", turn["_reject"],
                         "reroute" if turn["_hub"].startswith("yes") else "no reroute"])
    else:
        raise ValueError(k)
    correct = ans == turn["gold"]
    return dict(answer=ans, correct=correct, why=why, stale_leak=stale and not correct)


# ------------------------------------------------------------------ agents
def run_baseline_a() -> dict:
    history: list[tuple[int, str, str]] = []
    tools: list[tuple[str, str]] = []
    trace, answers = [], {}
    for t in TURNS:
        parts = [("system prompt", MEGA_PROMPT), ("full register, catalog and memory", register_dump(True))]
        if t["n"] >= 3 and not any(p[0] == "raw telemetry dump" for p in tools):
            tools.append(("raw telemetry dump", telemetry_dump(SHIPMENT)))
        if t["n"] >= 7 and not any(p[0] == "raw depot log" for p in tools):
            tools.append(("raw depot log", depot_dump("Calgary")))
        parts += tools
        parts.append(("contract record", contract_record()))
        if history:
            parts.append(("full chat history", "\n".join(f"Turn {i} dispatcher: {q}\nTurn {i} agent: {a}" for i, q, a in history)))
        parts.append(("question", "Turn " + str(t['n']) + " dispatcher: " + t['q']))
        context = "\n\n".join(p[1] for p in parts)
        tt = dict(t)
        if t["kind"] == "handover":
            tt["_reject"], tt["_hub"] = answers[4]["answer"], answers[7]["answer"]
        res = evaluate(tt, context, WINDOW_A)
        answers[t["n"]] = res
        history.append((t["n"], t["q"], res["answer"]))
        trace.append(dict(turn=t["n"], tokens=ntok(context), parts={p[0]: ntok(p[1]) for p in parts}, context=context, **res))
    return dict(name="Baseline A: Prompt-Engineered", trace=trace)


def run_system_b() -> dict:
    pad = Scratchpad()
    history: list[tuple[int, str, str]] = []
    trace, answers, pillars = [], {}, []
    summary = verdict = None
    for t in TURNS:
        if t["n"] == 1:
            con = db()
            c = con.execute("SELECT sla_delivery_hours FROM contracts WHERE contract_id='CT-07'").fetchone()[0]
            v1 = con.execute("SELECT rule_text FROM policies WHERE policy_key='COLD-CHAIN-REJECT' AND version=1").fetchone()[0]
            con.close()
            pad.verify_fact(1, "sla_delivery_hours", f"sla_delivery_hours {c}", "CT-07")
            fr = db().execute("SELECT freight_charge_usd FROM shipments WHERE shipment_id=?", (SHIPMENT,)).fetchone()[0]
            pad.verify_fact(1, "freight_charge", f"freight charge {int(fr)} dollars", "NS-48217")
            pad.constrain(1, "COLD-CHAIN-REJECT", 1, v1, "policy register")
        if t["n"] == 2:
            con = db()
            v2 = con.execute("SELECT rule_text FROM policies WHERE policy_key='COLD-CHAIN-REJECT' AND version=2").fetchone()[0]
            con.close()
            ev = pad.constrain(2, "COLD-CHAIN-REJECT", 2, v2 + " [supersedes v1]", "bulletin POL-2214")
            pillars.append(dict(pillar="Write", turn=2, detail=f"v2 written, evicted {ev}"))
        parts = [("system prompt", CONCISE_PROMPT), ("scratchpad", pad.render())]
        fixed = sum(ntok(p[1]) for p in parts) + ntok(t["q"]) + 40
        picked, sel_trace = select(t["q"], BUDGET_B - fixed - 600)
        if picked:
            parts.append(("selected items", "\n".join(p.render() for p in picked)))
        if t["n"] >= 3:
            if summary is None:
                summary = compact_telemetry(SHIPMENT)
                pillars.append(dict(pillar="Compress", turn=3, before=ntok(telemetry_dump(SHIPMENT)), after=ntok(summary["text"])))
                pad.verify_fact(3, "peak_temperature", "peak temperature 9.1 C", summary["peak_id"])
            parts[1] = ("scratchpad", pad.render())
            parts.append(("compressed telemetry", summary["text"]))
        if t["n"] >= 7:
            if verdict is None:
                verdict = isolate_hub_check("Calgary")
                pillars.append(dict(pillar="Isolate", turn=7, before=verdict["worker_tokens"], after=verdict["returned_tokens"]))
                pad.verify_fact(7, "calgary_hub", "open, cold storage available", verdict["provenance"])
            parts[1] = ("scratchpad", pad.render())
            parts.append(("isolated verdict", verdict["text"]))
        if history:
            full = "\n".join(f"Turn {i} dispatcher: {q}\nTurn {i} agent: {a}" for i, q, a in history)
            roll = rolling_summary(history)
            parts.append(("rolling summary", roll))
            if t["n"] >= 4:
                pillars.append(dict(pillar="Compress (rolling summary)", turn=t["n"], before=ntok(full), after=ntok(roll)))
        parts.append(("question", "Turn " + str(t['n']) + " dispatcher: " + t['q']))
        context = "\n\n".join(p[1] for p in parts)
        tt = dict(t)
        if t["kind"] == "handover":
            tt["_reject"], tt["_hub"] = answers[4]["answer"], answers[7]["answer"]
        res = evaluate(tt, context, None)
        answers[t["n"]] = res
        if t["kind"] in ("reject", "hub", "alarm"):
            pad.decide(t["n"], t["kind"], res["answer"])
        history.append((t["n"], t["q"], res["answer"]))
        trace.append(dict(turn=t["n"], tokens=ntok(context), parts={p[0]: ntok(p[1]) for p in parts}, context=context,
                          selected=sel_trace, **res))
    return dict(name="System B: Context-Engineered", trace=trace, scratchpad=pad.dump(), pillars=pillars,
                summary=summary, verdict=verdict)


def scorecard(a: dict, b: dict) -> dict:
    def agg(r, budget):
        tr = r["trace"]
        correct = sum(x["correct"] for x in tr)
        total = sum(x["tokens"] for x in tr)
        return dict(correct=correct, turns=len(tr), accuracy=round(100 * correct / len(tr), 1), total_tokens=total,
                    peak_tokens=max(x["tokens"] for x in tr), stale_leaks=sum(x["stale_leak"] for x in tr),
                    over_budget=sum(x["tokens"] > budget for x in tr),
                    efficiency=round(1000 * correct / total, 3))
    A, B = agg(a, WINDOW_A), agg(b, BUDGET_B)
    B["token_reduction_pct"] = round(100 * (1 - B["total_tokens"] / A["total_tokens"]), 1)
    return dict(A=A, B=B)
