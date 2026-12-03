#!/usr/bin/env python3
"""Ask Auto-Ontology a question over its REST interface (streaming).

Set AUTO_ONTOLOGY_URL (default http://127.0.0.1:3000) and AUTO_ONTOLOGY_TOKEN
in the environment. Mint the token in the Auto-Ontology user menu (it is shown once).
"""
import json, os, sys, requests

BASE = os.environ.get("AUTO_ONTOLOGY_URL", "http://127.0.0.1:3000")
TOKEN = os.environ.get("AUTO_ONTOLOGY_TOKEN")
if not TOKEN:
    sys.exit("Set AUTO_ONTOLOGY_TOKEN in the environment (user menu, New token).")

def ask(q, show_steps=True):
    r = requests.post(
        f"{BASE}/api/chat/completions",
        headers={"x-api-key": TOKEN},
        json={"question": q},
        stream=True,
        timeout=1800,
    )
    r.raise_for_status()
    ans = None
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data:"):
            continue
        payload = line.removeprefix("data:").strip()
        if payload == "[DONE]":
            break
        ev = json.loads(payload)
        if ev["type"] == "step" and show_steps and ev.get("phase") == "end":
            print("  step:", ev.get("node"), "-", (ev.get("thought") or "")[:110].replace("\n", " "), flush=True)
        elif ev["type"] == "result":
            ans = ev["answer"]
        elif ev["type"] == "error":
            raise SystemExit("error: " + ev["message"])
    return ans

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What was our revenue in October 2026?"
    print("Question:", q)
    a = ask(q)
    print("\nAnswer :", a["response"])
    print("\nSQL:\n" + (a.get("sql_code") or "(none)"))
    print("\nRows  :", str(a.get("sql_response_from_db"))[:300])
