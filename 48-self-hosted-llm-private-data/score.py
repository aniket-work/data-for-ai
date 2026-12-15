"""Score every redaction method against the gold list of personal details.

leaked     = a gold detail still readable after redaction (the number that matters)
over       = a harmless detail (visit date, invoice, pain score, exercise) wrongly blacked out
usage: python score.py runs/q4_llm.jsonl [more runs ...]
"""
import json, re, sys
from pathlib import Path
from rich.console import Console
from rich.table import Table
from common import load_notes, redact, hybrid, TYPES
from pii_regex import regex_find

NOTES = {n["id"]: n for n in load_notes()}

def still_readable(g, red):
    """Strict check: a name counts as leaked if ANY word of it is still readable (a surname alone identifies),
    an address if its street part is still readable, everything else if the exact text is."""
    t = g["text"].lower()
    if t in red:
        return True
    if g["type"] == "NAME":
        return any(re.search(r"\b" + re.escape(w) + r"\b", red) for w in re.findall(r"[a-z][a-z'-]{2,}", t))
    if g["type"] == "ADDRESS":
        return t.split(",")[0] in red
    return False

def score(rows):
    per_type = {t: [0, 0] for t in TYPES}  # caught, total
    leaked_notes, over, leaks = 0, 0, []
    for nid, items in rows.items():
        n = NOTES[nid]
        red = redact(n["text"], items).lower()
        leak = False
        for g in n["gold"]:
            per_type[g["type"]][1] += 1
            if still_readable(g, red):
                leak = True
                leaks.append((nid, g["type"], g["text"]))
            else:
                per_type[g["type"]][0] += 1
        leaked_notes += leak
        over += sum(1 for t in n["not_pii"] if t.lower() not in red)
    caught = sum(c for c, _ in per_type.values()); total = sum(t for _, t in per_type.values())
    return {"recall": round(100 * caught / total, 1), "clean_notes": len(rows) - leaked_notes,
            "notes": len(rows), "over_redactions": over,
            "per_type": {t: round(100 * c / tot, 1) for t, (c, tot) in per_type.items()}, "leaks": leaks}

def load_llm(path):
    rows = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    return {r["id"]: r["items"] for r in rows}, rows

if __name__ == "__main__":
    out = {"regex": score({i: regex_find(n["text"]) for i, n in NOTES.items()})}
    for p in sys.argv[1:]:
        name = Path(p).stem.replace("_llm", "")
        llm, raw = load_llm(p)
        out[f"{name} llm"] = score(llm)
        hyb = {i: hybrid(NOTES[i]["text"], it, regex_find(NOTES[i]["text"])) for i, it in llm.items()}
        out[f"{name} hybrid"] = score(hyb)
        out[f"{name} llm"]["avg_out_tokens"] = round(sum(r["usage"].get("completion_tokens", 0) for r in raw) / len(raw))
        out[f"{name} llm"]["avg_in_tokens"] = round(sum(r["usage"].get("prompt_tokens", 0) for r in raw) / len(raw))
    Path("runs").mkdir(exist_ok=True)
    json.dump(out, open("runs/scorecard.json", "w"), indent=1)
    con = Console(width=150)
    t = Table(title="PII redaction on 40 synthetic notes (higher recall, fewer leaks is better)")
    for c in ["method", "caught", "notes fully clean", "harmless details blacked out"] + ["NAME", "ADDRESS", "DOB"]:
        t.add_column(c, justify="right")
    for k, v in out.items():
        t.add_row(k, f"{v['recall']}%", f"{v['clean_notes']}/{v['notes']}", str(v["over_redactions"]),
                  f"{v['per_type']['NAME']}%", f"{v['per_type']['ADDRESS']}%", f"{v['per_type']['DOB']}%")
    con.print(t)
