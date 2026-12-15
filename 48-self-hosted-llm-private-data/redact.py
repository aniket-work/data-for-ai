"""Redact PII from the synthetic notes with one method and save the results.

usage: python redact.py --method regex|llm|hybrid [--out runs/q4_llm.jsonl] [--only N01]
"""
import argparse, json, sys
from pathlib import Path
from rich.console import Console
from common import load_notes, llm_find, redact, hybrid
from pii_regex import regex_find

def run_one(note, method):
    usage, secs, items = {}, 0.0, []
    if method == "regex":
        items = regex_find(note["text"])
    else:
        items, usage, secs, _ = llm_find(note["text"])
        if method == "hybrid":
            items = hybrid(note["text"], items, regex_find(note["text"]))
    return {"id": note["id"], "method": method, "items": items, "redacted": redact(note["text"], items),
            "usage": usage, "seconds": round(secs, 2)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="llm", choices=["regex", "llm", "hybrid"])
    ap.add_argument("--out")
    ap.add_argument("--only")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    con = Console(width=110)
    notes = [n for n in load_notes() if not a.only or n["id"] == a.only]
    done = set()
    if a.out and Path(a.out).exists():
        done = {json.loads(l)["id"] for l in Path(a.out).read_text().splitlines() if l.strip()}
    for n in notes:
        if n["id"] in done:
            continue
        row = run_one(n, a.method)
        if a.out:
            with open(a.out, "a") as f:
                f.write(json.dumps(row) + "\n")
        if a.show:
            con.print(f"[bold #C77DFF]{n['id']} original[/]  {n['text']}")
            con.print(f"[bold #B8E986]{n['id']} redacted[/]  {row['redacted']}")
            u = row["usage"]
            if u:
                con.print(f"[dim]{u.get('prompt_tokens')} prompt + {u.get('completion_tokens')} output tokens, {row['seconds']} s, on this box[/]")
        else:
            print(n["id"], row["seconds"], flush=True)
